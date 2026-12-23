"""exclude_folders: the fleet vault repos are never inspected, shared or contacted."""
from __future__ import annotations

import json
from unittest import mock

from delta import config, remotes
from delta.config import Config
from delta.machines import load_projects, scan_and_save, shared_path
from tests.helpers import TempHome, git, make_repo


class MatchTests(TempHome):
    def test_default_covers_fleet_folders_on_every_machine(self):
        cfg = Config()
        for path in ("~/Documents/fleet", "~/Documents/fleet-keys/x", "/Users/ananth/Documents/fleet-dev",
                     "/Users/ananth1/Documents/fleet-staging/plain/a", "C:\\Users\\Ananth\\Documents\\fleet",
                     "c:/users/frostyfjord/documents/fleet-mailbox/fleet.git"):
            self.assertTrue(cfg.is_excluded(str(config.expand(path)) if path.startswith("~") else path), path)
        for path in ("/Users/ananth/Repos/fleet", "C:\\Users\\Ananth\\Documents\\github repos\\app", "", "/"):
            self.assertFalse(cfg.is_excluded(path), path)
        self.assertFalse(Config(exclude_folders=[]).is_excluded("/Users/a/Documents/fleet"))
        self.assertTrue(cfg.is_excluded("D:\\backup\\fleet-mailbox\\fleet.git"))

    def test_fleet_clone_elsewhere_is_caught_by_its_remote_alias(self):
        cfg = Config()
        clone = {"path": "/Users/a/Repos/vault-copy", "remotes": {"origin": "git@github-fleet:o/fleet.git"}}
        tools = {"path": "/x", "remotes": {"origin": "ssh://git@github-fleet-tools/o/fleet-tools.git"}}
        plain = {"path": "/y", "remotes": {"origin": "git@github.com:o/fleet.git", "b": "https://github.com/o/r"}}
        self.assertTrue(cfg.is_excluded_checkout(clone))
        self.assertTrue(cfg.is_excluded_checkout(tools))
        self.assertFalse(cfg.is_excluded_checkout(plain))


class ScanTests(TempHome):
    def test_excluded_repo_is_not_scanned_shared_or_kept(self):
        code = self.root / "code"
        make_repo(code / "app")
        vault = make_repo(code / "vault")
        git(vault, "remote", "add", "origin", "git@github.com:owner/vault.git")
        self.write_config(scan_folders=[str(code)])
        cfg = config.load()
        snap = scan_and_save(cfg)
        self.assertIn("vault", [c["name"] for c in snap["checkouts"]])
        # an old remote answer for the vault, as an earlier version would have stored it
        cache = json.loads((cfg.cache / "alpha.json").read_text(encoding="utf-8"))
        cache["remote_info"] = {"github.com/owner/vault": {"visibility": "private", "via": "git"}}
        (cfg.cache / "alpha.json").write_text(json.dumps(cache), encoding="utf-8")

        self.write_config(scan_folders=[str(code)], exclude_folders=[str(code / "vau*")])
        cfg = config.load()
        snap = scan_and_save(cfg)
        self.assertEqual([c["name"] for c in snap["checkouts"]], ["app"])
        shared = json.loads(shared_path(cfg).read_text(encoding="utf-8"))
        self.assertNotIn("vault", json.dumps(shared))
        self.assertEqual(shared["remote_info"], {})

    def test_other_machines_stale_entries_are_dropped(self):
        self.write_config()
        cfg = config.load()
        (cfg.data / "machines").mkdir(parents=True)
        old = {"machine": "io", "checkouts": [
            {"path": "C:\\Users\\Ananth\\Documents\\fleet", "name": "fleet", "git": True,
             "remotes": {"origin": "git@github-fleet:o/fleet.git"}},
            {"path": "C:\\Users\\Ananth\\Repos\\app", "name": "app", "git": True, "remotes": {}}]}
        (cfg.data / "machines" / "io.json").write_text(json.dumps(old), encoding="utf-8")
        _, projects, _ = load_projects(cfg)
        self.assertEqual([p.id for p in projects], ["app"])


class AliasScanTests(TempHome):
    def test_repo_using_fleet_alias_is_never_inspected(self):
        code = self.root / "code"
        clone = make_repo(code / "elsewhere")
        git(clone, "remote", "add", "origin", "git@github-fleet:o/fleet.git")
        make_repo(code / "app")
        self.write_config(scan_folders=[str(code)])
        cfg = config.load()
        with mock.patch("delta.scan.inspect", wraps=__import__("delta.gitstate").gitstate.inspect) as seen:
            snap = scan_and_save(cfg)
        self.assertEqual([c["name"] for c in snap["checkouts"]], ["app"])
        self.assertNotIn("elsewhere", str(seen.call_args_list))


class CheckTests(TempHome):
    def test_never_contacts_private_or_excluded_remotes(self):
        self.write_config()
        cfg = config.load()
        snaps = {
            "alpha": {"checkouts": [
                {"path": "/r/app", "remotes": {"origin": "git@github.com:me/app.git"}},
                {"path": "/r/secret", "private": True, "remotes": {"origin": "git@github.com:me/secret.git"}}]},
            "io": {"checkouts": [
                {"path": "C:\\Users\\Ananth\\Documents\\fleet", "remotes": {"origin": "git@github-fleet:o/fleet.git"}},
                {"path": "C:\\Users\\Ananth\\Repos\\x", "remotes": {"origin": "git@github.com:me/x.git"}}]},
        }
        asked = []
        fake = lambda key, tokens, url, machine, limits=None: asked.append(key) or {"visibility": "public"}
        with mock.patch.object(remotes, "_gh_tokens", lambda: [("me", "t")]), mock.patch.object(remotes, "check_one", fake):
            remotes.check(cfg, snaps)
        self.assertEqual(sorted(asked), ["github.com/me/app", "github.com/me/x"])
