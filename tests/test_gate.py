"""Sync on activity: the change check, the lock, per-field merges and the at-risk view."""
from __future__ import annotations

import json
import os
import time
from unittest import mock

from delta import config, gate
from delta.machines import scan_and_save
from delta.projects import Catalogue, Entry, merge_notes
from tests.helpers import TempHome, commit_file, make_repo


class DueTests(TempHome):
    def test_rules(self):
        now = 1_000_000.0
        state = {"strong": {"a": 1.0}, "weak": {"w": 1.0}, "synced_at": now - 60}
        self.assertIsNone(gate.due(state, {"a": 1.0}, {"w": 1.0}, now))  # nothing changed
        self.assertIsNone(gate.due(state, {"a": now - 10}, {"w": 1.0}, now))  # still moving: wait for quiet
        self.assertEqual(gate.due(state, {"a": now - 120}, {"w": 1.0}, now), "change")
        self.assertEqual(gate.due({**state, "strong": {"a": 1.0, "catalogue": 1.0}}, {"a": 1.0, "catalogue": now - 90},
                                  {"w": 1.0}, now), "catalogue")
        self.assertIsNone(gate.due(state, {"a": 1.0}, {"w": 2.0}, now))  # weak change, synced a minute ago
        self.assertEqual(gate.due({**state, "synced_at": now - 3600}, {"a": 1.0}, {"w": 2.0}, now), "activity")
        self.assertEqual(gate.due({**state, "unsent": "x"}, {"a": 1.0}, {"w": 1.0}, now), "retry")
        self.assertEqual(gate.due({**state, "synced_at": now - 7 * 3600}, {"a": 1.0}, {"w": 1.0}, now), "heartbeat")


class GateRunTests(TempHome):
    def setUp(self) -> None:
        super().setUp()
        self.repo = make_repo(self.root / "code" / "app")
        self.write_config(scan_folders=[str(self.root / "code")], peers=[str(self.root / "hub")])
        (self.root / "hub").mkdir()
        self.cfg = config.load()

    def age_everything(self) -> None:
        old = time.time() - 600
        for dirpath, dirnames, filenames in os.walk(self.root):
            for name in dirnames + filenames:
                os.utime(os.path.join(dirpath, name), (old, old))

    def test_syncs_after_a_commit_and_not_otherwise(self):
        reason, results = gate.run(self.cfg)
        self.assertEqual(reason, "first")
        self.assertTrue(results[0][1].startswith("ok"))
        self.assertTrue((self.root / "hub" / "machines" / "alpha.json").exists())
        self.assertEqual(gate.run(self.cfg), (None, []))  # nothing changed: no scan, no peer contact
        commit_file(self.repo, "b.txt", "x", "work")
        self.age_everything()  # the commit has been quiet for a while
        self.assertEqual(gate.run(self.cfg)[0], "change")
        self.assertIsNone(gate.load_state(self.cfg)["unsent"])

    def test_unreachable_hub_is_remembered_and_retried(self):
        self.write_config(scan_folders=[str(self.root / "code")], peers=[str(self.root / "missing")])
        cfg = config.load()
        _, results = gate.run(cfg)
        self.assertTrue(results[0][1].startswith("failed"))
        unsent = gate.load_state(cfg)["unsent"]
        self.assertTrue(unsent)
        self.assertEqual(gate.run(cfg)[0], "retry")
        self.assertEqual(gate.load_state(cfg)["unsent"], unsent)  # since the first failure

    def test_overlapping_runs_exit_at_once(self):
        with gate.Lock(self.cfg):
            with self.assertRaises(gate.Busy):
                gate.run(self.cfg)
            self.assertEqual(gate.main([]), 0)  # the scheduled entry point exits quietly when busy
        self.assertEqual(gate.load_state(self.cfg), {})  # neither run did anything
        lock = self.cfg.cache / "sync.lock"
        lock.write_text("old")
        old = time.time() - 3600
        os.utime(lock, (old, old))
        self.assertEqual(gate.run(self.cfg)[0], "first")  # a crashed run's lock is taken over

    def test_check_costs_no_git_and_no_network(self):
        gate.run(self.cfg)
        with mock.patch("subprocess.run", side_effect=AssertionError("no processes")), \
                mock.patch("subprocess.Popen", side_effect=AssertionError("no processes")):
            self.assertEqual(gate.run(self.cfg), (None, []))


