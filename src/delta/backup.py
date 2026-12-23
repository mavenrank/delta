"""Backups of the shared data (projects.yaml and machines/), out of reach of peer keys.

- `daily(cfg)`: once a day (the first scheduled check after midnight) copy the data folder's
  projects.yaml and machines/*.json to <backup_dir>/YYYY-MM-DD/, and drop copies older than backup_days.
  backup_dir must sit outside data_dir: the hub endpoint writes only inside data_dir, so a peer key
  can change or wipe the share but not its backups.
- `restore(cfg, name)`: put a backup back. The current state is saved first as pre-restore-<time>
  (the last 3 are kept), so a restore can itself be undone with `delta restore pre-restore-<time>`.
  Restored catalogue fields are stamped as fresh edits, so they win the next merge on every machine.
"""
from __future__ import annotations

import re
import shutil
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from delta.config import Config, expand, is_within
from delta.store import ShareLock, write_atomic

DAILY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PRE = re.compile(r"^pre-restore-\d{8}T\d{6}$")
KEEP_PRE = 3


class BackupError(RuntimeError):
    pass


def root(cfg: Config) -> Path:
    path = expand(cfg.backup_dir)
    if is_within(path, cfg.data) or is_within(cfg.data, path):
        raise BackupError(f"backup_dir {path} must be outside data_dir {cfg.data}")
    return path


def _copy_data(cfg: Config, target: Path) -> int:
    """Copy the shared files into a fresh folder, atomically (a half-written backup is never listed)."""
    tmp = target.with_name(f".{target.name}.partial")
    shutil.rmtree(tmp, ignore_errors=True)
    (tmp / "machines").mkdir(parents=True)
    count = 0
    with ShareLock(cfg.data):
        if (cfg.data / "projects.yaml").exists():
            shutil.copy2(cfg.data / "projects.yaml", tmp / "projects.yaml")
            count += 1
        for path in sorted((cfg.data / "machines").glob("*.json")):
            shutil.copy2(path, tmp / "machines" / path.name)
            count += 1
    tmp.rename(target)
    return count


def daily(cfg: Config, today: date | None = None) -> Path | None:
    """Today's backup, if not taken yet. Cheap when it exists: one stat."""
    base = root(cfg)
    today = today or date.today()
    target = base / today.isoformat()
    if target.exists() or not cfg.data.is_dir():
        return None
    base.mkdir(parents=True, exist_ok=True)
    _copy_data(cfg, target)
    limit = today - timedelta(days=cfg.backup_days)
    for old in base.iterdir():
        if DAILY.match(old.name) and date.fromisoformat(old.name) < limit:
            shutil.rmtree(old, ignore_errors=True)
    return target


def available(cfg: Config) -> list[dict]:
    base = root(cfg)
    if not base.is_dir():
        return []
    out = []
    for path in sorted(base.iterdir(), reverse=True):
        if path.is_dir() and (DAILY.match(path.name) or PRE.match(path.name)):
            machines = sorted(p.stem for p in (path / "machines").glob("*.json"))
            out.append({"name": path.name, "path": str(path), "catalogue": (path / "projects.yaml").exists(),
                        "machines": machines})
    return out


def _pre_restore(cfg: Config) -> Path:
    base = root(cfg)
    base.mkdir(parents=True, exist_ok=True)
    when = datetime.now(UTC)
    while (target := base / f"pre-restore-{when.strftime('%Y%m%dT%H%M%S')}").exists():
        when += timedelta(seconds=1)  # two restores in one second
    _copy_data(cfg, target)
    for old in sorted((p for p in base.iterdir() if PRE.match(p.name)), key=lambda p: p.name)[:-KEEP_PRE]:
        shutil.rmtree(old, ignore_errors=True)
    return target


def _after(now: str, stamps: list[str]) -> str:
    """A stamp newer than every stamp the entry has now (so the restored values win every merge)."""
    latest = max((s for s in stamps if s), default="")
    if latest < now:
        return now
    try:
        return (datetime.fromisoformat(latest) + timedelta(seconds=1)).isoformat(timespec="seconds")
    except ValueError:
        return now


def restore(cfg: Config, name: str, catalogue_only: bool = False) -> dict:
    """Put backup `name` (YYYY-MM-DD or pre-restore-...) back into data_dir."""
    from delta.projects import EDITABLE, Catalogue

    if not (DAILY.match(name) or PRE.match(name)):
        raise BackupError(f"{name!r} is not a backup name (YYYY-MM-DD or pre-restore-YYYYMMDDTHHMMSS)")
    source = root(cfg) / name
    if not source.is_dir():
        raise BackupError(f"no backup {name} in {root(cfg)}")
    saved = _pre_restore(cfg)
    now = datetime.now(UTC).isoformat(timespec="seconds")
    with ShareLock(cfg.data):
        entries = 0
        if (source / "projects.yaml").exists():
            current, old = Catalogue.load(cfg.data), Catalogue.load(source)
            for entry in old.entries:
                here = current.get(entry.id)
                stamp = _after(now, [*(here.stamps.values() if here else []), here.updated if here else ""])
                entry.stamps = {f: stamp for f in EDITABLE}
                entry.updated = stamp
                if here is None:
                    current.entries.append(entry)
                else:
                    current.entries[current.entries.index(here)] = entry
                entries += 1
            current._remember()  # the restored values carry their own stamps; don't restamp them
            current.save()
        machines = []
        if not catalogue_only:
            for path in sorted((source / "machines").glob("*.json")):
                if path.stem == cfg.machine_name:
                    continue  # this machine's own snapshot comes from its next scan
                write_atomic(cfg.data / "machines" / path.name, path.read_bytes())
                machines.append(path.stem)
    return {"restored": name, "entries": entries, "machines": machines, "undo": saved.name}
