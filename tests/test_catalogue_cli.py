from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import yaml
from typer.testing import CliRunner

from delta.cli import app
from delta.catalogue.store import Store
from delta.config import Config, save
from tests.helpers import git, make_repo


class CatalogueCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="delta-tests-")
        self.root = Path(self.temp.name)
        self.config = self.root / "config.yaml"
        self.runner = CliRunner()

    def tearDown(self):
        self.temp.cleanup()

    def invoke(self, *args):
        return self.runner.invoke(app, ["catalogue", "--config", str(self.config), *args])

    def test_inspection_does_not_create_state(self):
        result = self.invoke("list")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertFalse(self.config.exists())
        self.assertFalse((self.root / "catalogue.local.yaml").exists())

    def test_add_classify_filter_export(self):
        result = self.invoke("add", "my work", "--category", "local", "--tags", "python, app")
        self.assertEqual(result.exit_code, 0, result.output)
        result = self.invoke("list", "--category", "local", "--search", "python", "--json")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("my work", result.output)
        result = self.invoke("classify", "my work", "sensitive")
        self.assertEqual(result.exit_code, 0, result.output)
        result = self.invoke("classify", "my work", "public")
        self.assertEqual(result.exit_code, 2)
        export = self.root / "export.yaml"
        result = self.invoke("export", str(export))
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(yaml.safe_load(export.read_text(encoding="utf-8"))["projects"], [])
        result = self.invoke("export", str(self.root / "catalogue.local.yaml"), "--overwrite")
        self.assertEqual(result.exit_code, 2)

    def test_index_is_idempotent_and_does_not_classify_or_move(self):
        projects = self.root / "projects"
        repo = make_repo(projects / "example")
        git(repo, "remote", "add", "codeberg", "https://example.invalid/owner/repo.git")
        save(Config(scan_folders=[str(projects)], machine="test"), str(self.config))
        result = self.invoke("index")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("Indexed 1", result.output)
        result = self.invoke("index")
        self.assertIn("Indexed 0", result.output)
        store = Store(self.root / "catalogue.local.yaml")
        self.assertEqual(store.catalogue.projects[0].category.value, "unclassified")
        self.assertEqual(store.catalogue.projects[0].upstream_remote, "codeberg")
        self.assertTrue(repo.exists())

    def test_source_clone_requires_apply_and_sensitive_fetch_is_blocked(self):
        upstream = make_repo(self.root / "upstream")
        destination = self.root / "source"
        result = self.invoke("add", "reference", "--category", "reference", "--upstream", str(upstream))
        self.assertEqual(result.exit_code, 0, result.output)
        result = self.invoke("clone", "reference", "--path", str(destination))
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertFalse(destination.exists())
        result = self.invoke("clone", "reference", "--path", str(destination), "--apply")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertTrue((destination / ".git").exists())
        self.invoke("classify", "reference", "sensitive")
        result = self.invoke("fetch", "reference", "--apply")
        self.assertEqual(result.exit_code, 1, result.output)
        self.assertIn("local inspection only", result.output)

    def test_batch_update_requires_opt_in(self):
        self.invoke("add", "reference", "--category", "reference")
        result = self.invoke("update", "--all", "--apply")
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("not enabled", result.output)
        result = self.invoke("fetch")
        self.assertNotEqual(result.exit_code, 0)

    def test_invalid_yaml_is_reported_without_replacing_it(self):
        path = self.root / "catalogue.local.yaml"
        path.write_text("projects: [", encoding="utf-8")
        result = self.invoke("list")
        self.assertEqual(result.exit_code, 2, result.output)
        self.assertIn("invalid catalogue YAML", result.output)
        self.assertEqual(path.read_text(encoding="utf-8"), "projects: [")

    def test_foreign_device_location_keeps_posix_path(self):
        self.invoke("add", "server project", "--category", "local")
        result = self.invoke("location", "server project", "/srv/projects/demo", "--machine", "server")
        self.assertEqual(result.exit_code, 0, result.output)
        project = Store(self.root / "catalogue.local.yaml").find("server project")
        self.assertEqual(project.checkouts[0].path, "/srv/projects/demo")
        self.assertEqual(project.checkouts[0].git_common_dir, "")
