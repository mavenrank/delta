"""Read T3 Code threads (read-only) so they can be linked to checkouts by path."""
from __future__ import annotations

import json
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


def state_path(cfg: Config) -> Path | None:
    if cfg.t3_state:
        path = expand(cfg.t3_state)
        return path if path.exists() else None
    for name in ("statev2.sqlite", "state.sqlite"):
        path = Path.home() / ".t3" / "userdata" / name
        if path.exists():
            return path
    return None


def threads(cfg: Config) -> list[dict]:
    """Top-level (non-subagent) threads; empty if T3 is absent, locked or its schema changed."""
    path = state_path(cfg)
    if not path:
        return []
    try:
        con = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, timeout=2)
        try:
            try:
                rows = con.execute(_V2).fetchall()
            except sqlite3.Error:
                rows = con.execute(_LEGACY).fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []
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
