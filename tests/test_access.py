from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from delta.catalogue.access import verify_access
from delta.catalogue.models import Category, Project, classify
from delta.catalogue.store import Store
from tests.helpers import git, make_repo


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="delta-tests-")
        self.root = Path(self.temp.name)
        self.store = Store(self.root / "catalogue.local.yaml")

    def tearDown(self):
        self.temp.cleanup()

    def register(self, name, category, path):
        project = classify(Project(name=name), category)
        self.store.add_location(project, str(path), "test")
        self.store.replace(project)
        return project

    def test_linked_worktree_cannot_bypass_sensitive_policy_and_is_not_exported(self):
        private = make_repo(self.root / "private")
        linked = self.root / "public-looking"
        git(private, "worktree", "add", "-b", "public-looking", str(linked))
        self.register("private", Category.SENSITIVE, private)
        public = self.register("alias", Category.REFERENCE, linked)
        for action in ("fetch", "update", "clone"):
            with self.assertRaisesRegex(ValueError, "sensitive"):
                verify_access(self.store.catalogue, public, "test", action, str(linked))
        self.assertEqual(self.store.portable()["projects"], [])

    def test_nested_reference_and_clone_destination_stay_protected(self):
        private = self.root / "private-folder"
        private.mkdir()
        self.register("private folder", Category.SENSITIVE, private)
        nested = make_repo(private / "reference")
        project = self.register("nested source", Category.REFERENCE, nested)
        with self.assertRaisesRegex(ValueError, "sensitive"):
            verify_access(self.store.catalogue, project, "test", "fetch", str(nested))
        fresh = classify(Project(name="new source"), Category.REFERENCE)
        with self.assertRaisesRegex(ValueError, "sensitive"):
            verify_access(self.store.catalogue, fresh, "test", "clone", str(private / "new-source"))

    def test_unrelated_reference_is_allowed(self):
        self.register("private", Category.SENSITIVE, make_repo(self.root / "private"))
        public = self.register("source", Category.REFERENCE, make_repo(self.root / "source"))
        verify_access(self.store.catalogue, public, "test", "fetch")

    def test_foreign_paths_are_preserved_without_local_git_probes(self):
        first = Project(name="server")
        second = Project(name="case-sensitive server path")
        with patch("delta.catalogue.store.common_dir") as probe:
            self.store.add_location(first, "/srv/Code/Foo", "server", local=False)
            self.store.add_location(second, "/srv/Code/foo", "server", local=False)
            probe.assert_not_called()
        self.assertEqual(first.checkouts[0].path, "/srv/Code/Foo")
        self.store.replace(first)
        self.store.replace(second)
        self.store.save()
        self.assertEqual(len(Store(self.store.path).catalogue.projects), 2)
        with self.assertRaises(ValueError):
            self.store.add_location(first, "~/Code", "other-server", local=False)
