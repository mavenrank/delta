"""Read-only Git inspection. One checkout costs two git processes."""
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
    if "." not in host:  # an ssh alias such as github-fleet; real hostnames (gitlab.futo.org) stay
        host = next((real for prefix, real in _HOSTS.items() if host.startswith(prefix)), host)
    return f"{host}/{path}"


def _count(pattern: str, text: str) -> int:
    match = re.search(pattern, text)
    return int(match.group(1)) if match else 0


def _config_file(path: Path) -> Path | None:
    """The repository's config file, following worktree/submodule gitfiles; None if unsure."""
    dot = path / ".git"
    if dot.is_dir():
        return dot / "config"
    try:
        text = dot.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    if not text.startswith("gitdir:"):
        return None
    gitdir = Path(text[7:].strip())
    gitdir = gitdir if gitdir.is_absolute() else (path / gitdir)
    common = gitdir / "commondir"
    if common.exists():
        gitdir = gitdir / common.read_text(encoding="utf-8").strip()
    return gitdir / "config"


def ssh_alias(url: str) -> str | None:
    """The SSH host alias a remote goes through (github-fleet in git@github-fleet:o/r), else None.

    A host with no dot (and not localhost) can only resolve through ~/.ssh/config, often to a deploy key."""
    url = url.strip()
    if re.match(r"^[A-Za-z]:[\\/]", url):
        return None
    match = (re.match(r"^ssh://(?:[^@/]+@)?([^/:]+)", url, re.IGNORECASE)
             or (None if "://" in url else re.match(r"^(?:[^@/]+@)?([^/:]+):", url)))
    host = match.group(1).lower() if match else ""
    return host if host and "." not in host and host != "localhost" else None


def _git_dirs(path: Path) -> tuple[Path, Path] | None:
    """(the checkout's own git dir, the common git dir), following worktree/submodule gitfiles."""
    dot = path / ".git"
    if dot.is_dir():
        return dot, dot
    config = _config_file(path)
    if config is None:
        return None
    try:
        text = dot.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    own = Path(text[7:].strip())
    return (own if own.is_absolute() else path / own), config.parent


def watch_paths(path: str | Path) -> list[str]:
    """The files and folders whose timestamps change when Git's view of the checkout changes.

    A commit, checkout, branch or tag change, fetch, push, pull, stash or index refresh (git add, an
    editor's git status) each touches one of them; refs are written by renaming a lock file, which
    changes the folder's timestamp, so the ref folders cover every branch. Listed once per full
    inspection; later checks only stat them (no Git process, no file contents)."""
    path = Path(path)
    dirs = _git_dirs(path)
    if dirs is None:
        return [str(path / ".git")]
    own, common = dirs
    # The .git folder's own timestamp is left out: every git command's lock file changes it.
    gitfile = [] if (path / ".git").is_dir() else [path / ".git"]
    paths = [*gitfile, *(own / n for n in ("HEAD", "index", "logs/HEAD", "ORIG_HEAD")),
             *(common / n for n in ("packed-refs", "config", "FETCH_HEAD", "refs/stash", "logs/refs/stash"))]
    for top in (common / "refs",):
        for dirpath, dirnames, _ in os.walk(top):
            dirnames[:] = [d for d in dirnames if d != "tags"]  # tags rarely matter and can be many
            paths.append(Path(dirpath))
    return [str(p) for p in dict.fromkeys(paths)]


def stamp(paths: list[str]) -> list:
    """(mtime_ns, size) of each path, None when missing: a stat each, nothing read."""
    out = []
    for p in paths:
        try:
            st = os.stat(p)
            out.append([st.st_mtime_ns, st.st_size])
        except OSError:
            out.append(None)
    return out


def config_urls(path: Path) -> list[str]:
    """Remote URLs read from the repo's config file only: no git process, nothing in the work tree."""
    config = _config_file(path)
    try:
        text = config.read_text(encoding="utf-8", errors="replace") if config else ""
    except OSError:
        return []
    return re.findall(r"^\s*url\s*=\s*(\S+)\s*$", text, re.MULTILINE | re.IGNORECASE)


