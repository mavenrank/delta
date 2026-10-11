from __future__ import annotations

import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from delta.core.runtime import git as run, OUTPUT_LIMIT
from tests.helpers import git, make_repo


class RuntimeTests(unittest.TestCase):
    def test_real_git_output_is_bounded_and_budget_recovers(self):
        with tempfile.TemporaryDirectory(prefix="delta-output-") as temp:
            repo = make_repo(Path(temp) / "repo")
            (repo / "large.txt").write_bytes(b"x" * (OUTPUT_LIMIT + 65536))
            blob = git(repo, "hash-object", "-w", "large.txt")
            with self.assertRaisesRegex(ValueError, "output exceeded"):
                run(repo, "cat-file", "blob", blob)
            self.assertTrue(run(repo, "rev-parse", "HEAD"))

    def test_supervisor_terminates_timed_out_child_and_releases_budget(self):
        # Exercise the real supervisor/OS child handling without a slow remote.
        original = subprocess.Popen
        children = []

        def sleeping_child(command, **kwargs):
            if command[0] != "git":
                return original(command, **kwargs)
            child = original(
                [sys.executable, "-c", "import time; time.sleep(20)"], **kwargs
            )
            children.append(child)
            return child

        started = time.monotonic()
        with patch("delta.core.runtime.subprocess.Popen", side_effect=sleeping_child):
            with self.assertRaisesRegex(ValueError, "timed out"):
                run(None, "version", timeout=0.2)
        self.assertIsNotNone(children[0].poll())
        self.assertLess(time.monotonic() - started, 10)
        self.assertIn("git version", run(None, "version"))
