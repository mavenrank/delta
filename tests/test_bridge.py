from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from delta import bridge, config
from delta.machines import scan_and_save
from delta.server import Hub, make_handler
from tests.helpers import TempHome, commit_file, make_repo


class NormTests(TempHome):
    def test_paths_from_every_tool_meet(self):
        same = ["C:\\Users\\FrostyFjord\\Repos\\x", "c:\\Users\\FrostyFjord\\Repos\\x\\", "C:/Users/FrostyFjord/Repos/x"]
        self.assertEqual({bridge.norm(p) for p in same}, {"c:/users/frostyfjord/repos/x"})
        self.assertEqual(bridge.norm("/Users/ananth/Repos/X/"), "/Users/ananth/Repos/X")  # mac paths keep case
        self.assertEqual(bridge.norm("\\\\nas\\Share\\A"), "//nas/share/a")


class ExportTests(TempHome):
    def setUp(self) -> None:
        super().setUp()
        repo = make_repo(self.root / "code" / "alpha-tool")
        commit_file(repo, "a.txt", "one\n")
        (repo / "dirty.txt").write_text("x", encoding="utf-8")
        (self.root / "code" / "notes-folder").mkdir()
        (self.root / "code" / "notes-folder" / "n.md").write_text("n", encoding="utf-8")
        self.write_config(scan_folders=[str(self.root / "code")])
        scan_and_save(config.load())

    def test_export_lists_roots_with_state(self):
        data = bridge.export(config.load())
        self.assertEqual((data["app"], data["schema"], data["machine"]), ("delta", 1, "alpha"))
        alpha = next(p for p in data["projects"] if p["id"] == "alpha-tool")
        self.assertEqual(alpha["url"], "http://127.0.0.1:8765/#/project/alpha-tool")
        root = alpha["roots"][0]
        self.assertEqual(root["machine"], "alpha")
        self.assertEqual(root["norm"], bridge.norm(root["path"]))
        self.assertTrue(root["git"])
        self.assertEqual(root["dirty"], 1)
        folder = next(p for p in data["projects"] if p["id"] == "notes-folder")
        self.assertFalse(folder["roots"][0]["git"])
        self.assertEqual(bridge.etag(data), bridge.etag({**data, "generated": "later"}))

    def test_cli_prints_the_same_body(self):
        env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
        result = subprocess.run([sys.executable, "-m", "delta", "projects", "--json"], capture_output=True,
                                env=env, check=True)
        data = json.loads(result.stdout.decode("utf-8"))
        self.assertEqual(bridge.etag(data), bridge.etag(bridge.export(config.load())))


class FakeCCS:
    """A stand-in for CCS's /api/activity/by-project that honours If-None-Match."""

    def __init__(self, body: dict):
        self.body, self.calls = body, []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def do_GET(self) -> None:
                fake.calls.append((self.path, self.headers.get("If-None-Match")))
                if self.headers.get("If-None-Match") == '"v1"':
                    self.send_response(304)
                    self.end_headers()
                    return
                data = json.dumps(fake.body).encode()
                self.send_response(200)
                self.send_header("ETag", '"v1"')
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


class ChatsTests(TempHome):
    def test_reads_ccs_caches_and_survives_it_going_away(self):
        self.write_config()
        fake = FakeCCS({"generated": "2026-12-23T00:00:00+00:00", "unmatched_count": 4,
                        "projects": {"alpha-tool": {"chat_count": 3, "recent": []}}})
        os.environ["DELTA_CCS_URL"] = fake.url
        try:
            cfg = config.load()
            chats = bridge.Chats(cfg)
            got = chats.get(cfg)
            self.assertTrue(got["ok"])
            self.assertEqual(got["projects"]["alpha-tool"]["chat_count"], 3)
            chats.checked = 0
            self.assertEqual(chats.get(cfg)["projects"]["alpha-tool"]["chat_count"], 3)  # 304 keeps the copy
            self.assertEqual(fake.calls[-1], ("/api/activity/by-project", '"v1"'))
        finally:
            fake.close()
        again = bridge.Chats(cfg)  # a new app run, CCS gone: the disk copy still answers, marked offline
        got = again.get(cfg)
        self.assertFalse(got["ok"])
        self.assertEqual(got["projects"]["alpha-tool"]["chat_count"], 3)

    def test_off_when_no_url(self):
        self.write_config()
        cfg = config.load()
        self.assertEqual(bridge.Chats(cfg).get(cfg)["error"], "CCS link is off")


class ProjectsEndpointTests(TempHome):
    def test_etag_and_304(self):
        make_repo(self.root / "code" / "alpha-tool")
        self.write_config(scan_folders=[str(self.root / "code")])
        scan_and_save(config.load())
        hub = Hub(sync_every=0, idle_exit=0)
        server = ThreadingHTTPServer(("127.0.0.1", 0), None)
        port = server.server_address[1]
        server.RequestHandlerClass = make_handler(hub, port)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{port}/api/projects"
            with urllib.request.urlopen(url, timeout=10) as response:
                tag = response.headers["ETag"]
                ids = [p["id"] for p in json.loads(response.read())["projects"]]
            self.assertIn("alpha-tool", ids)
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(urllib.request.Request(url, headers={"If-None-Match": tag}), timeout=10)
            self.assertEqual(caught.exception.code, 304)
        finally:
            hub.stop.set()
            server.shutdown()
            server.server_close()
