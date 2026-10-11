from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path

try:
    from fastapi.testclient import TestClient

    from delta.web.api import create_app
except ModuleNotFoundError as exc:
    if exc.name not in {"fastapi", "starlette", "httpx"}:
        raise
    TestClient = None

from delta.catalogue.models import (
    Category,
    classify,
)
from delta.catalogue.store import Store
from delta.config import Config, save
from delta.core.runtime import git as run
from delta.core.runtime import operation_lock
from delta.web.jobs import Queue
from delta.web.state import State
from tests.helpers import git, make_repo


@unittest.skipIf(
    TestClient is None, "install the optional web dependencies for API tests"
)
class WebTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="delta-web-tests-")
        self.root = Path(self.temp.name)
        self.config = self.root / "config.yaml"
        save(
            Config(machine="test", source_root=str(self.root / "library")),
            str(self.config),
        )
        self.app = create_app(str(self.config), state_dir=str(self.root / "state"))
        self.client = TestClient(self.app, base_url="http://127.0.0.1:8877")
        self.client.__enter__()
        token = self.client.get("/api/session").json()["token"]
        self.client.headers.update(
            {"x-delta-session": token, "origin": "http://127.0.0.1:8877"}
        )

    def tearDown(self):
        self.client.__exit__(None, None, None)
        self.temp.cleanup()

    def add(self, name, category="reference", path="", upstream=""):
        result = self.client.post(
            "/api/projects",
            json=dict(
                name=name, category=category, path=str(path), upstream=str(upstream)
            ),
        )
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()["id"]

    def wait_job(self, job):
        queue = self.app.state.service.queue
        with queue.condition:
            queue.condition.wait_for(
                lambda: any(
                    j["id"] == job["id"] and j["state"] not in {"queued", "running"}
                    for j in queue.state.jobs()
                ),
                timeout=15,
            )
        return next(j for j in queue.state.jobs() if j["id"] == job["id"])

    def submit(self, **payload):
        response = self.client.post("/api/jobs", json=payload)
        self.assertEqual(response.status_code, 200, response.text)
        result = self.wait_job(response.json())
        self.assertNotIn(result["state"], {"queued", "running", "blocked"}, result)
        return result

    def test_operation_result_preserves_edits_made_during_git(self):
        from unittest.mock import patch

        from delta.catalogue.operations import fetch as native_fetch

        upstream = make_repo(self.root / "upstream")
        copy = self.root / "copy"
        git(self.root, "clone", str(upstream), str(copy))
        project = self.add("source", path=copy, upstream=upstream)

        def during(item, machine, path, apply):
            result = native_fetch(item, machine, path, apply)
            if apply:
                store = Store(self.root / "catalogue.local.yaml")
                current = classify(store.find(project), Category.SENSITIVE)
                current.notes = "user edit during queued fetch"
                store.replace(current)
                store.save()
            return result

        with patch("delta.application.operations.fetch", side_effect=during) as native:
            result = self.submit(action="fetch", project_id=project)
        current = Store(self.root / "catalogue.local.yaml").find(project)
        self.assertEqual(current.category, Category.SENSITIVE)
        self.assertEqual(current.notes, "user edit during queued fetch")
        self.assertTrue(current.checkouts[0].last_fetch)
        self.assertTrue(result["result"]["metadata_recorded"])
        self.assertEqual(sum(bool(call.args[3]) for call in native.call_args_list), 1)

    def test_branch_listing_uses_requested_remote_without_changing_saved_upstream(self):
        upstream = make_repo(self.root / "upstream")
        other = make_repo(self.root / "other")
        git(other, "branch", "other-only")
        copy = self.root / "copy"
        git(self.root, "clone", str(upstream), str(copy))
        git(copy, "remote", "add", "backup", str(other))
        project = self.add("source", path=copy, upstream=upstream)
        head = git(copy, "rev-parse", "HEAD")
        self.submit(
            action="check-remote", project_id=project, path=str(copy), remote="backup"
        )
        detail = self.client.get(
            "/api/projects/" + project, params={"path": str(copy), "remote": "backup"}
        ).json()
        self.assertIn("other-only", detail["evidence"]["advertisement"]["branches"])
        self.assertEqual(detail["project"]["upstream_remote"], "origin")
        self.assertEqual(git(copy, "rev-parse", "HEAD"), head)

    def test_all_job_options_have_action_specific_semantics(self):
        for payload in [
            dict(action="fetch", project_id="x", remote="ignored"),
            dict(action="update", project_id="x", remote="ignored"),
            dict(action="clone", project_id="x", remote="ignored"),
            dict(action="index", path="ignored"),
            dict(action="index", project_id="ignored"),
            dict(action="refresh", remote="ignored"),
            dict(action="refresh", path="ignored"),
            dict(action="fetch"),
        ]:
            with self.subTest(payload=payload):
                self.assertEqual(
                    self.client.post("/api/preview", json=payload).status_code, 422
                )
                self.assertEqual(
                    self.client.post("/api/jobs", json=payload).status_code, 422
                )
        self.assertEqual(self.app.state.service.state.jobs(), [])

    def test_session_host_origin_and_typed_actions(self):
        self.assertEqual(
            self.client.get(
                "/api/projects", headers={"x-delta-session": ""}
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                "/api/session", headers={"host": "evil.invalid"}
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                "/api/session", headers={"origin": "https://evil.invalid"}
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                "/api/jobs", json={"action": "push", "command": "bad"}
            ).status_code,
            422,
        )
        self.assertEqual(self.client.get("/api/projects").json()["projects"], [])
        self.assertFalse((self.root / "catalogue.local.yaml").exists())

    def test_local_folder_policy_index_and_export(self):
        folder = self.root / "non-git-code"
        make_repo(folder / "nested")
        rule = self.client.post("/api/folders", json={"path": str(folder)}).json()
        self.assertEqual(rule["privacy"], "local")
        self.submit(action="index")
        rows = self.client.get("/api/projects").json()["projects"]
        self.assertEqual(len(rows), 1)
        item = rows[0]
        store = Store(self.root / "catalogue.local.yaml")
        store.replace(classify(store.find(item["id"]), Category.PUBLIC))
        store.save()
        self.assertEqual(
            self.client.post(
                "/api/jobs", json={"action": "fetch", "project_id": item["id"]}
            ).status_code,
            409,
        )
        self.assertNotIn("nested", self.client.get("/api/export").text)
        self.assertEqual(
            self.client.put(
                "/api/folders/" + rule["id"],
                json={
                    "path": str(folder),
                    "privacy": "standard",
                    "exclude_export": False,
                },
            ).status_code,
            409,
        )

    def test_remote_listing_tip_availability_fetch_and_safe_update(self):
        upstream = make_repo(self.root / "upstream")
        copy = self.root / "copy"
        git(self.root, "clone", str(upstream), str(copy))
        project = self.add("source", path=copy, upstream=upstream)
        git(upstream, "checkout", "-b", "remote-only")
        (upstream / "new.txt").write_text("new")
        git(upstream, "add", "new.txt")
        git(upstream, "commit", "-m", "remote feature")
        git(upstream, "checkout", "main")
        self.submit(action="check-remote", project_id=project)
        evidence = self.client.get("/api/projects/" + project).json()["evidence"]
        branch = next(b for b in evidence["branches"] if b["name"] == "remote-only")
        self.assertIsNone(branch["local"])
        self.assertIsNone(branch["cached"])
        self.assertFalse(branch["tip_present"])
        self.submit(action="fetch", project_id=project)
        evidence = self.client.get("/api/projects/" + project).json()["evidence"]
        branch = next(b for b in evidence["branches"] if b["name"] == "remote-only")
        self.assertTrue(branch["cached"])
        self.assertTrue(branch["tip_present"])
        self.assertFalse((copy / "new.txt").exists())
        note = self.client.put(
            "/api/projects/" + project + "/branch",
            json=dict(
                path=str(copy),
                name="main",
                lifecycle="deprecated",
                note="retain <review> & history",
            ),
        )
        self.assertEqual(note.status_code, 200)
        git(upstream, "merge", "--ff-only", "remote-only")
        before = git(copy, "rev-parse", "HEAD")
        result = self.submit(action="update", project_id=project)
        self.assertEqual(result["result"]["before"], before)
        self.assertNotEqual(result["result"]["after"], before)
        self.assertTrue((copy / "new.txt").exists())
        evidence = self.client.get("/api/projects/" + project).json()["evidence"]
        self.assertEqual(
            next(b for b in evidence["branches"] if b["name"] == "main")["lifecycle"],
            "deprecated",
        )

    def test_policy_rechecked_for_waiting_job_and_stale_form(self):
        upstream = make_repo(self.root / "upstream")
        copy = self.root / "copy"
        git(self.root, "clone", str(upstream), str(copy))
        project = self.add("source", path=copy, upstream=upstream)
        self.client.put("/api/queue", json={"paused": True})
        job = self.client.post(
            "/api/jobs", json={"action": "fetch", "project_id": project}
        ).json()
        store = Store(self.root / "catalogue.local.yaml")
        store.replace(classify(store.find(project), Category.SENSITIVE))
        store.save()
        self.client.put("/api/queue", json={"paused": False})
        self.assertEqual(self.wait_job(job)["state"], "blocked")
        self.assertFalse((copy / ".git" / "FETCH_HEAD").exists())
        self.assertEqual(
            self.client.put(
                "/api/projects/" + project,
                json=dict(revision="stale", category="sensitive", name="changed"),
            ).status_code,
            409,
        )

    def test_valid_metadata_edit_preserves_selected_policy(self):
        for category, publication in [
            ("local", "local"),
            ("public", "planned"),
            ("reference", "local"),
            ("sensitive", "local"),
        ]:
            project = self.add(category, category)
            original = self.client.get("/api/projects/" + project).json()
            response = self.client.put(
                "/api/projects/" + project,
                json={
                    "revision": original["revision"],
                    "category": category,
                    "name": category + " renamed",
                    "publication": publication,
                },
            )
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(
                self.client.get("/api/projects/" + project).json()["category"], category
            )

    def test_publication_stage_cannot_override_local_classification(self):
        project = self.add("unpublished", "local")
        original = self.client.get("/api/projects/" + project).json()
        response = self.client.put(
            "/api/projects/" + project,
            json={
                "revision": original["revision"],
                "category": "local",
                "name": "unpublished",
                "publication": "published",
            },
        )
        self.assertEqual(response.status_code, 409, response.text)
        current = self.client.get("/api/projects/" + project).json()
        self.assertEqual(current["category"], "local")
        self.assertFalse(current["network_allowed"])

    def test_non_git_docs_and_path_confinement(self):
        project_root = self.root / "notes"
        (project_root / ".agents" / "skills" / "example").mkdir(parents=True)
        (project_root / "docs").mkdir()
        (project_root / "README.md").write_text(
            "<script>text only</script> ![external](https://invalid/image)"
        )
        (project_root / ".agents" / "skills" / "example" / "SKILL.md").write_text(
            "Read only"
        )
        (project_root / "docs" / ".env").write_text("private")
        project = self.add("notes", "sensitive", project_root)
        detail = self.client.get("/api/projects/" + project).json()
        self.assertFalse(detail["network_allowed"])
        self.assertFalse(detail["evidence"].get("git", False))
        self.assertEqual(len(detail["evidence"]["files"]), 2)
        self.assertEqual(
            self.client.get(
                "/api/projects/" + project + "/file",
                params={"relative": "../config.yaml"},
            ).status_code,
            409,
        )
        self.assertEqual(
            self.client.get(
                "/api/projects/" + project + "/file", params={"relative": "docs/.env"}
            ).status_code,
            409,
        )
        self.assertIn(
            "<script>",
            self.client.get(
                "/api/projects/" + project + "/file", params={"relative": "README.md"}
            ).json()["content"],
        )

    def test_shared_git_operation_lock(self):
        repo = make_repo(self.root / "repo")
        linked = self.root / "linked"
        git(repo, "worktree", "add", "-b", "linked", str(linked))
        with operation_lock(str(repo)):
            with self.assertRaisesRegex(ValueError, "another Delta operation"):
                with operation_lock(str(linked)):
                    self.fail("must not enter shared-store operation")

    def test_lazy_fetch_disabled_for_missing_promisor_object(self):
        upstream = make_repo(self.root / "upstream")
        git(upstream, "config", "uploadpack.allowFilter", "true")
        copy = self.root / "partial"
        git(
            self.root,
            "clone",
            "--filter=blob:none",
            "--no-checkout",
            upstream.as_uri(),
            str(copy),
        )
        blob = git(upstream, "rev-parse", "HEAD:README.txt")
        with self.assertRaises(ValueError):
            run(copy, "cat-file", "-p", blob)
        # Ordinary Git can fetch it, proving the fixture actually lacked this blob.
        self.assertEqual(git(copy, "cat-file", "-p", blob), "initial")

    def test_custom_fetch_refspec_remote_collisions_and_queued_endpoint_change(self):
        upstream = make_repo(self.root / "upstream")
        other = make_repo(self.root / "other")
        copy = self.root / "copy"
        git(self.root, "clone", str(upstream), str(copy))
        git(
            copy, "config", "remote.origin.fetch", "+refs/heads/*:refs/archive/origin/*"
        )
        git(copy, "remote", "add", "backup", str(other))
        git(copy, "fetch", "backup")
        git(copy, "fetch", "origin")
        git(copy, "update-ref", "-d", "refs/remotes/origin/main")
        project = self.add("mapped", path=copy, upstream=upstream)
        evidence = self.client.get("/api/projects/" + project).json()["evidence"]
        main = next(b for b in evidence["branches"] if b["name"] == "main")
        self.assertEqual(main["cached"]["ref"], "refs/archive/origin/main")
        self.assertEqual(len(evidence["branches"]), 1)
        self.client.put("/api/queue", json={"paused": True})
        job = self.client.post(
            "/api/jobs", json={"action": "fetch", "project_id": project}
        ).json()
        git(copy, "remote", "set-url", "origin", str(other))
        self.client.put("/api/queue", json={"paused": False})
        outcome = self.wait_job(job)
        self.assertEqual(outcome["state"], "blocked", outcome)
        self.assertIn("changed", outcome["message"])

    def test_foreign_device_copy_is_metadata_and_direct_page_routes(self):
        project = self.add("later", "public")
        response = self.client.post(
            "/api/projects/" + project + "/locations",
            json={
                "machine": "other-device",
                "path": "/srv/code/later",
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        detail = self.client.get("/api/projects/" + project).json()
        self.assertEqual(detail["selected_path"], "")
        self.assertFalse(detail["evidence"].get("git", False))
        for route in [
            "/projects",
            "/sources",
            "/review",
            "/local",
            "/jobs",
            "/folders",
            "/docs",
            "/settings",
        ]:
            page = self.client.get(route)
            # Native-only source installs may not have built browser assets yet.
            self.assertIn(page.status_code, {200, 503}, page.text)
            if page.status_code == 200:
                self.assertIn('id="root"', page.text)
        self.assertEqual(self.client.get("/unknown-page").status_code, 404)

    def test_unborn_detached_shallow_and_bare_evidence(self):
        unborn = self.root / "unborn"
        unborn.mkdir()
        git(unborn, "init", "-b", "main")
        project = self.add("unborn", "local", unborn)
        detail = self.client.get("/api/projects/" + project).json()
        self.assertEqual(detail["evidence"]["history"], [])
        upstream = make_repo(self.root / "upstream")
        git(upstream, "commit", "--allow-empty", "-m", "second")
        shallow = self.root / "shallow"
        git(self.root, "clone", "--depth=1", upstream.as_uri(), str(shallow))
        git(shallow, "checkout", "--detach")
        project = self.add("shallow", "local", shallow)
        detail = self.client.get("/api/projects/" + project).json()
        self.assertTrue(detail["evidence"]["shallow"])
        self.assertTrue(detail["evidence"]["status"]["detached"])
        bare = self.root / "bare.git"
        git(self.root, "clone", "--bare", str(upstream), str(bare))
        project = self.add("bare", "local", bare)
        detail = self.client.get("/api/projects/" + project).json()
        self.assertTrue(detail["evidence"]["status"]["error"])

    def test_document_link_escape_is_omitted(self):
        project_root = self.root / "docs-project"
        (project_root / "docs").mkdir(parents=True)
        outside = self.root / "outside.md"
        outside.write_text("outside")
        try:
            (project_root / "docs" / "linked.md").symlink_to(outside)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Windows symlink privilege unavailable")
            raise
        project = self.add("docs", "local", project_root)
        detail = self.client.get("/api/projects/" + project).json()
        self.assertEqual(detail["evidence"]["files"], [])
        self.assertEqual(
            self.client.get(
                "/api/projects/" + project + "/file",
                params={"relative": "docs/linked.md"},
            ).status_code,
            409,
        )


class QueueTests(unittest.TestCase):
    def test_coalescing_bounds_cancel_cooldown_and_restart(self):
        with tempfile.TemporaryDirectory(prefix="delta-queue-tests-") as temp:
            state = State(Path(temp) / "jobs.sqlite3")
            started = []
            active, peak = 0, 0

            def execute(job):
                nonlocal active, peak
                active += 1
                peak = max(peak, active)
                started.append(time.monotonic())
                active -= 1
                return {"state": "done"}

            queue = Queue(state, execute, lambda j: "host")
            queue.settings(paused=True, delay=0.06)
            first = queue.submit("fetch", "one")
            self.assertEqual(queue.submit("fetch", "one")["id"], first["id"])
            for n in range(99):
                queue.submit("fetch", str(n))
            with self.assertRaisesRegex(ValueError, "full"):
                queue.submit("fetch", "overflow")
            for job in list(queue.pending)[2:]:
                queue.cancel(job["id"])
            queue.settings(paused=False)
            with queue.condition:
                self.assertTrue(
                    queue.condition.wait_for(
                        lambda: not queue.pending and queue.active is None, timeout=5
                    )
                )
            self.assertEqual(peak, 1)
            self.assertGreaterEqual(started[1] - started[0], 0.055)
            queue.settings(paused=True)
            interrupted = queue.submit("update", "pending")
            queue.close()
            resumed = Queue(state, execute, lambda j: "host")
            self.assertEqual(
                next(j for j in state.jobs() if j["id"] == interrupted["id"])["state"],
                "interrupted",
            )
            self.assertFalse(resumed.pending)
            resumed.close()
            state.close()
