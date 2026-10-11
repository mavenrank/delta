from __future__ import annotations

import os
import posixpath
import socket
from enum import StrEnum
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Category(StrEnum):
    UNCLASSIFIED = "unclassified"
    PUBLIC = "public"
    REFERENCE = "reference"
    LOCAL = "local"
    ADOPTED = "adopted"
    SENSITIVE = "sensitive"


class Kind(StrEnum):
    UNCLASSIFIED = "unclassified"
    OWNED = "owned"
    REFERENCE = "reference"
    ADOPTED = "adopted"


class Publication(StrEnum):
    LOCAL = "local"
    PLANNED = "planned"
    REVIEW = "review"
    READY = "ready"
    PUBLISHED = "published"


class UpdateMode(StrEnum):
    MANUAL = "manual"
    FF_ONLY = "ff-only"


REVIEW_ITEMS = ("contents", "history", "license", "attribution", "destination")


def machine_id() -> str:
    return socket.gethostname().lower()


def path_key(path: str) -> str:
    value = os.path.expanduser(path)
    if (len(value) > 1 and value[1] == ":") or value.startswith(("\\\\", "//")):
        return value.replace("\\", "/").rstrip("/").casefold()
    if value.startswith("/"):
        return posixpath.normpath(value).rstrip("/")
    return os.path.normcase(os.path.abspath(value)).replace("\\", "/").rstrip("/")


def local_path(path: str) -> str:
    return str(Path(path).expanduser().absolute())


def validate_url(value: str) -> str:
    value = value.strip()
    if not value:
        return value
    if value.startswith("-") or any(c in value for c in ("\n", "\r", "\0")) or "::" in value:
        raise ValueError("invalid repository URL")
    parsed = urlsplit(value)
    if "://" in value:
        if parsed.scheme not in {"https", "http", "ssh", "git", "file"}:
            raise ValueError("unsupported Git URL scheme")
        if parsed.password or (parsed.scheme in {"http", "https"} and parsed.username):
            raise ValueError("keep credentials in Git's credential helper, not the catalogue")
    return value


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Checkout(Record):
    machine: str = Field(default_factory=machine_id, min_length=1)
    path: str = Field(min_length=1)
    git_common_dir: str = ""
    last_fetch: str = ""
    last_update: str = ""
    last_error: str = ""


class PublishTarget(Record):
    name: str = Field(min_length=1)
    remote: str = Field(min_length=1)
    url: str = Field(min_length=1)
    account: str = Field(min_length=1)

    _url = field_validator("url")(validate_url)

    @field_validator("remote")
    @classmethod
    def remote_name(cls, value: str) -> str:
        if value.startswith("-") or any(c.isspace() for c in value):
            raise ValueError("invalid remote name")
        return value


class Project(Record):
    id: str = Field(default_factory=lambda: uuid4().hex[:12], min_length=1)
    name: str = Field(min_length=1)
    kind: Kind = Kind.UNCLASSIFIED
    publication: Publication = Publication.LOCAL
    sensitive: bool = False
    upstream: str = ""
    upstream_remote: str = "origin"
    branch: str = ""
    pin: str = ""
    update: UpdateMode = UpdateMode.MANUAL
    tags: list[str] = Field(default_factory=list)
    notes: str = ""
    checkouts: list[Checkout] = Field(default_factory=list)
    targets: list[PublishTarget] = Field(default_factory=list)
    review: dict[str, bool] = Field(default_factory=lambda: dict.fromkeys(REVIEW_ITEMS, False))

    _upstream = field_validator("upstream")(validate_url)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = value.strip()
        if not value or any(c in value for c in ("\n", "\r", "\0")):
            raise ValueError("project name must be nonempty and on one line")
        return value

    @field_validator("upstream_remote", "branch", "pin")
    @classmethod
    def safe_argument(cls, value: str) -> str:
        if value.startswith("-") or any(c in value for c in ("\n", "\r", "\0")):
            raise ValueError("invalid Git argument")
        return value

    @model_validator(mode="after")
    def valid_metadata(self):
        if set(self.review) != set(REVIEW_ITEMS):
            raise ValueError("review must contain the five documented checkpoints")
        if len({t.name for t in self.targets}) != len(self.targets):
            raise ValueError("publication target names must be unique")
        if self.update == UpdateMode.FF_ONLY and (
            self.kind != Kind.REFERENCE or self.sensitive or self.pin
        ):
            raise ValueError("batch ff-only updates require an unpinned, nonsensitive reference project")
        if self.kind == Kind.ADOPTED and self.publication in {Publication.READY, Publication.PUBLISHED}:
            if not all(self.review.values()):
                raise ValueError("complete all adopted-project review checkpoints before marking ready")
        return self

    @property
    def category(self) -> Category:
        if self.sensitive:
            return Category.SENSITIVE
        if self.kind == Kind.REFERENCE:
            return Category.REFERENCE
        if self.kind == Kind.ADOPTED:
            return Category.ADOPTED
        if self.kind == Kind.OWNED:
            return Category.LOCAL if self.publication == Publication.LOCAL else Category.PUBLIC
        return Category.UNCLASSIFIED

    def checkout(self, machine: str) -> Checkout | None:
        return next((c for c in self.checkouts if c.machine.casefold() == machine.casefold()), None)

    def search_text(self) -> str:
        return " ".join([
            self.id, self.name, self.category.value, self.publication.value, self.upstream,
            *self.tags, self.notes, *(c.path for c in self.checkouts),
            *(t.account for t in self.targets),
        ]).casefold()


