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


def _is_repo(path: Path) -> bool:
    return (path / ".git").exists()


def _children(path: Path) -> list[Path]:
    try:
        entries = sorted(os.scandir(path), key=lambda e: e.name.lower())
    except OSError:
        return []
    return [Path(e.path) for e in entries
            if e.name not in SKIP and not e.name.startswith(".") and e.is_dir(follow_symlinks=False)
            and not os.path.isjunction(e.path)]


def _repos_under(path: Path, depth: int) -> list[Path]:
    found = [path] if _is_repo(path) else []
    if depth > 0:
        for child in _children(path):
            found += _repos_under(child, depth - 1)
    return found


def discover(folders: list[str], max_depth: int = 6) -> list[tuple[Path, bool]]:
    """Return (path, is_git). A top-level folder with no repo inside counts as a non-Git project."""
    found: dict[str, tuple[Path, bool]] = {}

    def add(path: Path, is_git: bool) -> None:
        found.setdefault(os.path.normcase(os.path.realpath(path)), (path, is_git))

    for folder in folders:
        root = expand(folder)
        if not root.is_dir():
            continue
        root_is_repo = _is_repo(root)
        if root_is_repo:
            add(root, True)
        for child in _children(root):
            repos = _repos_under(child, max_depth)
            for repo in repos:
                add(repo, True)
            if not repos and not root_is_repo:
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
