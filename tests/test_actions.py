from __future__ import annotations

from typer.testing import CliRunner

from delta.cli import app
from tests.helpers import TempHome, commit_file, git, make_repo

runner = CliRunner()


class ActionTests(TempHome):
    def setUp(self):
        super().setUp()
        origin = self.root / "origin.git"
        origin.mkdir()
        git(origin, "init", "-q", "--bare", "-b", "main")
        self.author = make_repo(self.root / "author")
        git(self.author, "remote", "add", "origin", str(origin))
        git(self.author, "push", "-q", "-u", "origin", "main")
        repos = self.root / "Repos"
        repos.mkdir()
        for name in ("clean", "dirty"):
            git(repos, "clone", "-q", str(origin), name)
        (repos / "dirty" / "README.txt").write_text("local edit", encoding="utf-8")
        commit_file(self.author, "new.txt", "new", "upstream change")
        git(self.author, "push", "-q")
        self.repos = repos
        self.write_config(scan_folders=[str(repos)])
        runner.invoke(app, ["scan"])

    def test_pull_fast_forwards_only_clean_copies(self):
        # both clones share a local-path remote, so they group by folder name: two projects
        result = runner.invoke(app, ["pull", "clean", "dirty"])
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("updated", result.output)
        self.assertIn("skipped: uncommitted changes", result.output)
        self.assertTrue((self.repos / "clean" / "new.txt").exists())
        self.assertFalse((self.repos / "dirty" / "new.txt").exists())

    def test_fetch_requires_targets_and_skips_private(self):
        self.assertEqual(runner.invoke(app, ["fetch"]).exit_code, 1)
        runner.invoke(app, ["set", "dirty", "--private"])
        result = runner.invoke(app, ["fetch", "--all"])
        self.assertIn("fetched", result.output)
        self.assertIn("skipped: private", result.output)
        self.assertEqual(git(self.repos / "dirty", "rev-list", "--count", "--all"), "1")
