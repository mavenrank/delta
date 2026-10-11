from __future__ import annotations

import os
import re
from dataclasses import asdict
from pathlib import Path
from urllib.parse import quote, urlsplit

from delta.catalogue.git_runner import root_check, run
from delta.git_ops import get_info


def optional(path, *args):
    try:
        return run(path, *args, timeout=10)
    except ValueError:
        return ""


def web_link(url: str, mappings: dict, commit: str = "") -> str:
    if re.match(r"^[^/@:]+@[^/:]+:", url):
        host, repo = url.split("@", 1)[1].split(":", 1)
        base = mappings.get(host, f"https://{host}")
    else:
        parsed = urlsplit(url)
        if parsed.scheme not in {"http", "https", "ssh", "git"} or not parsed.hostname:
            return ""
        host, repo = parsed.hostname, parsed.path.lstrip("/")
        base = mappings.get(
            host,
            f"{parsed.scheme if parsed.scheme in {'http', 'https'} else 'https'}://{parsed.netloc.split('@')[-1]}",
        )
    repo = repo.removesuffix(".git").strip("/")
    if not repo:
        return ""
    result = base.rstrip("/") + "/" + quote(repo, safe="/")
    return result + (f"/commit/{commit}" if commit else "")


def inspect(path: str, mappings: dict) -> dict:
    root = Path(path)
    if not root.is_dir():
        raise ValueError("checkout folder is missing")
    if not (root / ".git").exists() and not (root / "objects").is_dir():
        return dict(
            git=False,
            files=files(path),
            refs=[],
            remotes=[],
            history=[],
            changes="",
            diff="",
            staged="",
            status=dict(branch="\u2014", health="non-git", error=""),
            shallow=False,
            partial=False,
            sparse=False,
        )
    root_check(path)
    info = get_info(path)
    status = asdict(info)
    status["health"] = str(info.health)
    refs = []
    fmt = "%(refname)%00%(objectname)%00%(upstream)%00%(upstream:track)%00%(HEAD)%00%(worktreepath)"
    output = run(path, "for-each-ref", "--sort=refname", f"--format={fmt}", "refs")
    lines = output.splitlines()
    if len(lines) > 2000:
        raise ValueError(
            "more than 2000 refs; narrow this repository before inspecting"
        )
    for line in lines:
        fields = line.split("\0")
        if len(fields) != 6:
            continue
        ref, tip, tracking, track, current, worktree = fields
        if ref.endswith("/HEAD") and optional(path, "symbolic-ref", "-q", ref):
            continue
        refs.append(
            dict(
                ref=ref,
                name=ref.removeprefix("refs/heads/").removeprefix("refs/remotes/"),
                tip=tip,
                local=ref.startswith("refs/heads/"),
                cached=ref.startswith("refs/remotes/"),
                tracking=tracking,
                track=track,
                current=current == "*",
                worktree=worktree,
            )
        )
    ref_tips = {ref["ref"]: ref["tip"] for ref in refs}
    for ref in refs:
        ref["tracking_tip"] = ref_tips.get(ref["tracking"], "")
    remotes = [
        dict(
            name=r.name,
            url=r.url,
            direction=r.direction,
            web_url=web_link(r.url, mappings),
        )
        for r in info.remotes
    ]
    history = []
    fmt = "%H%x00%P%x00%s%x00%an%x00%ct%x00%D"
    for line in optional(
        path, "log", "--all", "--date-order", "-100", f"--format={fmt}"
    ).splitlines():
        fields = line.split("\0", 5)
        if len(fields) != 6:
            continue
        sha, parents, subject, author, date, decoration = fields
        history.append(
            dict(
                hash=sha,
                parents=parents.split(),
                subject=subject,
                author=author,
                date=date,
                decoration=decoration,
            )
        )
    upstream = next((r["url"] for r in remotes if r["direction"] == "fetch"), "")
    for commit in history:
        commit["web_url"] = web_link(upstream, mappings, commit["hash"])
    # Literal previews, no external diff tools/text converters.
    diff = optional(path, "diff", "--no-ext-diff", "--no-textconv", "--color=never")
    staged = optional(
        path, "diff", "--cached", "--no-ext-diff", "--no-textconv", "--color=never"
    )
    changes = optional(path, "status", "--porcelain=v1", "--untracked-files=all")
    return dict(
        git=True,
        status=status,
        refs=refs,
        remotes=remotes,
        history=history,
        shallow=optional(path, "rev-parse", "--is-shallow-repository") == "true",
        partial=bool(optional(path, "config", "--get-regexp", r"remote\..*\.promisor")),
        sparse=optional(path, "config", "--bool", "core.sparseCheckout") == "true",
        changes=changes,
        diff="\n".join(diff.splitlines()[:400]),
        staged="\n".join(staged.splitlines()[:400]),
        files=files(path),
    )


def files(path: str) -> list[dict]:
    root = Path(path).resolve()
    found = []
    starts = [
        root,
        *(
            root / d
            for d in ("docs", ".agents/skills", ".opencode/skills", ".claude/skills")
        ),
    ]
    visited = set()
    remaining = 600
    for start in starts:
        if (
            not start.is_dir()
            or start.is_symlink()
            or (hasattr(start, "is_junction") and start.is_junction())
        ):
            continue
        for folder, dirs, names in os.walk(start, followlinks=False):
            remaining -= 1
            if remaining < 0:
                return found[:200]
            current = Path(folder)
            dirs[:] = [
                d
                for d in dirs
                if not d.startswith(".")
                and d not in {"node_modules", "dist", "build", "venv", "__pycache__"}
                and not (current / d).is_symlink()
                and not (hasattr(Path, "is_junction") and (current / d).is_junction())
            ]
            if start == root:
                dirs[:] = []
            for name in names:
                file = current / name
                if (
                    file.suffix.lower() not in {".md", ".txt"}
                    or file.is_symlink()
                    or not file.resolve().is_relative_to(root)
                ):
                    continue
                relative = file.relative_to(root).as_posix()
                if (
                    relative in visited
                    or name.startswith(".")
                    or file.stat().st_size > 262144
                ):
                    continue
                visited.add(relative)
                found.append(
                    dict(
                        path=relative,
                        kind="skill" if name.upper() == "SKILL.MD" else "doc",
                        size=file.stat().st_size,
                    )
                )
                if len(found) >= 200:
                    return found
    return found


def read_file(path: str, relative: str) -> str:
    allowed = {f["path"] for f in files(path)}
    if relative not in allowed:
        raise ValueError("file is outside the approved documentation list")
    root = Path(path).resolve()
    file = root / relative
    if file.is_symlink() or not file.resolve().is_relative_to(root):
        raise ValueError("file escapes the project root")
    with file.open("rb") as handle:
        data = handle.read(262145)
    if len(data) > 262144:
        raise ValueError("file exceeds the 256 KiB preview limit")
    return data.decode("utf-8", errors="replace")
