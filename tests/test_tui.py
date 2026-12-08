from __future__ import annotations

import asyncio

from typer.testing import CliRunner

from delta.cli import app
from delta.tui import DeltaApp
from tests.helpers import TempHome, make_repo


class TuiTests(TempHome):
    def test_table_filter_toggles_and_detail(self):
        for name in ("alpha", "beta"):
            make_repo(self.root / "Repos" / name)
        self.write_config(scan_folders=[str(self.root / "Repos")])
        runner = CliRunner()
        runner.invoke(app, ["scan"])
        runner.invoke(app, ["set", "beta", "--status", "archived"])

        async def drive():
            tui = DeltaApp()
            async with tui.run_test() as pilot:
                table = tui.query_one("DataTable")
                self.assertEqual(table.row_count, 1)
                await pilot.press("h")
                await pilot.pause()
                self.assertEqual(table.row_count, 2)
                await pilot.press("slash", *"alp")
                await pilot.pause()
                self.assertEqual(table.row_count, 1)
                self.assertIn("alpha", str(tui.query_one("#detail").render()))
                await pilot.press("escape", "a")
                await pilot.pause()
                self.assertEqual(table.row_count, 0)

        asyncio.run(drive())
