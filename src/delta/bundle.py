"""The sync bundle: what one machine sends another over the restricted SSH endpoint.

On the wire: base64(gzip(JSON)), one line. The JSON is
    {"schema": 1, "from": "<machine>", "catalogue": "<projects.yaml text>", "machines": {"<name>": {snapshot}}}

Since 0.15 a peer that knows the hub is 0.15 or newer also sends "have" ({machine: taken_at} for every
snapshot it holds) and "catalogue_sig" (catalogue_signature of its catalogue), and leaves out what the
hub already has; the hub then answers with only what the peer lacks, plus its own "have" and
"catalogue_sig". Older peers send neither and get the old answer.

Both sides treat what they receive as hostile: sizes are capped before and after decompression, the
catalogue is read with a YAML loader that allows only plain data (no tags, no aliases), every catalogue
field and snapshot is type-checked, machine names must be short slugs, and timestamps may not be in the
future (a future stamp would win every later merge). Anything wrong rejects the whole bundle.
"""
from __future__ import annotations

import base64
import binascii
import gzip
import hashlib
import json
import re
import zlib
from datetime import UTC, datetime, timedelta

import yaml

SCHEMA = 1
MAX_WIRE = 12 * 1024 * 1024  # base64 text: 8 MB of gzip, plus base64's third
MAX_RAW = 32 * 1024 * 1024  # JSON after decompression
MAX_CATALOGUE = 4 * 1024 * 1024
MAX_SNAPSHOT = 8 * 1024 * 1024
MAX_MACHINES = 64
MAX_ENTRIES = 5000
MAX_CHECKOUTS = 5000
MAX_THREADS = 50000
FUTURE_SLACK = timedelta(hours=1)  # clock skew allowed between machines

MACHINE = re.compile(r"^[a-z0-9-]{1,32}$")
PROJECT_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,99}$")
TEXT_FIELDS = {"id": 100, "name": 500, "status": 20, "description": 10_000, "successor": 100,
               "notes": 200_000, "created": 40, "updated": 40}
LIST_FIELDS = {"tags": (200, 100), "remotes": (200, 2000), "folders": (200, 2000), "links": (500, 4000),
               "t3_projects": (200, 500)}
STATUSES = ("idea", "active", "paused", "done", "deprecated", "archived")


class BundleError(ValueError):
    """The input is not a valid bundle. The message is safe to log (no input echoed)."""


class _PlainLoader(yaml.SafeLoader):
    """safe_load without anchors/aliases (no expansion bombs); tags beyond plain YAML already fail."""

    def compose_node(self, parent, index):
        if self.check_event(yaml.events.AliasEvent):
            raise BundleError("catalogue uses YAML aliases")
        event = self.peek_event()
        if getattr(event, "anchor", None):
            raise BundleError("catalogue uses YAML anchors")
        return super().compose_node(parent, index)


def encode(data: dict) -> bytes:
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.b64encode(gzip.compress(raw, compresslevel=6)) + b"\n"


def decode(wire: bytes) -> dict:
    if len(wire) > MAX_WIRE:
        raise BundleError("bundle too large")
    try:
        packed = base64.b64decode(b"".join(wire.split()), validate=True)
    except (binascii.Error, ValueError):
        raise BundleError("bundle is not base64") from None
    inflater = zlib.decompressobj(16 + zlib.MAX_WBITS)  # gzip framing
    try:
        raw = inflater.decompress(packed, MAX_RAW + 1)
    except zlib.error:
        raise BundleError("bundle is not gzip") from None
    if len(raw) > MAX_RAW or inflater.unconsumed_tail:
        raise BundleError("bundle too large once decompressed")
    if not inflater.eof:
        raise BundleError("bundle is truncated")
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        raise BundleError("bundle is not JSON") from None
    return validate(data)


def _iso(value, what: str, now: datetime) -> str:
    if not isinstance(value, str) or len(value) > 40:
        raise BundleError(f"{what} is not a timestamp")
    try:
        when = datetime.fromisoformat(value)
    except ValueError:
        raise BundleError(f"{what} is not a timestamp") from None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    if when > now + FUTURE_SLACK:
        raise BundleError(f"{what} is in the future")
    return value


def check_machine(name) -> str:
    if not isinstance(name, str) or not MACHINE.match(name):
        raise BundleError("bad machine name")
    return name


def parse_catalogue(text: str) -> list[dict]:
    """The catalogue's entries as plain dicts, checked field by field."""
    if not isinstance(text, str) or len(text.encode("utf-8")) > MAX_CATALOGUE:
        raise BundleError("catalogue too large")
    if not text.strip():
        return []
    try:
        raw = yaml.load(text, Loader=_PlainLoader)
    except BundleError:
        raise
    except (yaml.YAMLError, RecursionError):
        raise BundleError("catalogue is not plain YAML") from None
    if raw is None:
        return []
    if not isinstance(raw, dict) or set(raw) - {"projects"}:
        raise BundleError("catalogue has unexpected keys")
    items = raw.get("projects") or []
    if not isinstance(items, list) or len(items) > MAX_ENTRIES:
        raise BundleError("catalogue projects is not a list")
    now, seen = datetime.now(UTC), set()
    for item in items:
        _check_entry(item, now)
        if item["id"] in seen:
            raise BundleError("catalogue repeats a project id")
        seen.add(item["id"])
    return items


