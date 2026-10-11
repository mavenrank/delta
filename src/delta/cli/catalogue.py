from __future__ import annotations

from pathlib import Path

import typer
import yaml
from rich.console import Console
from rich.table import Table
from rich.text import Text

from delta.catalogue.models import (
    Category,
    Project,
    Publication,
    UpdateMode,
    classify,
)
from delta.catalogue.store import duplicate_candidates
from delta.cli.context import Context, errors, open_context, save_project
from delta.cli.operations import register
from delta.persistence import atomic_write
from delta.scanner import scan_folders_with_git_info

app = typer.Typer(
    help="Classify, inspect and manage local projects.", no_args_is_help=True
)


@app.callback()
def catalogue(
    ctx: typer.Context,
    config_path: str = typer.Option("", "--config", "-c"),
    path: str = typer.Option(
        "", "--catalogue", help="Override the local catalogue path."
    ),
):
    with errors():
        ctx.obj = open_context(config_path, path)


@app.command("list")
def list_projects(
    ctx: typer.Context,
    search: str = typer.Option("", "--search", "-s"),
    category: Category | None = typer.Option(None),
    json_output: bool = typer.Option(False, "--json"),
):
    context: Context = ctx.obj
    projects = [
        p
        for p in context.store.catalogue.projects
        if (not category or p.category == category)
        and search.casefold() in p.search_text()
    ]
    if json_output:
        import json

        typer.echo(json.dumps([p.model_dump(mode="json") for p in projects], indent=2))
        return
    table = Table("ID", "Project", "Category", "Stage", "Copies", "Upstream")
    for project in projects:
        table.add_row(
            Text(project.id),
            Text(project.name),
            Text(project.category.value),
            Text(project.publication.value),
            str(len(project.checkouts)),
            Text(project.upstream),
        )
    Console().print(table)


@app.command()
def index(ctx: typer.Context):
    """Index configured folders in place; do not move, fetch or classify them."""
    context: Context = ctx.obj
    with errors():
        from delta.catalogue.discovery import index_repos

        count = index_repos(
            context.store,
            scan_folders_with_git_info(
                context.config.scan_folders
                + [
                    r.path
                    for r in context.store.catalogue.folder_rules
                    if r.machine.casefold() == context.machine.casefold()
                ]
            ),
            context.machine,
        )
        typer.echo(
            f"Indexed {count} new projects in place; classifications remain unclassified."
        )


@app.command()
def add(
    ctx: typer.Context,
    name: str,
    category: Category = typer.Option(Category.UNCLASSIFIED),
    upstream: str = typer.Option(""),
    path: str = typer.Option("", help="Optional checkout path on this device."),
    tags: str = typer.Option("", help="Comma-separated tags."),
):
    context: Context = ctx.obj
    with errors():
        project = classify(Project(name=name, upstream=upstream), category)
        project.tags = [t.strip() for t in tags.split(",") if t.strip()]
        if path:
            context.store.add_location(project, path, context.machine)
        save_project(context, project)
        typer.echo(f"Added {project.id}: {project.name} ({project.category.value})")


@app.command("classify")
def classify_project(
    ctx: typer.Context,
    project: str,
    category: Category,
    declassify: bool = typer.Option(
        False, help="Explicitly remove an existing sensitive policy."
    ),
):
    context: Context = ctx.obj
    with errors():
        item = classify(context.store.find(project), category, declassify)
        save_project(context, item)
        typer.echo(f"{item.id}: {item.category.value}")


@app.command("set")
def set_metadata(
    ctx: typer.Context,
    project: str,
    upstream: str | None = typer.Option(None),
    remote: str | None = typer.Option(None, help="Selected upstream remote name."),
    branch: str | None = typer.Option(None),
    pin: str | None = typer.Option(
        None, help="Pinned tag/commit; empty string clears it."
    ),
    update: UpdateMode | None = typer.Option(None),
    publication: Publication | None = typer.Option(None),
    tags: str | None = typer.Option(None),
    notes: str | None = typer.Option(None),
):
    context: Context = ctx.obj
    with errors():
        item = context.store.find(project)
        data = item.model_dump()
        changes = dict(
            upstream=upstream,
            upstream_remote=remote,
            branch=branch,
            pin=pin,
            update=update,
            publication=publication,
            notes=notes,
        )
        data.update({key: value for key, value in changes.items() if value is not None})
        if tags is not None:
            data["tags"] = [t.strip() for t in tags.split(",") if t.strip()]
        save_project(context, Project.model_validate(data))
        typer.echo(f"Updated metadata for {item.id}")


@app.command()
def location(
    ctx: typer.Context, project: str, path: str, machine: str = typer.Option("")
):
    """Register another checkout without moving or cloning it."""
    context: Context = ctx.obj
    with errors():
        item = context.store.find(project)
        context.store.add_location(
            item,
            path,
            machine or context.machine,
            local=not machine or machine.casefold() == context.machine.casefold(),
        )
        save_project(context, item)
        typer.echo(f"Registered checkout for {item.id}")


@app.command()
def show(ctx: typer.Context, project: str):
    context: Context = ctx.obj
    with errors():
        typer.echo(
            yaml.safe_dump(
                context.store.find(project).model_dump(mode="json"), sort_keys=False
            )
        )


@app.command()
def export(ctx: typer.Context, path: Path, overwrite: bool = typer.Option(False)):
    """Export classified, nonsensitive entries; omit device paths and notes."""
    context: Context = ctx.obj
    with errors():
        if path.expanduser().resolve() == context.store.path.resolve():
            raise ValueError("export must not replace the live local catalogue")
        if path.exists() and not overwrite:
            raise ValueError("output exists; select another path or use --overwrite")
        atomic_write(
            path,
            yaml.safe_dump(
                context.store.portable(), sort_keys=False, allow_unicode=True
            ),
        )
        typer.echo(
            "Exported portable metadata; sensitive/unclassified entries and device paths were omitted."
        )


@app.command("import")
def import_projects(ctx: typer.Context, path: Path):
    """Add new IDs from a portable export; preserve existing entries."""
    context: Context = ctx.obj
    with errors():
        count = context.store.import_portable(path)
        if count:
            context.store.save()
        typer.echo(
            f"Imported {count} new projects; register device checkout paths separately."
        )


@app.command()
def duplicates(ctx: typer.Context):
    context: Context = ctx.obj
    groups = duplicate_candidates(context.store.catalogue)
    for group in groups:
        typer.echo("Candidate group: " + ", ".join(f"{p.id} ({p.name})" for p in group))
    typer.echo(
        f"{len(groups)} candidate groups. Matching URLs do not prove identical history or files."
    )


register(app)
