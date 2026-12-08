"""Read-only Git inspection. One checkout costs four git processes (five with stashes)."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

_ENV = {**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}
_HOSTS = {"github": "github.com", "codeberg": "codeberg.org", "gitlab": "gitlab.com"}


class GitError(RuntimeError):
    pass


def git(cwd: str | Path, *args: str, timeout: float = 60) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=False,
            encoding="utf-8", errors="replace", timeout=timeout, env=_ENV,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GitError(str(exc)) from exc
    if result.returncode:
        raise GitError(result.stderr.strip() or f"git {args[0]} exited {result.returncode}")
    return result.stdout


def remote_key(url: str) -> str | None:
    """Normalize a remote URL to host/owner/repo; None for local-path remotes."""
    url = url.strip()
    if not url or re.match(r"^([A-Za-z]:[\\/]|[/.~\\]|file:)", url):
        return None
    match = (re.match(r"^[a-z][a-z0-9+.-]*://(?:[^@/]+@)?([^/:]+)(?::\d+)?/(.+)$", url, re.IGNORECASE)
             or re.match(r"^(?:[^@/]+@)?([^/:]+):(.+)$", url))
    if not match:
        return None
    host, path = match.group(1).lower(), match.group(2).strip("/").lower().removesuffix(".git")
    host = next((real for prefix, real in _HOSTS.items() if host.startswith(prefix)), host)
    return f"{host}/{path}"


def _count(pattern: str, text: str) -> int:
    match = re.search(pattern, text)
    return int(match.group(1)) if match else 0


def inspect(path: str | Path) -> dict:
    path = Path(path)
    info: dict = {"path": str(path), "name": path.name, "git": True}
    try:
        status = git(path, "status", "--porcelain=v2", "--branch")
    except GitError as exc:
        info["error"] = str(exc)[:300]
        return info
    head = upstream = None
    ahead = behind = changed = untracked = 0
    for line in status.splitlines():
        if line.startswith("# branch.head "):
            head = line[14:]
        elif line.startswith("# branch.upstream "):
            upstream = line[18:]
        elif line.startswith("# branch.ab "):
            a, b = line[12:].split()
            ahead, behind = int(a), -int(b)
        elif line[:2] in ("1 ", "2 ", "u "):
            changed += 1
        elif line.startswith("? "):
            untracked += 1
    info.update(branch=None if head == "(detached)" else head, detached=head == "(detached)",
                upstream=upstream, ahead=ahead, behind=behind, changed=changed, untracked=untracked)

    refs = git(path, "for-each-ref", "--format=%(refname)%09%(upstream:short)%09%(upstream:track,nobracket)",
               "refs/heads", "refs/remotes", "refs/stash")
    branches, remote_branches, has_stash = [], [], False
    for line in refs.splitlines():
        ref, up, track = (line.split("\t") + ["", ""])[:3]
        if ref.startswith("refs/heads/"):
            branches.append({"name": ref[11:], "upstream": up or None, "gone": track == "gone",
                             "ahead": _count(r"ahead (\d+)", track), "behind": _count(r"behind (\d+)", track)})
        elif ref.startswith("refs/remotes/") and not ref.endswith("/HEAD"):
            remote_branches.append(ref[13:])
        elif ref == "refs/stash":
            has_stash = True
    for b in branches:
        if not b["upstream"]:
            b["on_remote"] = [r for r in remote_branches if r.split("/", 1)[-1] == b["name"]]
    tracked = {b["upstream"] for b in branches if b["upstream"]}
    local = {b["name"] for b in branches}
    info["branches"] = branches
    info["remote_only"] = [r for r in remote_branches if r not in tracked and r.split("/", 1)[-1] not in local]
    info["stashes"] = int(git(path, "rev-list", "--walk-reflogs", "--count", "refs/stash").strip() or 0) if has_stash else 0

    try:
        sha, when, subject = git(path, "log", "-1", "--format=%H%x09%ct%x09%s").rstrip("\n").split("\t", 2)
        info.update(head=sha, last_commit=int(when), subject=subject)
    except (GitError, ValueError):
        info.update(head=None, last_commit=0, subject="")
    try:
        lines = git(path, "config", "--get-regexp", r"^remote\..*\.url$").splitlines()
    except GitError:
        lines = []
    info["remotes"] = {line.split(" ", 1)[0][7:-4]: line.split(" ", 1)[1] for line in lines if " " in line}
    return info


def unpushed(info: dict) -> int:
    """Commits ahead of upstream, plus branches that exist on no remote (when remotes exist)."""
    total = sum(b["ahead"] for b in info.get("branches", []))
    if info.get("remotes"):
        total += sum(1 for b in info.get("branches", []) if not b["upstream"] and not b.get("on_remote"))
    return total
