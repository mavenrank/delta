from __future__ import annotations

import time

from textual.message import Message

from delta.catalogue.models import machine_id
from delta.catalogue.store import Store, catalogue_path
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
        store = Store(catalogue_path(config, config_path))
        machine = config.machine or machine_id()
        folders = list(config.scan_folders)
        folders.extend(
            r.path
            for r in store.catalogue.folder_rules
            if r.machine.casefold() == machine.casefold()
        )
        folders.extend(
            c.path
            for p in store.catalogue.projects
            for c in p.checkouts
            if c.machine.casefold() == machine.casefold()
        )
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
