from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

from delta.server import Hub, make_handler
from tests.helpers import TempHome, commit_file, make_repo


class AppServerTests(TempHome):
    def setUp(self) -> None:
        super().setUp()
        self.repo = make_repo(self.root / "code" / "alpha-tool")
        commit_file(self.repo, "a.txt", "one\n", "first change")
        self.write_config(scan_folders=[str(self.root / "code")])
        self.hub = Hub(sync_every=0, idle_exit=0)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), None)
        self.port = self.server.server_address[1]
        self.server.RequestHandlerClass = make_handler(self.hub, self.port)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        threading.Thread(target=self.hub.worker, daemon=True).start()

    def tearDown(self) -> None:
        self.hub.stop.set()
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def call(self, path: str, body: dict | None = None, token: str | None = None, host: str | None = None):
        headers = {"Host": host or f"127.0.0.1:{self.port}", "Content-Type": "application/json"}
        if token is not None:
            headers["X-Delta-Token"] = token
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read())
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read())

    def wait_jobs(self) -> list[dict]:
        for _ in range(100):
            jobs = self.call("/api/state")[1]["jobs"]
            if jobs and all(j["state"] in ("done", "failed") for j in jobs):
                return jobs
            time.sleep(0.1)
        self.fail("job did not finish")

    def test_scan_job_then_state_history_and_edit(self):
        status, job = self.call("/api/jobs", {"kind": "scan"}, token=self.hub.token)
        self.assertEqual(status, 200, job)
        self.assertEqual(self.wait_jobs()[0]["state"], "done")
        state = self.call("/api/state")[1]
        project = next(p for p in state["projects"] if p["id"] == "alpha-tool")
        self.assertEqual(project["machines"], ["alpha"])

        status, history = self.call("/api/history?path=" + urllib.request.quote(str(self.repo)))
        self.assertEqual(status, 200, history)
        self.assertIn("first change", history["graph"])

        before = self.hub.version
        status, _ = self.call("/api/project", {"id": "alpha-tool", "status": "paused", "note": "waiting on API"},
                              token=self.hub.token)
        self.assertEqual(status, 200)
        self.assertGreater(self.hub.version, before)
        project = next(p for p in self.call("/api/state")[1]["projects"] if p["id"] == "alpha-tool")
        self.assertEqual(project["status"], "paused")
        self.assertIn("waiting on API", project["notes"])

    def test_new_idea_warns_about_similar_names(self):
        self.call("/api/jobs", {"kind": "scan"}, token=self.hub.token)
        self.wait_jobs()
        status, result = self.call("/api/project", {"new": True, "name": "alpha tools"}, token=self.hub.token)
        self.assertEqual(status, 200)
        self.assertIn("alpha-tool", result["similar"])
        status, result = self.call("/api/project", {"new": True, "name": "alpha tools", "force": True}, token=self.hub.token)
        self.assertEqual(result, {"id": "alpha-tools"})

    def test_guards(self):
        self.assertEqual(self.call("/api/jobs", {"kind": "scan"})[0], 403)  # no token
        self.assertEqual(self.call("/api/jobs", {"kind": "scan"}, token="wrong")[0], 403)
        self.assertEqual(self.call("/api/state", host="evil.example:80")[0], 403)  # DNS rebinding
        self.assertEqual(self.call("/api/jobs", {"kind": "rm -rf"}, token=self.hub.token)[0], 400)
        self.assertEqual(self.call("/api/history?path=" + urllib.request.quote(str(self.root)))[0], 404)
        self.assertEqual(self.call("/api/open", {"path": str(self.root), "how": "folder"}, token=self.hub.token)[0], 404)

    def test_mark_account_and_check_remotes_job(self):
        from unittest import mock

        from delta import remotes
        from tests.helpers import git

        git(self.repo, "remote", "add", "origin", "git@github.com:pal/alpha-tool.git")
        self.call("/api/jobs", {"kind": "scan"}, token=self.hub.token)
        self.wait_jobs()
        project = next(p for p in self.call("/api/state")[1]["projects"] if p["id"] == "alpha-tool")
        self.assertFalse(project["remotes"][0]["mine"])
        status, body = self.call("/api/account", {"account": "github.com/pal"}, token=self.hub.token)
        self.assertEqual((status, body["accounts"]), (200, ["github.com/pal"]))
        self.assertEqual(self.call("/api/account", {"account": "nope"}, token=self.hub.token)[0], 400)
        fake = lambda key, tokens, url, machine, limits=None: {"visibility": "public", "checked_at": "2026-12-23T00:00:00+00:00"}
        with mock.patch.object(remotes, "check_one", fake), mock.patch.object(remotes, "_gh_tokens", list):
            self.call("/api/jobs", {"kind": "remotes", "projects": ["alpha-tool"]}, token=self.hub.token)
            job = self.wait_jobs()[0]
        self.assertEqual((job["state"], job["lines"]), ("done", ["checked 1 remotes: 1 public"]))
        state = self.call("/api/state")[1]
        remote = next(p for p in state["projects"] if p["id"] == "alpha-tool")["remotes"][0]
        self.assertEqual((remote["mine"], remote["visibility"]), (True, "public"))
        self.assertIn("github.com/pal", state["accounts"])
