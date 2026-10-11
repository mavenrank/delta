from __future__ import annotations

import ast
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from delta.application.context import context_for_config, open_context
from delta.application.folders import discovery_roots, save_folder
from delta.application.operations import OperationRequest, run_operation
from delta.application.projects import add_project, edit_project, revision
from delta.catalogue.models import Category, FolderRule, classify
from delta.catalogue.operations import fetch as native_fetch
from delta.catalogue.store import CatalogueLockedError, Store
from delta.cli import app
from delta.config import Config, save
from tests.helpers import git, make_repo


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="delta-application-tests-")
        self.root = Path(self.temp.name)
        self.config = self.root / "config.yaml"
        save(
            Config(machine="test", source_root=str(self.root / "library")),
            str(self.config),
        )

    def tearDown(self):
        self.temp.cleanup()

    def context(self):
        return open_context(str(self.config))

    def source(self):
        upstream = make_repo(self.root / "upstream")
        copy = self.root / "copy"
        git(self.root, "clone", str(upstream), str(copy))
        project = add_project(
            self.context(),
            name="source",
            category=Category.REFERENCE,
            upstream=str(upstream),
            path=str(copy),
        )
        return project, copy

    def test_framework_free_dependency_boundary_and_native_context_import(self):
        package = Path(__file__).parents[1] / "src/delta/application"
        forbidden = (
            "delta.cli",
            "delta.tui",
            "delta.web",
            "typer",
            "textual",
            "fastapi",
        )
        for path in package.glob("*.py"):
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
                names = (
                    [node.module or ""]
                    if isinstance(node, ast.ImportFrom)
                    else (
                        [alias.name for alias in node.names]
                        if isinstance(node, ast.Import)
                        else []
                    )
                )
                self.assertFalse(
                    any(name.startswith(forbidden) for name in names), str(path)
                )
        result = subprocess.run(
            [
                sys.executable,
                "-B",
                "-c",
                "import sys; from delta.catalogue.cli_context import open_context; "
                "import delta.application.operations; "
                'assert "delta.cli" not in sys.modules; assert "fastapi" not in sys.modules; '
                'assert "textual" not in sys.modules',
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_current_device_roots_deduplicate_and_tui_includes_registered_copies(self):
        context = self.context()
        configured = self.root / "configured"
        context.config.scan_folders = [str(configured), str(configured / ".")]
        context.store.catalogue.folder_rules = [
            FolderRule(path=str(configured), machine="test"),
            FolderRule(path=str(self.root / "rule"), machine="TEST"),
            FolderRule(path="/srv/foreign", machine="server"),
        ]
        project = add_project(
            context, name="own", category=Category.LOCAL, path=str(self.root / "copy")
        )
        self.assertEqual(
            discovery_roots(context), [str(configured), str(self.root / "rule")]
        )
        self.assertIn(
            project.checkouts[0].path, discovery_roots(context, include_registered=True)
        )
        cfg = Config(machine="runtime", catalogue=str(context.store.path))
        self.assertEqual(context_for_config(cfg, str(self.config)).machine, "runtime")

    def test_full_edit_guards_classification_but_explicit_publication_patch_is_retained(
        self,
    ):
        project = add_project(self.context(), name="local", category=Category.LOCAL)
        with self.assertRaisesRegex(ValueError, "conflicts"):
            edit_project(
                self.context(),
                project.id,
                {"publication": "published"},
                category=Category.LOCAL,
            )
        original = self.context().store.find(project.id)
        with self.assertRaisesRegex(ValueError, "changed"):
            edit_project(
                self.context(), project.id, {"notes": "wrong"}, expected_revision="old"
            )
        edit_project(
            self.context(),
            project.id,
            {"publication": "planned"},
            expected_revision=revision(original),
        )
        self.assertEqual(
            self.context().store.find(project.id).category, Category.PUBLIC
        )

    def test_folder_partial_edit_preserves_restrictions_and_explicit_relaxation_is_required(
        self,
    ):
        rule = save_folder(
            self.context(),
            path=str(self.root / "secret"),
            privacy="sensitive",
            exclude_export=True,
        )
        updated = save_folder(
            self.context(), path=rule.path, label="Renamed", rule_id=rule.id
        )
        self.assertEqual((updated.privacy, updated.exclude_export), ("sensitive", True))
        with self.assertRaisesRegex(ValueError, "explicit review"):
            save_folder(
                self.context(), path=rule.path, privacy="standard", rule_id=rule.id
            )
        changed = save_folder(
            self.context(),
            path=rule.path,
            privacy="standard",
            exclude_export=False,
            review_relax=True,
            rule_id=rule.id,
        )
        self.assertEqual((changed.privacy, changed.exclude_export), ("standard", False))

    def test_operation_options_rejected_before_git_and_clone_confinement_is_explicit(
        self,
    ):
        with self.assertRaisesRegex(ValueError, "remote selection"):
            OperationRequest(action="fetch", project="anything", remote="ignored")
        with self.assertRaisesRegex(ValueError, "target selection"):
            OperationRequest(action="update", project="anything", target="ignored")
        with self.assertRaisesRegex(ValueError, "publication target"):
            OperationRequest(action="publish-plan", project="anything")
        project, _ = self.source()
        request = OperationRequest(
            action="clone", project=project.id, path=str(self.root / "custom")
        )
        self.assertEqual(
            run_operation(self.context(), request).outcome.state, "planned"
        )
        with self.assertRaisesRegex(ValueError, "registered folder"):
            run_operation(self.context(), request, confine_clone=True)
        self.assertFalse((self.root / "custom").exists())

    def test_preview_and_apply_reload_latest_sensitive_policy(self):
        project, copy = self.source()
        old = self.context()
        fresh = self.context()
        fresh.store.replace(classify(fresh.store.find(project.id), Category.SENSITIVE))
        fresh.store.save()
        for apply in (False, True):
            with (
                self.subTest(apply=apply),
                patch("delta.application.operations.fetch") as native,
            ):
                with self.assertRaisesRegex(ValueError, "local inspection only"):
                    run_operation(
                        old,
                        OperationRequest(action="fetch", project=project.id),
                        apply=apply,
                    )
                native.assert_not_called()
        self.assertFalse((copy / ".git/FETCH_HEAD").exists())

    def fetch_with_concurrent_edit(self, project, copy, *, cli=False, tui=False):
        def operation(item, machine, path, apply):
            outcome = native_fetch(item, machine, path, apply)
            fresh = self.context()
            current = classify(fresh.store.find(project.id), Category.SENSITIVE)
            current.name = "renamed during fetch"
            current.notes = "concurrent user edit"
            fresh.store.replace(current)
            fresh.store.save()
            return outcome

        with patch(
            "delta.application.operations.fetch", side_effect=operation
        ) as native:
            if cli:
                result = CliRunner().invoke(
                    app,
                    [
                        "catalogue",
                        "--config",
                        str(self.config),
                        "fetch",
                        project.id,
                        "--path",
                        str(copy),
                        "--apply",
                    ],
                )
                self.assertEqual(result.exit_code, 0, result.output)
            elif tui:
                from delta.tui.operation_screen import OperationScreen

                screen = OperationScreen(self.context(), project.id, "fetch")
                with patch.object(screen, "post_message") as message:
                    screen._perform(str(copy), "", 1, True)
                    self.assertEqual(message.call_args.args[0].error, "")
                    self.assertEqual(message.call_args.args[0].outcome.state, "done")
            else:
                result = run_operation(
                    self.context(),
                    OperationRequest(action="fetch", project=project.id),
                    apply=True,
                )
                self.assertTrue(result.metadata_recorded)
            self.assertEqual(native.call_count, 1)
        current = self.context().store.find(project.id)
        self.assertEqual(current.category, Category.SENSITIVE)
        self.assertEqual(current.notes, "concurrent user edit")
        self.assertEqual(current.name, "renamed during fetch")
        self.assertTrue(current.checkouts[0].last_fetch)

    def test_completed_operation_merges_only_results_into_fresh_metadata(self):
        self.fetch_with_concurrent_edit(*self.source())

    def test_cli_completed_fetch_preserves_concurrent_gui_style_edit(self):
        self.fetch_with_concurrent_edit(*self.source(), cli=True)

    def test_tui_worker_completed_fetch_preserves_concurrent_edit(self):
        self.fetch_with_concurrent_edit(*self.source(), tui=True)

    def test_removed_checkout_registration_is_reported_without_restoring_it(self):
        project, copy = self.source()

        def during(item, machine, path, apply):
            result = native_fetch(item, machine, path, apply)
            fresh = self.context()
            current = fresh.store.find(project.id)
            current.checkouts = []
            fresh.store.replace(current)
            fresh.store.save()
            return result

        with patch("delta.application.operations.fetch", side_effect=during) as native:
            result = run_operation(
                self.context(),
                OperationRequest(action="fetch", project=project.id),
                apply=True,
            )
        self.assertEqual(result.outcome.state, "done")
        self.assertFalse(result.metadata_recorded)
        self.assertIn("checkout registration changed", result.outcome.message)
        self.assertEqual(self.context().store.find(project.id).checkouts, [])
        self.assertEqual(native.call_count, 1)

    def test_catalogue_conflict_retry_never_repeats_git_and_failure_is_truthful(self):
        project, copy = self.source()
        original_save = Store.save
        calls = []

        def conflict_once(store):
            calls.append(store)
            if len(calls) == 1:
                raise CatalogueLockedError("fixture writer")
            original_save(store)

        with (
            patch.object(Store, "save", conflict_once),
            patch("delta.application.operations.fetch", wraps=native_fetch) as native,
        ):
            result = run_operation(
                self.context(),
                OperationRequest(action="fetch", project=project.id),
                apply=True,
            )
            self.assertTrue(result.metadata_recorded)
            self.assertEqual(len(calls), 2)
            self.assertEqual(native.call_count, 1)
        with patch.object(
            Store, "save", side_effect=CatalogueLockedError("fixture persistent lock")
        ) as save_mock:
            with patch(
                "delta.application.operations.fetch", wraps=native_fetch
            ) as native:
                response = CliRunner().invoke(
                    app,
                    [
                        "catalogue",
                        "-c",
                        str(self.config),
                        "fetch",
                        project.id,
                        "--apply",
                    ],
                )
                self.assertEqual(response.exit_code, 1, response.output)
                self.assertIn("Git operation finished", response.output)
                self.assertIn("not recorded", response.output)
                self.assertEqual(native.call_count, 1)
                self.assertEqual(save_mock.call_count, 3)
        self.assertTrue((copy / ".git/FETCH_HEAD").exists())
