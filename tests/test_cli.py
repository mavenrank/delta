from __future__ import annotations

import json

from typer.testing import CliRunner

from delta.cli import app
from tests.helpers import TempHome, make_repo

runner = CliRunner()


def run(*args: str):
    result = runner.invoke(app, list(args))
    assert result.exit_code == 0, result.output
    return result.output


class CliTests(TempHome):
    def test_scan_ls_show(self):
        make_repo(self.root / "Repos" / "alpha-app")
        self.write_config(scan_folders=[str(self.root / "Repos")])
        self.assertIn("1 checkouts", run("scan"))
        listed = json.loads(run("ls", "--json"))
        self.assertEqual([p["id"] for p in listed], ["alpha-app"])
        self.assertIn("on main", run("show", "alpha-app"))
        self.assertEqual(runner.invoke(app, ["show", "zzz"]).exit_code, 1)
