"""The restricted SSH endpoint a hub offers its peers. It replaces sftp/shell access for Delta keys.

A hub authorizes each peer's Delta key with a forced command, so the key can run nothing else:

    restrict,command="<python> -I -m delta.endpoint --share <dir> --hub <name> --peer <name>" ssh-ed25519 ... delta@<peer>

The client's requested command arrives in SSH_ORIGINAL_COMMAND and must be exactly one of:

    version    print the endpoint version
    pull       send the hub's catalogue and machine snapshots
    exchange   read the peer's bundle on stdin, merge it in, send back what the peer lacks

Anything else is refused and logged. The endpoint
- runs only under an isolated interpreter (`python -I`: no cwd, user site or PYTHON* variables) and
  drops every environment variable except the two it reads;
- writes only inside the share: machines/<name>.json, projects.yaml, and .endpoint/ (log, rate counter),
  each atomically and under the share lock; it never deletes and never overwrites the hub's own snapshot;
- caps input before and after decompression, validates every field (see delta.bundle), and re-applies the
  fleet exclusions, so excluded checkouts never land on the hub;
- allows each peer key 6 pulls/exchanges and 30 requests a minute.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from delta import __version__
from delta.bundle import (
    MACHINE,
    MAX_WIRE,
    SCHEMA,
    BundleError,
    catalogue_signature,
    check_snapshot,
    decode,
    encode,
)
from delta.config import Config
from delta.projects import Catalogue
from delta.store import LockTimeout, ShareLock, write_atomic

COMMANDS = ("version", "pull", "exchange")
DATA_PER_MINUTE = 6
ALL_PER_MINUTE = 30
LOG_LINES = 1000
MAX_MACHINE_FILES = 64

EXIT_OK, EXIT_REFUSED, EXIT_BAD_INPUT, EXIT_BUSY = 0, 1, 2, 3


class Refused(Exception):
    def __init__(self, code: int, reason: str):
        super().__init__(reason)
        self.code, self.reason = code, reason


def _clean(text: str, limit: int = 100) -> str:
    """Printable ASCII only, for the log: a refused command is attacker-chosen text."""
    return re.sub(r"[^\x20-\x7e]", "?", text[:limit]).replace('"', "'")


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Endpoint:
    def __init__(self, share: Path, hub: str, peer: str, client: str = ""):
        self.share, self.hub, self.peer = share, hub, peer
        self.client = re.sub(r"[^0-9a-fA-F.: ]", "", client)[:80]
        self.state = share / ".endpoint"
        self.excluder = Config()  # the built-in exclusions (fleet vault); the hub user's config is not read

    # --- bookkeeping -------------------------------------------------------------------------------
    def log(self, command: str, result: str, size_in: int = 0, size_out: int = 0) -> None:
        line = (f'{_now()} peer={self.peer} client="{self.client}" cmd="{_clean(command)}" '
                f"in={size_in} out={size_out} {result}\n")
        path = self.state / "endpoint.log"
        try:
            old = path.read_text(encoding="utf-8").splitlines(keepends=True)[-(LOG_LINES - 1):]
        except OSError:
            old = []
        write_atomic(path, "".join(old) + line)

    def admit(self, data: bool) -> None:
        """Count this request; refuse it when the peer is over its per-minute allowance."""
        path, now = self.state / "rate.json", time.time()
        try:
            rates = json.loads(path.read_text(encoding="utf-8"))
            rates = rates if isinstance(rates, dict) else {}
        except (OSError, ValueError):
            rates = {}
        mine = rates.get(self.peer) if isinstance(rates.get(self.peer), dict) else {}
        recent = {k: [t for t in mine.get(k, []) if isinstance(t, (int, float)) and now - t < 60]
                  for k in ("all", "data")}
        if len(recent["all"]) >= ALL_PER_MINUTE:
            raise Refused(EXIT_BUSY, "rate limited (silent)")
        recent["all"].append(now)
        over = data and len(recent["data"]) >= DATA_PER_MINUTE
        if data and not over:
            recent["data"].append(now)
        rates = {p: v for p, v in rates.items() if isinstance(v, dict) and MACHINE.match(str(p))}
        rates[self.peer] = recent
        write_atomic(path, json.dumps(rates))
        if over:
            raise Refused(EXIT_BUSY, "rate limited")

    # --- data --------------------------------------------------------------------------------------
    def _snapshots(self) -> dict[str, dict]:
        out = {}
        for path in sorted((self.share / "machines").glob("*.json")):
            name = path.stem
            if not MACHINE.match(name):
                continue
            try:
                snap = check_snapshot(name, json.loads(path.read_text(encoding="utf-8")))
            except (OSError, ValueError):
                continue  # BundleError is a ValueError: an unreadable or invalid file is not served
            out[name] = self._without_excluded(snap)
        return out

    def _without_excluded(self, snap: dict) -> dict:
        checkouts = [c for c in snap.get("checkouts", []) if not self.excluder.is_excluded_checkout(c)]
        threads = [t for t in snap.get("threads", []) if not self.excluder.is_excluded(t.get("path") or "")]
        return {**snap, "checkouts": checkouts, "threads": threads}

    def _catalogue_text(self) -> str:
        path = self.share / "projects.yaml"
        return path.read_text(encoding="utf-8") if path.exists() else ""

    def take(self, incoming: dict) -> tuple[int, int]:
        """Fold a validated bundle into the share. Returns (snapshots taken, catalogue entries changed)."""
        machines = self.share / "machines"
        existing = {p.stem for p in machines.glob("*.json")} if machines.is_dir() else set()
        taken = 0
        for name, snap in incoming.get("machines", {}).items():
            if name == self.hub:
                continue  # the hub's own snapshot is written only by the hub
            target = machines / f"{name}.json"
            try:
                mine = json.loads(target.read_text(encoding="utf-8")).get("taken_at", "")
            except (OSError, ValueError, AttributeError):
                mine = ""
            if snap.get("taken_at", "") <= mine:
                continue
            if name not in existing and len(existing) >= MAX_MACHINE_FILES:
                raise Refused(EXIT_BAD_INPUT, "too many machines")
            body = json.dumps(self._without_excluded(snap), indent=1, ensure_ascii=False)
            write_atomic(target, body)
            existing.add(name)
            taken += 1
        entries = 0
        if incoming.get("catalogue", "").strip():
            hub = Catalogue.load(self.share)
            entries = hub.merge(Catalogue.parse(incoming["catalogue"]))
            if entries:
                hub.save()
        return taken, entries

    def reply(self, incoming: dict, stats: dict) -> dict:
        """What the peer lacks. A 0.15+ peer says what it has ("have"); older ones get the old answer."""
        theirs = {n: w for n, w in (incoming.get("have") or {}).items() if isinstance(w, str)}
        for n, s in incoming.get("machines", {}).items():
            theirs[n] = max(theirs.get(n, ""), s.get("taken_at", ""))
        snapshots = self._snapshots()
        machines = {n: s for n, s in snapshots.items() if s.get("taken_at", "") > theirs.get(n, "")}
        text = self._catalogue_text()
        out = {"schema": SCHEMA, "hub": self.hub, "version": __version__, "catalogue": text,
               "machines": machines, "stats": stats}
        if "have" in incoming:
            sig = catalogue_signature(text)
            out["have"] = {n: s.get("taken_at", "") for n, s in snapshots.items()}
            out["catalogue_sig"] = sig
            if incoming.get("catalogue_sig") == sig:
                out["catalogue"] = ""  # the peer has the same entries
        return out

    # --- one request -------------------------------------------------------------------------------
    def serve(self, command: str, stdin, stdout) -> int:
        command = command or ""
        verb = command.strip()
        try:
            with ShareLock(self.share, wait=20):
                self.admit(data=verb in ("pull", "exchange"))
            if verb not in COMMANDS:
                raise Refused(EXIT_REFUSED, "refused: not an allowed command")
            if verb == "version":
                out = f"delta-endpoint {__version__} hub={self.hub}\n".encode()
                stdout.write(out)
                self._log_locked(command, "ok", 0, len(out))
                return EXIT_OK
            wire = b""
            incoming: dict = {"schema": SCHEMA, "machines": {}, "catalogue": ""}
            if verb == "exchange":
                wire = stdin.read(MAX_WIRE + 1)
                incoming = decode(wire)
                if incoming.get("from") != self.peer:
                    raise Refused(EXIT_BAD_INPUT, "rejected: bundle is not from this key's machine")
            with ShareLock(self.share, wait=20):
                stats = dict(zip(("took_snapshots", "took_entries"), self.take(incoming), strict=True)) \
                    if verb == "exchange" else {}
                body = encode(self.reply(incoming, stats))
            stdout.write(body)
            detail = f"took={stats['took_snapshots']}/{stats['took_entries']}" if stats else ""
            self._log_locked(command, f"ok {detail}".strip(), len(wire), len(body))
            return EXIT_OK
        except Refused as exc:
            if exc.reason != "rate limited (silent)":
                self._log_locked(command, exc.reason)
                sys.stderr.write(f"delta-endpoint: {exc.reason}\n")
            return exc.code
        except BundleError as exc:
            self._log_locked(command, f"rejected: {exc}", len(locals().get("wire") or b""))
            sys.stderr.write(f"delta-endpoint: rejected: {exc}\n")
            return EXIT_BAD_INPUT
        except LockTimeout:
            sys.stderr.write("delta-endpoint: busy, try again\n")
            return EXIT_BUSY

    def _log_locked(self, command: str, result: str, size_in: int = 0, size_out: int = 0) -> None:
        try:
            with ShareLock(self.share, wait=10):
                self.log(command, result, size_in, size_out)
        except (LockTimeout, OSError):
            pass


def _arg(argv: list[str], name: str) -> str:
    if argv.count(name) != 1 or argv.index(name) + 1 >= len(argv):
        raise SystemExit(f"delta-endpoint: {name} is required once")
    return argv[argv.index(name) + 1]


def main(argv: list[str] | None = None) -> int:
    command = os.environ.get("SSH_ORIGINAL_COMMAND", "")
    client = os.environ.get("SSH_CLIENT", "")
    os.environ.clear()  # nothing else from the session's environment is used
    if not sys.flags.isolated:
        sys.stderr.write("delta-endpoint: run it as `python -I -m delta.endpoint` (isolated)\n")
        return EXIT_REFUSED
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 6:
        sys.stderr.write("delta-endpoint: usage: --share <dir> --hub <name> --peer <name>\n")
        return EXIT_REFUSED
    share, hub, peer = Path(_arg(args, "--share")), _arg(args, "--hub"), _arg(args, "--peer")
    if not share.is_absolute() or not share.is_dir() or not MACHINE.match(hub) or not MACHINE.match(peer):
        sys.stderr.write("delta-endpoint: misconfigured (share must be an existing absolute folder)\n")
        return EXIT_REFUSED
    return Endpoint(share, hub, peer, client).serve(command, sys.stdin.buffer, sys.stdout.buffer)


if __name__ == "__main__":
    raise SystemExit(main())
