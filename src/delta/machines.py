"""Machine snapshots: data_dir/machines/<machine>.json (shared) and a full local cache."""
from __future__ import annotations

import json
import os
from pathlib import Path

from delta.config import Config
from delta.gitstate import remote_key
from delta.projects import Catalogue, Project, build


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def shared_path(cfg: Config) -> Path:
    return cfg.data / "machines" / f"{cfg.machine_name}.json"


def local_path(cfg: Config) -> Path:
    return cfg.cache / f"{cfg.machine_name}.json"


def load_all(cfg: Config) -> dict[str, dict]:
    """Every machine's shared snapshot, with this machine's full local cache in place of its own."""
    snaps = {}
    for path in sorted((cfg.data / "machines").glob("*.json")):
        if (snap := _read(path)) is not None:
            snaps[snap.get("machine") or path.stem] = snap
    if (own := _read(local_path(cfg))) is not None:
        snaps[cfg.machine_name] = own
    return snaps


def save(cfg: Config, snap: dict, catalogue: Catalogue) -> None:
    """Store the full scan locally; share it without private checkouts or private threads."""
    projects = mark_private(snap, catalogue)
    _write(local_path(cfg), snap)
    shared_threads = _private_free_threads(projects, snap.get("threads", []))
    public = [c for c in snap["checkouts"] if not c.get("private")]
    private_keys = {k for c in snap["checkouts"] if c.get("private") for u in (c.get("remotes") or {}).values()
                    if (k := remote_key(u))} - {k for c in public for u in (c.get("remotes") or {}).values() if (k := remote_key(u))}
    info = {k: v for k, v in (snap.get("remote_info") or {}).items() if k not in private_keys}
    shared = {**snap, "checkouts": public, "threads": shared_threads, "remote_info": info}
    _write(shared_path(cfg), shared)


def mark_private(snap: dict, catalogue: Catalogue) -> list[Project]:
    """Flag checkouts of projects the catalogue marks private (they stay on this machine)."""
    projects = build(catalogue, {snap["machine"]: snap})
    private_paths = {c["path"] for p in projects if p.private for _, c in p.checkouts}
    for checkout in snap["checkouts"]:
        if checkout["path"] in private_paths:
            checkout["private"] = True
    return projects


def _private_free_threads(projects: list[Project], threads: list[dict]) -> list[dict]:
    private = {(t.get("id")) for p in projects if p.private for t in p.threads}
    return [t for t in threads if t.get("id") not in private]


def memo_path(cfg: Config) -> Path:
    return cfg.cache / "scan-memo.json"


#: What the last scan_and_save did, for the sync log: checkouts inspected, folder walk, snapshot kept.
last_scan: dict = {}


def _same(a: dict, b: dict) -> bool:
    return {**a, "taken_at": ""} == {**b, "taken_at": ""}


def scan_and_save(cfg: Config, quick: bool = False, bump: bool = True) -> dict:
    """Inspect this machine's checkouts and store the snapshot (local cache + shared copy).

    quick: look for changes only (see scan.scan). bump=False: when nothing changed, keep the last
    snapshot as it is, taken_at included, so peers have nothing new to pull."""
    from delta.scan import scan

    old = _read(local_path(cfg)) or {}
    memo = (_read(memo_path(cfg)) or {}) if quick else {}
    memo_before = json.dumps(memo, sort_keys=True)
    walked_before = memo.get("roots")
    snap = scan(cfg, previous=old if quick and old else None, memo=memo)
    # Keep earlier remote answers only for remotes some copy still uses (dropped: excluded folders' remotes).
    others = [s for m, s in load_all(cfg).items() if m != cfg.machine_name]
    used = {k for s in [*others, snap] for c in s.get("checkouts", []) if not cfg.is_excluded_checkout(c)
            for u in (c.get("remotes") or {}).values() if (k := remote_key(u))}
    snap["remote_info"] = {k: v for k, v in (old.get("remote_info") or {}).items() if k in used}
    mark_risk(snap, old)
    last_scan.clear()
    last_scan.update(inspected=memo.get("inspected", 0), walked=not quick or memo.get("roots") is not walked_before)
    if json.dumps(memo, sort_keys=True) != memo_before:
        _write(memo_path(cfg), memo)
    catalogue = Catalogue.load(cfg.data)
    if not bump and old and shared_path(cfg).exists():
        mark_private(snap, catalogue)
        if _same(snap, old):
            last_scan["kept"] = True
            return old
    save(cfg, snap, catalogue)
    return snap


def mark_risk(snap: dict, old: dict) -> None:
    """Note when each copy started holding work that exists nowhere else (uncommitted or unpushed)."""
    from datetime import UTC, datetime

    from delta.gitstate import unpushed

    since = {c["path"]: c.get("risk_since") for c in old.get("checkouts", []) if c.get("risk_since")}
    now = datetime.now(UTC).isoformat(timespec="seconds")
    for c in snap.get("checkouts", []):
        if c.get("git") and not c.get("error") and (c.get("changed") or c.get("untracked") or unpushed(c)):
            c["risk_since"] = since.get(c["path"]) or now


def check_remotes(cfg: Config, keys: list[str] | None = None) -> dict[str, dict]:
    """Ask the forges about remotes (network) and keep the answers in this machine's snapshot."""
    from delta.remotes import check

    snaps = load_all(cfg)
    results = check(cfg, snaps, keys)
    own = snaps.get(cfg.machine_name) or scan_and_save(cfg)
    # a full check replaces this machine's answers; a per-project check updates them
    own["remote_info"] = results if keys is None else {**(own.get("remote_info") or {}), **results}
    save(cfg, own, Catalogue.load(cfg.data))
    return results


def load_projects(cfg: Config) -> tuple[Catalogue, list[Project], dict[str, dict]]:
    catalogue = Catalogue.load(cfg.data)
    snaps = load_all(cfg)
    for snap in snaps.values():  # older snapshots (or other laptops) may still list excluded folders
        snap["checkouts"] = [c for c in snap.get("checkouts", []) if not cfg.is_excluded_checkout(c)]
    return catalogue, build(catalogue, snaps, cfg.accounts), snaps

