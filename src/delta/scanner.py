from __future__ import annotations

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from typing import Iterator, Optional, TYPE_CHECKING

from delta.git_info import Info
from delta.git_ops import get_info

if TYPE_CHECKING:
    from delta.catalogue.models import Project

_SKIP_DIRS = frozenset({
    "node_modules", ".venv", "venv", "__pycache__", ".next", ".nuxt",
    "dist", "build", ".cache", "target", ".gradle", ".idea", ".vscode",
    "env", ".env", "vendor", "Pods", "bin", "obj", ".git", ".hg", ".svn",
    "site-packages", ".langchain-venv", "ephemeral", "Runner", "RunnerTests",
    "Flutter", "__pypackages__",
})
_PROJECT_MARKERS = frozenset({
    "package.json", "go.mod", "Cargo.toml", "requirements.txt", "pyproject.toml",
    "Makefile", "CMakeLists.txt", "pom.xml", "build.gradle", "package-lock.json",
    "yarn.lock", "pnpm-lock.yaml", "tsconfig.json", "composer.json", "setup.py", "setup.cfg",
})
_CODE_EXTS = frozenset({
    ".go", ".py", ".js", ".ts", ".jsx", ".tsx", ".c", ".cpp", ".h", ".hpp",
    ".rs", ".java", ".rb", ".php", ".cs", ".swift", ".kt",
})


@dataclass
class Repo:
    path: str
    name: str
    is_git: bool = False
    git_info: Optional[Info] = field(default=None)
    is_bare: bool = False
    discovery_error: str = ""
    project: Optional[Project] = field(default=None)


def scan_folders(folders: list[str]) -> list[Repo]:
    repos: list[Repo] = []
    visited: set[str] = set()
    for folder in folders:
        folder = os.path.abspath(os.path.expanduser(folder.strip().strip('"')))
        if os.path.isdir(folder):
            _walk(folder, repos, inside_project=False, visited=visited)
    return repos


def scan_folders_with_git_info(folders: list[str]) -> list[Repo]:
    repos = scan_folders(folders)
    for repo in repos:
        if repo.is_git and not repo.is_bare:
            repo.git_info = get_info(repo.path)
    return repos


def scan_folders_streaming(folders: list[str]) -> Iterator[Repo]:
    raw = scan_folders(folders)
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(raw)))) as executor:
        futures = {
            executor.submit(get_info, repo.path): repo
            for repo in raw if repo.is_git and not repo.is_bare
        }
        for future in as_completed(futures):
            repo = futures[future]
            repo.git_info = future.result()
            yield repo
    for repo in raw:
        if not repo.is_git or repo.is_bare:
            yield repo


def _git_root(path: str) -> tuple[bool, bool]:
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", path,
             "rev-parse", "--is-bare-repository"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        )
        if result.returncode:
            return False, False
        if result.stdout.strip() == "true":
            return True, True
        top = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", path,
             "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        )
        valid = top.returncode == 0 and (
            os.path.normcase(os.path.realpath(top.stdout.strip()))
            == os.path.normcase(os.path.realpath(path))
        )
        return valid, False
    except (OSError, subprocess.TimeoutExpired):
        return False, False


def _walk(root: str, repos: list[Repo], inside_project: bool, visited: set[str]) -> None:
    if os.path.islink(root) or os.path.isjunction(root):
        return
    key = os.path.normcase(os.path.realpath(root))
    if key in visited:
        return
    visited.add(key)
    try:
        entries = os.listdir(root)
    except OSError:
        return

    marker = ".git" in entries
    bare_marker = {"HEAD", "objects", "refs"}.issubset(entries)
    if marker or bare_marker:
        valid, bare = _git_root(root)
        repos.append(Repo(
            path=root, name=os.path.basename(root), is_git=valid, is_bare=bare,
            discovery_error="" if valid else "Git marker could not be validated",
        ))
        inside_project = True
        if bare:
            return
    elif not inside_project and (_is_code_project(entries) or _is_grouped_project(root, entries)):
        repos.append(Repo(path=root, name=os.path.basename(root)))
        inside_project = True

    for entry in entries:
        if entry in _SKIP_DIRS or entry.startswith("."):
            continue
        full = os.path.join(root, entry)
        if os.path.isdir(full):
            _walk(full, repos, inside_project=inside_project, visited=visited)


def _is_grouped_project(root: str, entries: list[str]) -> bool:
    code_children = 0
    for entry in entries:
        full = os.path.join(root, entry)
        if entry in _SKIP_DIRS or entry.startswith(".") or not os.path.isdir(full):
            continue
        try:
            child_entries = os.listdir(full)
        except OSError:
            continue
        if ".git" in child_entries:
            return False
        if _PROJECT_MARKERS.intersection(child_entries):
            code_children += 1
    return code_children >= 2


def _is_code_project(entries: list[str]) -> bool:
    return bool(_PROJECT_MARKERS.intersection(entries)) or any(
        os.path.splitext(entry)[1] in _CODE_EXTS for entry in entries
    )
