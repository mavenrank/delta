"""Sync on activity: the scheduled check (`delta-gate`, or `delta sync --if-changed`).

The OS scheduler runs this every few minutes. It decides from file timestamps alone (no git process,
no network) whether anything worth sharing happened since the last sync:

- strong signals: a commit or branch change (.git/HEAD, logs/HEAD, refs, packed-refs), a project-list
  edit, a config change, a project folder appearing → sync once they have been quiet for a minute;
- weak signals: an editor refreshing .git/index, T3's state database changing → at most every 30 min;
- a heartbeat every 6 hours, so other machines can tell "quiet" from "off";
- a sync that reached no peer is retried at every check ("unsent since ...").

A lock file makes overlapping runs exit at once. This module imports only what the check needs, so a
check costs a few hundredths of a second; the sync itself loads the rest.
"""
from __future__ import annotations

import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Self

from delta import config as config_mod

QUIET = 60  # seconds a strong change must sit still before it is synced
WEAK_EVERY = 30 * 60
HEARTBEAT = 6 * 3600
STALE_LOOK = 10 * 60  # "pull on look": data older than this is refreshed when someone looks
LOCK_STALE = 15 * 60
STRONG_GIT = ("HEAD", "logs/HEAD", "packed-refs", "refs/heads")


def _mtime(path: Path | str) -> float:
    try:
        return os.stat(path).st_mtime
    except OSError:
        return 0.0


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def state_path(cfg: config_mod.Config) -> Path:
    return cfg.cache / "gate.json"


def load_state(cfg: config_mod.Config) -> dict:
    return _read(state_path(cfg))


def signals(cfg: config_mod.Config) -> tuple[dict[str, float], dict[str, float]]:
    """(strong, weak): path -> mtime. Reads the last snapshot for the list of checkouts."""
    snap = _read(cfg.cache / f"{cfg.machine_name}.json")
    strong: dict[str, float] = {}
    weak: dict[str, float] = {}
    for checkout in snap.get("checkouts", []):
        root = Path(checkout.get("path", ""))
        if not checkout.get("git"):
            weak[str(root)] = _mtime(root)
            continue
        dot = root / ".git"
        if dot.is_dir():
            for rel in STRONG_GIT:
                strong[f"{root}|{rel}"] = _mtime(dot / rel)
            weak[f"{root}|index"] = _mtime(dot / "index")
        else:  # a worktree or submodule: its .git file is all we watch cheaply
            strong[f"{root}|.git"] = _mtime(dot)
    for folder in cfg.scan_folders:
        strong[f"scan|{folder}"] = _mtime(config_mod.expand(folder))
    strong["catalogue"] = _mtime(cfg.data / "projects.yaml")
    strong["config"] = _mtime(config_mod.config_path())
    t3 = config_mod.expand(cfg.t3_state) if cfg.t3_state else Path.home() / ".t3" / "userdata" / "statev2.sqlite"
    for suffix in ("", "-wal"):
        weak[f"t3{suffix}"] = _mtime(f"{t3}{suffix}")
    return strong, weak


def due(state: dict, strong: dict, weak: dict, now: float) -> str | None:
    """Why a sync is due now, or None."""
    if not state:
        return "first"  # never synced on this machine
    old = state.get("strong") or {}
    changed = [k for k, v in strong.items() if old.get(k) != v]
    if changed:
        newest = max(strong[k] for k in changed)
        if now - newest < QUIET:
            return None  # still moving: the next check picks it up
        return "catalogue" if set(changed) <= {"catalogue", "config"} else "change"
    if state.get("unsent"):
        return "retry"
    synced = state.get("synced_at", 0)
    if weak != (state.get("weak") or {}) and now - synced >= WEAK_EVERY:
        return "activity"
    if now - synced >= HEARTBEAT:
        return "heartbeat"
    return None


class Busy(Exception):
    pass


class Lock:
    """One sync at a time per machine; a run that finds it held exits at once (no stacking)."""

    def __init__(self, cfg: config_mod.Config):
        self.path = cfg.cache / "sync.lock"

    def __enter__(self) -> Self:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()} {datetime.now(UTC).isoformat(timespec='seconds')}".encode())
                os.close(fd)
                return self
            except FileExistsError:
                if time.time() - _mtime(self.path) < LOCK_STALE:
                    raise Busy("another sync is running") from None
                self.path.unlink(missing_ok=True)  # left by a crashed run
        raise Busy("could not take the sync lock")

    def __exit__(self, *exc) -> None:
        self.path.unlink(missing_ok=True)


def run(cfg: config_mod.Config, reason: str | None = None, scan: bool = True) -> tuple[str | None, list]:
    """Sync if due (or always, when a reason is given). Returns (reason or None, [(peer, outcome)])."""
    with Lock(cfg):
        state, now = load_state(cfg), time.time()
        strong, weak = signals(cfg)
        reason = reason or due(state, strong, weak, now)
        if reason is None:
            return None, []
        from delta import peers
        from delta.machines import scan_and_save

        if scan and reason not in ("catalogue", "retry"):
            scan_and_save(cfg)
        results = peers.sync(cfg) if cfg.peers else []
        peers.log(cfg, [(peer, f"[{reason}] {outcome}") for peer, outcome in results])
        reached = not cfg.peers or any(o.startswith("ok") for _, o in results)
        strong, weak = signals(cfg)  # after the scan and the merge, so our own writes aren't "changes"
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        new = {"strong": strong, "weak": weak, "reason": reason, "checked": stamp,
               "synced_at": now if reached else state.get("synced_at", 0),
               "unsent": None if reached else (state.get("unsent") or stamp),
               "peers": {peer: outcome for peer, outcome in results}}
        path = state_path(cfg)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(new), encoding="utf-8")
        os.replace(tmp, path)
        return reason, results


def stale(cfg: config_mod.Config) -> bool:
    return time.time() - load_state(cfg).get("synced_at", 0) > STALE_LOOK


def summary(cfg: config_mod.Config) -> dict:
    """For the app: when this machine last shared, and whether something is waiting to go out."""
    state = load_state(cfg)
    synced = state.get("synced_at", 0)
    return {"synced_at": datetime.fromtimestamp(synced, UTC).isoformat(timespec="seconds") if synced else "",
            "unsent": state.get("unsent"), "reason": state.get("reason", ""), "peers": state.get("peers") or {}}


def main(argv: list[str] | None = None) -> int:
    """`delta-gate [--pull-if-stale]`: the scheduled check. Quiet; problems go to sync.log."""
    args = sys.argv[1:] if argv is None else argv
    cfg = config_mod.load()
    reason = "look" if "--pull-if-stale" in args and stale(cfg) else None
    if "--pull-if-stale" in args and reason is None:
        return 0
    try:
        run(cfg, reason)
    except Busy:
        return 0
    daily_backup(cfg)
    return 0


def daily_backup(cfg: config_mod.Config) -> None:
    """Once a day, copy the shared data somewhere peer keys can't reach. Problems go to sync.log."""
    if (config_mod.expand(cfg.backup_dir) / datetime.now().date().isoformat()).exists():
        return  # the usual case: one stat
    from delta import backup, peers

    try:
        if (made := backup.daily(cfg)) is not None:
            peers.log(cfg, [("backup", f"saved {made}")])
    except Exception as exc:  # noqa: BLE001 - a failed backup must not stop the scheduled check
        peers.log(cfg, [("backup", f"failed: {exc}")])


if __name__ == "__main__":
    raise SystemExit(main())
