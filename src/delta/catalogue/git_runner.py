from __future__ import annotations

import os
from delta.core.runtime import git
from pathlib import Path

from delta.catalogue.models import validate_url


run = git


def root_check(path: str) -> None:
    if not Path(path).is_dir():
        raise ValueError("checkout folder is missing")
    if run(path, "rev-parse", "--is-bare-repository") == "true":
        raise ValueError("working-tree operations do not support bare repositories")
    actual = run(path, "rev-parse", "--show-toplevel")
    if os.path.normcase(os.path.realpath(actual)) != os.path.normcase(os.path.realpath(path)):
        raise ValueError("path is not the repository root")


def clean_branch(path: str) -> tuple[str, str]:
    root_check(path)
    status = run(path, "status", "--porcelain=v1", "--untracked-files=all")
    if status:
        raise ValueError("checkout has local changes; review them before updating or publishing")
    try:
        branch = run(path, "symbolic-ref", "--quiet", "--short", "HEAD")
    except ValueError as exc:
        raise ValueError("checkout has detached HEAD") from exc
    head = run(path, "rev-parse", "--verify", "HEAD")
    return branch, head


def fetch_url(path: str, remote: str, expected: str = "") -> str:
    url = run(path, "remote", "get-url", remote)
    validate_url(url)
    raw = run(path, "config", "--get", f"remote.{remote}.url")
    if expected and expected not in {url, raw}:
        raise ValueError("selected remote differs from the saved upstream URL; review its configuration")
    return url


def common_dir(path: str) -> str:
    root = Path(path)
    if not root.is_dir() or not ((root / ".git").exists() or (root / "objects").is_dir()):
        return ""
    try:
        return run(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
    except ValueError:
        return ""
