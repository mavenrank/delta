from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from delta.catalogue.models import Project, machine_id
from delta.catalogue.store import Store, catalogue_path
from delta.config import Config, load


@dataclass
class Context:
    store: Store
    config: Config
    config_path: str
    machine: str

    def reload(self) -> Context:
        return open_context(self.config_path, str(self.store.path))


def open_context(config_path: str = "", path: str = "") -> Context:
    return context_for_config(load(config_path), config_path, path)


def context_for_config(
    config: Config, config_path: str = "", path: str = ""
) -> Context:
    store = Store(catalogue_path(config, config_path) if not path else Path(path))
    return Context(store, config, config_path, config.machine or machine_id())


def save_project(context: Context, project: Project) -> None:
    validated = Project.model_validate(project.model_dump())
    context.store.replace(validated)
    context.store.save()
