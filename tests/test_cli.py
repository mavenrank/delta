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


class CatalogueCommandTests(TempHome):
    def setUp(self):
        super().setUp()
        make_repo(self.root / "Repos" / "tunevault")
        self.write_config(scan_folders=[str(self.root / "Repos")])
        run("scan")

    def test_new_warns_about_duplicates_and_set_claims_checkouts(self):
        result = runner.invoke(app, ["new", "Tune Vault 2"])
        self.assertEqual(result.exit_code, 1)
        self.assertIn("tunevault", result.output)
        run("new", "Tune Vault 2", "--force", "-d", "successor")
        run("set", "tunevault", "--status", "deprecated", "--successor", "tune-vault-2", "-t", "music", "-n", "slow")
        by_id = {p["id"]: p for p in json.loads(run("ls", "--json", "--all"))}
        self.assertEqual(by_id["tunevault"]["status"], "deprecated")
        self.assertEqual(len(by_id["tunevault"]["checkouts"]), 1)  # entry still owns the checkout
        self.assertEqual(by_id["tune-vault-2"]["status"], "idea")
        self.assertNotIn("tunevault", [p["id"] for p in json.loads(run("ls", "--json"))])
        self.assertEqual(runner.invoke(app, ["set", "tunevault", "--status", "bogus"]).exit_code, 1)

    def test_link_and_import_ideas(self):
        run("link", "tunevault", "t3-thread://v2/env/abc")
        ideas = self.root / "ideas"
        ideas.mkdir()
        (ideas / "projects.json").write_text(json.dumps({"projects": [
            {"id": "mesh-network", "name": "Mesh Network", "layer": 1, "status": "concept",
             "description": "VPN", "dependencies": [], "enables": ["file-transfer"]},
            {"id": "tunevault", "name": "dup", "status": "concept"}]}), encoding="utf-8")
        self.assertIn("Imported 1 ideas", run("import-ideas", str(ideas)))
        by_id = {p["id"]: p for p in json.loads(run("ls", "--json", "--all"))}
        self.assertEqual(by_id["mesh-network"]["status"], "idea")
        self.assertIn("enables: file-transfer", by_id["mesh-network"]["notes"])
        self.assertEqual(by_id["tunevault"]["links"], ["t3-thread://v2/env/abc"])


class ReportTests(TempHome):
    def test_report_embeds_projects_safely(self):
        make_repo(self.root / "Repos" / "site")
        self.write_config(scan_folders=[str(self.root / "Repos")])
        run("scan")
        run("new", "evil </script> idea", "--force")
        out_file = self.root / "out" / "d.html"
        run("report", "--out", str(out_file))
        html = out_file.read_text(encoding="utf-8")
        self.assertIn('"id": "site"', html)
        self.assertNotIn("evil </script>", html)
        self.assertEqual(html.count("</script>"), 1)


class VersionTests(TempHome):
    def test_versions_agree(self):
        import tomllib
        from pathlib import Path

        from delta import __version__
        root = Path(__file__).resolve().parents[1]
        self.assertEqual((root / "VERSION.txt").read_text(encoding="utf-8").strip(), __version__)
        self.assertEqual(tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"], __version__)
        self.assertIn(__version__, run("version"))
