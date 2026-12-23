"""Projects: catalogue entries (projects.yaml) merged with checkouts from every machine."""
from __future__ import annotations

import difflib
import os
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import date
from pathlib import Path

import yaml

from delta.gitstate import remote_key, unpushed
from delta.remotes import describe, merge_info

STATUSES = ("idea", "active", "paused", "done", "deprecated", "archived")
HIDDEN = ("done", "deprecated", "archived")
QUIET_FLAGS = {"stash", "no remote"}  # shown, but not "needs attention"
AT_RISK_HOURS = 24  # uncommitted/unpushed work older than this is "at risk": it exists on one machine only


@dataclass
class Entry:
    id: str
    name: str = ""
    status: str = "active"
    description: str = ""
    tags: list[str] = field(default_factory=list)
    private: bool = False
    remotes: list[str] = field(default_factory=list)
    folders: list[str] = field(default_factory=list)
    successor: str = ""
    notes: str = ""
    links: list[str] = field(default_factory=list)
    t3_projects: list[str] = field(default_factory=list)
    created: str = field(default_factory=lambda: date.today().isoformat())
    updated: str = ""
    stamps: dict[str, str] = field(default_factory=dict)  # field -> when it was last edited (UTC ISO)

    def touch(self) -> None:
        """Mark as edited now; sync keeps the newest edit of each entry."""
        from datetime import UTC, datetime
        self.updated = datetime.now(UTC).isoformat(timespec="seconds")

    def to_yaml(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v not in ("", [], False, {}) or k in ("id", "status")}

    def stamp(self, name: str) -> str:
        """When this field was last edited. Entries from before per-field stamps count every field as
        edited at `updated`; in a stamped entry, a field without a stamp predates stamping."""
        return self.stamps.get(name) or ("" if self.stamps else self.updated)


# Fields that sync merges one by one: the newest edit of each field wins, and notes keep both sides' lines.
EDITABLE = ("name", "status", "description", "tags", "private", "remotes", "folders", "successor", "notes",
            "links", "t3_projects")


def _now() -> str:
    from datetime import UTC, datetime
    return datetime.now(UTC).isoformat(timespec="seconds")


def _signature(path: Path) -> tuple[int, int] | None:
    try:
        st = os.stat(path)
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def merge_notes(mine: str, theirs: str, theirs_wins: bool) -> str:
    """Never drop a note line: keep the superset, else the newer text plus the other side's missing lines."""
    a, b = mine.splitlines(), theirs.splitlines()
    if set(b) <= set(a):
        return mine
    if set(a) <= set(b):
        return theirs
    winner, loser = (b, a) if theirs_wins else (a, b)
    seen = set(winner)
    return "\n".join(winner + [line for line in loser if line not in seen])