class MergeTests(TempHome):
    def catalogue(self, name: str, *entries: Entry) -> Catalogue:
        path = self.root / name
        path.mkdir(exist_ok=True)
        c = Catalogue(path / "projects.yaml", list(entries))
        c._remember()
        return c

    def test_both_laptops_keep_their_edits(self):
        base = Entry(id="p", status="active", notes="2026-12-01: start", updated="2026-12-01T00:00:00+00:00")
        a = Entry(**{**base.__dict__, "stamps": {}})
        b = Entry(**{**base.__dict__, "stamps": {}})
        a.status, a.stamps["status"], a.updated = "paused", "2026-12-02T10:00:00+00:00", "2026-12-02T10:00:00+00:00"
        b.notes = base.notes + "\n2026-12-02: idea"
        b.stamps["notes"], b.updated = "2026-12-02T11:00:00+00:00", "2026-12-02T11:00:00+00:00"
        one, two = self.catalogue("one", a), self.catalogue("two", b)
        one.merge(self.catalogue("x", Entry(**{**b.__dict__, "stamps": dict(b.stamps)})))
        two.merge(self.catalogue("y", Entry(**{**a.__dict__, "stamps": dict(a.stamps)})))
        for side in (one, two):  # same result whatever the order
            e = side.get("p")
            self.assertEqual((e.status, e.notes), ("paused", "2026-12-01: start\n2026-12-02: idea"))
        self.assertEqual(one.merge(two), 0)  # converged

    def test_notes_never_lose_a_line(self):
        self.assertEqual(merge_notes("a\nb", "a", False), "a\nb")
        self.assertEqual(merge_notes("a", "a\nc", False), "a\nc")
        self.assertEqual(merge_notes("a\nb", "a\nc", True), "a\nc\nb")

    def test_save_stamps_only_local_edits(self):
        self.write_config()
        cfg = config.load()
        c = Catalogue.load(cfg.data)
        c.entries.append(Entry(id="p", status="idea", updated="2026-01-01T00:00:00+00:00"))
        c.save()
        c = Catalogue.load(cfg.data)
        c.get("p").status = "active"
        c.save()
        stamps = Catalogue.load(cfg.data).get("p").stamps
        self.assertEqual(list(stamps), ["status"])


class RiskTests(TempHome):
    def test_risk_since_is_kept_until_clean(self):
        repo = make_repo(self.root / "code" / "app")
        self.write_config(scan_folders=[str(self.root / "code")])
        cfg = config.load()
        (repo / "wip.txt").write_text("unsaved", encoding="utf-8")
        first = scan_and_save(cfg)["checkouts"][0]["risk_since"]
        local = json.loads((cfg.cache / "alpha.json").read_text(encoding="utf-8"))
        local["checkouts"][0]["risk_since"] = "2026-01-01T00:00:00+00:00"
        (cfg.cache / "alpha.json").write_text(json.dumps(local), encoding="utf-8")
        self.assertTrue(first)
        self.assertEqual(scan_and_save(cfg)["checkouts"][0]["risk_since"], "2026-01-01T00:00:00+00:00")
        from delta.machines import load_projects
        self.assertTrue(next(p for p in load_projects(cfg)[1] if p.id == "app").at_risk())
        (repo / "wip.txt").unlink()
        self.assertNotIn("risk_since", scan_and_save(cfg)["checkouts"][0])


