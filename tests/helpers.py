from __future__ import annotations

import subprocess
from pathlib import Path


def git(path: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "user.name=Delta Test", "-c", "user.email=delta@example.invalid",
         "-c", "commit.gpgsign=false", "-C", str(path), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    )
    return result.stdout.strip()


def make_repo(path: Path, commit: bool = True) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-b", "main")
    if commit:
        (path / "README.txt").write_text("initial\n", encoding="utf-8")
        git(path, "add", "README.txt")
        git(path, "commit", "-m", "initial")
    return path
