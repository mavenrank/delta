from __future__ import annotations

from pathlib import Path

from delta.application.context import Context
from delta.catalogue.discovery import index_repos
from delta.catalogue.models import FolderRule, path_key
from delta.config import save
from delta.scanner import Repo, scan_folders_with_git_info


def discovery_roots(context: Context, *, include_registered: bool = False) -> list[str]:
    roots = [
        *context.config.scan_folders,
        *(
            r.path
            for r in context.store.catalogue.folder_rules
            if r.machine.casefold() == context.machine.casefold()
        ),
    ]
    if include_registered:
        roots.extend(
            c.path
            for p in context.store.catalogue.projects
            for c in p.checkouts
            if c.machine.casefold() == context.machine.casefold()
        )
    unique = {}
    for root in roots:
        expanded = str(Path(root).expanduser().absolute())
        unique.setdefault(path_key(expanded), expanded)
    return list(unique.values())


def folder_listing(context: Context) -> list[dict]:
    rows = [r.model_dump() for r in context.store.catalogue.folder_rules]
    registered = {
        path_key(r["path"])
        for r in rows
        if r["machine"].casefold() == context.machine.casefold()
    }
    rows.extend(
        dict(
            id="",
            path=p,
            label=Path(p).name,
            machine=context.machine,
            privacy="standard",
            exclude_export=False,
            legacy=True,
        )
        for p in context.config.scan_folders
        if path_key(p) not in registered
    )
    return rows


def index_projects(context: Context, repos: list[Repo] | None = None) -> int:
    discovered = (
        scan_folders_with_git_info(discovery_roots(context)) if repos is None else repos
    )
    fresh = context.reload()
    if fresh.machine != context.machine:
        raise ValueError("device identity changed during discovery; scan again")
    return index_repos(fresh.store, discovered, fresh.machine)


def set_source_root(context: Context, path: str) -> str:
    if not path.strip():
        raise ValueError("source-library root must not be empty")
    context.config.source_root = str(Path(path).expanduser().absolute())
    save(context.config, context.config_path)
    return context.config.source_root


def save_folder(
    context: Context,
    *,
    path: str,
    label: str = "",
    privacy: str | None = None,
    exclude_export: bool | None = None,
    review_relax: bool = False,
    rule_id: str = "",
) -> FolderRule:
    if not path.strip():
        raise ValueError("folder path must not be empty")
    path = str(Path(path).expanduser().absolute())
    rules = context.store.catalogue.folder_rules
    old = next((r for r in rules if r.id == rule_id), None)
    if rule_id and not old:
        raise ValueError("folder rule is missing")
    if old and (
        path_key(old.path) != path_key(path)
        or old.machine.casefold() != context.machine.casefold()
    ):
        raise ValueError(
            "edit restrictions in place; add a separate rule for another folder/device"
        )
    # Omitted edit fields preserve restrictions; adding non-git-code defaults to local.
    privacy = privacy or (
        old.privacy
        if old
        else "local"
        if Path(path).name.casefold() == "non-git-code"
        else "standard"
    )
    exclude = (
        exclude_export
        if exclude_export is not None
        else (old.exclude_export if old else privacy in {"local", "sensitive"})
    )
    levels = {"standard": 0, "local": 1, "sensitive": 2}
    if privacy not in levels:
        raise ValueError("invalid folder privacy")
    if (
        old
        and (
            levels[privacy] < levels[old.privacy]
            or (old.exclude_export and not exclude)
        )
        and not review_relax
    ):
        raise ValueError("explicit review is required to lower folder restrictions")
    if any(
        r.id != rule_id
        and r.machine.casefold() == context.machine.casefold()
        and path_key(r.path) == path_key(path)
        for r in rules
    ):
        raise ValueError("folder already has a rule")
    rule = FolderRule(
        path=path,
        label=label or (old.label if old else Path(path).name),
        privacy=privacy,
        exclude_export=exclude,
        machine=context.machine,
        **({"id": rule_id} if old else {}),
    )
    context.store.catalogue.folder_rules = [r for r in rules if r.id != rule_id] + [
        rule
    ]
    context.store.save()
    return rule
