from __future__ import annotations

import json
import unittest
from pathlib import Path

from delta.config import Config, load
from delta.gitstate import inspect, remote_key, unpushed
from delta.machines import load_all, save
from delta.projects import Catalogue, Entry, build, find, similar
from delta.scan import discover, scan
from tests.helpers import TempHome, commit_file, git, make_repo


class RemoteKeyTests(unittest.TestCase):
    def test_forms_normalize(self):
        for url in ("https://github.com/Owner/Repo.git", "git@github.com:owner/repo.git",
                    "git@github-fleet:owner/repo.git", "ssh://git@github.com:22/owner/repo"):
            self.assertEqual(remote_key(url), "github.com/owner/repo", url)
        self.assertEqual(remote_key("ssh://git@codeberg.org/me/x.git"), "codeberg.org/me/x")

    def test_local_paths_have_no_key(self):
        for url in ("C:/Users/me/mailbox/fleet.git", "/srv/git/x.git", "../x", "file:///tmp/x"):
            self.assertIsNone(remote_key(url), url)


class InspectTests(TempHome):
    def test_dirty_ahead_behind_remote_only_and_stash(self):
        origin = self.root / "origin.git"
        origin.mkdir()
        git(origin, "init", "-q", "--bare", "-b", "main")
        repo = make_repo(self.root / "work")
        git(repo, "remote", "add", "origin", str(origin))
        git(repo, "push", "-q", "-u", "origin", "main")
        git(repo, "push", "-q", "origin", "main:feature")
        git(repo, "fetch", "-q", "origin")
        commit_file(repo, "a.txt", "a")
        git(repo, "branch", "local-only")
        (repo / "a.txt").write_text("changed", encoding="utf-8")
        (repo / "new.txt").write_text("n", encoding="utf-8")
        git(repo, "stash", "push", "-q", "--", "a.txt")
        (repo / "a.txt").write_text("changed again", encoding="utf-8")

        info = inspect(repo)
        self.assertEqual(info["branch"], "main")
        self.assertEqual((info["ahead"], info["behind"]), (1, 0))
        self.assertEqual((info["changed"], info["untracked"], info["stashes"]), (1, 1, 1))
        self.assertEqual(info["remote_only"], ["origin/feature"])
        self.assertIn("origin", info["remotes"])
        self.assertEqual(unpushed(info), 2)  # main ahead 1 + one branch with no upstream
        self.assertTrue(info["head"])

    def test_empty_repo_and_broken_marker(self):
        empty = make_repo(self.root / "empty", commit=False)
        info = inspect(empty)
        self.assertEqual(info["last_commit"], 0)
        broken = self.root / "broken"
        (broken / ".git").mkdir(parents=True)
        self.assertIn("error", inspect(broken))


class DiscoverTests(TempHome):
    def test_nested_repos_plain_folders_and_skips(self):
        base = self.root / "Repos"
        make_repo(base / "app")
        make_repo(base / "group" / "inner")
        (base / "notes" ).mkdir(parents=True)
        (base / "notes" / "idea.md").write_text("x", encoding="utf-8")
        make_repo(base / "app" / "node_modules" / "dep")
        parent = make_repo(self.root / "GitHub")
        (parent / "plain").mkdir()
        make_repo(parent / "child")

        found = {p.name: is_git for p, is_git in discover([str(base), str(parent)])}
        self.assertEqual(found, {"app": True, "inner": True, "notes": False, "GitHub": True, "child": True})


class ReposOnlyTests(TempHome):
    def test_plain_folders_under_a_repos_only_folder_are_not_projects(self):
        docs = self.root / "Documents"
        make_repo(docs / "app")
        (docs / "Wallpapers").mkdir()
        found = discover([str(docs)], repos_only=[str(docs)])
        self.assertEqual([(p.name, g) for p, g in found], [("app", True)])
        self.assertEqual(sorted(p.name for p, _ in discover([str(docs)])), ["Wallpapers", "app"])


