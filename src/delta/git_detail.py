from __future__ import annotations

import subprocess
import time
from dataclasses import dataclass
from typing import Optional


@dataclass
class LogEntry:
    hash: str = ""
    short_hash: str = ""
    message: str = ""
    author: str = ""
    date: float = 0.0
    refs: str = ""

    def relative_time(self) -> str:
        if self.date == 0.0:
            return ""
        delta = time.time() - self.date
        if delta < 3600:
            return f"{int(delta // 60)}m ago"
        if delta < 86400:
            return f"{int(delta // 3600)}h ago"
        if delta < 30 * 86400:
            return f"{int(delta // 86400)}d ago"
        if delta < 365 * 86400:
            return f"{int(delta // (30 * 86400))}mo ago"
        return f"{int(delta // (365 * 86400))}y ago"


@dataclass
class Branch:
    name: str
    is_remote: bool = False
    is_current: bool = False
    tracking: str = ""
    ahead: int = 0
    behind: int = 0


@dataclass
class StashEntry:
    index: int
    message: str
    date: float = 0.0


def _run_git(path: str, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", path, *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        )
        return result.stdout.strip() if result.returncode == 0 else ""
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return ""


def get_log(path: str, count: int = 20) -> list[LogEntry]:
    fmt = "%H%x00%h%x00%s%x00%an%x00%ct%x00%D"
    output = _run_git(path, "log", f"-{count}", f"--format={fmt}")
    if not output:
        return []
    entries: list[LogEntry] = []
    for line in output.split("\n"):
        parts = line.split("\0", 5)
        if len(parts) < 5:
            continue
        try:
            date = float(parts[4])
        except ValueError:
            date = 0.0
        refs = parts[5] if len(parts) > 5 else ""
        entries.append(LogEntry(
            hash=parts[0], short_hash=parts[1],
            message=parts[2], author=parts[3],
            date=date, refs=refs,
        ))
    return entries


def get_branches(path: str) -> list[Branch]:
    branches: list[Branch] = []
    current = _run_git(path, "rev-parse", "--abbrev-ref", "HEAD")

    output = _run_git(path, "branch", "-vv", "--no-color")
    if output:
        for line in output.split("\n"):
            line = line.strip()
            if not line:
                continue
            is_current = line.startswith("*")
            if is_current:
                line = line[1:].strip()
            parts = line.split()
            if not parts:
                continue
            name = parts[0]
            tracking, ahead, behind = _parse_tracking(line)
            branches.append(Branch(
                name=name, is_current=is_current and name == current,
                tracking=tracking, ahead=ahead, behind=behind,
            ))

    remote_output = _run_git(path, "branch", "-r", "--no-color")
    if remote_output:
        for line in remote_output.split("\n"):
            line = line.strip()
            if not line or "HEAD" in line:
                continue
            branches.append(Branch(name=line, is_remote=True))
    return branches


def _parse_tracking(line: str) -> tuple[str, int, int]:
    tracking, ahead, behind = "", 0, 0
    start = line.find("[")
    if start == -1:
        return tracking, ahead, behind
    end = line.find("]", start)
    if end == -1:
        return tracking, ahead, behind
    info = line[start + 1:end]
    tracking = info.split(":")[0].strip()
    if "ahead" in info:
        try:
            idx = info.index("ahead")
            ahead = int(info[idx + 5:].strip().split()[0].rstrip(","))
        except (ValueError, IndexError):
            pass
    if "behind" in info:
        try:
            idx = info.index("behind")
            behind = int(info[idx + 6:].strip().split()[0].rstrip(","))
        except (ValueError, IndexError):
            pass
    return tracking, ahead, behind


def get_stash(path: str) -> list[StashEntry]:
    output = _run_git(path, "stash", "list", "--format=%gd|%s|%ct")
    if not output:
        return []
    entries: list[StashEntry] = []
    for line in output.split("\n"):
        parts = line.split("|", 2)
        if len(parts) < 2:
            continue
        try:
            idx = int(parts[0].replace("stash@{", "").replace("}", ""))
        except ValueError:
            idx = 0
        try:
            date = float(parts[2]) if len(parts) > 2 else 0.0
        except ValueError:
            date = 0.0
        entries.append(StashEntry(index=idx, message=parts[1], date=date))
    return entries
