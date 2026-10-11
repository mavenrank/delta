from __future__ import annotations

import subprocess
from typing import Optional

from delta.git_info import (
    Info, Status, Commit, Remote, Health, determine_health,
)


def _run_git(path: str, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", path, *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        )
        return result.stdout.strip() if result.returncode == 0 else ""
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return ""


def get_info(path: str) -> Info:
    info = Info(path=path)

    branch, status, ahead, behind, detached = _get_status_snapshot(path)
    if not branch:
        info.error = "could not get branch"
        return info
    info.branch = branch
    info.detached = detached
    info.status = status
    info.last_commit = _get_last_commit(path)
    info.ahead, info.behind = ahead, behind
    info.remotes = _get_remotes(path)
    info.health = determine_health(info)
    return info


def _get_status_snapshot(path: str) -> tuple[str, Status, int, int, bool]:
    output = _run_git(path, "status", "--porcelain=v1", "-b", "--ahead-behind")
    if not output:
        return "", Status(is_clean=True), 0, 0, False

    s = Status(is_clean=True)
    branch = ""
    ahead = behind = 0
    detached = False
    for line in output.split("\n"):
        if line.startswith("## "):
            tracking = line[3:]
            branch = tracking.split("...", 1)[0].strip()
            detached = branch.startswith("HEAD")
            for prefix in ("No commits yet on ", "Initial commit on "):
                if branch.startswith(prefix):
                    branch = branch[len(prefix):]
            if detached:
                branch = "HEAD"
            if "[" in tracking and "]" in tracking:
                details = tracking.split("[", 1)[1].split("]", 1)[0]
                for part in details.split(","):
                    value = part.strip().split()
                    if len(value) == 2:
                        try:
                            if value[0] == "ahead":
                                ahead = int(value[1])
                            elif value[0] == "behind":
                                behind = int(value[1])
                        except ValueError:
                            pass
            continue
        if len(line) < 2:
            continue
        x, y = line[0], line[1]
        if x == "?" and y == "?":
            s.untracked += 1
        else:
            if x != " " and x != "?":
                s.staged += 1
            if y != " " and y != "?":
                s.modified += 1
            if y == "?":
                s.untracked += 1
    s.is_clean = s.modified == 0 and s.untracked == 0 and s.staged == 0
    return branch, s, ahead, behind, detached


def _get_last_commit(path: str) -> Optional[Commit]:
    output = _run_git(path, "log", "-1", "--format=%s|%ct")
    if not output:
        return None
    parts = output.rsplit("|", 1)
    if len(parts) != 2:
        return None
    try:
        return Commit(message=parts[0], date=float(parts[1]))
    except ValueError:
        return None


def _get_remotes(path: str) -> list[Remote]:
    output = _run_git(path, "remote", "-v")
    if not output:
        return []
    seen: set[str] = set()
    remotes: list[Remote] = []
    for line in output.split("\n"):
        parts = line.split()
        if len(parts) < 2:
            continue
        name, url = parts[0], parts[1]
        direction = parts[2].strip("()") if len(parts) > 2 else "fetch"
        key = f"{name}|{url}|{direction}"
        if key not in seen:
            seen.add(key)
            remotes.append(Remote(name=name, url=url, direction=direction))
    return remotes


def _get_ahead_behind(path: str) -> tuple[int, int]:
    output = _run_git(path, "rev-list", "--left-right", "--count", "HEAD...@{upstream}")
    if not output:
        return 0, 0
    parts = output.split()
    if len(parts) != 2:
        return 0, 0
    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return 0, 0