class Catalogue:
    def __init__(self, path: Path, entries: list[Entry] | None = None):
        self.path, self.entries = path, entries or []

    @classmethod
    def load(cls, data_dir: Path) -> Catalogue:
        path = data_dir / "projects.yaml"
        text = path.read_text(encoding="utf-8") if path.exists() else ""
        catalogue = cls.parse(text, path)
        catalogue._disk = _signature(path)
        return catalogue

    @classmethod
    def parse(cls, text: str, path: Path = Path("projects.yaml")) -> Catalogue:
        raw = yaml.safe_load(text) or {} if text else {}
        fields = Entry.__dataclass_fields__
        entries = [Entry(**{k: v for k, v in item.items() if k in fields}) for item in raw.get("projects") or []]
        catalogue = cls(path, entries)
        catalogue._remember()
        return catalogue

    def dump(self) -> str:
        body = {"projects": [e.to_yaml() for e in sorted(self.entries, key=lambda e: e.id)]}
        return yaml.safe_dump(body, sort_keys=False, allow_unicode=True)

    def _remember(self) -> None:
        self._loaded = {e.id: ({f: getattr(e, f) for f in EDITABLE}, dict(e.stamps)) for e in self.entries}

    def _stamp_edits(self) -> None:
        """Stamp fields edited here since load (a merge brings its own stamps, so those aren't restamped)."""
        now = None
        for e in self.entries:
            values, stamps = getattr(self, "_loaded", {}).get(e.id, (None, None))
            if values is None:
                continue
            for f in EDITABLE:
                if getattr(e, f) != values[f] and e.stamps.get(f) == stamps.get(f):
                    now = now or _now()
                    e.stamps[f] = now
                    e.updated = max(e.updated, now)

    def save(self) -> None:
        """Write under the data folder's lock. If another writer (a sync, the hub endpoint, another
        window) changed the file since it was loaded, their edits are merged in first, not lost."""
        from delta.store import ShareLock, write_atomic

        self._stamp_edits()
        with ShareLock(self.path.parent):
            if getattr(self, "_disk", None) is not None and _signature(self.path) != self._disk:
                self.merge(Catalogue.load(self.path.parent))
            write_atomic(self.path, self.dump())
            self._disk = _signature(self.path)
        self._remember()

    def merge(self, other: Catalogue) -> int:
        """Fold in another copy field by field: the newest edit of each field wins, notes keep every line.
        The result doesn't depend on merge order. Returns how many entries changed here."""
        mine, changed = {e.id: e for e in self.entries}, 0
        for theirs in other.entries:
            here = mine.get(theirs.id)
            if here is None:
                self.entries.append(theirs)
                changed += 1
                continue
            before = (here.to_yaml(), here.updated)
            for f in EDITABLE:
                hv, tv = getattr(here, f), getattr(theirs, f)
                hs, ts = here.stamp(f), theirs.stamp(f)
                theirs_wins = (ts, repr(tv)) > (hs, repr(hv))
                if f == "notes" and hv != tv:
                    here.notes = merge_notes(hv, tv, theirs_wins)
                elif theirs_wins and hv != tv:
                    setattr(here, f, tv)
                if ts > hs:
                    here.stamps[f] = ts
            here.updated = max(here.updated, theirs.updated)
            if (here.to_yaml(), here.updated) != before:
                changed += 1
        return changed

    def get(self, project_id: str) -> Entry | None:
        return next((e for e in self.entries if e.id == project_id), None)


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "project"


def checkout_keys(checkout: dict) -> list[str]:
    keys = sorted({k for url in (checkout.get("remotes") or {}).values() if (k := remote_key(url))})
    return keys or ["name:" + checkout["name"].lower()]


