from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from textual.widgets import Button, Checkbox, Input, Select, Static

from delta.catalogue.cli_context import open_context
from delta.catalogue.models import Category, Project, classify
from delta.catalogue.store import Store
from delta.config import Config, save
from delta.scanner import Repo
from delta.tui.app import DeltaApp
from delta.tui.catalogue_screen import CatalogueScreen
from delta.tui.detail_screen import DetailScreen
from delta.tui.operation_screen import OperationScreen
from delta.tui.project_editor import ProjectEditor
from delta.tui.scanner_worker import RepoBatchMsg, ScanCompleteMsg
from tests.helpers import git, make_repo


class TuiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="delta-tests-")
        self.root = Path(self.temp.name)
        self.roots = self.root / "projects"
        self.first = make_repo(self.roots / "Z-parent" / "alpha")
        self.second = make_repo(self.roots / "A-parent" / "zeta")
        self.config_path = self.root / "config.yaml"
        self.config = Config(scan_folders=[str(self.roots)], machine="test",
                             source_root=str(self.root / "sources"))
        save(self.config, str(self.config_path))
        self.app = DeltaApp(self.config, str(self.config_path))

    def tearDown(self):
        self.temp.cleanup()

    async def settle(self, pilot):
        for _ in range(100):
            await pilot.pause(0.05)
            if not self.app.scanning and not self.app.detail_panel._active:
                return
        self.fail("local UI workers did not settle")

    def add_project(self, name, category, path="", upstream="", tags=None):
        context = open_context(str(self.config_path))
        project = classify(Project(name=name, upstream=upstream, tags=tags or []), category)
        if path:
            context.store.add_location(project, path, context.machine)
        context.store.replace(project)
        context.store.save()
        return project

    async def wait_result(self, pilot):
        for _ in range(100):
            await pilot.pause(0.05)
            screen = self.app.screen
            text = str(screen.query_one("#operation-result", Static).content)
            if not text.startswith(("Reading", "Checking", "Performing")):
                return text
        self.fail("operation preview did not settle")

    async def test_split_panel_sorting_preserves_selection_and_narrow_details(self):
        async with self.app.run_test(size=(144, 42)) as pilot:
            await self.settle(pilot)
            self.assertEqual(len(self.app.repos), 2)
            self.assertTrue(self.app.detail_panel.display)
            await pilot.press("j")
            await pilot.pause()
            selected = self.app.repo_list.get_selected_repo().path
            await pilot.press("s")
            await pilot.pause()
            self.assertEqual(self.app.sort_mode, "folder")
            self.assertEqual(self.app.repo_list.get_selected_repo().path, selected)
            await pilot.resize_terminal(80, 30)
            await pilot.pause()
            self.assertFalse(self.app.detail_panel.display)
            await pilot.press("enter")
            await pilot.pause()
            self.assertIsInstance(self.app.screen, DetailScreen)
            await pilot.press("escape")
            await self.settle(pilot)

    async def test_search_includes_tags_and_category_filter(self):
        self.add_project("alpha", Category.LOCAL, str(self.first), tags=["special-tag"])
        async with self.app.run_test(size=(144, 42)) as pilot:
            await self.settle(pilot)
            await pilot.press("/", *"special-tag", "enter")
            await pilot.pause()
            self.assertEqual([r.name for r in self.app.filtered], ["alpha"])
            await pilot.press("escape", "g")
            await pilot.pause()
            self.assertEqual(self.app.category_filter, Category.UNCLASSIFIED)
            self.assertEqual([r.name for r in self.app.filtered], ["zeta"])

    async def test_stale_scan_messages_and_streamed_filters(self):
        async with self.app.run_test(size=(144, 42)) as pilot:
            await self.settle(pilot)
            old = self.app._generation
            await pilot.press("r", "r")
            await self.settle(pilot)
            self.app.post_message(RepoBatchMsg([Repo("stale-path", "stale")], 1, old))
            self.app.post_message(ScanCompleteMsg(99, "old error", 1, old))
            await pilot.pause()
            self.assertNotIn("stale", [r.name for r in self.app.repos])
            self.assertNotEqual(self.app.error, "old error")
            self.app.filter_text = "alpha"
            self.app.apply_filter()
            self.app.post_message(RepoBatchMsg([Repo("other-path", "other")], 3, self.app._generation))
            await pilot.pause()
            self.assertEqual([r.name for r in self.app.filtered], ["alpha"])
            await self.settle(pilot)

    async def test_settings_save_classification_without_initializing_other_repos(self):
        async with self.app.run_test(size=(144, 42)) as pilot:
            await self.settle(pilot)
            await pilot.press("m")
            await pilot.pause()
            self.assertIsInstance(self.app.screen, ProjectEditor)
            self.app.screen.query_one("#project-category", Select).value = "sensitive"
            self.app.screen.query_one("#project-tags", Input).value = "private"
            await pilot.pause()
            await pilot.click("#save")
            await self.settle(pilot)
            store = Store(self.root / "catalogue.local.yaml")
            project = store.catalogue.projects[0]
            self.assertEqual(project.category, Category.SENSITIVE)
            self.assertEqual(project.tags, ["private"])
            self.assertTrue((self.first / ".git").exists())

    async def test_catalogue_indexes_and_adds_pending_source(self):
        async with self.app.run_test(size=(144, 42)) as pilot:
            await self.settle(pilot)
            await pilot.press("c")
            await pilot.pause()
            self.assertIsInstance(self.app.screen, CatalogueScreen)
            await pilot.press("i")
            await self.settle(pilot)
            self.assertEqual(len(Store(self.root / "catalogue.local.yaml").catalogue.projects), 2)
            await pilot.press("n")
            await pilot.pause()
            self.app.screen.query_one("#project-name", Input).value = "new library"
            self.app.screen.query_one("#project-upstream", Input).value = "https://example.invalid/owner/source.git"
            await pilot.click("#save")
            await self.settle(pilot)
            project = Store(self.root / "catalogue.local.yaml").find("new library")
            self.assertEqual(project.category, Category.REFERENCE)
            self.assertEqual(project.checkouts, [])
            self.assertFalse((self.root / "sources").exists())
            await pilot.press("escape")
            await self.settle(pilot)

    async def test_operation_reloads_policy_before_apply(self):
        project = self.add_project("source", Category.REFERENCE, str(self.second))
        git(self.second, "remote", "add", "origin", str(self.first))
        async with self.app.run_test(size=(144, 42)) as pilot:
            await self.settle(pilot)
            context = open_context(str(self.config_path))
            self.app.push_screen(OperationScreen(context, project.id, "fetch"))
            text = await self.wait_result(pilot)
            self.assertIn("planned", text)
            self.assertFalse(self.app.screen.query_one("#operation-run", Button).disabled)
            store = Store(self.root / "catalogue.local.yaml")
            store.replace(classify(store.find(project.id), Category.SENSITIVE))
            store.save()
            await pilot.click("#operation-run")
            text = await self.wait_result(pilot)
            self.assertIn("local inspection only", text)
            self.assertFalse((self.second / ".git" / "FETCH_HEAD").exists())
            await pilot.click("#operation-close")
            await self.settle(pilot)

    async def test_operation_preview_does_not_clone(self):
        project = self.add_project("download", Category.REFERENCE, upstream=str(self.first))
        async with self.app.run_test(size=(144, 42)) as pilot:
            await self.settle(pilot)
            self.app.push_screen(OperationScreen(open_context(str(self.config_path)), project.id, "clone"))
            text = await self.wait_result(pilot)
            self.assertIn("Preview only", text)
            destination = Path(self.app.screen.query_one("#operation-path", Input).value)
            self.assertFalse(destination.exists())
            await pilot.click("#operation-close")
            await self.settle(pilot)

    async def test_literal_markup_names_and_sensitive_editor_cancel(self):
        project = self.add_project("[untrusted]", Category.SENSITIVE, str(self.first))
        async with self.app.run_test(size=(144, 42)) as pilot:
            await self.settle(pilot)
            await pilot.press("m")
            await pilot.pause()
            self.app.screen.query_one("#project-category", Select).value = "public"
            await pilot.pause()
            await pilot.click("#save")
            await pilot.pause()
            self.assertIsInstance(self.app.screen, ProjectEditor)
            self.assertIn("declassification", str(self.app.screen.query_one("#editor-error", Static).content))
            await pilot.press("escape")
            await self.settle(pilot)
            self.assertEqual(Store(self.root / "catalogue.local.yaml").find(project.id).category, Category.SENSITIVE)

    async def test_catalogue_reports_invalid_file_without_crashing(self):
        (self.root / "catalogue.local.yaml").write_text("projects: [", encoding="utf-8")
        async with self.app.run_test(size=(144, 42)) as pilot:
            await self.settle(pilot)
            self.assertIn("invalid catalogue YAML", self.app.error)
            await pilot.press("c")
            await pilot.pause()
            await pilot.press("n")
            await pilot.pause()
            self.assertIsInstance(self.app.screen, CatalogueScreen)
            self.assertIn("invalid catalogue YAML", str(self.app.screen.query_one("#catalogue-status", Static).content))

    async def test_mouse_selection_updates_detail_panel(self):
        from delta.tui.repo_item import RepoItem
        async with self.app.run_test(size=(144, 42)) as pilot:
            await self.settle(pilot)
            items = list(self.app.repo_list.query(RepoItem))
            await pilot.click(items[1])
            await self.settle(pilot)
            self.assertEqual(self.app.repo_list.get_selected_repo().name, "zeta")
            self.assertIn("zeta", str(self.app.detail_panel.query_one("#selected-title", Static).content))
