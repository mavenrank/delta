from __future__ import annotations

import hashlib
import os
from pathlib import Path, PurePosixPath, PureWindowsPath

import yaml

from delta.catalogue.git_runner import common_dir
from delta.catalogue.models import (
    Catalogue,
    Checkout,
    Kind,
    Project,
    local_path,
    path_key,
)
from delta.config import Config, default_path
from delta.persistence import atomic_write


def catalogue_path(config: Config, config_path: str = "") -> Path:
    base = Path(config_path or default_path()).expanduser().absolute().parent
    if config.catalogue:
        path = Path(config.catalogue).expanduser()
        return path if path.is_absolute() else base / path
    return base / "catalogue.local.yaml"


def _read(path: Path) -> tuple[str, bytes]:
    data = path.read_bytes() if path.exists() else b""
    return hashlib.sha256(data).hexdigest(), data


class CatalogueChangedError(ValueError):
    """Optimistic write conflict; reload metadata before retrying the write."""


class CatalogueLockedError(ValueError):
    """Another writer owns the catalogue lock."""


class Store:
    def __init__(self, path: Path):
        self.path = path.expanduser().absolute()
        self._revision, data = _read(self.path)
        try:
            value = yaml.safe_load(data.decode("utf-8"))
        except yaml.YAMLError as exc:
            raise ValueError(
                "invalid catalogue YAML; correct the file before continuing"
            ) from exc
        self.catalogue = Catalogue.model_validate(value or {})

    def save(self) -> None:
        validated = Catalogue.model_validate(self.catalogue.model_dump())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock = self.path.with_name(self.path.name + ".lock")
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError as exc:
            raise CatalogueLockedError(
                "catalogue is locked by another writer; inspect the lock before retrying"
            ) from exc
        try:
            os.close(fd)
            revision, _ = _read(self.path)
            if revision != self._revision:
                raise CatalogueChangedError(
                    "catalogue changed since it was loaded; reload before saving"
                )
            text = yaml.safe_dump(
                validated.model_dump(mode="json"), sort_keys=False, allow_unicode=True
            )
            atomic_write(self.path, text)
            self._revision, _ = _read(self.path)
            self.catalogue = validated
        finally:
            lock.unlink(missing_ok=True)

    def find(self, query: str) -> Project:
        matches = [
            p
            for p in self.catalogue.projects
            if p.id == query or p.name.casefold() == query.casefold()
        ]
        if not matches:
            matches = [p for p in self.catalogue.projects if p.id.startswith(query)]
        if len(matches) != 1:
            raise ValueError(f"project selector is missing or ambiguous: {query}")
        return matches[0]

    def replace(self, project: Project) -> None:
        for index, old in enumerate(self.catalogue.projects):
            if old.id == project.id:
                self.catalogue.projects[index] = project
                return
        self.catalogue.projects.append(project)

    def by_path(self, path: str, machine: str) -> Project | None:
        key = path_key(path)
        return next(
            (
                p
                for p in self.catalogue.projects
                for c in p.checkouts
                if c.machine.casefold() == machine.casefold()
                and path_key(c.path) == key
            ),
            None,
        )

    def check_location(self, project: Project, path: str, machine: str) -> None:
        existing = self.by_path(path, machine)
        if existing and existing.id != project.id:
            raise ValueError(f"checkout already belongs to project {existing.id}")

    def add_location(
        self, project: Project, path: str, machine: str, local: bool = True
    ) -> None:
        if not local and not (
            PurePosixPath(path).is_absolute() or PureWindowsPath(path).is_absolute()
        ):
            raise ValueError("use an absolute path for another device")
        path = local_path(path) if local else path
        self.check_location(project, path, machine)
        if not any(
            c.machine.casefold() == machine.casefold()
            and path_key(c.path) == path_key(path)
            for c in project.checkouts
        ):
            project.checkouts.append(
                Checkout(
                    path=path,
                    machine=machine,
                    git_common_dir=common_dir(path) if local else "",
                )
            )

    def portable(self) -> dict:
        from delta.catalogue.access import protected_ids

        protected = protected_ids(self.catalogue, for_export=True)
        projects = []
        for project in self.catalogue.projects:
            if project.id in protected or project.kind == Kind.UNCLASSIFIED:
                continue
            data = project.model_dump(mode="json")
            data["checkouts"] = []
            data["notes"] = ""
            projects.append(data)
        return {"schema_version": 1, "projects": projects}

    def import_portable(self, path: Path) -> int:
        incoming = Catalogue.model_validate(
            yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        )
        if any(p.sensitive or p.checkouts for p in incoming.projects):
            raise ValueError(
                "portable import must not contain sensitive entries or device checkout paths"
            )
        existing = {p.id for p in self.catalogue.projects}
        additions = [p for p in incoming.projects if p.id not in existing]
        self.catalogue.projects.extend(additions)
        return len(additions)


def duplicate_candidates(catalogue: Catalogue) -> list[list[Project]]:
    groups: dict[str, list[Project]] = {}
    for project in catalogue.projects:
        if project.upstream:
            key = project.upstream.strip().rstrip("/").removesuffix(".git")
            groups.setdefault(key, []).append(project)
    return [projects for projects in groups.values() if len(projects) > 1]
