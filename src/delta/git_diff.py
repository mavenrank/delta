from __future__ import annotations

import subprocess
from dataclasses import dataclass


@dataclass
class DiffFile:
    path: str
    status: str
    old_path: str = ""
    additions: int = 0
    deletions: int = 0


def _run_git(path: str, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", path, *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10,
        )
        return result.stdout.strip() if result.returncode == 0 else ""
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return ""


def get_diff_summary(path: str, staged: bool = False) -> list[DiffFile]:
    args = ["diff", "--numstat", "--name-status"]
    if staged:
        args.append("--cached")
    output = _run_git(path, *args)
    if not output:
        return []
    files: list[DiffFile] = []
    for line in output.split("\n"):
        parts = line.split("\t")
        if len(parts) < 3:
            continue
        try:
            additions = int(parts[0]) if parts[0] != "-" else 0
            deletions = int(parts[1]) if parts[1] != "-" else 0
        except ValueError:
            continue
        status = parts[2][0] if parts[2] else "M"
        file_path = parts[2][1:].strip() if len(parts[2]) > 1 else parts[2]
        files.append(DiffFile(
            path=file_path, status=status,
            additions=additions, deletions=deletions,
        ))
    return files


def get_diff_text(path: str, staged: bool = False, max_lines: int = 50) -> str:
    args = ["diff", "--color=never"]
    if staged:
        args.append("--cached")
    output = _run_git(path, *args)
    if not output:
        return ""
    lines = output.split("\n")
    if len(lines) > max_lines:
        return "\n".join(lines[:max_lines]) + f"\n... ({len(lines) - max_lines} more lines)"
    return output


def remote_to_web_url(remote_url: str) -> str:
    url = remote_url.strip()
    if url.startswith("git@"):
        url = url.replace(":", "/", 1).replace("git@", "https://")
    if url.endswith(".git"):
        url = url[:-4]
    if url.startswith("ssh://"):
        url = url.replace("ssh://", "https://")
    if "git@" in url:
        url = url.replace("git@", "https://").replace(":", "/", 1)
    return url


def commit_web_url(remote_url: str, commit_hash: str) -> str:
    base = remote_to_web_url(remote_url)
    if "bitbucket.org" in base:
        return f"{base}/commits/{commit_hash}"
    return f"{base}/commit/{commit_hash}"


def repo_web_url(remote_url: str) -> str:
    return remote_to_web_url(remote_url)
