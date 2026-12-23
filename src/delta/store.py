"""Shared-data helpers: one writer at a time in data_dir, and atomic file writes.

The data folder can be written by this machine's Delta (scans, edits, syncs) and, on a hub, by the SSH
endpoint serving another machine. Both take `<data_dir>/.lock` around read-modify-write, so neither
loses the other's update. The lock is re-entrant within a process and taken over if a crashed writer
left it behind.
"""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path
from typing import Self

LOCK_STALE = 120  # seconds: a holder that old crashed (writes take milliseconds)
LOCK_WAIT = 30

_held: dict[str, int] = {}
_guard = threading.RLock()


class LockTimeout(RuntimeError):
    pass


class ShareLock:
    def __init__(self, folder: Path, wait: float = LOCK_WAIT):
        self.path, self.wait = Path(folder) / ".lock", wait

    def __enter__(self) -> Self:
        _guard.acquire()
        try:
            self._take()
        except BaseException:
            _guard.release()
            raise
        return self

    def _take(self) -> None:
        key = str(self.path)
        if _held.get(key):
            _held[key] += 1
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self.wait
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.write(fd, str(os.getpid()).encode())
                os.close(fd)
                _held[key] = 1
                return
            except FileExistsError:
                try:
                    if time.time() - os.stat(self.path).st_mtime > LOCK_STALE:
                        os.unlink(self.path)
                        continue
                except OSError:
                    continue
                if time.monotonic() > deadline:
                    raise LockTimeout(f"{self.path} is held by another writer") from None
                time.sleep(0.05)

    def __exit__(self, *exc) -> None:
        key = str(self.path)
        try:
            _held[key] -= 1
            if not _held[key]:
                del _held[key]
                try:
                    os.unlink(self.path)
                except OSError:
                    pass
        finally:
            _guard.release()


def write_atomic(path: Path, data: bytes | str) -> None:
    """Write next to the target, then rename over it: readers see the old file or the new one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        with open(tmp, "wb") as f:
            f.write(data.encode("utf-8") if isinstance(data, str) else data)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()
