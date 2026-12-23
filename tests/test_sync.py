from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from typer.testing import CliRunner

from delta.cli import app
from delta.peers import split
from tests.helpers import TempHome, make_repo

runner = CliRunner()


class SyncTests(TempHome):
    def use(self, machine: str, peers: list[str]):
        os.environ["DELTA_CONFIG"] = str(self.root / f"{machine}.yaml")
        os.environ["DELTA_CACHE"] = str(self.root / f"cache-{machine}")
        self.write_config(machine=machine, data_dir=str(self.root / f"data-{machine}"),
                          scan_folders=[str(self.root / machine)], peers=peers)

    def invoke(self, *args):
        result = runner.invoke(app, list(args))
        self.assertEqual(result.exit_code, 0, result.output)
        return " ".join(result.output.split())

    def test_laptops_see_each_other_through_a_hub(self):
        hub = str(self.root / "data-hub")
        for machine in ("hub", "mac", "nb"):
            make_repo(self.root / machine / f"{machine}-app")
        self.use("hub", [])
        self.invoke("scan")
        self.use("mac", [hub])
        self.invoke("sync")
        self.invoke("new", "Mac idea", "--force")
        self.assertIn("and the catalogue", self.invoke("sync", "--no-scan"))
        self.use("nb", [hub])
        self.assertIn("received 2 snapshots and 1 catalogue edits", self.invoke("sync"))
        time.sleep(1.1)  # timestamps have one-second resolution
        self.invoke("set", "mac-idea", "--status", "paused")
        self.invoke("sync", "--no-scan")
        self.use("mac", [hub])
        self.invoke("sync")
        by_id = {p["id"]: p for p in json.loads(runner.invoke(app, ["ls", "--json", "--all"]).output)}
        self.assertEqual(set(by_id) >= {"hub-app", "mac-app", "nb-app", "mac-idea"}, True)
        self.assertEqual(by_id["mac-idea"]["status"], "paused")  # nb's later edit won
        self.assertEqual(by_id["nb-app"]["machines"], ["nb"])

    def test_unreachable_peer_fails_cleanly(self):
        self.use("solo", [str(self.root / "missing")])
        result = runner.invoke(app, ["sync", "--no-scan"])
        self.assertEqual(result.exit_code, 1)
        self.assertIn("failed", result.output)
        self.write_config(peers=[])
        result = runner.invoke(app, ["sync"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("No peers configured", result.output)

    def test_peer_spec_parsing(self):
        self.assertEqual(split("FrostyFjord@fjora"), ("FrostyFjord@fjora", ".local/share/delta"))
        self.assertEqual(split("me@mac:delta-data"), ("me@mac", "delta-data"))


class ScheduleTests(TempHome):
    def test_dry_run_describes_the_os_scheduler(self):
        self.write_config()
        result = runner.invoke(app, ["autosync", "--every", "15", "--dry-run"])
        self.assertEqual(result.exit_code, 0, result.output)
        flat = " ".join(result.output.split())
        self.assertTrue(any(word in flat for word in ("schtasks", "launchctl", "crontab")))
        self.assertTrue("delta-gate" in flat or "sync --if-changed --quiet" in flat, flat)
        if "schtasks" in flat:
            self.assertIn("IgnoreNew", flat)  # runs never stack
            self.assertIn("--headless", flat)  # no console window


class SftpCommandTests(unittest.TestCase):
    def test_glob_is_outside_quotes(self):

        from delta import peers

        with mock.patch.object(peers, "_sftp") as sftp, tempfile.TemporaryDirectory() as tmp:
            peers.download("me@box", Path(tmp))
        get = sftp.call_args.args[1][0]
        self.assertIn('/machines/"*.json', get)

