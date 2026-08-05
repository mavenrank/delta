from __future__ import annotations

import os
import time

from textual.message import Message

from delta.config import Config
from delta.scanner import Repo, scan_folders_streaming


class RepoBatchMsg(Message):
    def __init__(self, repos: list[Repo], total_found: int) -> None:
        super().__init__()
        self.repos = repos
        self.total_found = total_found


class ScanCompleteMsg(Message):
    def __init__(self, elapsed: float, error: str | None, total: int) -> None:
        super().__init__()
        self.elapsed = elapsed
        self.error = error
        self.total = total


def run_scan_streaming(config: Config, post_message) -> None:
    start = time.time()
    error: str | None = None
    count = 0
    batch: list[Repo] = []

    try:
        folders = [os.path.expanduser(f) for f in config.scan_folders]
        for repo in scan_folders_streaming(folders):
            count += 1
            batch.append(repo)
            if len(batch) >= 8:
                post_message(RepoBatchMsg(batch, count))
                batch = []
    except Exception as e:
        error = str(e)

    if batch:
        post_message(RepoBatchMsg(batch, count))
    elapsed = time.time() - start
    post_message(ScanCompleteMsg(elapsed, error, count))
