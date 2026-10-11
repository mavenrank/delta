from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import yaml

from delta.catalogue.models import (
    Catalogue, Category, Kind, Project, Publication, UpdateMode, classify, Checkout, REVIEW_ITEMS,
)
from delta.catalogue.policy import require
from delta.catalogue.store import Store, duplicate_candidates


class CatalogueTests(unittest.TestCase):
    def test_five_classifications_and_unclassified(self):
        expected = {
            Category.PUBLIC: ("fetch",),
            Category.REFERENCE: ("fetch", "clone", "update"),
            Category.LOCAL: (),
            Category.ADOPTED: ("fetch",),
            Category.SENSITIVE: (),
            Category.UNCLASSIFIED: (),
        }
        for category, allowed in expected.items():
            project = classify(Project(name="example"), category)
            self.assertEqual(project.category, category)
            for action in ("fetch", "clone", "update"):
                if action in allowed:
                    require(project, action)
                else:
                    with self.assertRaises(ValueError):
                        require(project, action)

    def test_sensitive_classification_is_explicit_and_preserves_origin(self):
        project = classify(Project(name="adopted"), Category.ADOPTED)
        project = classify(project, Category.SENSITIVE)
        self.assertEqual(project.kind, Kind.ADOPTED)
        with self.assertRaises(ValueError):
            classify(project, Category.PUBLIC)
        self.assertEqual(classify(project, Category.PUBLIC, declassify=True).category, Category.PUBLIC)

    def test_same_classification_does_not_reset_publication(self):
        project = classify(Project(name="public"), Category.PUBLIC)
        project.publication = Publication.PUBLISHED
        self.assertEqual(classify(project, Category.PUBLIC).publication, Publication.PUBLISHED)

    def test_batch_update_requires_unpinned_reference(self):
        for category in (Category.PUBLIC, Category.LOCAL, Category.SENSITIVE, Category.ADOPTED):
            data = classify(Project(name="example"), category).model_dump()
            data["update"] = "ff-only"
            with self.assertRaises(ValueError):
                Project.model_validate(data)
        project = classify(Project(name="reference"), Category.REFERENCE)
        data = project.model_dump()
        data.update(update="ff-only", pin="v1")
        with self.assertRaises(ValueError):
            Project.model_validate(data)

    def test_adopted_ready_requires_all_checkpoints(self):
        data = classify(Project(name="adopted"), Category.ADOPTED).model_dump()
        data["publication"] = "ready"
        with self.assertRaises(ValueError):
            Project.model_validate(data)
        data["review"] = dict.fromkeys(REVIEW_ITEMS, True)
        self.assertEqual(Project.model_validate(data).publication, Publication.READY)

    def test_store_roundtrip_and_read_only_absence(self):
        with tempfile.TemporaryDirectory(prefix="delta-tests-") as temp:
            path = Path(temp) / "new" / "catalogue.local.yaml"
            store = Store(path)
            self.assertFalse(path.parent.exists())
            project = classify(Project(name="example"), Category.REFERENCE)
            store.add_location(project, str(Path(temp) / "checkout"), "laptop")
            store.replace(project)
            store.save()
            loaded = Store(path)
            self.assertEqual(loaded.find(project.id).id, project.id)
            self.assertEqual(loaded.find(project.id).checkout("laptop").path, str(Path(temp) / "checkout"))
            self.assertFalse(path.with_name(path.name + ".lock").exists())

    def test_concurrent_writer_is_not_overwritten(self):
        with tempfile.TemporaryDirectory(prefix="delta-tests-") as temp:
            path = Path(temp) / "catalogue.local.yaml"
            first, second = Store(path), Store(path)
            first.replace(Project(name="first"))
            first.save()
            second.replace(Project(name="second"))
            with self.assertRaisesRegex(ValueError, "changed"):
                second.save()
            self.assertEqual([p.name for p in Store(path).catalogue.projects], ["first"])

    def test_duplicate_checkout_and_schema_are_rejected(self):
        checkout = Checkout(machine="laptop", path="C:/Projects/one")
        with self.assertRaises(ValueError):
            Catalogue(projects=[
                Project(name="one", checkouts=[checkout]),
                Project(name="two", checkouts=[Checkout(machine="LAPTOP", path="c:\\projects\\one")]),
            ])
        with self.assertRaises(ValueError):
            Catalogue(schema_version=2)
        with self.assertRaises(ValueError):
            Catalogue.model_validate({"schema_version": 1, "unexpected": True})

    def test_export_and_import_omit_sensitive_unknown_paths_and_notes(self):
        with tempfile.TemporaryDirectory(prefix="delta-tests-") as temp:
            store = Store(Path(temp) / "local.yaml")
            for category in (Category.PUBLIC, Category.REFERENCE, Category.LOCAL, Category.SENSITIVE, Category.UNCLASSIFIED):
                project = classify(Project(name=category.value, notes="private note"), category)
                store.add_location(project, str(Path(temp) / category.value), "laptop")
                store.replace(project)
            portable = store.portable()
            text = yaml.safe_dump(portable)
            self.assertNotIn("private note", text)
            self.assertNotIn(str(Path(temp)), text)
            self.assertEqual(len(portable["projects"]), 3)
            export = Path(temp) / "export.yaml"
            export.write_text(text, encoding="utf-8")
            other = Store(Path(temp) / "other.yaml")
            self.assertEqual(other.import_portable(export), 3)
            self.assertEqual(other.import_portable(export), 0)

    def test_multiple_locations_and_duplicate_candidates_are_not_merged(self):
        first = Project(name="first", upstream="https://example.invalid/owner/repo.git")
        second = Project(name="second", upstream="https://example.invalid/owner/repo")
        first.checkouts = [Checkout(machine="a", path="C:/one"), Checkout(machine="b", path="/home/one")]
        catalogue = Catalogue(projects=[first, second])
        self.assertEqual(len(duplicate_candidates(catalogue)), 1)
        self.assertEqual(len(catalogue.projects), 2)

    def test_urls_do_not_accept_credentials_options_or_helpers(self):
        for url in ("-argument", "ext::command", "https://token@example.invalid/repo.git", "disabled://source"):
            with self.assertRaises(ValueError):
                Project(name="source", upstream=url)
