from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Iterator, Optional

from delta.git_info import Info
from delta.git_ops import get_info

_SKIP_DIRS = frozenset({
    "node_modules", ".venv", "venv", "__pycache__",
    ".next", ".nuxt", "dist", "build", ".cache",
    "target", ".gradle", ".idea", ".vscode",
    "env", ".env", "vendor", "Pods", "bin", "obj",
    ".git", ".hg", ".svn", "site-packages",
    ".langchain-venv", "ephemeral", "Runner",
    "RunnerTests", "Flutter", "__pypackages__",
})

_PROJECT_MARKERS = frozenset({
    "package.json", "go.mod", "Cargo.toml",
    "requirements.txt", "pyproject.toml",
    "Makefile", "CMakeLists.txt", "pom.xml",
    "build.gradle", "package-lock.json",
    "yarn.lock", "pnpm-lock.yaml",
    "tsconfig.json", "composer.json",
    "setup.py", "setup.cfg",
})

_CODE_EXTS = frozenset({
    ".go", ".py", ".js", ".ts", ".jsx", ".tsx",
    ".c", ".cpp", ".h", ".hpp", ".rs", ".java",
    ".rb", ".php", ".cs", ".swift", ".kt",
})

_CONTAINER_THRESHOLD = 3


@dataclass
class Repo:
    path: str
    name: str
    is_git: bool = False
    git_info: Optional[Info] = field(default=None)


def scan_folders(folders: list[str]) -> list[Repo]:
    repos: list[Repo] = []
    for folder in folders:
        folder = os.path.normpath(os.path.expanduser(folder.strip().strip('"')))
        if not os.path.isdir(folder):
            continue
        _walk(folder, repos, inside_git=False)
    return _dedup(repos)


def scan_folders_with_git_info(folders: list[str]) -> list[Repo]:
    repos = scan_folders(folders)
    for repo in repos:
        if repo.is_git:
            repo.git_info = get_info(repo.path)
    return repos


def scan_folders_streaming(folders: list[str]) -> Iterator[Repo]:
    raw: list[Repo] = []
    for folder in folders:
        folder = os.path.normpath(os.path.expanduser(folder.strip().strip('"')))
        if not os.path.isdir(folder):
            continue
        _walk(folder, raw, inside_git=False)
    raw = _dedup(raw)
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(raw)))) as executor:
        futures = {
            executor.submit(get_info, repo.path): repo
            for repo in raw if repo.is_git
        }
        for future in as_completed(futures):
            repo = futures[future]
            repo.git_info = future.result()
            yield repo

    for repo in raw:
        if not repo.is_git:
            yield repo


def _walk(root: str, repos: list[Repo], inside_git: bool) -> None:
    try:
        entries = os.listdir(root)
    except PermissionError:
        return

    has_git = ".git" in entries

    if has_git:
        subrepo_count = _count_subrepos(root, entries)
        is_container = subrepo_count >= _CONTAINER_THRESHOLD

        if not is_container:
            repos.append(Repo(path=root, name=os.path.basename(root), is_git=True))

        for entry in entries:
            full = os.path.join(root, entry)
            if not os.path.isdir(full) or _should_skip(entry):
                continue
            _walk(full, repos, inside_git=True)
        return

    if not inside_git:
        if _is_grouped_project(root, entries):
            repos.append(Repo(path=root, name=os.path.basename(root), is_git=False))
            return

        if _is_code_project(root, entries) and not _has_git_subrepo(root, entries):
            repos.append(Repo(path=root, name=os.path.basename(root), is_git=False))
            return

    for entry in entries:
        full = os.path.join(root, entry)
        if not os.path.isdir(full) or _should_skip(entry):
            continue
        _walk(full, repos, inside_git=inside_git)


def _should_skip(name: str) -> bool:
    return name in _SKIP_DIRS or name.startswith(".")


def _count_subrepos(root: str, entries: list[str]) -> int:
    count = 0
    for entry in entries:
        if not os.path.isdir(os.path.join(root, entry)) or _should_skip(entry):
            continue
        if os.path.isdir(os.path.join(root, entry, ".git")):
            count += 1
    return count


def _has_git_subrepo(root: str, entries: list[str]) -> bool:
    for entry in entries:
        if not os.path.isdir(os.path.join(root, entry)) or _should_skip(entry):
            continue
        if os.path.isdir(os.path.join(root, entry, ".git")):
            return True
    return False


def _is_grouped_project(root: str, entries: list[str]) -> bool:
    code_children = 0
    for entry in entries:
        if not os.path.isdir(os.path.join(root, entry)) or _should_skip(entry):
            continue
        subdir = os.path.join(root, entry)
        if os.path.isdir(os.path.join(subdir, ".git")):
            return False
        try:
            sub_entries = os.listdir(subdir)
        except PermissionError:
            continue
        for sub_entry in sub_entries:
            if sub_entry in _PROJECT_MARKERS:
                code_children += 1
                break
    return code_children >= 2


def _is_code_project(root: str, entries: list[str]) -> bool:
    for entry in entries:
        if entry == ".git":
            return False
        if entry in _PROJECT_MARKERS:
            return True
        _, ext = os.path.splitext(entry)
        if ext.lower() in _CODE_EXTS:
            return True
    return False


def _dedup(repos: list[Repo]) -> list[Repo]:
    seen: set[str] = set()
    result: list[Repo] = []
    for repo in repos:
        if repo.path not in seen:
            seen.add(repo.path)
            result.append(repo)
    return result
