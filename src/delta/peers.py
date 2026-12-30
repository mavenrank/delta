"""Peer sync over SSH/SFTP (e.g. across Tailscale) or a plain folder.

Each peer holds the same layout: <data_dir>/machines/*.json and <data_dir>/projects.yaml.
A sync downloads the peer's files, keeps the newest snapshot per machine and the newest edit of
each catalogue entry, then uploads the merged result. Peers relay for each other, so a laptop that
syncs only with a hub still sees every other laptop.

Peer specs:
- "endpoint:user@host": the restricted endpoint (delta.endpoint) behind a forced-command Delta key
  (~/.ssh/delta_ed25519). One SSH session per sync, nothing else can run with that key. Preferred.
- "user@host" (data in ~/.local/share/delta there) or "user@host:relative/or/abs/dir": sftp with the
  user's normal SSH setup (older; being retired).
- a local/mounted folder path.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from delta.config import Config, expand
from delta.projects import Catalogue, slug
from delta.store import ShareLock

REMOTE_DEFAULT = ".local/share/delta"
SSH_OPTS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=5"]


class PeerError(RuntimeError):
    pass


ENDPOINT = "endpoint:"


def is_endpoint(spec: str) -> bool:
    return spec.startswith(ENDPOINT)


def ssh_command(cfg: Config, host: str, command: str) -> list[str]:
    """ssh with the Delta key only: no user ssh config (-F none), no agent, no forwarding, no tty."""
    return ["ssh", "-F", "none", "-i", str(expand(cfg.ssh_key)), "-o", "IdentitiesOnly=yes",
            "-o", "IdentityAgent=none", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
            "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3", "-o", "RequestTTY=no",
            "-o", "ClearAllForwardings=yes", "-o", "ForwardAgent=no", "-o", "ForwardX11=no",
            "-o", "PermitLocalCommand=no", "-o", "LogLevel=ERROR", "-T", host, command]


def call_endpoint(cfg: Config, spec: str, command: str, payload: bytes = b"") -> bytes:
    host = spec.removeprefix(ENDPOINT)
    if not re.match(r"^[A-Za-z0-9._-]+@[A-Za-z0-9._-]+$", host):
        raise PeerError(f"bad endpoint peer {spec!r} (use endpoint:user@host)")
    if not expand(cfg.ssh_key).exists():
        raise PeerError(f"no Delta key at {cfg.ssh_key} (run: delta keygen)")
    try:
        result = subprocess.run(ssh_command(cfg, host, command), input=payload, capture_output=True,
                                timeout=120, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise PeerError(str(exc)) from exc
    if result.returncode:
        err = result.stderr.decode("utf-8", "replace").strip().splitlines()
        raise PeerError(err[-1] if err else f"ssh exited {result.returncode}")
    return result.stdout


def _bundle_out(cfg: Config) -> tuple[dict, list[str]]:
    """This machine's copy of the shared data, minus anything the hub would reject (reported)."""
    from delta.bundle import BundleError, check_snapshot, parse_catalogue

    skipped, machines = [], {}
    for path in sorted((cfg.data / "machines").glob("*.json")):
        try:
            snap = check_snapshot(path.stem, json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            skipped.append(f"{path.stem}: {exc}")
            continue
        snap = {**snap, "checkouts": [c for c in snap.get("checkouts", []) if not cfg.is_excluded_checkout(c)]}
        machines[path.stem] = snap
    path = cfg.data / "projects.yaml"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    try:
        parse_catalogue(text)
    except BundleError as exc:
        raise PeerError(f"this machine's projects.yaml would be rejected: {exc}") from None
    return {"schema": 1, "from": cfg.machine_name, "catalogue": text, "machines": machines}, skipped


def _peer_state_path(cfg: Config) -> Path:
    return cfg.cache / "peer-state.json"


def _peer_states(cfg: Config) -> dict:
    try:
        data = json.loads(_peer_state_path(cfg).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _knows_have(version: str) -> bool:
    return tuple(int(x) for x in re.findall(r"\d+", version or "")[:3]) >= (0, 15, 0)


def exchange(cfg: Config, spec: str, stage: Path) -> tuple[int, int, int, dict]:
    """One round trip with an endpoint hub. Returns (snapshots received, catalogue edits taken here,
    snapshots sent, the hub's stats).

    With a 0.15+ hub only changes travel: snapshots newer than the hub had at the last exchange, the
    catalogue only when its entries differ, and the hub sends back only what this machine lacks."""
    from delta.bundle import BundleError, catalogue_signature, decode, encode

    out, _skipped = _bundle_out(cfg)
    states = _peer_states(cfg)
    known = states.get(spec) if isinstance(states.get(spec), dict) else {}
    if _knows_have(known.get("version", "")):
        hub_has = known.get("have") or {}
        sig = catalogue_signature(out["catalogue"])
        out["have"] = {n: s.get("taken_at", "") for n, s in out["machines"].items()}
        out["machines"] = {n: s for n, s in out["machines"].items() if s.get("taken_at", "") > hub_has.get(n, "")}
        out["catalogue_sig"] = sig
        if known.get("catalogue_sig") == sig:
            out["catalogue"] = ""
    wire = call_endpoint(cfg, spec, "exchange", encode(out))
    try:
        reply = decode(wire)
    except BundleError as exc:
        raise PeerError(f"the hub's reply was rejected: {exc}") from None
    (stage / "machines").mkdir(parents=True, exist_ok=True)
    for name, snap in reply.get("machines", {}).items():
        snap = {**snap, "checkouts": [c for c in snap.get("checkouts", []) if not cfg.is_excluded_checkout(c)]}
        (stage / "machines" / f"{name}.json").write_text(json.dumps(snap, indent=1, ensure_ascii=False),
                                                         encoding="utf-8")
    if reply.get("catalogue", "").strip():
        (stage / "projects.yaml").write_text(reply["catalogue"], encoding="utf-8")
    snaps, entries = merge(cfg, stage)
    states[spec] = {"version": str(reply.get("version") or "")[:20], "have": reply.get("have") or {},
                    "catalogue_sig": reply.get("catalogue_sig") or ""}
    from delta.store import write_atomic

    write_atomic(_peer_state_path(cfg), json.dumps(states))
    return snaps, entries, len(out["machines"]), reply.get("stats") or {}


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
    with ShareLock(cfg.data):
        return _merge(cfg, stage)


def _merge(cfg: Config, stage: Path) -> tuple[int, int]:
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


def log(cfg: Config, results: list[tuple[str, str]]) -> None:
    """Append to ~/.cache/delta/sync.log (scheduled runs have no console). Keeps the last 500 lines."""
    from datetime import datetime

    path = cfg.cache / "sync.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().isoformat(timespec="seconds")
    old = path.read_text(encoding="utf-8").splitlines(keepends=True)[-500:] if path.exists() else []
    path.write_text("".join(old + [f"{stamp} {peer} {outcome}\n" for peer, outcome in results]), encoding="utf-8")


def sync(cfg: Config) -> list[tuple[str, str]]:
    """Exchange with every peer once. Returns (peer, outcome) pairs; unreachable peers are reported, not fatal.

    Only sftp runs on a peer: each machine shares its own changes, so peers are never asked to rescan."""
    results = []
    for spec in cfg.peers:
        stage = cfg.cache / "peers" / slug(spec)
        shutil.rmtree(stage, ignore_errors=True)
        stage.mkdir(parents=True)
        try:
            if is_endpoint(spec):
                snaps, entries, sent, hub = exchange(cfg, spec, stage)
                results.append((spec, (f"ok: received {snaps} snapshots and {entries} catalogue edits, "
                                      f"sent {sent} snapshots (the hub took {hub.get('took_snapshots', 0)} "
                                      f"and {hub.get('took_entries', 0)} catalogue edits)")))
                continue
            download(spec, stage)
            snaps, entries = merge(cfg, stage)
            files, catalogue = outgoing(cfg, stage)
            upload(spec, cfg.data, files, catalogue)
            results.append((spec, (f"ok: received {snaps} snapshots and {entries} catalogue edits, "
                                  f"sent {len(files)} snapshots{' and the catalogue' if catalogue else ''}")))
        except PeerError as exc:
            results.append((spec, f"failed: {exc}"))
    return results
