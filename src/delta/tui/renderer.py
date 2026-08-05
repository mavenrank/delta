from __future__ import annotations

import os

from delta.config import Config
from delta.scanner import Repo

COL_REPO = 35
COL_BRANCH = 12
COL_STATUS = 10
COL_HEALTH = 10
COL_REMOTE = 16
COL_COMMIT = 12


def format_header() -> str:
    return (
        f"  {'Repo':<{COL_REPO}s} {'Branch':<{COL_BRANCH}s} {'Status':<{COL_STATUS}s} "
        f"{'Health':<{COL_HEALTH}s} {'Remote':<{COL_REMOTE}s} {'LastCommit':<{COL_COMMIT}s} Path"
    )


def format_repo_row(repo: Repo, all_repos: list[Repo], config: Config) -> str:
    name = _display_name(repo, all_repos)
    branch, status, health, remote, last_commit = _parse_git_info(repo, config)
    path = _shorten_path(repo.path)

    return (
        f"  {name:<{COL_REPO}s} {branch:<{COL_BRANCH}s} {status:<{COL_STATUS}s} "
        f"{health:<{COL_HEALTH}s} {remote:<{COL_REMOTE}s} {last_commit:<{COL_COMMIT}s} {path}"
    )


def _display_name(repo: Repo, all_repos: list[Repo]) -> str:
    name_counts: dict[str, int] = {}
    for r in all_repos:
        name_counts[r.name] = name_counts.get(r.name, 0) + 1

    if name_counts.get(repo.name, 0) > 1:
        parent = os.path.basename(os.path.dirname(repo.path))
        full = f"{parent}/{repo.name}"
        return _truncate(full, COL_REPO)
    return _truncate(repo.name, COL_REPO)


def _parse_git_info(repo: Repo, config: Config) -> tuple[str, str, str, str, str]:
    if not repo.git_info:
        return "-", "-", "-", "local", "-"

    gi = repo.git_info

    if gi.detached:
        branch = "(detached)"
    else:
        branch = _truncate(gi.branch, COL_BRANCH)

    status = _format_status(gi.status)
    health = str(gi.health)
    remote = gi.remote_summary()

    if gi.last_commit:
        last_commit = gi.last_commit.relative_time()
        if config.stale.enabled and gi.last_commit.is_stale(config.stale.threshold_days):
            last_commit = f"! {last_commit}"
    else:
        last_commit = "-"

    return branch, status, health, remote, last_commit


def _format_status(status) -> str:
    if status.is_clean:
        return "clean"
    has_mod = status.modified > 0
    has_stg = status.staged > 0
    has_new = status.untracked > 0
    types = sum([has_mod, has_stg, has_new])
    if types == 1:
        if has_mod:
            return "modified"
        if has_stg:
            return "staged"
        return "untracked"
    return "dirty"


def _shorten_path(p: str) -> str:
    home = os.path.expanduser("~")
    if p.startswith(home):
        p = "~" + p[len(home):]
    return p.replace("\\", "/")


def _truncate(s: str, n: int) -> str:
    if len(s) <= n:
        return s
    return s[: n - 3] + "..."