def _remotes(path: Path) -> dict[str, str]:
    """Remote URLs read straight from the config file (no process); falls back to git for includes."""
    config = _config_file(path)
    try:
        lines = config.read_text(encoding="utf-8", errors="replace").splitlines() if config else None
    except OSError:
        lines = None
    if lines is None or any(re.match(r"\s*\[\s*include", line, re.IGNORECASE) for line in lines):
        try:
            out = git(path, "config", "--get-regexp", r"^remote\..*\.url$").splitlines()
        except GitError:
            return {}
        return {line.split(" ", 1)[0][7:-4]: line.split(" ", 1)[1] for line in out if " " in line}
    remotes, section = {}, None
    for line in lines:
        if header := re.match(r'\s*\[\s*remote\s+"(.+)"\s*\]', line):
            section = header.group(1)
        elif re.match(r"\s*\[", line):
            section = None
        elif section and (value := re.match(r"\s*url\s*=\s*(.*?)\s*$", line, re.IGNORECASE)):
            remotes.setdefault(section, value.group(1).strip('"'))
    return remotes


def inspect(path: str | Path) -> dict:
    """Two git processes per checkout: status (with stash count) and for-each-ref (with commit info)."""
    path = Path(path)
    info: dict = {"path": str(path), "name": path.name, "git": True}
    try:
        status = git(path, "status", "--porcelain=v2", "--branch", "--show-stash")
    except GitError as exc:
        info["error"] = str(exc)[:300]
        return info
    head = upstream = oid = None
    ahead = behind = changed = untracked = stashes = 0
    for line in status.splitlines():
        if line.startswith("# branch.head "):
            head = line[14:]
        elif line.startswith("# branch.oid "):
            oid = line[13:]
        elif line.startswith("# branch.upstream "):
            upstream = line[18:]
        elif line.startswith("# branch.ab "):
            a, b = line[12:].split()
            ahead, behind = int(a), -int(b)
        elif line.startswith("# stash "):
            stashes = int(line[8:])
        elif line[:2] in ("1 ", "2 ", "u "):
            changed += 1
        elif line.startswith("? "):
            untracked += 1
    info.update(branch=None if head == "(detached)" else head, detached=head == "(detached)",
                upstream=upstream, ahead=ahead, behind=behind, changed=changed, untracked=untracked, stashes=stashes)

    refs = git(path, "for-each-ref",
               "--format=%(refname)%09%(upstream:short)%09%(upstream:track,nobracket)%09%(objectname)"
               "%09%(committerdate:unix)%09%(contents:subject)", "refs/heads", "refs/remotes")
    branches, remote_branches, commits = [], [], {}
    for line in refs.splitlines():
        ref, up, track, sha, when, subject = (line.split("\t", 5) + [""] * 5)[:6]
        commits.setdefault(sha, (int(when or 0), subject))
        if ref == f"refs/heads/{head}":
            commits[sha] = (int(when or 0), subject)
        if ref.startswith("refs/heads/"):
            branches.append({"name": ref[11:], "upstream": up or None, "gone": track == "gone",
                             "ahead": _count(r"ahead (\d+)", track), "behind": _count(r"behind (\d+)", track)})
        elif ref.startswith("refs/remotes/") and not ref.endswith("/HEAD"):
            remote_branches.append(ref[13:])
    for b in branches:
        if not b["upstream"]:
            b["on_remote"] = [r for r in remote_branches if r.split("/", 1)[-1] == b["name"]]
    tracked = {b["upstream"] for b in branches if b["upstream"]}
    local = {b["name"] for b in branches}
    info["branches"] = branches
    info["remote_only"] = [r for r in remote_branches if r not in tracked and r.split("/", 1)[-1] not in local]

    if oid in commits:
        info.update(head=oid, last_commit=commits[oid][0], subject=commits[oid][1])
    elif oid and oid != "(initial)":  # detached at a commit no ref points to
        try:
            sha, when, subject = git(path, "log", "-1", "--format=%H%x09%ct%x09%s").rstrip("\n").split("\t", 2)
            info.update(head=sha, last_commit=int(when), subject=subject)
        except (GitError, ValueError):
            info.update(head=oid, last_commit=0, subject="")
    else:
        info.update(head=None, last_commit=0, subject="")
    info["remotes"] = _remotes(path)
    return info


def unpushed(info: dict) -> int:
    """Commits ahead of upstream, plus branches that exist on no remote (when remotes exist)."""
    total = sum(b["ahead"] for b in info.get("branches", []))
    if info.get("remotes"):
        total += sum(1 for b in info.get("branches", []) if not b["upstream"] and not b.get("on_remote"))
    return total