@dataclass
class Project:
    id: str
    entry: Entry | None
    checkouts: list[tuple[str, dict]] = field(default_factory=list)
    threads: list[dict] = field(default_factory=list)
    keys: list[str] = field(default_factory=list)
    remotes: list[dict] = field(default_factory=list)

    @property
    def name(self) -> str:
        if self.entry and self.entry.name:
            return self.entry.name
        return self.checkouts[0][1]["name"] if self.checkouts else self.id

    @property
    def status(self) -> str:
        return self.entry.status if self.entry else ""

    @property
    def private(self) -> bool:
        return bool(self.entry and self.entry.private) or any(c.get("private") for _, c in self.checkouts)

    @property
    def machines(self) -> list[str]:
        return sorted({m for m, _ in self.checkouts})

    @property
    def last_activity(self) -> int:
        times = [c.get("last_commit") or 0 for _, c in self.checkouts]
        times += [iso_epoch(t.get("updated_at", "")) for t in self.threads]
        return max(times, default=0)

    def flags(self) -> list[str]:
        out = []
        cs = [c for _, c in self.checkouts]
        if any(c.get("changed") or c.get("untracked") for c in cs):
            out.append("dirty")
        if any(unpushed(c) for c in cs):
            out.append("unpushed")
        if any(c.get("behind") for c in cs):
            out.append("behind")
        if any(c.get("stashes") for c in cs):
            out.append("stash")
        if any(c.get("error") for c in cs):
            out.append("error")
        if any(c.get("git") for c in cs) and not any(r["kind"] != "machine" for r in self.remotes):
            out.append("no remote")
        if len({(c.get("branch"), c.get("head")) for c in cs if c.get("git") and c.get("head")}) > 1:
            out.append("desync")
        return out

    def at_risk(self, hours: int = AT_RISK_HOURS) -> list[tuple[str, dict]]:
        """Copies whose uncommitted or unpushed work has sat for more than `hours` (it exists only there)."""
        limit = time.time() - hours * 3600
        return [(m, c) for m, c in self.checkouts if c.get("risk_since") and iso_epoch(c["risk_since"]) < limit]

    def needs_attention(self) -> bool:
        return bool(set(self.flags()) - QUIET_FLAGS)

    def is_stale(self, days: int) -> bool:
        return bool(self.checkouts) and self.last_activity < time.time() - days * 86400

    def summary(self) -> dict:
        e = self.entry
        return {
            "id": self.id, "name": self.name, "status": self.status, "private": self.private,
            "description": e.description if e else "", "tags": e.tags if e else [],
            "successor": e.successor if e else "", "notes": e.notes if e else "",
            "links": e.links if e else [], "keys": self.keys, "machines": self.machines, "remotes": self.remotes,
            "last_activity": self.last_activity, "flags": self.flags(),
            "at_risk": [{"machine": m, "path": c["path"], "since": c["risk_since"]} for m, c in self.at_risk()],
            "checkouts": [{"machine": m, **c} for m, c in self.checkouts], "threads": self.threads,
        }


def entry_for(catalogue: Catalogue, project: Project) -> Entry:
    """The catalogue entry for a project, created (claiming its remotes/folders) if missing."""
    if project.entry:
        return project.entry
    entry = catalogue.get(project.id) or Entry(
        id=project.id, name=project.name if project.name != project.id else "",
        remotes=[k for k in project.keys if not k.startswith("name:")],
        folders=[k[5:] for k in project.keys if k.startswith("name:")])
    if entry not in catalogue.entries:
        catalogue.entries.append(entry)
    return entry


def ago(epoch: float) -> str:
    if not epoch:
        return "-"
    seconds = time.time() - epoch
    for unit, size in (("y", 31536000), ("mo", 2592000), ("d", 86400), ("h", 3600), ("m", 60)):
        if seconds >= size:
            return f"{int(seconds // size)}{unit} ago"
    return "just now"


def iso_epoch(value: str) -> int:
    try:
        from datetime import datetime
        return int(datetime.fromisoformat(value).timestamp())
    except ValueError:
        return 0


class _Union:
    def __init__(self):
        self.parent: dict[str, str] = {}

    def find(self, key: str) -> str:
        self.parent.setdefault(key, key)
        while self.parent[key] != key:
            self.parent[key] = self.parent[self.parent[key]]
            key = self.parent[key]
        return key

    def union(self, keys: list[str]) -> None:
        for other in keys[1:]:
            self.parent[self.find(other)] = self.find(keys[0])


