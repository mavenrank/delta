"""Find checkouts under the scan folders and inspect them in parallel."""
from __future__ import annotations

import os
import platform
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from delta import __version__
from delta.config import Config, expand
from delta.gitstate import config_urls, inspect, stamp, watch_paths
from delta.remotes import local_accounts
from delta.t3 import threads, workspaces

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


def _repos_under(path: str, depth: int, skip=lambda p: False) -> list[str]:
    if skip(path):
        return []  # excluded: not even listed
    has_git, children = _list(path)
    found = [path] if has_git else []
    if depth > 0 and len(children) <= WIDE:
        for child in children:
            found += _repos_under(child, depth - 1, skip)
    return found


def discover(folders: list[str], max_depth: int = 6, repos_only: list[str] = (),
             skip=lambda p: False, workers: int = 8) -> list[tuple[Path, bool]]:
    """Return (path, is_git). A top-level folder with no repo inside counts as a non-Git project,
    except under a repos_only folder (a mixed ~/Documents), where only repos count.

    Repos nested inside repos (clones under tmp/, vendored projects) are found too."""
    found: dict[str, tuple[Path, bool]] = {}

    def add(path: str, is_git: bool) -> None:
        found.setdefault(os.path.normcase(os.path.realpath(path)), (Path(path), is_git))

    only = {os.path.normcase(os.path.abspath(expand(f))) for f in repos_only}
    roots = []
    for folder in folders:
        root = expand(folder)
        if root.is_dir() and not skip(str(root)):
            root_is_repo, children = _list(str(root))
            plain_ok = not root_is_repo and os.path.normcase(os.path.abspath(root)) not in only
            roots.append((str(root), root_is_repo, plain_ok, children))
    jobs = [child for *_, children in roots for child in children]
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        walked = dict(zip(jobs, pool.map(lambda c: _repos_under(c, max_depth, skip), jobs), strict=True))
    for root, root_is_repo, plain_ok, children in roots:
        if root_is_repo:
            add(root, True)
        for child in children:
            for repo in walked[child]:
                add(repo, True)
            if not walked[child] and plain_ok and not skip(child):
                add(child, False)
    return list(found.values())


def _folder_info(path: Path) -> dict:
    try:
        newest = max((e.stat().st_mtime for e in os.scandir(path)), default=path.stat().st_mtime)
    except OSError:
        newest = 0
    return {"path": str(path), "name": path.name, "git": False, "last_commit": int(newest)}


def with_workspaces(found: list[tuple[Path, bool]], spaces: list[tuple[str, str]]) -> tuple[list, dict]:
    """Add T3 project folders the scan missed. Returns (found, {normalised path: T3 title}).

    A plain folder that holds other checkouts (a T3 project opened on ~/Repos) is a container,
    not a project: it is skipped."""
    seen = {os.path.normcase(os.path.realpath(p)) for p, _ in found}
    titles = {}
    for root, title in spaces:
        path = Path(root)
        key = os.path.normcase(os.path.realpath(path))
        titles[key] = title
        is_git = (path / ".git").exists()
        if not is_git and any(s.startswith(key.rstrip(os.sep) + os.sep) for s in seen):
            continue
        if key not in seen and path.is_dir():
            seen.add(key)
            found.append((path, is_git))
    return found, titles


def _containers(folders: list[str], found: list[tuple[Path, bool]]) -> list[str]:
    """The scan folders, and their subfolders that are not projects themselves (folders of projects):
    cloning, moving or deleting a project changes one of their timestamps. Project folders are left out,
    since files come and go in them all the time."""
    projects = {os.path.normcase(str(p)) for p, _ in found}
    paths = []
    for folder in folders:
        root = expand(folder)
        if root.is_dir():
            paths.append(str(root))
            paths += [c for c in _list(str(root))[1] if os.path.normcase(c) not in projects]
    return paths


def _stamps(paths: list[str]) -> dict[str, list | None]:
    return dict(zip(paths, stamp(paths), strict=True))


def scan(cfg: Config, previous: dict | None = None, memo: dict | None = None) -> dict:
    """Inspect this machine's checkouts.

    With `previous` (the last snapshot) and `memo` (what the last scan watched), the scan looks for
    changes only: the folder walk is skipped when no scan folder or project folder changed, and a
    checkout whose Git files (watch_paths) still have the same timestamps keeps its last result
    without running Git. `memo` is updated in place. Without them, everything is inspected."""
    quick = previous is not None and memo is not None
    memo = memo if memo is not None else {}
    spaces = [(root, title) for root, title in workspaces(cfg) if not cfg.is_excluded(root)]
    roots = memo.get("roots") or {}
    if quick and roots and memo.get("found") is not None and _stamps(list(roots)) == roots \
            and sorted(memo.get("folders") or []) == sorted(cfg.scan_folders):
        found = [(Path(p), g) for p, g in memo["found"]]
    else:
        found = discover(cfg.scan_folders, repos_only=cfg.repos_only, skip=cfg.is_excluded, workers=cfg.scan_workers)
        found = [(p, g) for p, g in found if not cfg.is_excluded(p) and not (g and cfg.excluded_alias(config_urls(p)))]
        memo["found"], memo["folders"] = [[str(p), g] for p, g in found], list(cfg.scan_folders)
        memo["roots"] = _stamps(_containers(cfg.scan_folders, found))
    walked = {p for p, _ in memo["found"]}
    found, titles = with_workspaces(list(found), spaces)
    found = [(p, g) for p, g in found if not cfg.is_excluded(p)
             and (str(p) in walked or not (g and cfg.excluded_alias(config_urls(p))))]
    last = {c["path"]: c for c in (previous or {}).get("checkouts", [])} if quick else {}
    old_marks = memo.get("checkouts") or {}
    marks: dict[str, dict] = {}
    inspected: list[str] = []

    def look(item: tuple[Path, bool]) -> dict:
        path, is_git = item
        if not is_git:
            return _folder_info(path)
        key = str(path)
        mark = old_marks.get(key) if quick else None
        if mark and key in last and stamp(mark["paths"]) == mark["stamp"]:  # errors too, until something changes
            marks[key] = mark
            return dict(last[key])
        paths = watch_paths(path)
        before = stamp(paths)
        info = inspect(path)
        inspected.append(key)
        if before == stamp(paths):  # unchanged while Git looked: safe to trust next time
            marks[key] = {"paths": paths, "stamp": before}
        return info

    with ThreadPoolExecutor(max_workers=max(1, cfg.scan_workers)) as pool:
        checkouts = list(pool.map(look, found))
    memo["checkouts"] = marks
    memo["inspected"] = len(inspected)
    checkouts = [c for c in checkouts if not cfg.is_excluded_checkout(c)]  # e.g. an alias set through an include
    for checkout in checkouts:
        for key in ("t3_project", "private", "risk_since"):  # set again below and by mark_risk
            checkout.pop(key, None)
        if title := titles.get(os.path.normcase(os.path.realpath(checkout["path"]))):
            checkout["t3_project"] = title
    for checkout in checkouts:
        if cfg.is_private_path(checkout["path"]):
            checkout["private"] = True
    return {
        "machine": cfg.machine_name, "os": platform.system(), "delta": __version__,
        "taken_at": datetime.now(UTC).isoformat(timespec="seconds"), "checkouts": checkouts,
        "threads": [t for t in threads(cfg) if not cfg.is_excluded(t.get("path") or "")],
        "accounts": local_accounts(cfg),
    }
