from __future__ import annotations

import os

from typer.testing import CliRunner

from delta.cli import app
from tests.helpers import TempHome, git, make_repo

runner = CliRunner()


class SyncTests(TempHome):
    def use(self, machine: str, data):
        os.environ["DELTA_CONFIG"] = str(self.root / f"{machine}.yaml")
        os.environ["DELTA_CACHE"] = str(self.root / f"cache-{machine}")
        self.write_config(machine=machine, data_dir=str(data), scan_folders=[str(self.root / machine)])

    def invoke(self, *args):
        result = runner.invoke(app, list(args))
        self.assertEqual(result.exit_code, 0, result.output)
        return result.output

    def test_two_machines_share_snapshots_through_a_git_remote(self):
        hub = self.root / "hub.git"
        hub.mkdir()
        git(hub, "init", "-q", "--bare", "-b", "main")
        for machine in ("alpha", "beta"):
            make_repo(self.root / machine / f"{machine}-app")
            data = self.root / f"data-{machine}"
            data.mkdir()
            git(data, "init", "-q", "-b", "main")
            git(data, "remote", "add", "origin", str(hub))
        self.use("alpha", self.root / "data-alpha")
        self.invoke("sync")
        self.use("beta", self.root / "data-beta")
        git(self.root / "data-beta", "pull", "-q", "origin", "main")
        self.invoke("sync")
        self.use("alpha", self.root / "data-alpha")
        self.invoke("sync")
        listed = self.invoke("ls", "--json")
        self.assertIn("beta-app", listed)
        self.assertIn("alpha-app", listed)

    def test_plain_folder_explains_setup(self):
        self.write_config(data_dir=str(self.root / "plain"))
        result = runner.invoke(app, ["sync", "--no-scan"])
        self.assertEqual(result.exit_code, 1)
        self.assertIn("not a Git repository", result.output)