def build(catalogue: Catalogue, machines: dict[str, dict], accounts: list[str] = ()) -> list[Project]:
    """Group checkouts sharing a remote (or, without remotes, a folder name) into projects."""
    uf = _Union()
    rows: list[tuple[str, dict, list[str]]] = []
    for machine, snap in machines.items():
        for checkout in snap.get("checkouts", []):
            keys = checkout_keys(checkout)
            uf.union(keys)
            rows.append((machine, checkout, keys))
    _join_by_repo_name(uf, rows)
    for entry in catalogue.entries:
        claims = [r.lower() for r in entry.remotes] + ["name:" + f.lower() for f in entry.folders]
        uf.union(["entry:" + entry.id, *claims])

    groups: dict[str, Project] = {}
    for machine, checkout, keys in rows:
        project = groups.setdefault(uf.find(keys[0]), Project(id="", entry=None))
        project.checkouts.append((machine, checkout))
        project.keys = sorted(set(project.keys) | set(keys))
    for entry in catalogue.entries:
        project = groups.setdefault(uf.find("entry:" + entry.id), Project(id=entry.id, entry=entry))
        if project.entry is None:
            project.entry, project.id = entry, entry.id

    taken = {e.id for e in catalogue.entries}
    for project in groups.values():
        if not project.id:
            project.id = _free_id(project, taken)
            taken.add(project.id)
        project.checkouts.sort(key=lambda mc: -(mc[1].get("last_commit") or 0))
    info = merge_info(machines)
    mine = {a.lower() for a in accounts} | {a for s in machines.values() for a in s.get("accounts") or []}
    for project in groups.values():
        project.remotes = describe(project.checkouts, info, mine)

    by_path = {(m, os.path.normcase(os.path.abspath(c["path"]))): p for p in groups.values() for m, c in p.checkouts}
    by_t3 = {t.lower(): p for p in groups.values() if p.entry for t in p.entry.t3_projects}
    for machine, snap in machines.items():
        for thread in snap.get("threads", []):
            target = by_t3.get((thread.get("t3_project") or "").lower()) or _owner(machine, thread.get("path", ""), by_path)
            if target:
                target.threads.append({"machine": machine, **thread})
    return sorted(groups.values(), key=lambda p: -p.last_activity)


def _base(key: str) -> str:
    return slug(key.removeprefix("name:").split("/")[-1].removesuffix(".git"))


def _join_by_repo_name(uf: _Union, rows: list[tuple[str, dict, list[str]]]) -> None:
    """A copy with no remote (a T3 workspace, a local clone) joins the one project whose remote
    has the same repo name. Two remotes of that name (forks) is ambiguous: leave it alone."""
    remote_groups: dict[str, set[str]] = {}
    for _, _, keys in rows:
        for key in keys:
            if not key.startswith("name:"):
                remote_groups.setdefault(_base(key), set()).add(uf.find(key))
    for _, _, keys in rows:
        if keys[0].startswith("name:"):
            groups = {uf.find(k) for k in remote_groups.get(_base(keys[0]), ())}
            if len(groups) == 1:
                uf.union([groups.pop(), keys[0]])


def _free_id(project: Project, taken: set[str]) -> str:
    key = project.keys[0] if project.keys else project.name
    parts = key.removeprefix("name:").split("/")
    for candidate in (slug(parts[-1]), slug("-".join(parts[-2:]))):
        if candidate not in taken:
            return candidate
    n = 2
    while f"{slug(parts[-1])}-{n}" in taken:
        n += 1
    return f"{slug(parts[-1])}-{n}"


def _owner(machine: str, path: str, by_path: dict) -> Project | None:
    """The project whose checkout on this machine contains path (deepest match)."""
    current = os.path.normcase(os.path.abspath(path)) if path else ""
    while current:
        if (machine, current) in by_path:
            return by_path[(machine, current)]
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent
    return None


def find(projects: list[Project], query: str) -> Project:
    q = query.lower()
    for match in (lambda p: p.id == q, lambda p: p.name.lower() == q, lambda p: p.id.startswith(q)):
        hits = [p for p in projects if match(p)]
        if len(hits) == 1:
            return hits[0]
    names = [p.id for p in projects]
    hint = difflib.get_close_matches(q, names, n=3)
    raise LookupError(f"No single project matches '{query}'." + (f" Did you mean: {', '.join(hint)}?" if hint else ""))


def similar(projects: list[Project], name: str) -> list[str]:
    """Existing projects whose id or name resembles a new idea's name."""
    target = slug(name)
    out = []
    for p in projects:
        for candidate in {p.id, slug(p.name)}:
            if (difflib.SequenceMatcher(None, target, candidate).ratio() >= 0.75
                    or (len(target) > 3 and (target in candidate or candidate in target))):
                out.append(p.id)
                break
    return out
