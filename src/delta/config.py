"""User configuration: ~/.config/delta/config.yaml (override with DELTA_CONFIG)."""
from __future__ import annotations

import os
import platform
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
    repos_only: list[str] = field(default_factory=list)  # scan folders where plain subfolders are not projects
    peers: list[str] = field(default_factory=list)
    accounts: list[str] = field(default_factory=list)  # host/owner that are yours, beyond gh sign-ins
    editor: str = "code"
    stale_days: int = 90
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
