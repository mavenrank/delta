"""Delta ↔ CCS (the chat archive). A loose, read-only link through each app's localhost API.

Delta publishes its projects and every folder they live in (`GET /api/projects`, or
`delta projects --json` when the app isn't running). CCS matches each chat's working folder to a
project with the same path rule (`norm`) and serves chat activity per project back to Delta.
Neither app reads the other's files or writes to the other's data; if one is down, the other just
shows less.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from datetime import UTC, datetime

from delta import config as config_mod
from delta.gitstate import unpushed
from delta.machines import load_projects

SCHEMA = 1
APP_URL = "http://127.0.0.1:8765"
NORMALISE = "forward slashes; a path with a drive letter or UNC prefix is casefolded; trailing / dropped"
_WINDOWS = re.compile(r"^[A-Za-z]:/|^//")


def norm(path: str) -> str:
    """The shared path rule. CCS mirrors it exactly, so keep the two in step."""
    p = path.replace("\\", "/").rstrip("/")
    return p.casefold() if _WINDOWS.match(p) else p


def export(cfg: config_mod.Config) -> dict:
    """Every project and the folders it lives in, on every machine Delta knows about."""
    _, projects, _ = load_projects(cfg)
    out = []
    for p in projects:
        roots = [{
            "machine": machine.lower(), "path": c["path"], "norm": norm(c["path"]), "git": bool(c.get("git")),
            "branch": c.get("branch") or "", "dirty": int(c.get("changed") or 0) + int(c.get("untracked") or 0),
            "ahead": int(c.get("ahead") or 0), "behind": int(c.get("behind") or 0), "unpushed": unpushed(c),
            "t3_project": c.get("t3_project") or None, "private": bool(c.get("private") or p.private),
        } for machine, c in p.checkouts]
        if roots:
            out.append({"id": p.id, "name": p.name, "status": p.status, "url": f"{APP_URL}/#/project/{p.id}",
                        "flags": p.flags(), "roots": roots})
    return {"app": "delta", "schema": SCHEMA, "machine": cfg.machine_name.lower(),
            "generated": datetime.now(UTC).isoformat(timespec="seconds"), "normalise": NORMALISE, "projects": out}


def etag(data: dict) -> str:
    """A strong tag over the content (not the time it was made), so it survives restarts."""
    body = json.dumps({k: v for k, v in data.items() if k != "generated"}, sort_keys=True, ensure_ascii=False)
    return '"' + hashlib.sha1(body.encode("utf-8")).hexdigest()[:20] + '"'


# ---- reading CCS --------------------------------------------------------------------------------
CCS_TIMEOUT = 2
CCS_FRESH = 30  # seconds a CCS answer is reused before asking again (with If-None-Match)


def ccs_url(cfg: config_mod.Config) -> str:
    return os.environ.get("DELTA_CCS_URL", cfg.ccs_url).rstrip("/")


class Chats:
    """Chat activity per project from the local CCS, cached in memory and on disk."""

    def __init__(self, cfg: config_mod.Config):
        self.path = cfg.cache / "ccs.json"
        self.checked = 0.0
        self.error = ""
        try:
            self.data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.data = {}

    def get(self, cfg: config_mod.Config) -> dict:
        base = ccs_url(cfg)
        if not base:
            return {"ok": False, "error": "CCS link is off", "projects": {}}
        if time.time() - self.checked > CCS_FRESH:
            self.checked = time.time()
            self._refresh(base)
        body = self.data.get("body") or {}
        return {"ok": not self.error, "error": self.error, "fetched": self.data.get("fetched", ""),
                "generated": body.get("generated", ""), "unmatched": body.get("unmatched_count", 0),
                "projects": body.get("projects") or {}}

    def _refresh(self, base: str) -> None:
        request = urllib.request.Request(f"{base}/api/activity/by-project", headers={"Accept": "application/json"})
        if self.data.get("etag"):
            request.add_header("If-None-Match", self.data["etag"])
        try:
            with urllib.request.urlopen(request, timeout=CCS_TIMEOUT) as response:
                body = json.loads(response.read())
                if not isinstance(body, dict) or not isinstance(body.get("projects"), dict):
                    raise TypeError("unexpected answer from CCS")
                self.data = {"etag": response.headers.get("ETag", ""), "body": body,
                             "fetched": datetime.now(UTC).isoformat(timespec="seconds")}
        except urllib.error.HTTPError as exc:
            if exc.code != 304:
                self.error = f"CCS answered {exc.code}"
                return
            self.data["fetched"] = datetime.now(UTC).isoformat(timespec="seconds")
        except (OSError, ValueError, TypeError) as exc:
            self.error = "CCS isn't running" if isinstance(exc, (ConnectionError, TimeoutError, urllib.error.URLError)) \
                else str(exc)
            return
        self.error = ""
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
