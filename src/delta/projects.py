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

    def touch(self) -> None:
        """Mark as edited now; sync keeps the newest edit of each entry."""
        from datetime import UTC, datetime
        self.updated = datetime.now(UTC).isoformat(timespec="seconds")

    def to_yaml(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v not in ("", [], False) or k in ("id", "status")}


class Catalogue:
    def __init__(self, path: Path, entries: list[Entry] | None = None):
        self.path, self.entries = path, entries or []

    @classmethod
    def load(cls, data_dir: Path) -> Catalogue:
        path = data_dir / "projects.yaml"
        raw = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}
        fields = Entry.__dataclass_fields__
        entries = [Entry(**{k: v for k, v in item.items() if k in fields}) for item in raw.get("projects") or []]
        return cls(path, entries)

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".yaml.tmp")
        body = {"projects": [e.to_yaml() for e in sorted(self.entries, key=lambda e: e.id)]}
        tmp.write_text(yaml.safe_dump(body, sort_keys=False, allow_unicode=True), encoding="utf-8")
        os.replace(tmp, self.path)

    def merge(self, other: Catalogue) -> int:
        """Take entries from other that are new here or edited more recently. Returns the count taken."""
        mine, taken = {e.id: e for e in self.entries}, 0
        for theirs in other.entries:
            here = mine.get(theirs.id)
            if here is None or theirs.updated > here.updated:
                if here is not None:
                    self.entries.remove(here)
                self.entries.append(theirs)
                taken += 1
        return taken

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
