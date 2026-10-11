from __future__ import annotations

import time

from textual.message import Message

from delta.application.context import context_for_config
from delta.application.folders import discovery_roots
from delta.config import Config
from delta.scanner import Repo, scan_folders_streaming


class RepoBatchMsg(Message):
    def __init__(self, repos: list[Repo], total_found: int, generation: int = 0):
        super().__init__()
        self.repos, self.total_found, self.generation = repos, total_found, generation


class ScanCompleteMsg(Message):
    def __init__(
        self, elapsed: float, error: str | None, total: int, generation: int = 0
    ):
        super().__init__()
        self.elapsed, self.error, self.total, self.generation = (
            elapsed,
            error,
            total,
            generation,
        )


def run_scan_streaming(
    config: Config, post_message, generation: int = 0, config_path: str = ""
) -> None:
    start = time.monotonic()
    error = None
    count = 0
    batch = []
    try:
        context = context_for_config(config, config_path)
        store, machine = context.store, context.machine
        folders = discovery_roots(context, include_registered=True)
        for repo in scan_folders_streaming(folders):
            repo.project = store.by_path(repo.path, machine)
            count += 1
            batch.append(repo)
            if len(batch) >= 8:
                post_message(RepoBatchMsg(batch, count, generation))
                batch = []
    except Exception as exc:
        error = str(exc)
    if batch:
        post_message(RepoBatchMsg(batch, count, generation))
    post_message(ScanCompleteMsg(time.monotonic() - start, error, count, generation))
