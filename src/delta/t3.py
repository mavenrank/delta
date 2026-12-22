"""Read T3 Code projects and threads (read-only): workspaces become checkouts, threads attach by path."""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from delta.config import Config, expand

_V2 = """
SELECT t.thread_id, t.title, t.updated_at, t.archived_at, t.payload_json, p.workspace_root, p.title
FROM orchestration_v2_projection_threads t JOIN projection_projects p ON p.project_id = t.project_id
WHERE t.deleted_at IS NULL AND p.deleted_at IS NULL
"""
_LEGACY = """
SELECT t.thread_id, t.title, t.updated_at, t.archived_at,
       json_object('worktreePath', t.worktree_path, 'branch', t.branch), p.workspace_root, p.title
FROM projection_threads t JOIN projection_projects p ON p.project_id = t.project_id
WHERE t.deleted_at IS NULL AND p.deleted_at IS NULL
"""
_PROJECTS = "SELECT workspace_root, title FROM projection_projects WHERE deleted_at IS NULL"


def state_path(cfg: Config) -> Path | None:
    if cfg.t3_state:
        path = expand(cfg.t3_state)
        return path if path.exists() else None
    for name in ("statev2.sqlite", "state.sqlite"):
        path = Path.home() / ".t3" / "userdata" / name
        if path.exists():
            return path
    return None


def _query(cfg: Config, *queries: str) -> list[tuple]:
    """Rows of the first query that works; empty if T3 is absent, locked or its schema changed."""
    path = state_path(cfg)
    if not path:
        return []
    try:
        con = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=2)
        try:
            for query in queries:
                try:
                    return con.execute(query).fetchall()
                except sqlite3.Error:
                    continue
        finally:
            con.close()
    except sqlite3.Error:
        pass
    return []


def workspaces(cfg: Config) -> list[tuple[str, str]]:
    """(folder, title) of each T3 project, minus scratch chats and the home folder (or above it)."""
    home = os.path.normcase(str(Path.home()))
    scratch = os.path.join(home, ".t3", "scratch")
    out = []
    for root, title in _query(cfg, _PROJECTS):
        norm = os.path.normcase(os.path.abspath(root or ""))
        if not root or norm == scratch or norm.startswith(scratch + os.sep):
            continue
        if home == norm or home.startswith(norm.rstrip(os.sep) + os.sep):
            continue
        out.append((root, title))
    return out


def threads(cfg: Config) -> list[dict]:
    """Top-level (non-subagent) threads."""
    rows = _query(cfg, _V2, _LEGACY)
    out = []
    for thread_id, title, updated, archived, payload, root, project_title in rows:
        data = json.loads(payload or "{}")
        if (data.get("lineage") or {}).get("parentThreadId"):
            continue
        thread = {"id": thread_id, "title": title, "updated_at": updated or "", "archived": bool(archived),
                  "settled": bool(data.get("settledAt")), "path": data.get("worktreePath") or root,
                  "branch": data.get("branch"), "t3_project": project_title}
        if cfg.t3_environment:
            thread["link"] = f"t3-thread://v2/{cfg.t3_environment}/{thread_id}"
        out.append(thread)
    return out
