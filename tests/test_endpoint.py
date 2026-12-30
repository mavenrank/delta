"""The restricted SSH endpoint (delta.endpoint), its bundle checks, the endpoint transport, and backups.

The endpoint runs here as the hub would run it: `python -I -m delta.endpoint ...` with the client's
request in SSH_ORIGINAL_COMMAND. No SSH, no network.
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest import mock

from typer.testing import CliRunner

from delta import backup, bundle, peers
from delta.cli import app
from delta.config import load
from delta.projects import Catalogue, Entry
from tests.helpers import TempHome

NOW = datetime.now(UTC).isoformat(timespec="seconds")


def snap(machine: str, taken: str = NOW, checkouts=None) -> dict:
    return {"machine": machine, "taken_at": taken, "checkouts": checkouts if checkouts is not None else
            [{"name": f"{machine}-app", "path": f"/Users/x/Repos/{machine}-app", "git": True, "remotes": {}}],
            "threads": [], "remote_info": {}, "accounts": []}


def wire(data: dict) -> bytes:
    return bundle.encode(data)


def raw_wire(payload: bytes) -> bytes:
    return base64.b64encode(gzip.compress(payload))


def tree(folder: Path) -> dict[str, str]:
    """Every file under folder with its hash (the endpoint's own .endpoint/ bookkeeping excluded)."""
    return {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file() and ".endpoint" not in p.parts}


class Hub:
    """A share on disk and a way to call the endpoint over it as a peer would."""

    def __init__(self, root: Path, name: str = "hub", peer: str = "alpha"):
        self.root, self.name, self.peer = root, name, peer
        self.share = root / "share"
        (self.share / "machines").mkdir(parents=True)
        (self.share / "machines" / f"{name}.json").write_text(json.dumps(snap(name)), encoding="utf-8")
        Catalogue(self.share / "projects.yaml", [Entry(id="hub-project", name="Hub project")]).save()

    def argv(self, isolated: bool = True) -> list[str]:
        return [sys.executable, *(["-I"] if isolated else []), "-m", "delta.endpoint", "--share", str(self.share),
                "--hub", self.name, "--peer", self.peer]

    def call(self, command: str | None, stdin: bytes = b"", isolated: bool = True, env: dict | None = None):
        environ = {**os.environ, **(env or {}), "SSH_CLIENT": "100.64.0.9 50000 22"}
        if command is None:
            environ.pop("SSH_ORIGINAL_COMMAND", None)
        else:
            environ["SSH_ORIGINAL_COMMAND"] = command
        return subprocess.run(self.argv(isolated), input=stdin, capture_output=True, env=environ, timeout=60,
                              check=False)

    def log(self) -> str:
        path = self.share / ".endpoint" / "endpoint.log"
        return path.read_text(encoding="utf-8") if path.exists() else ""


class EndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.hub = Hub(self.root)
        (self.root / "outside").mkdir()
        (self.root / "outside" / "sentinel.txt").write_text("untouched", encoding="utf-8")

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def outside(self) -> dict[str, str]:
        return {k: v for k, v in tree(self.root).items() if not k.startswith("share")}

    def test_version_and_pull(self):
        result = self.hub.call("version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(b"delta-endpoint", result.stdout)
        result = self.hub.call("pull")
        self.assertEqual(result.returncode, 0, result.stderr)
        reply = bundle.decode(result.stdout)
        self.assertEqual(reply["hub"], "hub")
        self.assertIn("hub", reply["machines"])
        self.assertIn("hub-project", reply["catalogue"])

    def test_anything_else_is_refused_and_logged(self):
        before = tree(self.hub.share)
        for command in ("whoami", "", "pull; whoami", "pull && id", "sftp", "internal-sftp", "scp -t /tmp",
                        "scan", "cmd.exe /c dir", "powershell -c Get-ChildItem", "exchange\nwhoami"):
            with self.subTest(command=command):
                result = self.hub.call(command)
                self.assertEqual(result.returncode, 1, (command, result.stdout, result.stderr))
                self.assertEqual(result.stdout, b"")
        self.assertEqual(self.hub.call(None).returncode, 1)  # no command: an interactive login attempt
        self.assertEqual(tree(self.hub.share), before)
        self.assertGreaterEqual(self.hub.log().count("refused"), 11)
        self.assertNotIn("\n" + "whoami", self.hub.log())  # attacker text is flattened onto one log line

    def test_only_runs_isolated_and_as_configured(self):
        self.assertEqual(self.hub.call("version", isolated=False).returncode, 1)
        bad = subprocess.run([sys.executable, "-I", "-m", "delta.endpoint", "--share", "relative", "--hub", "hub",
                              "--peer", "alpha"], capture_output=True, env={**os.environ, "SSH_ORIGINAL_COMMAND":
                                                                             "version"}, check=False)
        self.assertEqual(bad.returncode, 1)
        bad = subprocess.run([sys.executable, "-I", "-m", "delta.endpoint", "--share", str(self.hub.share),
                              "--hub", "../hub", "--peer", "alpha"], capture_output=True,
                             env={**os.environ, "SSH_ORIGINAL_COMMAND": "version"}, check=False)
        self.assertEqual(bad.returncode, 1)

    def test_exchange_merges_and_returns_what_the_peer_lacks(self):
        catalogue = Catalogue(Path("x"), [Entry(id="alpha-idea", name="Alpha idea", stamps={"name": NOW},
                                                updated=NOW)]).dump()
        data = {"schema": 1, "from": "alpha", "catalogue": catalogue,
                "machines": {"alpha": snap("alpha"), "hub": snap("hub", "2000-01-01T00:00:00+00:00")}}
        result = self.hub.call("exchange", wire(data))
        self.assertEqual(result.returncode, 0, result.stderr)
        reply = bundle.decode(result.stdout)
        self.assertEqual(reply["stats"], {"took_snapshots": 1, "took_entries": 1})
        self.assertIn("hub", reply["machines"])  # newer than the copy the peer sent
        self.assertNotIn("alpha", reply["machines"])  # the peer has it already
        self.assertNotIn("have", reply)  # a 0.14 peer gets the answer it understands
        self.assertTrue((self.hub.share / "machines" / "alpha.json").exists())
        text = (self.hub.share / "projects.yaml").read_text(encoding="utf-8")
        self.assertIn("alpha-idea", text)
        self.assertIn("hub-project", text)
        hub_snap = json.loads((self.hub.share / "machines" / "hub.json").read_text(encoding="utf-8"))
        self.assertEqual(hub_snap["taken_at"], NOW)  # never overwritten by a peer
        self.assertEqual(self.outside(), {"outside/sentinel.txt": self.outside()["outside/sentinel.txt"]})

    def test_fleet_checkouts_are_dropped_on_the_hub(self):
        checkouts = [
            {"name": "fleet", "path": "/Users/x/Documents/fleet", "git": True, "remotes": {}},
            {"name": "fleet-dev", "path": "C:\\Users\\x\\Documents\\fleet-dev", "git": True, "remotes": {}},
            {"name": "tools", "path": "/Users/x/Repos/tools", "git": True,
             "remotes": {"origin": "git@github-fleet-tools:owner/tools.git"}},
            {"name": "keep", "path": "/Users/x/Repos/keep", "git": True, "remotes": {}},
        ]
        data = {"schema": 1, "from": "alpha", "catalogue": "", "machines": {"alpha": snap("alpha", checkouts=checkouts)}}
        self.assertEqual(self.hub.call("exchange", wire(data)).returncode, 0)
        stored = (self.hub.share / "machines" / "alpha.json").read_text(encoding="utf-8")
        self.assertIn("keep", stored)
        self.assertNotIn("fleet", stored)

    def test_hostile_pushes_change_nothing(self):
        later = (datetime.now(UTC) + timedelta(days=2)).isoformat(timespec="seconds")
        ok = {"schema": 1, "from": "alpha", "catalogue": "", "machines": {"alpha": snap("alpha")}}
        deep = b"[" * 100000 + b"]" * 100000
        cases = {
            "not base64": b"!!!! not base64 !!!!",
            "not gzip": base64.b64encode(b"plain bytes"),
            "gzip bomb": raw_wire(b"0" * (bundle.MAX_RAW + 10)),
            "oversize": b"A" * (bundle.MAX_WIRE + 10),
            "not json": raw_wire(b"{nope"),
            "deep json": raw_wire(deep),
            "wrong schema": wire({**ok, "schema": 99}),
            "extra keys": wire({**ok, "run": "whoami"}),
            "from another machine": wire({**ok, "from": "friday-mba"}),
            "path in a name": wire({**ok, "machines": {"../outside/evil": snap("../outside/evil")}}),
            "name mismatch": wire({**ok, "machines": {"alpha": snap("beta")}}),
            "future snapshot": wire({**ok, "machines": {"alpha": snap("alpha", later)}}),
            "checkout without path": wire({**ok, "machines": {"alpha": snap("alpha", checkouts=[{"name": "x"}])}}),
            "python tag": wire({**ok, "catalogue": "projects:\n- id: x\n  name: !!python/object/apply:os.system [id]\n"}),
            "yaml alias bomb": wire({**ok, "catalogue": 'a: &a ["x","x"]\nb: &b [*a,*a]\nprojects: [*b]\n'}),
            "unknown field": wire({**ok, "catalogue": "projects:\n- id: x\n  shell: whoami\n"}),
            "bad id": wire({**ok, "catalogue": "projects:\n- id: ../../x\n"}),
            "future stamp": wire({**ok, "catalogue": f"projects:\n- id: x\n  stamps: {{name: '{later}'}}\n"}),
            "huge notes": wire({**ok, "catalogue": "projects:\n- id: x\n  notes: " + "n" * 300_000 + "\n"}),
            "bad status": wire({**ok, "catalogue": "projects:\n- id: x\n  status: rm -rf\n"}),
        }
        for label, payload in cases.items():
            with self.subTest(label):
                hub = Hub(self.root / label.replace(" ", "-"))
                before = tree(hub.share)
                result = hub.call("exchange", payload)
                self.assertEqual(result.returncode, 2, (label, result.stderr))
                self.assertEqual(result.stdout, b"")
                self.assertEqual(tree(hub.share), before)
                self.assertIn("rejected", hub.log())
        self.assertFalse(any("evil" in p.name for p in self.root.rglob("*")))

    def test_rate_limit(self):
        codes = [self.hub.call("pull").returncode for _ in range(7)]
        self.assertEqual(codes[:6], [0] * 6)
        self.assertEqual(codes[6], 3)
        self.assertIn("rate limited", self.hub.log())


class TransportTests(TempHome):
    def test_spoke_syncs_through_the_endpoint(self):
        hub = Hub(self.root / "hubside")
        key = self.root / "delta_ed25519"
        key.write_text("dummy", encoding="utf-8")
        self.write_config(machine="alpha", peers=["endpoint:me@hub.example"], ssh_key=str(key))
        cfg = load()
        (cfg.data / "machines").mkdir(parents=True)
        (cfg.data / "machines" / "alpha.json").write_text(json.dumps(snap("alpha")), encoding="utf-8")
        catalogue = Catalogue.load(cfg.data)
        catalogue.entries.append(Entry(id="alpha-idea", name="Alpha idea"))
        catalogue.save()
        seen = []

        def fake_ssh(_cfg, host, command):
            seen.append((host, command))
            os.environ["SSH_ORIGINAL_COMMAND"] = command
            return hub.argv()

        try:
            with mock.patch.object(peers, "ssh_command", fake_ssh):
                results = peers.sync(cfg)
        finally:
            os.environ.pop("SSH_ORIGINAL_COMMAND", None)
        self.assertTrue(results[0][1].startswith("ok"), results)
        self.assertEqual(seen, [("me@hub.example", "exchange")])
        self.assertTrue((cfg.data / "machines" / "hub.json").exists())
        self.assertIsNotNone(Catalogue.load(cfg.data).get("hub-project"))
        self.assertIsNotNone(Catalogue.load(hub.share).get("alpha-idea"))

    def test_after_the_first_exchange_only_changes_travel(self):
        hub = Hub(self.root / "hubside")
        key = self.root / "delta_ed25519"
        key.write_text("dummy", encoding="utf-8")
        self.write_config(machine="alpha", peers=["endpoint:me@hub.example"], ssh_key=str(key))
        cfg = load()
        (cfg.data / "machines").mkdir(parents=True)
        (cfg.data / "machines" / "alpha.json").write_text(json.dumps(snap("alpha")), encoding="utf-8")
        sent, got = [], []
        real = peers.call_endpoint

        def recording(cfg_, spec, command, payload=b""):
            sent.append(bundle.decode(payload))
            out = real(cfg_, spec, command, payload)
            got.append(bundle.decode(out))
            return out

        def fake_ssh(_cfg, host, command):
            os.environ["SSH_ORIGINAL_COMMAND"] = command
            return hub.argv()

        try:
            with mock.patch.object(peers, "ssh_command", fake_ssh), mock.patch.object(peers, "call_endpoint", recording):
                for _ in range(3):
                    self.assertTrue(peers.sync(cfg)[0][1].startswith("ok"))
                later = (datetime.now(UTC) + timedelta(seconds=1)).isoformat(timespec="seconds")
                (cfg.data / "machines" / "alpha.json").write_text(json.dumps(snap("alpha", later)), encoding="utf-8")
                self.assertTrue(peers.sync(cfg)[0][1].startswith("ok"))
        finally:
            os.environ.pop("SSH_ORIGINAL_COMMAND", None)
        self.assertEqual(sorted(sent[0]["machines"]), ["alpha"])  # first: everything, the old way
        self.assertNotIn("have", sent[0])
        self.assertTrue(got[0]["catalogue"] and got[0]["machines"])
        self.assertIn("have", sent[1])  # the hub said it is 0.15: from now on, changes only
        self.assertEqual((sent[2]["machines"], sent[2]["catalogue"]), ({}, ""))
        self.assertEqual((got[2]["machines"], got[2]["catalogue"]), ({}, ""))  # nothing new either way
        self.assertEqual(sorted(sent[3]["machines"]), ["alpha"])  # a new snapshot goes out
        self.assertEqual(json.loads((hub.share / "machines" / "alpha.json").read_text(encoding="utf-8"))["taken_at"],
                         later)

    def test_ssh_uses_only_the_delta_key(self):
        self.write_config(machine="alpha")
        argv = peers.ssh_command(load(), "me@hub", "exchange")
        joined = " ".join(argv)
        for option in ("-F none", "IdentitiesOnly=yes", "BatchMode=yes", "RequestTTY=no", "ClearAllForwardings=yes",
                       "IdentityAgent=none", "delta_ed25519"):
            self.assertIn(option, joined)
        self.assertEqual(argv[-2:], ["me@hub", "exchange"])

    def test_hub_line(self):
        self.write_config(machine="hub")
        key = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIC6xH5k1n2Y4r0w5mTqk7wH8bX1nQ2c3d4e5f6g7h8i9 delta@alpha"
        result = CliRunner().invoke(app, ["hub-line", key, "--peer", "alpha", "--python", "/opt/py/bin/python",
                                          "--share", "/srv/share"])
        self.assertEqual(result.exit_code, 0, result.output)
        line = result.output.strip()
        self.assertTrue(line.startswith('restrict,command="/opt/py/bin/python -I -m delta.endpoint --share /srv/share '
                                        '--hub hub --peer alpha" ssh-ed25519 '), line)
        self.assertEqual(CliRunner().invoke(app, ["hub-line", "not a key", "--peer", "alpha"]).exit_code, 1)
        self.assertEqual(CliRunner().invoke(app, ["hub-line", key, "--peer", "Alpha Laptop"]).exit_code, 1)


class StoreTests(TempHome):
    def test_concurrent_writers_both_keep_their_edits(self):
        data = self.root / "data"
        Catalogue(data / "projects.yaml", [Entry(id="p", name="P")]).save()
        first, second = Catalogue.load(data), Catalogue.load(data)
        first.get("p").name = "Renamed"
        first.save()
        second.get("p").status = "paused"
        second.save()
        final = Catalogue.load(data).get("p")
        self.assertEqual((final.name, final.status), ("Renamed", "paused"))


class BackupTests(TempHome):
    def setUp(self) -> None:
        super().setUp()
        self.write_config(machine="alpha", backup_dir=str(self.root / "backups"))
        self.cfg = load()
        (self.cfg.data / "machines").mkdir(parents=True)
        for name in ("alpha", "beta"):
            (self.cfg.data / "machines" / f"{name}.json").write_text(json.dumps(snap(name)), encoding="utf-8")
        Catalogue(self.cfg.data / "projects.yaml", [Entry(id="p", name="Good", notes="keep me")]).save()

    def test_daily_once_and_pruned(self):
        old = self.root / "backups" / (date.today() - timedelta(days=40)).isoformat()
        old.mkdir(parents=True)
        made = backup.daily(self.cfg)
        self.assertTrue((made / "projects.yaml").exists())
        self.assertTrue((made / "machines" / "beta.json").exists())
        self.assertIsNone(backup.daily(self.cfg))
        self.assertFalse(old.exists())

    def test_restore_wins_and_can_be_undone(self):
        backup.daily(self.cfg)
        damaged = Catalogue.load(self.cfg.data)
        damaged.get("p").name, damaged.get("p").notes = "Vandalised", ""
        damaged.save()
        (self.cfg.data / "machines" / "beta.json").unlink()
        done = backup.restore(self.cfg, date.today().isoformat())
        entry = Catalogue.load(self.cfg.data).get("p")
        self.assertEqual((entry.name, entry.notes), ("Good", "keep me"))
        self.assertGreater(entry.stamp("name"), damaged.get("p").stamp("name"))  # wins the next merge
        self.assertTrue((self.cfg.data / "machines" / "beta.json").exists())
        self.assertEqual(done["machines"], ["beta"])  # alpha's own snapshot comes from its next scan
        backup.restore(self.cfg, done["undo"])
        self.assertEqual(Catalogue.load(self.cfg.data).get("p").name, "Vandalised")

    def test_keeps_three_pre_restore_states_and_checks_names(self):
        backup.daily(self.cfg)
        with mock.patch.object(backup, "datetime") as fake:
            for second in range(5):
                fake.now.return_value = datetime(2026, 12, 23, 10, 0, second, tzinfo=UTC)
                backup.restore(self.cfg, date.today().isoformat(), catalogue_only=True)
        pre = [p.name for p in (self.root / "backups").iterdir() if p.name.startswith("pre-restore")]
        self.assertEqual(len(pre), 3)
        for name in ("../data", "2026-12-23/../../x", "latest"):
            with self.assertRaises(backup.BackupError):
                backup.restore(self.cfg, name)

    def test_backups_must_be_outside_the_share(self):
        self.write_config(machine="alpha", backup_dir=str(self.root / "data" / "backups"))
        with self.assertRaises(backup.BackupError):
            backup.daily(load())


if __name__ == "__main__":
    unittest.main()