class BuildTests(unittest.TestCase):
    def snap(self, *checkouts, threads=()):
        return {"checkouts": list(checkouts), "threads": list(threads)}

    def test_mirrors_and_machines_group_and_ideas_appear(self):
        a = {"path": "/a/delta", "name": "delta", "git": True, "last_commit": 5,
             "remotes": {"github": "git@github.com:me/delta.git", "codeberg": "ssh://git@codeberg.org/me/delta.git"}}
        b = {"path": "C:/x/delta-copy", "name": "delta-copy", "git": True, "last_commit": 9,
             "remotes": {"origin": "https://codeberg.org/me/delta"}}
        local = {"path": "/a/notes", "name": "Notes", "git": False, "last_commit": 1}
        cat = Catalogue(None, [Entry(id="garden", status="idea"), Entry(id="jot", folders=["notes"], status="paused")])
        projects = build(cat, {"mac": self.snap(a, local), "win": self.snap(b)})
        by_id = {p.id: p for p in projects}
        self.assertEqual(sorted(by_id), ["delta", "garden", "jot"])
        self.assertEqual(by_id["delta"].machines, ["mac", "win"])
        self.assertEqual(by_id["delta"].checkouts[0][1]["name"], "delta-copy")
        self.assertEqual(by_id["jot"].status, "paused")
        self.assertEqual(by_id["garden"].checkouts, [])

    def test_threads_attach_to_containing_checkout_only(self):
        c = {"path": "/r/app", "name": "app", "git": True}
        threads = [{"id": "1", "title": "in", "path": "/r/app/sub"}, {"id": "2", "title": "parent", "path": "/r"}]
        project = build(Catalogue(None), {"m": self.snap(c, threads=threads)})[0]
        self.assertEqual([t["id"] for t in project.threads], ["1"])

    def test_same_names_with_different_remotes_get_distinct_ids(self):
        x = {"path": "/1/dsa", "name": "dsa", "git": True, "remotes": {"o": "git@github.com:me/dsa.git"}}
        y = {"path": "/2/dsa", "name": "dsa", "git": True, "remotes": {"o": "git@github.com:other/dsa.git"}}
        ids = sorted(p.id for p in build(Catalogue(None), {"m": self.snap(x, y)}))
        self.assertEqual(len(set(ids)), 2)

    def test_copy_without_remote_joins_the_one_project_of_that_repo_name(self):
        hub = {"path": "/r/delta", "name": "delta", "git": True, "remotes": {"o": "git@github.com:me/delta.git"}}
        t3 = {"path": "/h/.t3/projects/delta", "name": "delta", "git": True}
        bare = {"path": "/r/photos.git", "name": "photos.git", "git": True}
        photos = {"path": "/w/photos", "name": "photos", "git": True, "remotes": {"o": "https://github.com/me/photos"}}
        notes = {"path": "/h/.t3/projects/notes", "name": "notes", "git": False}
        notes_mac = {"path": "/Users/me/.t3/projects/notes", "name": "notes", "git": False}
        projects = build(Catalogue(None), {"win": self.snap(hub, t3, bare, notes), "mac": self.snap(photos, notes_mac)})
        by_id = {p.id: p for p in projects}
        self.assertEqual(sorted(by_id), ["delta", "notes", "photos"])
        self.assertEqual(len(by_id["delta"].checkouts), 2)
        self.assertEqual(by_id["photos"].machines, ["mac", "win"])
        self.assertEqual(by_id["notes"].machines, ["mac", "win"])

    def test_copy_without_remote_stays_apart_when_forks_share_the_name(self):
        x = {"path": "/1/dsa", "name": "dsa", "git": True, "remotes": {"o": "git@github.com:me/dsa.git"}}
        y = {"path": "/2/dsa", "name": "dsa", "git": True, "remotes": {"o": "git@github.com:other/dsa.git"}}
        z = {"path": "/3/dsa", "name": "dsa", "git": True}
        self.assertEqual(len(build(Catalogue(None), {"m": self.snap(x, y, z)})), 3)

    def test_find_and_similar(self):
        projects = build(Catalogue(None, [Entry(id="tunevault"), Entry(id="grove")]), {})
        self.assertEqual(find(projects, "tune").id, "tunevault")
        with self.assertRaises(LookupError):
            find(projects, "nothing")
        self.assertEqual(similar(projects, "Tune Vault"), ["tunevault"])