class ChangesOnlyTests(TempHome):
    """A scheduled sync looks for changes only: Git runs where Git's files changed, nothing else."""

    def setUp(self) -> None:
        super().setUp()
        self.a = make_repo(self.root / "code" / "a")
        self.b = make_repo(self.root / "code" / "b")
        self.write_config(scan_folders=[str(self.root / "code")], peers=[str(self.root / "hub")])
        (self.root / "hub").mkdir()
        self.cfg = config.load()

    def git_calls(self, fn):
        from delta import gitstate, scan
        calls, real = [], gitstate.git

        def counting(cwd, *args, **kw):
            calls.append((os.path.basename(str(cwd)), args[0]))
            return real(cwd, *args, **kw)

        with mock.patch.object(gitstate, "git", counting), mock.patch.object(scan, "discover", wraps=scan.discover) as walk:
            result = fn()
        return result, calls, walk.call_count

    def test_only_changed_checkouts_run_git(self):
        scan_and_save(self.cfg, quick=True)  # the first scan inspects everything
        _, calls, walks = self.git_calls(lambda: scan_and_save(self.cfg, quick=True, bump=False))
        self.assertEqual((calls, walks), ([], 0))  # nothing changed: no Git, no folder walk
        commit_file(self.b, "x.txt", "x", "work")
        snap, calls, walks = self.git_calls(lambda: scan_and_save(self.cfg, quick=True, bump=False))
        self.assertEqual({c[0] for c in calls}, {"b"})
        self.assertEqual(walks, 0)
        self.assertEqual(next(c for c in snap["checkouts"] if c["name"] == "b")["subject"], "work")
        make_repo(self.root / "code" / "c")  # a new project folder: the walk runs and finds it
        snap, calls, walks = self.git_calls(lambda: scan_and_save(self.cfg, quick=True, bump=False))
        self.assertEqual((walks, {c[0] for c in calls}), (1, {"c"}))
        self.assertEqual(sorted(c["name"] for c in snap["checkouts"]), ["a", "b", "c"])

    def test_unchanged_snapshot_is_kept_as_it_was(self):
        first = scan_and_save(self.cfg, quick=True)
        shared = self.cfg.data / "machines" / "alpha.json"
        before = shared.stat().st_mtime_ns
        time.sleep(1.1)  # taken_at has one-second resolution
        self.assertEqual(scan_and_save(self.cfg, quick=True, bump=False)["taken_at"], first["taken_at"])
        self.assertEqual(shared.stat().st_mtime_ns, before)  # not even rewritten: peers have nothing to pull
        self.assertNotEqual(scan_and_save(self.cfg, quick=True, bump=True)["taken_at"], first["taken_at"])

    def test_gate_does_a_full_scan_every_few_hours(self):
        self.assertEqual(gate.run(self.cfg)[0], "first")
        self.assertIn("full scan", (self.cfg.cache / "sync.log").read_text(encoding="utf-8"))
        state = gate.load_state(self.cfg)
        commit_file(self.a, "y.txt", "y", "more")
        old = time.time() - 600
        for dirpath, dirnames, filenames in os.walk(self.a):
            for name in dirnames + filenames:
                os.utime(os.path.join(dirpath, name), (old, old))
        _, calls, _ = self.git_calls(lambda: gate.run(self.cfg))
        self.assertEqual({c[0] for c in calls}, {"a"})
        state = gate.load_state(self.cfg)
        state["full_at"] -= gate.FULL_EVERY
        gate.state_path(self.cfg).write_text(json.dumps(state), encoding="utf-8")
        _, calls, _ = self.git_calls(lambda: gate.run(self.cfg, "change"))
        self.assertEqual({c[0] for c in calls}, {"a", "b"})


class PutOffTests(TempHome):
    def setUp(self) -> None:
        super().setUp()
        make_repo(self.root / "code" / "app")
        self.write_config(scan_folders=[str(self.root / "code")], peers=[str(self.root / "hub")])
        (self.root / "hub").mkdir()
        self.cfg = config.load()

    def test_a_game_puts_the_sync_off_for_at_most_15_minutes(self):
        game = lambda: "a full-screen game is running"
        self.assertEqual(gate.run(self.cfg, busy=game), (None, []))
        self.assertEqual(gate.load_state(self.cfg), {})  # nothing ran
        put_off = json.loads(gate.deferred_path(self.cfg).read_text(encoding="utf-8"))
        self.assertEqual(put_off["why"], "a full-screen game is running")
        self.assertEqual(gate.run(self.cfg, busy=game), (None, []))  # still within 15 minutes
        put_off["since"] -= 15 * 60
        gate.deferred_path(self.cfg).write_text(json.dumps(put_off), encoding="utf-8")
        self.assertEqual(gate.run(self.cfg, busy=game)[0], "first")  # runs anyway
        self.assertFalse(gate.deferred_path(self.cfg).exists())
        self.assertIn("running anyway after 15 min", (self.cfg.cache / "sync.log").read_text(encoding="utf-8"))

    def test_asked_for_syncs_never_wait(self):
        self.assertEqual(gate.run(self.cfg, "manual", busy=lambda: "CPU at 90%")[0], "manual")

    def test_free_machine_runs_at_once(self):
        self.assertEqual(gate.run(self.cfg, busy=lambda: None)[0], "first")


class QuietTests(TempHome):
    def test_switches_for_tests_and_quiet_machines(self):
        from delta import quiet
        self.assertEqual(quiet.lower_priority(), [])  # DELTA_KEEP_PRIORITY=1 in tests
        self.assertIsNone(quiet.busy())  # DELTA_NEVER_PAUSE=1 in tests
        self.assertEqual(quiet._battery_reason(15), "battery at 15% and not charging")
        self.assertIsNone(quiet._battery_reason(None))  # charging, plugged in or no battery
        self.assertIsNone(quiet._battery_reason(60))
