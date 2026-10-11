"""Sorting recovered from the saved TUI stash and extended for catalogue categories."""
from __future__ import annotations

import os

from delta.scanner import Repo

SORT_MODES = ("name", "folder", "remote", "recent", "category", "health")


def sort_repos(repos: list[Repo], mode: str) -> list[Repo]:
    def key(repo: Repo):
        name = repo.name.casefold()
        if mode == "folder":
            return os.path.dirname(repo.path).casefold(), name, repo.path
        if mode == "remote":
            remote = repo.git_info.remote_summary() if repo.git_info else "local"
            return remote, name, repo.path
        if mode == "recent":
            date = repo.git_info.last_commit.date if repo.git_info and repo.git_info.last_commit else 0
            return -date, name, repo.path
        if mode == "category":
            return repo.project.category.value if repo.project else "unclassified", name, repo.path
        if mode == "health":
            return str(repo.git_info.health) if repo.git_info else "unknown", name, repo.path
        return name, repo.path
    return sorted(repos, key=key)


def next_sort_mode(mode: str) -> str:
    return SORT_MODES[(SORT_MODES.index(mode) + 1) % len(SORT_MODES)]
