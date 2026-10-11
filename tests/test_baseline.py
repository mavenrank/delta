from __future__ import annotations

import os
import json
import tempfile
import tomllib
import unittest
from pathlib import Path

from delta import __version__
from delta.config import Config, load, save
from delta.git_ops import get_info
from delta.scanner import scan_folders
from delta.tui.footer import render_header
from tests.helpers import git, make_repo


class BaselineTests(unittest.TestCase):
    def test_all_version_sources_agree(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual((root / "VERSION.txt").read_text().strip(), __version__)
        self.assertEqual(tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"], __version__)
        lock = tomllib.loads((root / "uv.lock").read_text())
        package = next(p for p in lock["package"] if p["name"] == "delta")
        self.assertEqual(package["version"], __version__)
        self.assertIn(__version__, render_header())
        self.assertEqual(json.loads((root / "web" / "package.json").read_text(encoding="utf-8"))["version"], __version__)

    def test_missing_config_read_does_not_create_files(self):
        with tempfile.TemporaryDirectory(prefix="delta-tests-") as temp:
            target = Path(temp) / "new" / "config.yaml"
            self.assertEqual(load(str(target)), Config())
            self.assertFalse(target.parent.exists())
            save(Config(scan_folders=["example"]), str(target))
            self.assertEqual(load(str(target)).scan_folders, ["example"])

    def test_relative_config_save(self):
        with tempfile.TemporaryDirectory(prefix="delta-tests-") as temp:
            original = os.getcwd()
            try:
                os.chdir(temp)
                save(Config(), "config.yaml")
                self.assertTrue(Path("config.yaml").is_file())
            finally:
                os.chdir(original)

    def test_parent_nested_repos_and_overlapping_roots(self):
        with tempfile.TemporaryDirectory(prefix="delta-tests-") as temp:
            parent = make_repo(Path(temp) / "parent")
            for name in ("one", "two", "three"):
                make_repo(parent / name)
            repos = scan_folders([str(parent), str(parent / "one")])
            self.assertEqual({r.name for r in repos}, {"parent", "one", "two", "three"})
            self.assertEqual(len(repos), 4)
            self.assertTrue(all(r.is_git for r in repos))

    def test_invalid_marker_and_real_worktree(self):
        with tempfile.TemporaryDirectory(prefix="delta-tests-") as temp:
            root = Path(temp)
            repo = make_repo(root / "main")
            linked = root / "linked"
            git(repo, "worktree", "add", "-b", "linked", str(linked))
            broken = root / "broken"
            broken.mkdir()
            (broken / ".git").write_text("invalid\n")
            repos = {r.name: r for r in scan_folders([temp])}
            self.assertTrue(repos["linked"].is_git)
            self.assertFalse(repos["broken"].is_git)
            self.assertTrue(repos["broken"].discovery_error)

    def test_bare_repository(self):
        with tempfile.TemporaryDirectory(prefix="delta-tests-") as temp:
            bare = Path(temp) / "archive.git"
            bare.mkdir()
            git(bare, "init", "--bare")
            repo = scan_folders([temp])[0]
            self.assertTrue(repo.is_git)
            self.assertTrue(repo.is_bare)

    def test_remote_directions_and_disabled_push(self):
        with tempfile.TemporaryDirectory(prefix="delta-tests-") as temp:
            repo = make_repo(Path(temp) / "repo")
            git(repo, "remote", "add", "origin", "https://example.invalid/source.git")
            git(repo, "remote", "set-url", "--push", "origin", "disabled://publishing")
            remotes = get_info(str(repo)).remotes
            self.assertEqual(
                {(r.direction, r.url) for r in remotes},
                {("fetch", "https://example.invalid/source.git"), ("push", "disabled://publishing")},
            )

    def test_unborn_and_detached_branch(self):
        with tempfile.TemporaryDirectory(prefix="delta-tests-") as temp:
            repo = make_repo(Path(temp) / "repo", commit=False)
            self.assertEqual(get_info(str(repo)).branch, "main")
            (repo / "readme").write_text("a")
            git(repo, "add", "readme")
            git(repo, "commit", "-m", "subject | separator")
            info = get_info(str(repo))
            self.assertEqual(info.last_commit.message, "subject | separator")
            git(repo, "checkout", "--detach")
            self.assertTrue(get_info(str(repo)).detached)

    def test_unicode_repository_and_delimited_log_subject(self):
        from delta.git_detail import get_log
        with tempfile.TemporaryDirectory(prefix="delta-tests-") as temp:
            repo = make_repo(Path(temp) / "日本語")
            (repo / "file.txt").write_text("value", encoding="utf-8")
            git(repo, "add", "file.txt")
            git(repo, "commit", "-m", "日本語 | [literal]")
            self.assertTrue(scan_folders([temp])[0].is_git)
            self.assertEqual(get_info(str(repo)).last_commit.message, "日本語 | [literal]")
            log = get_log(str(repo), 1)[0]
            self.assertEqual(log.message, "日本語 | [literal]")
            self.assertEqual(log.author, "Delta Test")
            self.assertGreater(log.date, 0)