def classify(project: Project, category: Category, declassify: bool = False) -> Project:
    if project.category == category:
        return project
    if project.sensitive and category != Category.SENSITIVE and not declassify:
        raise ValueError("use explicit declassification to remove the sensitive policy")
    presets = {
        Category.UNCLASSIFIED: (Kind.UNCLASSIFIED, Publication.LOCAL, False),
        Category.PUBLIC: (Kind.OWNED, Publication.PLANNED, False),
        Category.REFERENCE: (Kind.REFERENCE, Publication.LOCAL, False),
        Category.LOCAL: (Kind.OWNED, Publication.LOCAL, False),
        Category.ADOPTED: (Kind.ADOPTED, Publication.REVIEW, False),
        Category.SENSITIVE: (Kind.OWNED, Publication.LOCAL, True),
    }
    kind, publication, sensitive = presets[category]
    if category == Category.SENSITIVE and project.kind != Kind.UNCLASSIFIED:
        kind = project.kind
    data = project.model_dump()
    data.update(kind=kind, publication=publication, sensitive=sensitive, update=UpdateMode.MANUAL)
    return Project.model_validate(data)


class FolderRule(Record):
    id: str = Field(default_factory=lambda: uuid4().hex[:12])
    machine: str = Field(default_factory=machine_id, min_length=1)
    path: str = Field(min_length=1)
    label: str = ""
    privacy: str = "standard"
    exclude_export: bool = False

    @field_validator("privacy")
    @classmethod
    def valid_privacy(cls, value):
        if value not in {"standard", "local", "sensitive"}:
            raise ValueError("invalid folder privacy")
        return value


class BranchNote(Record):
    lifecycle: str = "not-set"
    note: str = ""

    @field_validator("lifecycle")
    @classmethod
    def valid_lifecycle(cls, value):
        if value not in {"not-set", "active", "deprecated"}:
            raise ValueError("invalid branch lifecycle")
        return value


class Catalogue(Record):
    schema_version: int = 1
    projects: list[Project] = Field(default_factory=list)
    folder_rules: list[FolderRule] = Field(default_factory=list)

    @model_validator(mode="after")
    def unique_records(self):
        if self.schema_version != 1:
            raise ValueError("unsupported catalogue schema version")
        if len({r.id for r in self.folder_rules}) != len(self.folder_rules):
            raise ValueError("duplicate folder rule ID")
        ids: set[str] = set()
        locations: set[tuple[str, str]] = set()
        for project in self.projects:
            if project.id in ids:
                raise ValueError("duplicate project ID")
            ids.add(project.id)
            for checkout in project.checkouts:
                key = (checkout.machine.casefold(), path_key(checkout.path))
                if key in locations:
                    raise ValueError(f"checkout belongs to more than one entry: {checkout.path}")
                locations.add(key)
        return self
