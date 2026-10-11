from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path


class State:
    """Small device-local cache. Not a portable catalogue or credential store."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        self.db.execute(
            "CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, value TEXT NOT NULL)"
        )
        self.db.commit()

    def get(self, key, default=None):
        with self.lock:
            row = self.db.execute(
                "SELECT value FROM cache WHERE key=?", (key,)
            ).fetchone()
            return json.loads(row[0]) if row else default

    def set(self, key, value):
        with self.lock:
            self.db.execute(
                "INSERT OR REPLACE INTO cache VALUES (?, ?)", (key, json.dumps(value))
            )
            self.db.commit()

    def save_job(self, job):
        with self.lock:
            self.db.execute(
                "INSERT OR REPLACE INTO jobs VALUES (?, ?)",
                (job["id"], json.dumps(job)),
            )
            # Bound retained history; never prune pending/running jobs.
            rows = self.db.execute(
                "SELECT id,value FROM jobs ORDER BY rowid DESC"
            ).fetchall()
            finished = [
                (i, json.loads(v))
                for i, v in rows
                if json.loads(v)["state"] not in {"queued", "running"}
            ]
            for i, _ in finished[200:]:
                self.db.execute("DELETE FROM jobs WHERE id=?", (i,))
            self.db.commit()

    def jobs(self):
        with self.lock:
            return [
                json.loads(r[0])
                for r in self.db.execute("SELECT value FROM jobs ORDER BY rowid DESC")
            ]

    def close(self):
        self.db.close()
