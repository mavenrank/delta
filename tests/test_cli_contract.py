from __future__ import annotations

import json
import tempfile
import unittest
from enum import Enum
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import MagicMock, patch

from typer.main import get_command
from typer.testing import CliRunner

from delta.application.context import open_context
from delta.application.operations import OperationRequest, OperationResult
from delta.catalogue.models import Category, FolderRule
from delta.catalogue.operations import Outcome
from delta.catalogue.store import Store
from delta.cli import app
from delta.config import Config, load, save
from tests.helpers import make_repo


def contract(command):
    result = {
        "params": [
            dict(
                name=p.name,
                opts=p.opts,
                secondary_opts=getattr(p, "secondary_opts", []),
                default=p.default.value if isinstance(p.default, Enum) else p.default,
                required=p.required,
                nargs=p.nargs,
                multiple=p.multiple,
                is_flag=getattr(p, "is_flag", False),
                choices=list(getattr(p.type, "choices", [])),
            )
            for p in command.params
        ]
    }
    if hasattr(command, "commands"):
        result["commands"] = {
            name: contract(cmd) for name, cmd in sorted(command.commands.items())
        }
    return result


class CliContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="delta-cli-contract-")
        self.root = Path(self.temp.name)
        self.config = self.root / "custom.yaml"
        self.catalogue = self.root / "alternate.yaml"
        self.runner = CliRunner()
        save(
            Config(
                machine="option-device",
                source_root=str(self.root / "sources"),
                session_label="Fixture",
            ),
            str(self.config),
        )

    def tearDown(self):
        self.temp.cleanup()

    def invoke(self, *args, expected=0):
        result = self.runner.invoke(
            app,
            [
                "catalogue",
                "-c",
                str(self.config),
                "--catalogue",
                str(self.catalogue),
                *args,
            ],
        )
        self.assertEqual(
            result.exit_code, expected, result.output or repr(result.exception)
        )
        return result

    def test_every_command_parameter_default_alias_pair_and_choice_is_preserved(self):
        baseline = json.loads(
            (Path(__file__).parent / "fixtures/cli-contract-0.5.0.json").read_text()
        )
        self.assertEqual(contract(get_command(app)), baseline)

        def help_tree(command, prefix):
            result = self.runner.invoke(app, [*prefix, "--help"])
            self.assertEqual(result.exit_code, 0, result.output)
            if hasattr(command, "commands"):
                for name, child in command.commands.items():
                    child_prefix = [*prefix, name]
                    if name == "catalogue":
                        child_prefix += [
                            "--config",
                            str(self.config),
                            "--catalogue",
                            str(self.catalogue),
                        ]
                    help_tree(child, child_prefix)

        help_tree(get_command(app), [])

    def test_metadata_fields_filters_short_aliases_and_explicit_clearing(self):
        local = make_repo(self.root / "checkout")
        self.invoke(
            "add",
            "Option source",
            "--category",
            "reference",
            "--upstream",
            str(local),
            "--path",
            str(local),
            "--tags",
            "first, second",
        )
        project = Store(self.catalogue).find("Option source")
        self.assertEqual(
            (project.category, project.tags), (Category.REFERENCE, ["first", "second"])
        )
        self.assertEqual(project.checkouts[0].machine, "option-device")
        self.invoke(
            "set",
            project.id,
            "--upstream",
            "https://example.invalid/team/source.git",
            "--remote",
            "codeberg",
            "--branch",
            "dev",
            "--pin",
            "v1",
            "--update",
            "manual",
            "--publication",
            "local",
            "--tags",
            "edited, source",
            "--notes",
            "literal $() and unicode Δ",
        )
        changed = Store(self.catalogue).find(project.id)
        self.assertEqual(
            (changed.upstream_remote, changed.branch, changed.pin),
            ("codeberg", "dev", "v1"),
        )
        self.assertEqual(changed.upstream, "https://example.invalid/team/source.git")
        self.assertEqual(changed.notes, "literal $() and unicode Δ")
        result = self.invoke(
            "list", "-s", "edited", "--category", "reference", "--json"
        )
        self.assertEqual(json.loads(result.output)[0]["id"], project.id)
        self.assertIn("Option source", self.invoke("list").output)
        self.assertIn("codeberg", self.invoke("show", project.id).output)
        self.invoke(
            "set",
            project.id,
            "--pin",
            "",
            "--notes",
            "",
            "--tags",
            "",
            "--update",
            "ff-only",
        )
        changed = Store(self.catalogue).find(project.id)
        self.assertEqual(
            (changed.pin, changed.notes, changed.tags, changed.update.value),
            ("", "", [], "ff-only"),
        )
        self.invoke("classify", project.id, "sensitive")
        self.invoke("classify", project.id, "public", expected=2)
        self.invoke("classify", project.id, "public", "--declassify")
        self.invoke("set", project.id, "--publication", "published")
        self.assertEqual(
            Store(self.catalogue).find(project.id).publication.value, "published"
        )
        self.invoke("location", project.id, "/srv/source", "--machine", "server")
        self.invoke("location", project.id, str(self.root / "second"))
        copies = Store(self.catalogue).find(project.id).checkouts
        self.assertIn(("server", "/srv/source"), [(c.machine, c.path) for c in copies])
        self.assertIn("option-device", [c.machine for c in copies])
        self.assertFalse((self.root / "catalogue.local.yaml").exists())

    def test_index_uses_device_folder_rules_and_catalogue_override(self):
        checkout = make_repo(self.root / "rule-root" / "project")
        context = open_context(str(self.config), str(self.catalogue))
        context.store.catalogue.folder_rules = [
            FolderRule(path=str(checkout.parent), machine="option-device")
        ]
        context.store.save()
        self.invoke("index")
        self.assertEqual(
            Store(self.catalogue).catalogue.projects[0].checkouts[0].path, str(checkout)
        )
        self.invoke("index")
        self.assertEqual(len(Store(self.catalogue).catalogue.projects), 1)
        self.assertFalse((self.root / "catalogue.local.yaml").exists())

    def test_review_destinations_export_import_overwrite_and_duplicates(self):
        self.invoke(
            "add",
            "adopted",
            "--category",
            "adopted",
            "--upstream",
            "https://example.invalid/a/repo.git",
        )
        self.invoke(
            "target",
            "adopted",
            "personal",
            "--url",
            "https://example.invalid/me/repo.git",
            "--account",
            "personal-account",
            "--remote",
            "publish",
        )
        self.invoke("review", "adopted", "license", "--pending")
        self.assertFalse(Store(self.catalogue).find("adopted").review["license"])
        self.invoke("review", "adopted", "license", "--done")
        self.assertTrue(Store(self.catalogue).find("adopted").review["license"])
        target = Store(self.catalogue).find("adopted").targets[0]
        self.assertEqual(
            (target.name, target.url, target.account, target.remote),
            (
                "personal",
                "https://example.invalid/me/repo.git",
                "personal-account",
                "publish",
            ),
        )
        self.invoke(
            "add",
            "other",
            "--category",
            "reference",
            "--upstream",
            "https://example.invalid/a/repo.git",
        )
        self.assertIn("1 candidate groups", self.invoke("duplicates").output)
        output = self.root / "export.yaml"
        self.invoke("export", str(output))
        self.invoke("export", str(output), expected=2)
        self.invoke("export", str(output), "--overwrite")
        alternate = self.root / "imported.yaml"
        result = self.runner.invoke(
            app,
            [
                "catalogue",
                "--config",
                str(self.config),
                "--catalogue",
                str(alternate),
                "import",
                str(output),
            ],
        )
        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(len(Store(alternate).catalogue.projects), 2)

    def test_native_action_arguments_apply_batch_paths_and_publication_target_forward(
        self,
    ):
        self.invoke("add", "reference", "--category", "reference")
        self.invoke("set", "reference", "--update", "ff-only")
        with patch(
            "delta.cli.operations.run_operation",
            return_value=OperationResult(Outcome("fetch", "planned", "fixture")),
        ) as service:
            self.invoke("clone", "reference", "--path", "chosen", "--apply")
            self.assertEqual(
                service.call_args.args[1],
                OperationRequest(action="clone", project="reference", path="chosen"),
            )
            self.assertTrue(service.call_args.kwargs["apply"])
            self.invoke("clone", "reference")
            self.assertFalse(service.call_args.kwargs["apply"])
            for action in ("fetch", "update"):
                self.invoke(action, "reference", "--path", "chosen", "--apply")
                self.assertEqual(service.call_args.args[1].path, "chosen")
                self.assertEqual(service.call_args.args[1].action, action)
                self.assertTrue(service.call_args.kwargs["apply"])
                self.invoke(action, "--all")
                self.assertFalse(service.call_args.kwargs["apply"])
                self.assertEqual(
                    service.call_args.kwargs["require_batch_opt_in"], action == "update"
                )
            self.invoke(
                "publish-plan", "reference", "--target", "personal", "--path", "chosen"
            )
            self.assertEqual(
                service.call_args.args[1],
                OperationRequest(
                    action="publish-plan",
                    project="reference",
                    path="chosen",
                    target="personal",
                ),
            )
        self.invoke("fetch", expected=2)
        self.invoke("update", "reference", "--all", expected=2)

    def test_config_commands_and_effective_scope_with_scan_detail_and_tui_forwarding(
        self,
    ):
        empty = self.root / "empty.yaml"
        for args in (
            ["config", "init", "-c", str(empty)],
            ["config", "init", "--config", str(empty)],
            ["config", "add", str(self.root / "legacy"), "-c", str(self.config)],
        ):
            result = self.runner.invoke(app, args)
            self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(
            load(str(self.config)).scan_folders, [str(self.root / "legacy")]
        )
        result = self.runner.invoke(app, ["config", "path", "-c", str(self.config)])
        self.assertEqual(result.output.strip(), str(self.config))
        context = open_context(str(self.config))
        context.store.catalogue.folder_rules = [
            FolderRule(
                path=str(self.root / "protected"),
                machine="option-device",
                privacy="sensitive",
            )
        ]
        context.store.save()
        shown = self.runner.invoke(
            app, ["config", "show", "--config", str(self.config)]
        )
        self.assertEqual(shown.exit_code, 0, shown.output)
        for value in (
            "option-device",
            "sources",
            "protected",
            "privacy=sensitive",
            "Fixture",
        ):
            self.assertIn(value, shown.output)
        for detail in (False, True):
            scanner = "scan_folders_with_git_info" if detail else "scan_folders"
            with patch("delta.cli." + scanner, return_value=[]) as scan:
                result = self.runner.invoke(
                    app, ["scan", "-c", str(self.config), *(["-d"] if detail else [])]
                )
                self.assertEqual(result.exit_code, 0, result.output)
                self.assertEqual(
                    scan.call_args.args[0],
                    [str(self.root / "legacy"), str(self.root / "protected")],
                )
        with patch("delta.tui.app.DeltaApp") as tui:
            result = self.runner.invoke(app, ["tui", "--config", str(self.config)])
            self.assertEqual(result.exit_code, 0, result.output)
            self.assertEqual(tui.call_args.args[1], str(self.config))
            self.assertEqual(tui.call_args.args[0].machine, "option-device")
            tui.return_value.run.assert_called_once()

    @unittest.skipIf(
        find_spec("fastapi") is None or find_spec("uvicorn") is None,
        "optional GUI dependencies are not installed",
    )
    def test_gui_options_forward_without_starting_server_or_browser(self):
        fake_timer = MagicMock()
        with patch("delta.web.api.create_app", return_value=object()) as create:
            with (
                patch("uvicorn.run") as serve,
                patch("threading.Timer", return_value=fake_timer) as timer,
            ):
                result = self.runner.invoke(
                    app,
                    [
                        "gui",
                        "--config",
                        str(self.config),
                        "--catalogue",
                        str(self.catalogue),
                        "--state-dir",
                        str(self.root / "state"),
                        "--port",
                        "8891",
                        "--dev",
                        "--open",
                    ],
                )
                self.assertEqual(result.exit_code, 0, result.output)
                self.assertEqual(
                    create.call_args.args,
                    (
                        str(self.config),
                        str(self.catalogue),
                        str(self.root / "state"),
                        8891,
                        "http://127.0.0.1:5173",
                    ),
                )
                self.assertEqual(serve.call_args.kwargs["host"], "127.0.0.1")
                self.assertEqual(serve.call_args.kwargs["port"], 8891)
                fake_timer.start.assert_called_once()
                self.assertTrue(fake_timer.daemon)
                with patch("webbrowser.open") as opened:
                    timer.call_args.args[1]()
                    opened.assert_called_once_with("http://127.0.0.1:8891")
                fake_timer.reset_mock()
                result = self.runner.invoke(
                    app, ["gui", "--config", str(self.config), "--no-dev"]
                )
                self.assertEqual(result.exit_code, 0, result.output)
                self.assertEqual(create.call_args.args[-2:], (8877, ""))
                fake_timer.start.assert_not_called()
                for port in ("1023", "65536"):
                    invalid = self.runner.invoke(app, ["gui", "--port", port])
                    self.assertEqual(invalid.exit_code, 2)
