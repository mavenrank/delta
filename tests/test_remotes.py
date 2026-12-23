from __future__ import annotations

import json
import os
import unittest
from unittest import mock

from typer.testing import CliRunner

from delta import remotes
from delta.cli import app
from delta.gitstate import remote_key
from delta.projects import Catalogue, build
from tests.helpers import TempHome, git, make_repo


def checkout(path, remotes_=None, branches=()):
    return {"path": path, "name": path.rsplit("/", 1)[-1], "git": True, "remotes": remotes_ or {},
            "branches": list(branches)}


class ParseTests(unittest.TestCase):
    def test_aliases_map_but_real_hosts_stay(self):
        self.assertEqual(remote_key("git@github-fleet:me/fleet.git"), "github.com/me/fleet")
        self.assertEqual(remote_key("https://gitlab.futo.org/video/plugins/youtube.git"),
                         "gitlab.futo.org/video/plugins/youtube")

    def test_pieces_and_kinds(self):
        self.assertEqual(remotes.parse("github.com/me/app")["account"], "github.com/me")
        self.assertEqual(remotes.parse("gitlab.com/group/sub/app")["owner"], "group/sub")
        self.assertEqual(remotes.parse("fjora.tail1.ts.net/c:/users/me/x")["kind"], "machine")
        self.assertEqual(remotes.parse("git.example.org/me/x")["kind"], "other")


class StateTests(unittest.TestCase):
    def test_copy_state_counts_push_pull_and_local_branches(self):
        c = checkout("/r/app", {"origin": "git@github.com:me/app.git"}, [
            {"name": "main", "upstream": "origin/main", "gone": False, "ahead": 2, "behind": 1},
            {"name": "wip", "upstream": None, "gone": False, "ahead": 0, "behind": 0, "on_remote": []},
            {"name": "docs", "upstream": None, "gone": False, "ahead": 0, "behind": 0, "on_remote": ["origin/docs"]}])
        state = remotes.copy_state(c, "origin")
        self.assertEqual((state["tracking"], state["ahead"], state["behind"]), (1, 2, 1))
        self.assertEqual((state["matched"], state["only_here"]), (1, ["wip"]))

    def test_definite_answer_beats_newer_unknown(self):
        snaps = {"a": {"remote_info": {"k": {"visibility": "private", "checked_at": "2026-01-01"}}},
                 "b": {"remote_info": {"k": {"visibility": "no access", "checked_at": "2026-02-01"}}}}
        self.assertEqual(remotes.merge_info(snaps)["k"]["visibility"], "private")

    def test_projects_know_owner_visibility_and_no_remote(self):
        mine = checkout("/r/app", {"origin": "https://github.com/me/app"},
                        [{"name": "main", "upstream": "origin/main", "gone": False, "ahead": 0, "behind": 0}])
        fork = checkout("/r/lib", {"origin": "https://github.com/someone/lib"})
        local = checkout("/r/notes")
        snaps = {"m": {"checkouts": [mine, fork, local], "accounts": ["github.com/me"],
                       "remote_info": {"github.com/me/app": {"visibility": "private", "checked_at": "x"}}}}
        by_id = {p.id: p for p in build(Catalogue(None), snaps)}
        app_remote = by_id["app"].remotes[0]
        self.assertTrue(app_remote["mine"])
        self.assertEqual(app_remote["visibility"], "private")
        self.assertEqual(app_remote["copies"][0]["tracking"], 1)
        self.assertFalse(by_id["lib"].remotes[0]["mine"])
        self.assertIn("no remote", by_id["notes"].flags())
        self.assertFalse(by_id["notes"].needs_attention())


class AccountTests(TempHome):
    def test_gh_sign_ins_and_config_accounts(self):
        gh = self.root / "gh"
        gh.mkdir()
        (gh / "hosts.yml").write_text("github.com:\n    users:\n        Alice:\n        bob:\n    user: Alice\n", encoding="utf-8")
        from delta.config import Config
        with mock.patch.dict(os.environ, {"GH_CONFIG_DIR": str(gh)}):
            self.assertEqual(remotes.gh_accounts(), ["github.com/alice", "github.com/bob"])
            cfg = Config(accounts=["Codeberg.org/Me/"])
            self.assertEqual(remotes.local_accounts(cfg), ["codeberg.org/me", "github.com/alice", "github.com/bob"])


