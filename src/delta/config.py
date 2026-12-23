"""User configuration: ~/.config/delta/config.yaml (override with DELTA_CONFIG)."""
from __future__ import annotations

import fnmatch
import os
import platform
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml


def config_path() -> Path:
    return Path(os.environ.get("DELTA_CONFIG") or Path.home() / ".config" / "delta" / "config.yaml")


def expand(value: str | os.PathLike) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(str(value).strip().strip('"'))))


def is_within(path: str | Path, folder: str | Path) -> bool:
    try:
        Path(os.path.normcase(os.path.abspath(path))).relative_to(os.path.normcase(os.path.abspath(folder)))
        return True
    except ValueError:
        return False


@dataclass
class Config:
    scan_folders: list[str] = field(default_factory=lambda: ["~/Repos"])
    data_dir: str = "~/.local/share/delta"
    machine: str = ""
    private_folders: list[str] = field(default_factory=list)
    # Never inspected, shared or contacted, even when T3 lists them. Globs allowed. The fleet vault repos
    # hold decrypted machine facts and must not be read, fetched or ls-remoted by other tools.
    exclude_folders: list[str] = field(default_factory=lambda: ["~/Documents/fleet*", "*/fleet-mailbox*"])
    # ...and any repo whose remote goes through one of these SSH host aliases (the fleet deploy keys).
    exclude_remote_aliases: list[str] = field(default_factory=lambda: ["github-fleet*"])
    repos_only: list[str] = field(default_factory=list)  # scan folders where plain subfolders are not projects
    peers: list[str] = field(default_factory=list)
    ssh_key: str = "~/.ssh/delta_ed25519"  # the Delta-only key endpoint: peers use (delta keygen)
    backup_dir: str = "~/.local/share/delta-backups"  # daily copies; keep it outside data_dir
    backup_days: int = 30
    accounts: list[str] = field(default_factory=list)  # host/owner that are yours, beyond gh sign-ins
    editor: str = "code"
    stale_days: int = 90
    scan_workers: int = 8  # git processes a scan runs at once; lower it on a machine that should stay light
    t3_state: str = ""
    t3_environment: str = ""
    ccs_url: str = "http://127.0.0.1:8787"  # the local CCS chat archive; empty turns the link off

    @property
    def machine_name(self) -> str:
        return self.machine or platform.node() or "this-machine"

    @property
    def data(self) -> Path:
        return expand(self.data_dir)

    @property
    def cache(self) -> Path:
        return expand(os.environ.get("DELTA_CACHE") or "~/.cache/delta")

    def is_private_path(self, path: str) -> bool:
        return any(is_within(path, expand(folder)) for folder in self.private_folders)

    def excluded_alias(self, urls) -> bool:
        from delta.gitstate import ssh_alias

        aliases = [a.casefold() for a in self.exclude_remote_aliases]
        return any((alias := ssh_alias(u)) and any(fnmatch.fnmatchcase(alias, a) for a in aliases) for u in urls)

    def is_excluded_checkout(self, checkout: dict) -> bool:
        """An excluded folder, or a repo that talks to an excluded SSH alias (a fleet clone elsewhere)."""
        return self.is_excluded(checkout.get("path", "")) or self.excluded_alias((checkout.get("remotes") or {}).values())

    def is_excluded(self, path: str | Path) -> bool:
        """True if the path or a folder above it matches an exclude_folders entry.

        Works for any machine's paths: `~/…` patterns also match under another machine's home
        (/Users/<u>, /home/<u>, C:\\Users\\<u>), so stale snapshots from other laptops are caught too."""
        if not self.exclude_folders or not str(path):
            return False
        patterns = [_portable(str(expand(p))) for p in self.exclude_folders]
        patterns += [_portable(p) for p in self.exclude_folders if p.startswith("~")]
        candidates = {_portable(str(path))}
        if (relative := _home_relative(str(path))) is not None:
            candidates.add(relative)
        for candidate in candidates:
            parts = candidate.split("/")
            for end in range(len(parts), 0, -1):
                prefix = "/".join(parts[:end])
                if prefix and any(fnmatch.fnmatchcase(prefix, pattern) for pattern in patterns):
                    return True
        return False


_HOME = re.compile(r"^(?:/Users/[^/]+|/home/[^/]+|[a-z]:/users/[^/]+)(?=/|$)", re.IGNORECASE)


def _portable(path: str) -> str:
    """Forward slashes, no trailing slash, case-folded (paths are compared case-insensitively)."""
    return path.replace("\\", "/").rstrip("/").casefold()


def _home_relative(path: str) -> str | None:
    p = _portable(path)
    match = _HOME.match(p)
    return "~" + p[match.end():] if match else None


def load(path: Path | None = None) -> Config:
    path = path or config_path()
    if not path.exists():
        return Config()
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    fields = Config.__dataclass_fields__
    return Config(**{k: v for k, v in raw.items() if k in fields and v is not None})


def save(cfg: Config, path: Path | None = None) -> Path:
    """Write known settings, keeping any unknown keys already in the file."""
    path = path or config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}
    existing.update(asdict(cfg))
    path.write_text(yaml.safe_dump(existing, sort_keys=False), encoding="utf-8")
    return path
