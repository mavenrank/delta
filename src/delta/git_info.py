from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Optional


class Health(IntEnum):
    CLEAN = 0
    AHEAD = 1
    BEHIND = 2
    DIVERGED = 3
    DIRTY = 4
    DETACHED = 5
    UNKNOWN = 6

    def __str__(self) -> str:
        return {
            0: "clean", 1: "ahead", 2: "behind", 3: "diverged",
            4: "dirty", 5: "detached", 6: "unknown",
        }.get(int(self), "unknown")


@dataclass
class Status:
    modified: int = 0
    untracked: int = 0
    staged: int = 0
    is_clean: bool = True


@dataclass
class Commit:
    message: str = ""
    date: float = 0.0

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

    def is_stale(self, threshold_days: int = 90) -> bool:
        if self.date == 0.0:
            return False
        return (time.time() - self.date) > threshold_days * 86400


@dataclass
class Remote:
    name: str
    url: str
    direction: str = "fetch"


def remote_label(url: str) -> str:
    for pattern, label in [
        ("github.com", "github"), ("codeberg.org", "codeberg"),
        ("gitlab.com", "gitlab"), ("bitbucket.org", "bitbucket"),
        ("sr.ht", "sourcehut"), ("forgejo", "forgejo"),
        ("gitea.com", "gitea"), ("gitea.", "gitea"),
        ("notabug.org", "notabug"),
    ]:
        if pattern in url:
            return label
    return "remote"


@dataclass
class Info:
    path: str = ""
    branch: str = "unknown"
    status: Status = field(default_factory=Status)
    health: Health = Health.UNKNOWN
    ahead: int = 0
    behind: int = 0
    last_commit: Optional[Commit] = None
    remotes: list[Remote] = field(default_factory=list)
    detached: bool = False
    error: Optional[str] = None

    def has_remote(self) -> bool:
        return len(self.remotes) > 0

    def remote_summary(self) -> str:
        if not self.remotes:
            return "local"
        labels: list[str] = []
        seen: set[str] = set()
        for r in self.remotes:
            label = remote_label(r.url)
            if label not in seen:
                seen.add(label)
                labels.append(label)
        return "+".join(labels)


def determine_health(info: Info) -> Health:
    if info.detached:
        return Health.DETACHED
    if not info.status.is_clean:
        return Health.DIRTY
    if info.ahead > 0 and info.behind > 0:
        return Health.DIVERGED
    if info.ahead > 0:
        return Health.AHEAD
    if info.behind > 0:
        return Health.BEHIND
    return Health.CLEAN