def _check_entry(item, now: datetime) -> None:
    if not isinstance(item, dict):
        raise BundleError("catalogue entry is not a mapping")
    unknown = set(item) - set(TEXT_FIELDS) - set(LIST_FIELDS) - {"private", "stamps"}
    if unknown:
        raise BundleError("catalogue entry has unknown fields")
    if not isinstance(item.get("id"), str) or not PROJECT_ID.match(item["id"]):
        raise BundleError("catalogue entry has a bad id")
    for key, limit in TEXT_FIELDS.items():
        if key in item and (not isinstance(item[key], str) or len(item[key]) > limit):
            raise BundleError(f"catalogue field {key} is not text or too long")
    if "status" in item and item["status"] not in STATUSES:
        raise BundleError("catalogue entry has an unknown status")
    if item.get("successor") and not PROJECT_ID.match(item["successor"]):
        raise BundleError("catalogue entry has a bad successor")
    for key, (count, limit) in LIST_FIELDS.items():
        if key in item:
            value = item[key]
            if (not isinstance(value, list) or len(value) > count
                    or any(not isinstance(v, str) or len(v) > limit for v in value)):
                raise BundleError(f"catalogue field {key} is not a short list of text")
    if "private" in item and not isinstance(item["private"], bool):
        raise BundleError("catalogue field private is not true/false")
    if item.get("updated"):
        _iso(item["updated"], "catalogue updated", now)
    stamps = item.get("stamps", {})
    if not isinstance(stamps, dict) or len(stamps) > 32:
        raise BundleError("catalogue stamps is not a mapping")
    for key, value in stamps.items():
        if key not in TEXT_FIELDS and key not in LIST_FIELDS and key != "private":
            raise BundleError("catalogue stamps name an unknown field")
        _iso(value, "catalogue stamp", now)


SIG = re.compile(r"^[0-9a-f]{64}$")


def catalogue_signature(text: str) -> str:
    """The same for two catalogues with the same entries, however they are written or ordered."""
    entries = sorted(parse_catalogue(text), key=lambda e: e["id"])
    return hashlib.sha256(json.dumps(entries, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def check_have(have) -> dict:
    if not isinstance(have, dict) or len(have) > MAX_MACHINES:
        raise BundleError("bundle have is not a mapping")
    now = datetime.now(UTC)
    for name, when in have.items():
        check_machine(name)
        if when:
            _iso(when, "have taken_at", now)
    return have


def check_snapshot(name: str, snap, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    if not isinstance(snap, dict):
        raise BundleError("snapshot is not a mapping")
    if snap.get("machine") != name:
        raise BundleError("snapshot machine does not match its name")
    _iso(snap.get("taken_at"), "snapshot taken_at", now)
    checkouts, threads = snap.get("checkouts", []), snap.get("threads", [])
    if not isinstance(checkouts, list) or len(checkouts) > MAX_CHECKOUTS:
        raise BundleError("snapshot checkouts is not a list")
    if not isinstance(threads, list) or len(threads) > MAX_THREADS:
        raise BundleError("snapshot threads is not a list")
    for c in checkouts:
        if not isinstance(c, dict) or not isinstance(c.get("path"), str) or not isinstance(c.get("name", ""), str):
            raise BundleError("snapshot checkout has no path")
        if not isinstance(c.get("remotes") or {}, dict):
            raise BundleError("snapshot checkout remotes is not a mapping")
    if any(not isinstance(t, dict) for t in threads):
        raise BundleError("snapshot thread is not a mapping")
    for key in ("remote_info",):
        if not isinstance(snap.get(key) or {}, dict):
            raise BundleError(f"snapshot {key} is not a mapping")
    if not isinstance(snap.get("accounts") or [], list):
        raise BundleError("snapshot accounts is not a list")
    if len(json.dumps(snap, ensure_ascii=False).encode("utf-8")) > MAX_SNAPSHOT:
        raise BundleError("snapshot too large")
    return snap


def validate(data) -> dict:
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise BundleError("not a delta bundle")
    if set(data) - {"schema", "from", "catalogue", "machines", "hub", "version", "stats", "have", "catalogue_sig"}:
        raise BundleError("bundle has unexpected keys")
    if "have" in data:
        check_have(data["have"])
    if "catalogue_sig" in data and not (isinstance(data["catalogue_sig"], str) and SIG.match(data["catalogue_sig"])):
        raise BundleError("bundle catalogue_sig is not a signature")
    check_machine(data.get("from") or data.get("hub"))
    parse_catalogue(data.get("catalogue", ""))
    machines = data.get("machines", {})
    if not isinstance(machines, dict) or len(machines) > MAX_MACHINES:
        raise BundleError("bundle machines is not a mapping")
    now = datetime.now(UTC)
    for name, snap in machines.items():
        check_snapshot(check_machine(name), snap, now)
    return data
