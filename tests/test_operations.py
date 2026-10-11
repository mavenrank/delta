from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from delta.catalogue.models import Category, Checkout, Project, PublishTarget, classify, REVIEW_ITEMS
from delta.catalogue.operations import clone, fetch, update
from delta.catalogue.publication import publication_plan
from delta.catalogue.source import source_path
from tests.helpers import git, make_repo


class OperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="delta-tests-")
        self.root = Path(self.temp.name)
        self.upstream = make_repo(self.root / "upstream")
        self.copy = self.root / "copy"
        self.project = classify(Project(name="library", upstream=str(self.upstream)), Category.REFERENCE)
        clone(self.project, self.copy, apply=True)
        self.project.checkouts.append(Checkout(machine="test", path=str(self.copy)))

    def tearDown(self):
        self.temp.cleanup()

    def change_upstream(self):
        (self.upstream / "README.txt").write_text("changed upstream\n", encoding="utf-8")
        git(self.upstream, "add", "README.txt")
        git(self.upstream, "commit", "-m", "upstream change")

    def test_fetch_downloads_without_changing_files_and_update_fast_forwards(self):
        before = git(self.copy, "rev-parse", "HEAD")
        self.change_upstream()
        result = fetch(self.project, "test", apply=True)
        self.assertTrue(result.fetched)
        self.assertEqual(git(self.copy, "rev-parse", "HEAD"), before)
        self.assertEqual((self.copy / "README.txt").read_text(), "initial\n")
        result = update(self.project, "test", apply=True)
        self.assertEqual(result.state, "done")
        self.assertEqual(git(self.copy, "rev-parse", "HEAD"), git(self.upstream, "rev-parse", "HEAD"))

    def test_dry_run_changes_neither_refs_nor_checkout(self):
        self.change_upstream()
        before = git(self.copy, "rev-parse", "refs/remotes/origin/main")
        self.assertEqual(update(self.project, "test").state, "planned")
        self.assertEqual(git(self.copy, "rev-parse", "refs/remotes/origin/main"), before)

    def test_dirty_tree_blocks_before_fetch(self):
        self.change_upstream()
        before = git(self.copy, "rev-parse", "refs/remotes/origin/main")
        (self.copy / "untracked").write_text("local")
        with self.assertRaisesRegex(ValueError, "local changes"):
            update(self.project, "test", apply=True)
        self.assertEqual(git(self.copy, "rev-parse", "refs/remotes/origin/main"), before)

    def test_divergence_does_not_merge_reset_or_discard_work(self):
        (self.copy / "local").write_text("local")
        git(self.copy, "add", "local")
        git(self.copy, "commit", "-m", "local change")
        before = git(self.copy, "rev-parse", "HEAD")
        self.change_upstream()
        result = update(self.project, "test", apply=True)
        self.assertEqual(result.state, "blocked")
        self.assertTrue(result.fetched)
        self.assertEqual(git(self.copy, "rev-parse", "HEAD"), before)
        self.assertTrue((self.copy / "local").exists())

    def test_detached_pin_and_missing_checkout_block(self):
        git(self.copy, "checkout", "--detach")
        with self.assertRaisesRegex(ValueError, "detached"):
            update(self.project, "test", apply=True)
        self.project.pin = "v1"
        with self.assertRaisesRegex(ValueError, "pinned"):
            update(self.project, "test", apply=True)
        self.project.checkouts[0].path = str(self.root / "missing")
        with self.assertRaises(ValueError):
            fetch(self.project, "test", apply=True)

    def test_sensitive_local_and_unknown_never_start_git(self):
        for category in (Category.SENSITIVE, Category.LOCAL, Category.UNCLASSIFIED):
            project = classify(self.project, category)
            with patch("delta.catalogue.operations.run") as runner:
                with self.assertRaises(ValueError):
                    fetch(project, "test", apply=True)
                with self.assertRaises(ValueError):
                    update(project, "test", apply=True)
                with self.assertRaises(ValueError):
                    clone(project, self.root / "new", apply=True)
                runner.assert_not_called()

    def test_selected_remote_is_checked_and_existing_destination_is_preserved(self):
        self.project.upstream = str(self.root / "other")
        with self.assertRaisesRegex(ValueError, "differs"):
            fetch(self.project, "test", apply=True)
        with self.assertRaisesRegex(ValueError, "already exists"):
            clone(self.project, self.copy, apply=True)
        self.assertEqual((self.copy / "README.txt").read_text(), "initial\n")

    def test_multiple_copies_require_explicit_selection(self):
        self.project.checkouts.append(Checkout(machine="test", path=str(self.root / "other")))
        with self.assertRaisesRegex(ValueError, "select"):
            fetch(self.project, "test")
        self.assertEqual(fetch(self.project, "test", path=str(self.copy)).state, "planned")

    def test_pinned_clone_is_detached(self):
        git(self.upstream, "tag", "v1")
        project = classify(Project(name="pin", upstream=str(self.upstream), pin="v1"), Category.REFERENCE)
        path = self.root / "pinned"
        clone(project, path, apply=True)
        self.assertEqual(git(path, "rev-parse", "--abbrev-ref", "HEAD"), "HEAD")

    def test_publication_plan_requires_review_target_and_has_no_push(self):
        project = classify(self.project, Category.ADOPTED)
        target = PublishTarget(name="mine", remote="origin", url=str(self.upstream), account="test-account")
        project.targets.append(target)
        with self.assertRaises(ValueError):
            publication_plan(project, "mine", "test")
        data = project.model_dump()
        data.update(publication="ready", review=dict.fromkeys(REVIEW_ITEMS, True))
        project = Project.model_validate(data)
        before = git(self.upstream, "rev-parse", "HEAD")
        plan = publication_plan(project, "mine", "test")
        self.assertIn("test-account", plan)
        self.assertIn("Manual command", plan)
        self.assertEqual(git(self.upstream, "rev-parse", "HEAD"), before)
        git(self.copy, "remote", "set-url", "--push", "origin", "disabled://publishing")
        with self.assertRaisesRegex(ValueError, "differ"):
            publication_plan(project, "mine", "test")

    def test_source_path_stays_below_root(self):
        path = source_path(str(self.root), "https://example.invalid/../CON.git", "name")
        self.assertTrue(path.is_relative_to(self.root))
        self.assertNotIn("..", path.parts)
        self.assertTrue(path.name.startswith("_"))
