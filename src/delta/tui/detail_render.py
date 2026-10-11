from __future__ import annotations

from textual.widgets import DataTable
from rich.text import Text

from delta.git_info import Info
from delta.git_detail import (
    get_log, get_branches, get_stash, StashEntry, LogEntry, Branch,
)
from delta.git_diff import (
    get_diff_summary, get_diff_text, remote_to_web_url, DiffFile,
)


def render_header(repo, gi: Info | None) -> str:
    if not gi:
        return f"  {repo.name}\n  {repo.path}"
    lines = [
        f"  {repo.name}",
        f"  {repo.path}",
        f"  Branch: {gi.branch}  |  Health: {gi.health}  |  "
        f"Ahead: {gi.ahead}  Behind: {gi.behind}",
    ]
    if gi.last_commit:
        lines.append(
            f"  Last commit: {gi.last_commit.message} "
            f"({gi.last_commit.relative_time()})"
        )
    return "\n".join(lines)


def render_remotes(gi: Info) -> str:
    if not gi.remotes:
        return "  No remotes configured (local only)"
    lines = []
    for r in gi.remotes:
        web = remote_to_web_url(r.url)
        lines.append(f"  {r.name:12s} ({r.direction}) {r.url}")
        lines.append(f"  {'':12s} web: {web}")
    return "\n".join(lines)


def populate_log_table(table: DataTable, path: str) -> None:
    entries = get_log(path, count=20)
    for e in entries:
        table.add_row(
            Text(e.short_hash),
            Text(e.message[:50]),
            Text(e.author[:15]),
            e.relative_time(),
            Text(e.refs[:20] if e.refs else ""),
        )


def populate_branch_table(table: DataTable, path: str) -> None:
    branches = get_branches(path)
    local = [b for b in branches if not b.is_remote]
    remote = [b for b in branches if b.is_remote]

    for b in local:
        marker = "*" if b.is_current else " "
        status = _branch_status(b)
        table.add_row(marker, b.name, b.tracking, status)

    for b in remote:
        table.add_row(" ", b.name, "", "")


def _branch_status(b: Branch) -> str:
    parts = []
    if b.ahead > 0:
        parts.append(f"+{b.ahead}")
    if b.behind > 0:
        parts.append(f"-{b.behind}")
    return " ".join(parts)


def render_diff(path: str, staged: bool) -> str:
    files = get_diff_summary(path, staged=staged)
    if not files:
        return "  No changes"

    status_map = {"M": "mod", "A": "add", "D": "del", "R": "ren", "C": "cpy"}
    lines = []
    for f in files:
        label = status_map.get(f.status, f.status)
        lines.append(f"  {label:4s} +{f.additions:<4d} -{f.deletions:<4d} {f.path}")

    text = get_diff_text(path, staged=staged, max_lines=30)
    if text:
        lines.append("")
        lines.append(text)
    return "\n".join(lines)


def render_stash(entries: list[StashEntry]) -> str:
    lines = []
    for e in entries:
        lines.append(f"  stash@{{{e.index}}}: {e.message}")
    return "\n".join(lines)
