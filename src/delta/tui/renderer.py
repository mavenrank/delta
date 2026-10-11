from __future__ import annotations

import os

from delta.config import Config
from delta.scanner import Repo

COL_REPO = 25
COL_CATEGORY = 12
COL_BRANCH = 12
COL_STATE = 10
COL_REMOTE = 10


def format_header() -> str:
    return (
        f"{'Repository':<{COL_REPO}} {'Category':<{COL_CATEGORY}} "
        f"{'Branch':<{COL_BRANCH}} {'State':<{COL_STATE}} {'Remote':<{COL_REMOTE}}"
    )


def format_repo_row(repo: Repo, all_repos: list[Repo], config: Config) -> str:
    name = _display_name(repo, all_repos)
    category = repo.project.category.value if repo.project else "unclassified"
    info = repo.git_info
    branch = "(detached)" if info and info.detached else (info.branch if info else "-")
    state = str(info.health) if info and not info.error else (
        "invalid" if repo.discovery_error else "bare" if repo.is_bare else "unknown" if repo.is_git else "no Git")
    remote = info.remote_summary() if info else "local"
    return (
        f"{name:<{COL_REPO}} {_truncate(category, COL_CATEGORY):<{COL_CATEGORY}} "
        f"{_truncate(branch, COL_BRANCH):<{COL_BRANCH}} {_truncate(state, COL_STATE):<{COL_STATE}} "
        f"{_truncate(remote, COL_REMOTE):<{COL_REMOTE}}"
    )


def _display_name(repo: Repo, all_repos: list[Repo]) -> str:
    repeated = sum(r.name == repo.name for r in all_repos) > 1
    name = f"{os.path.basename(os.path.dirname(repo.path))}/{repo.name}" if repeated else repo.name
    return _truncate(name, COL_REPO)


def _truncate(value: str, width: int) -> str:
    return value if len(value) <= width else value[:width - 3] + "..."
