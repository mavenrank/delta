from __future__ import annotations

import os
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from delta.persistence import atomic_write


class ColumnsConfig(BaseModel):
    repo: bool = True
    branch: bool = True
    status: bool = True
    health: bool = True
    remote: bool = True
    last_commit: bool = True
    path: str = "short"


class StaleConfig(BaseModel):
    enabled: bool = True
    threshold_days: int = 90


class Config(BaseModel):
    scan_folders: list[str] = Field(default_factory=list)
    editor: str = "code"
    columns: ColumnsConfig = Field(default_factory=ColumnsConfig)
    stale: StaleConfig = Field(default_factory=StaleConfig)
    catalogue: str = ""
    source_root: str = "~/SourceLibrary"
    machine: str = ""
    session_label: str = ""


def default_path() -> str:
    return str(Path.home() / ".config" / "delta" / "config.yaml")


def load(path: str = "") -> Config:
    target = Path(path or default_path()).expanduser()
    if not target.exists():
        return Config()
    try:
        data = yaml.safe_load(target.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError("invalid configuration YAML; correct the file before continuing") from exc
    return Config.model_validate(data or {})


def save(cfg: Config, path: str = "") -> None:
    target = Path(path or default_path()).expanduser()
    atomic_write(target, yaml.safe_dump(cfg.model_dump(), sort_keys=False))


def add_folder(cfg: Config, folder: str) -> None:
    folder = os.path.abspath(os.path.expanduser(folder.strip().strip('"')))
    if os.path.normcase(folder) in {os.path.normcase(p) for p in cfg.scan_folders}:
        raise ValueError(f"folder already in config: {folder}")
    cfg.scan_folders.append(folder)
