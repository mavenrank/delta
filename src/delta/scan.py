"""Find checkouts under the scan folders and inspect them in parallel."""
from __future__ import annotations

import os
import platform
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from delta import __version__
from delta.config import Config, expand
from delta.gitstate import inspect
from delta.t3 import threads

SKIP = frozenset({
    "node_modules", ".venv", "venv", "env", "__pycache__", "dist", "build", "target", "vendor",
    ".next", ".nuxt", ".cache", ".gradle", ".idea", ".vscode", "bin", "obj", "Pods", "site-packages",
})


def _list(path: str) -> tuple[bool, list[str]]:
    """One directory read: (has .git, child folders worth descending into)."""
    try:
        with os.scandir(path) as entries:
            has_git, children = False, []
            for e in entries:
                if e.name == ".git":
                    has_git = True
                elif (e.name not in SKIP and not e.name.startswith(".") and e.is_dir(follow_symlinks=False)
                      and not e.is_junction()):
                    children.append(e.path)
    except OSError:
        return False, []
    return has_git, sorted(children, key=str.lower)


WIDE = 150  # a folder with more subfolders than this is data (per-item dirs), not code


def _repos_under(path: str, depth: int) -> list[str]:
    has_git, children = _list(path)
    found = [path] if has_git else []
    if depth > 0 and len(children) <= WIDE:
        for child in children:
            found += _repos_under(child, depth - 1)
    return found


def discover(folders: list[str], max_depth: int = 6) -> list[tuple[Path, bool]]:
    """Return (path, is_git). A top-level folder with no repo inside counts as a non-Git project.

    Repos nested inside repos (clones under tmp/, vendored projects) are found too."""
    found: dict[str, tuple[Path, bool]] = {}

    def add(path: str, is_git: bool) -> None:
        found.setdefault(os.path.normcase(os.path.realpath(path)), (Path(path), is_git))

    roots = []
    for folder in folders:
        root = expand(folder)
        if root.is_dir():
            root_is_repo, children = _list(str(root))
            roots.append((str(root), root_is_repo, children))
    jobs = [child for _, _, children in roots for child in children]
    with ThreadPoolExecutor(max_workers=8) as pool:
        walked = dict(zip(jobs, pool.map(lambda c: _repos_under(c, max_depth), jobs), strict=True))
    for root, root_is_repo, children in roots:
        if root_is_repo:
            add(root, True)
        for child in children:
            for repo in walked[child]:
                add(repo, True)
            if not walked[child] and not root_is_repo:
                add(child, False)
    return list(found.values())


def _folder_info(path: Path) -> dict:
    try:
        newest = max((e.stat().st_mtime for e in os.scandir(path)), default=path.stat().st_mtime)
    except OSError:
        newest = 0
    return {"path": str(path), "name": path.name, "git": False, "last_commit": int(newest)}


def scan(cfg: Config) -> dict:
    found = discover(cfg.scan_folders)
    with ThreadPoolExecutor(max_workers=8) as pool:
        checkouts = list(pool.map(lambda f: inspect(f[0]) if f[1] else _folder_info(f[0]), found))
    for checkout in checkouts:
        if cfg.is_private_path(checkout["path"]):
            checkout["private"] = True
    return {
        "machine": cfg.machine_name, "os": platform.system(), "delta": __version__,
        "taken_at": datetime.now(UTC).isoformat(timespec="seconds"), "checkouts": checkouts,
        "threads": threads(cfg),
    }
