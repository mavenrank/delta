"""Peer sync over SSH/SFTP (e.g. across Tailscale) or a plain folder.

Each peer holds the same layout: <data_dir>/machines/*.json and <data_dir>/projects.yaml.
A sync downloads the peer's files, keeps the newest snapshot per machine and the newest edit of
each catalogue entry, then uploads the merged result. Peers relay for each other, so a laptop that
syncs only with a hub still sees every other laptop.

Peer spec: "user@host" (data in ~/.local/share/delta there), "user@host:relative/or/abs/dir",
or a local/mounted folder path.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from delta.config import Config, expand
from delta.projects import Catalogue, slug

REMOTE_DEFAULT = ".local/share/delta"
SSH_OPTS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=5"]


class PeerError(RuntimeError):
    pass


def is_local(spec: str) -> bool:
    return Path(spec).is_absolute() or spec.startswith(("~", "."))


def split(spec: str) -> tuple[str, str]:
    host, _, path = spec.partition(":") if "@" in spec or ":" in spec else (spec, "", "")
    return host, (path or REMOTE_DEFAULT).rstrip("/")


def _sftp(spec: str, commands: list[str]) -> None:
    host, _ = split(spec)
    with tempfile.NamedTemporaryFile("w", suffix=".sftp", delete=False, encoding="utf-8") as batch:
        batch.write("\n".join(commands) + "\n")
    try:
        result = subprocess.run(["sftp", *SSH_OPTS, "-q", "-b", batch.name, host],
                                capture_output=True, text=True, timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PeerError(str(exc)) from exc
    finally:
        os.unlink(batch.name)
    if result.returncode:
        raise PeerError((result.stderr or result.stdout).strip().splitlines()[-1] if (result.stderr or result.stdout).strip()
                        else f"sftp exited {result.returncode}")


def _q(path: str | Path) -> str:
    return '"' + str(path).replace("\\", "/") + '"'


def download(spec: str, stage: Path) -> None:
    if is_local(spec):
        src = expand(spec)
        if not src.is_dir():
            raise PeerError(f"{src} is not a folder")
        if (src / "machines").is_dir():
            shutil.copytree(src / "machines", stage / "machines", dirs_exist_ok=True)
        if (src / "projects.yaml").exists():
            shutil.copy2(src / "projects.yaml", stage / "projects.yaml")
        return
    _, rdir = split(spec)
    (stage / "machines").mkdir(parents=True, exist_ok=True)
    # The glob must stay outside the quotes: Windows sftp escapes a quoted `*`.
    _sftp(spec, [f"-get {_q(rdir + '/machines/')}*.json {_q(stage / 'machines')}",
                 f"-get {_q(rdir + '/projects.yaml')} {_q(stage / 'projects.yaml')}"])


def upload(spec: str, data: Path, files: list[Path], catalogue: bool) -> None:
    if not files and not catalogue:
        return
    if is_local(spec):
        dst = expand(spec)
        (dst / "machines").mkdir(parents=True, exist_ok=True)
        for f in files:
            shutil.copy2(f, dst / "machines" / f.name)
        if catalogue:
            shutil.copy2(data / "projects.yaml", dst / "projects.yaml")
        return
    _, rdir = split(spec)
    parts = rdir.split("/")
    mkdirs = [f"-mkdir {_q('/'.join(parts[:i]))}" for i in range(1, len(parts) + 1) if "/".join(parts[:i])]
    puts = [f"put {_q(f)} {_q(rdir + '/machines/' + f.name)}" for f in files]
    if catalogue:
        puts.append(f"put {_q(data / 'projects.yaml')} {_q(rdir + '/projects.yaml')}")
    _sftp(spec, [*mkdirs, f"-mkdir {_q(rdir + '/machines')}", *puts])


def merge(cfg: Config, stage: Path) -> tuple[int, int]:
    """Fold a downloaded peer copy into data_dir. Returns (snapshots taken, catalogue entries taken)."""
    machines = cfg.data / "machines"
    machines.mkdir(parents=True, exist_ok=True)
    snaps = 0
    for path in sorted(stage.rglob("*.json")):
        try:
            theirs = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        name = theirs.get("machine") or path.stem
        if name == cfg.machine_name:
            continue  # this machine's own snapshot is authoritative here
        target = machines / f"{name}.json"
        try:
            mine = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            mine = {}
        if theirs.get("taken_at", "") > mine.get("taken_at", ""):
            shutil.copy2(path, target)
            snaps += 1
    entries = 0
    if (stage / "projects.yaml").exists():
        catalogue = Catalogue.load(cfg.data)
        entries = catalogue.merge(Catalogue.load(stage))
        if entries:
            catalogue.save()
    return snaps, entries


def _taken(path: Path) -> str:
    try:
        return json.loads(path.read_text(encoding="utf-8")).get("taken_at", "")
    except (OSError, ValueError):
        return ""


def outgoing(cfg: Config, stage: Path) -> tuple[list[Path], bool]:
    """Only what the peer lacks: snapshots newer than its copies, and the catalogue if it is behind.
    Never re-uploading files the peer already has avoids overwriting another laptop's newer push."""
    theirs = {p.stem: _taken(p) for p in stage.rglob("*.json")}
    files = [f for f in sorted((cfg.data / "machines").glob("*.json")) if _taken(f) > theirs.get(f.stem, "")]
    behind = (cfg.data / "projects.yaml").exists() and Catalogue.load(stage).merge(Catalogue.load(cfg.data)) > 0
    return files, behind


def refresh(spec: str) -> str | None:
    """Ask an SSH peer to rescan itself first (best effort). Returns an error, or None."""
    if is_local(spec):
        return None
    host, _ = split(spec)
    try:
        result = subprocess.run(["ssh", *SSH_OPTS, host, 'PATH="$HOME/.local/bin:$PATH" delta scan -q'],
                                capture_output=True, text=True, timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return str(exc)
    return (result.stderr.strip().splitlines() or ["rescan failed"])[-1] if result.returncode else None


def log(cfg: Config, results: list[tuple[str, str]]) -> None:
    """Append to ~/.cache/delta/sync.log (scheduled runs have no console). Keeps the last 500 lines."""
    from datetime import datetime

    path = cfg.cache / "sync.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().isoformat(timespec="seconds")
    old = path.read_text(encoding="utf-8").splitlines(keepends=True)[-500:] if path.exists() else []
    path.write_text("".join(old + [f"{stamp} {peer} {outcome}\n" for peer, outcome in results]), encoding="utf-8")


def sync(cfg: Config, rescan_peers: bool = False) -> list[tuple[str, str]]:
    """Exchange with every peer. Returns (peer, outcome) pairs; unreachable peers are reported, not fatal.

    With rescan_peers, each SSH peer first rescans itself so its own snapshot is current."""
    results = []
    for spec in cfg.peers:
        if rescan_peers and (problem := refresh(spec)):
            results.append((spec, f"note: could not rescan the peer ({problem})"))
        stage = cfg.cache / "peers" / slug(spec)
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        try:
            download(spec, stage)
            snaps, entries = merge(cfg, stage)
            files, catalogue = outgoing(cfg, stage)
            upload(spec, cfg.data, files, catalogue)
            results.append((spec, (f"ok: received {snaps} snapshots and {entries} catalogue edits, "
                                  f"sent {len(files)} snapshots{' and the catalogue' if catalogue else ''}")))
        except PeerError as exc:
            results.append((spec, f"failed: {exc}"))
    return results
