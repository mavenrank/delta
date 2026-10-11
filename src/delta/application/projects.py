from __future__ import annotations

import hashlib
import json
from pathlib import Path

import yaml

from delta.application.context import Context, save_project
from delta.catalogue.models import (
    REVIEW_ITEMS,
    Category,
    Project,
    PublishTarget,
    classify,
)
from delta.persistence import atomic_write


def revision(project: Project) -> str:
    return hashlib.sha256(
        json.dumps(project.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()


def list_projects(
    context: Context, search: str = "", category: Category | None = None
) -> list[Project]:
    return [
        p
        for p in context.store.catalogue.projects
        if (not category or p.category == category)
        and search.casefold() in p.search_text()
    ]


def add_project(
    context: Context,
    *,
    name: str,
    category: Category = Category.UNCLASSIFIED,
    upstream: str = "",
    path: str = "",
    machine: str = "",
    tags: list[str] | None = None,
    notes: str = "",
) -> Project:
    project = classify(
        Project(name=name, upstream=upstream, tags=tags or [], notes=notes), category
    )
    if path:
        _add_location(context, project, path, machine)
    save_project(context, project)
    return project


def validate_edit(
    project: Project,
    changes: dict,
    *,
    category: Category | None = None,
    declassify: bool = False,
) -> Project:
    classified = (
        classify(project, category, declassify) if category is not None else project
    )
    values = classified.model_dump()
    if (
        "id" in changes
        or "checkouts" in changes
        or "sensitive" in changes
        or "kind" in changes
    ):
        raise ValueError(
            "identity, checkouts and classification require their explicit workflows"
        )
    values.update(changes)
    updated = Project.model_validate(values)
    if category is not None:
        if updated.category != category or (
            category
            in {
                Category.LOCAL,
                Category.SENSITIVE,
                Category.UNCLASSIFIED,
                Category.REFERENCE,
            }
            and updated.publication.value != "local"
        ):
            raise ValueError(
                "publication stage conflicts with the explicit classification; choose the intended category"
            )
        if updated.sensitive and updated.targets:
            raise ValueError(
                "remove publication targets before making this entry sensitive"
            )
    return updated


def edit_project(
    context: Context,
    selector: str,
    changes: dict,
    *,
    category: Category | None = None,
    declassify: bool = False,
    expected_revision: str | None = None,
) -> Project:
    project = context.store.find(selector)
    if expected_revision is not None and expected_revision != revision(project):
        raise ValueError("project changed since the form opened; refresh before saving")
    updated = validate_edit(project, changes, category=category, declassify=declassify)
    save_project(context, updated)
    return updated


def classify_project(
    context: Context, selector: str, category: Category, declassify: bool = False
) -> Project:
    project = classify(context.store.find(selector), category, declassify)
    save_project(context, project)
    return project


def _add_location(
    context: Context, project: Project, path: str, machine: str = ""
) -> None:
    context.store.add_location(
        project,
        path,
        machine or context.machine,
        local=not machine or machine.casefold() == context.machine.casefold(),
    )


def add_location(
    context: Context, selector: str, path: str, machine: str = ""
) -> Project:
    project = context.store.find(selector)
    _add_location(context, project, path, machine)
    save_project(context, project)
    return project


def set_review(context: Context, selector: str, checkpoint: str, done: bool) -> Project:
    if checkpoint not in REVIEW_ITEMS:
        raise ValueError("checkpoint must be one of: " + ", ".join(REVIEW_ITEMS))
    project = context.store.find(selector)
    review = {**project.review, checkpoint: done}
    return edit_project(context, selector, {"review": review})


def set_target(
    context: Context,
    selector: str,
    *,
    name: str,
    url: str,
    account: str,
    remote: str = "origin",
) -> Project:
    project = context.store.find(selector)
    if project.sensitive:
        raise ValueError("sensitive projects do not accept publication targets")
    target = PublishTarget(name=name, url=url, account=account, remote=remote)
    targets = [t.model_dump() for t in project.targets if t.name != name] + [
        target.model_dump()
    ]
    return edit_project(context, selector, {"targets": targets})


def portable_yaml(context: Context) -> str:
    return yaml.safe_dump(context.store.portable(), sort_keys=False, allow_unicode=True)


def export_projects(context: Context, path: Path, overwrite: bool = False) -> None:
    path = path.expanduser()
    if path.resolve() == context.store.path.resolve():
        raise ValueError("export must not replace the live local catalogue")
    if path.exists() and not overwrite:
        raise ValueError("output exists; select another path or use --overwrite")
    atomic_write(path, portable_yaml(context))


def import_projects(context: Context, path: Path) -> int:
    count = context.store.import_portable(path.expanduser())
    if count:
        context.store.save()
    return count
