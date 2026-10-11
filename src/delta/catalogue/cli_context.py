from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import typer

from delta.catalogue.models import Project, machine_id
from delta.catalogue.store import Store, catalogue_path
from delta.config import Config, load


@dataclass
class Context:
    store: Store
    config: Config
    config_path: str
    machine: str


@contextmanager
def errors():
    try:
        yield
    except (ValueError, OSError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(2) from exc


def open_context(config_path: str = "", path: str = "") -> Context:
    config = load(config_path)
    store = Store(catalogue_path(config, config_path) if not path else Path(path))
    return Context(store, config, config_path, config.machine or machine_id())


def save_project(context: Context, project: Project) -> None:
    validated = Project.model_validate(project.model_dump())
    context.store.replace(validated)
    context.store.save()