class CheckTests(unittest.TestCase):
    def test_api_answer_then_git_fallback(self):
        def fake_get(url, token):
            if "public-app" in url:
                return 200, {"private": False, "fork": True, "parent": {"full_name": "Up/App"}, "default_branch": "main"}
            return 404, {}

        with mock.patch.object(remotes, "_get", fake_get), \
                mock.patch.object(remotes, "_ls_remote", lambda url: (url.endswith("secret.git"), "ERROR: Repository not found.")):
            pub = remotes.check_one("github.com/me/public-app", [("me", "t")], None, "m")
            self.assertEqual((pub["visibility"], pub["parent"], pub["seen_by"]), ("public", "github.com/up/app", "me"))
            secret = remotes.check_one("github.com/team/secret", [], "git@github.com:team/secret.git", "m")
            self.assertEqual((secret["visibility"], secret["via"]), ("private", "git"))
        with mock.patch.object(remotes, "_get", lambda url, token: (404, {})), \
                mock.patch.object(remotes, "_ls_remote", lambda url: self.fail("ls-remote through an SSH alias")):
            aliased = remotes.check_one("github.com/team/secret", [], "git@github-team:team/secret.git", "m")
            self.assertEqual(aliased["visibility"], "no access")
            self.assertIn("github-team", aliased["error"])
        with mock.patch.object(remotes, "_get", fake_get), \
                mock.patch.object(remotes, "_ls_remote", lambda url: (url.endswith("secret.git"), "ERROR: Repository not found.")):
            gone = remotes.check_one("github.com/me/gone", [], "git@github.com:me/gone.git", "m")
            self.assertEqual((gone["visibility"], gone["error"]), ("unreachable", "ERROR: Repository not found."))
            self.assertEqual(remotes.check_one("github.com/x/y", [], None, "m")["visibility"], "no access")
            self.assertEqual(remotes.check_one("fjora.x.ts.net/c:/r/y", [], None, "m")["visibility"], "machine")
        with mock.patch.object(remotes, "_get", lambda url, token: (404, {})), \
                mock.patch.object(remotes, "_ls_remote", lambda url: (False, "fatal: could not read Username for 'https://github.com'")):
            self.assertEqual(remotes.check_one("github.com/me/x", [], "https://github.com/me/x", "m")["visibility"], "no access")
        calls = []

        def limited(url, token):
            calls.append(url)
            return 429, {}
        limits = remotes._Limits()
        with mock.patch.object(remotes, "_get", limited):
            first = remotes.check_one("github.com/a/one", [], None, "m", limits)
            remotes.check_one("github.com/a/two", [], None, "m", limits)
        self.assertEqual((len(calls), first["visibility"]), (1, "unknown"))

    def test_more_informative_answer_wins_over_newer_rate_limit(self):
        snaps = {"a": {"remote_info": {"k": {"visibility": "unreachable", "checked_at": "2026-01-01"}}},
                 "b": {"remote_info": {"k": {"visibility": "unknown", "checked_at": "2026-02-01"}}}}
        self.assertEqual(remotes.merge_info(snaps)["k"]["visibility"], "unreachable")


class CliTests(TempHome):
    def test_check_is_kept_across_scans_and_private_remotes_never_checked(self):
        repos = self.root / "Repos"
        app_repo = make_repo(repos / "app")
        git(app_repo, "remote", "add", "origin", "git@github.com:me/app.git")
        secret = make_repo(self.root / "Secret" / "diary")
        git(secret, "remote", "add", "origin", "git@github.com:me/diary.git")
        self.write_config(scan_folders=[str(repos), str(self.root / "Secret")], private_folders=[str(self.root / "Secret")],
                          accounts=["github.com/me"])
        runner = CliRunner()
        self.assertEqual(runner.invoke(app, ["scan"]).exit_code, 0)
        answers = {"github.com/me/app": "public", "github.com/me/diary": "private"}
        fake = lambda key, tokens, url, machine, limits=None: {"visibility": answers[key], "checked_at": "2026-12-23T00:00:00+00:00",
                                                  "checked_from": machine}
        with mock.patch.object(remotes, "check_one", fake), mock.patch.object(remotes, "_gh_tokens", list):
            result = runner.invoke(app, ["remotes", "--check", "--json"])
        self.assertEqual(result.exit_code, 0, result.output)
        rows = {r["project"]: r for r in json.loads(result.output[result.output.index("["):])}
        self.assertEqual(rows["app"]["visibility"], "public")
        self.assertTrue(rows["app"]["mine"])
        self.assertEqual(runner.invoke(app, ["scan"]).exit_code, 0)  # a rescan keeps the answers
        rows = {r["project"]: r for r in json.loads(runner.invoke(app, ["remotes", "--json"]).output)}
        self.assertEqual(rows["diary"]["visibility"], "")  # private copies are never checked
        shared = json.loads((self.root / "data" / "machines" / "alpha.json").read_text(encoding="utf-8"))
        self.assertEqual(list(shared["remote_info"]), ["github.com/me/app"])
        self.assertEqual(shared["accounts"], ["github.com/me"])