class SnapshotTests(TempHome):
    def test_private_checkouts_stay_local(self):
        repos = self.root / "Repos"
        make_repo(repos / "open")
        make_repo(repos / "secret")
        make_repo(repos / "flagged")
        self.write_config(scan_folders=[str(repos)], private_folders=[str(repos / "secret")])
        cfg = load()
        cat = Catalogue(cfg.data / "projects.yaml", [Entry(id="flagged", folders=["flagged"], private=True)])
        save(cfg, scan(cfg), cat)

        shared = json.loads((cfg.data / "machines" / "alpha.json").read_text(encoding="utf-8"))
        self.assertEqual([c["name"] for c in shared["checkouts"]], ["open"])
        self.assertEqual(len(load_all(cfg)["alpha"]["checkouts"]), 3)

    def test_other_machines_are_merged(self):
        self.write_config()
        cfg = load()
        other = cfg.data / "machines" / "beta.json"
        other.parent.mkdir(parents=True)
        other.write_text(json.dumps({"machine": "beta", "checkouts": [{"path": "/x", "name": "x", "git": False}]}), encoding="utf-8")
        self.assertIn("beta", load_all(cfg))

    def test_missing_config_reads_defaults_without_writing(self):
        self.assertEqual(load().scan_folders, Config().scan_folders)
        self.assertFalse((self.root / "config.yaml").exists())


class InspectEdgeCaseTests(unittest.TestCase):
    def test_worktree_remotes_stash_and_detached_head(self):
        import tempfile

        from delta.gitstate import inspect
        from tests.helpers import commit_file, git, make_repo

        with tempfile.TemporaryDirectory() as tmp:
            repo = make_repo(Path(tmp) / "main")
            git(repo, "remote", "add", "origin", "git@github.com:someone/thing.git")
            git(repo, "remote", "add", "mirror", "https://codeberg.org/someone/thing.git")
            (repo / "README.txt").write_text("edited\n", encoding="utf-8")
            git(repo, "stash", "push", "-q")
            info = inspect(repo)
            self.assertEqual(info["stashes"], 1)
            self.assertEqual(set(info["remotes"]), {"origin", "mirror"})
            self.assertGreater(info["last_commit"], 0)

            worktree = Path(tmp) / "wt"
            git(repo, "worktree", "add", "-q", "-b", "side", str(worktree))
            self.assertEqual(inspect(worktree)["remotes"]["origin"], "git@github.com:someone/thing.git")

            commit_file(repo, "b.txt", "b\n", "second")
            git(repo, "checkout", "-q", "--detach", "HEAD~1")
            commit_file(repo, "c.txt", "c\n", "only on a detached head")
            detached = inspect(repo)
            self.assertTrue(detached["detached"])
            self.assertEqual(detached["subject"], "only on a detached head")


class WideFolderTests(unittest.TestCase):
    def test_nested_repos_found_but_wide_data_folders_skipped(self):
        import tempfile

        from delta.scan import WIDE, discover
        from tests.helpers import make_repo

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outer = make_repo(root / "outer")
            make_repo(outer / "tmp" / "inner-clone")
            data = outer / "data"
            for i in range(WIDE + 1):
                (data / f"item-{i}").mkdir(parents=True)
            make_repo(data / "item-0" / "buried")
            found = {p.name for p, is_git in discover([str(root)]) if is_git}
            self.assertEqual(found, {"outer", "inner-clone"})
