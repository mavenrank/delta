from __future__ import annotations

import os
import subprocess
import tempfile
import unittest
from pathlib import Path


def git(path: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "user.name=Delta Test", "-c", "user.email=delta@example.invalid",
         "-c", "commit.gpgsign=false", "-c", "init.defaultBranch=main", "-C", str(path), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    )
    return result.stdout.strip()


def make_repo(path: Path, commit: bool = True) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    if commit:
        commit_file(path, "README.txt", "initial\n")
    return path


def commit_file(path: Path, name: str, text: str, message: str = "change") -> None:
    (path / name).write_text(text, encoding="utf-8")
    git(path, "add", name)
    git(path, "commit", "-q", "-m", message)


class TempHome(unittest.TestCase):
    """Isolated config, data and cache directories for each test."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self._env = {k: os.environ.get(k) for k in ("DELTA_CONFIG", "DELTA_CACHE", "GH_CONFIG_DIR", "DELTA_CCS_URL",
                                                    "DELTA_NEVER_PAUSE", "DELTA_KEEP_PRIORITY")}
        os.environ["DELTA_CONFIG"] = str(self.root / "config.yaml")
        os.environ["DELTA_CACHE"] = str(self.root / "cache")
        os.environ["GH_CONFIG_DIR"] = str(self.root / "gh")  # never the real gh sign-ins
        os.environ["DELTA_CCS_URL"] = ""  # never the real CCS; tests that need one start a fake
        os.environ["DELTA_NEVER_PAUSE"] = "1"  # the busy check samples the real machine
        os.environ["DELTA_KEEP_PRIORITY"] = "1"  # don't slow the test run down

    def tearDown(self) -> None:
        for key, value in self._env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        self._tmp.cleanup()

    def write_config(self, **values) -> None:
        from delta.config import Config, save
        values.setdefault("data_dir", str(self.root / "data"))
        values.setdefault("machine", "alpha")
        values.setdefault("t3_state", str(self.root / "no-t3.sqlite"))
        save(Config(**values))
