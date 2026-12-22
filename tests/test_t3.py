from __future__ import annotations

import json
import sqlite3

from typer.testing import CliRunner

from delta.cli import app
from tests.helpers import TempHome, make_repo


def make_state(path, root, threads):
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE projection_projects (project_id TEXT, title TEXT, workspace_root TEXT, deleted_at TEXT);
        CREATE TABLE orchestration_v2_projection_threads (thread_id TEXT, project_id TEXT, title TEXT,
            updated_at TEXT, archived_at TEXT, deleted_at TEXT, payload_json TEXT);
    """)
    con.execute("INSERT INTO projection_projects VALUES ('p1', 'Repos', ?, NULL)", (str(root),))
    for tid, title, payload in threads:
        con.execute("INSERT INTO orchestration_v2_projection_threads VALUES (?, 'p1', ?, '2026-12-01T00:00:00Z', NULL, NULL, ?)",
                    (tid, title, json.dumps(payload)))
    con.commit()
    con.close()


class ThreadTests(TempHome):
    def test_threads_link_by_worktree_and_skip_subagents(self):
        repos = self.root / "Repos"
        app_repo = make_repo(repos / "app")
        state = self.root / "statev2.sqlite"
        make_state(state, repos, [
            ("t1", "Build app", {"worktreePath": str(app_repo / "sub")}),
            ("t2", "Repo-wide chat", {}),
            ("t3", "Child", {"worktreePath": str(app_repo), "lineage": {"parentThreadId": "t1"}}),
        ])
        self.write_config(scan_folders=[str(repos)], t3_state=str(state), t3_environment="env1")
        runner = CliRunner()
        self.assertEqual(runner.invoke(app, ["scan"]).exit_code, 0)
        project = json.loads(runner.invoke(app, ["ls", "--json"]).output)[0]
        self.assertEqual([t["id"] for t in project["threads"]], ["t1"])
        self.assertEqual(project["threads"][0]["link"], "t3-thread://v2/env1/t1")
        unlinked = runner.invoke(app, ["threads", "--unlinked"]).output
        self.assertIn("Repo-wide chat", unlinked)
        self.assertNotIn("Child", unlinked)
        self.assertEqual(runner.invoke(app, ["set", "app", "--t3", "repos"]).exit_code, 0)
        project = json.loads(runner.invoke(app, ["ls", "--json"]).output)[0]
        self.assertEqual(sorted(t["id"] for t in project["threads"]), ["t1", "t2"])

    def test_missing_or_foreign_database_is_ignored(self):
        bogus = self.root / "bogus.sqlite"
        sqlite3.connect(bogus).close()
        make_repo(self.root / "Repos" / "x")
        self.write_config(scan_folders=[str(self.root / "Repos")], t3_state=str(bogus))
        self.assertEqual(CliRunner().invoke(app, ["scan"]).exit_code, 0)


class WorkspaceTests(TempHome):
    def test_t3_projects_outside_scan_folders_become_checkouts(self):
        from pathlib import Path

        repos = self.root / "Repos"
        make_repo(repos / "app")
        ws = make_repo(self.root / "t3" / "projects" / "garden")
        chats = self.root / "t3" / "projects" / "journal"
        chats.mkdir(parents=True)
        state = self.root / "statev2.sqlite"
        make_state(state, repos, [("t1", "Plan garden", {"worktreePath": str(ws)})])
        con = sqlite3.connect(state)
        rows = [("p2", "Garden", str(ws)), ("p3", "Journal", str(chats)), ("p4", "Gone", str(self.root / "missing")),
                ("p5", "Scratch", str(Path.home() / ".t3" / "scratch" / "x")), ("p6", "Home", str(Path.home()))]
        con.executemany("INSERT INTO projection_projects VALUES (?, ?, ?, NULL)", rows)
        con.commit()
        con.close()
        self.write_config(scan_folders=[str(repos)], t3_state=str(state))
        runner = CliRunner()
        self.assertEqual(runner.invoke(app, ["scan"]).exit_code, 0)
        by_id = {p["id"]: p for p in json.loads(runner.invoke(app, ["ls", "--all", "--json"]).output)}
        self.assertEqual(sorted(by_id), ["app", "garden", "journal"])
        self.assertEqual(by_id["garden"]["checkouts"][0]["t3_project"], "Garden")
        self.assertFalse(by_id["journal"]["checkouts"][0]["git"])
        self.assertEqual([t["id"] for t in by_id["garden"]["threads"]], ["t1"])
