from __future__ import annotations

from pathlib import Path

import typer
import yaml
from rich.console import Console
from rich.table import Table
from rich.text import Text

from delta.application import projects
from delta.application.folders import index_projects
from delta.catalogue.models import Category, Publication, UpdateMode
from delta.catalogue.store import duplicate_candidates
from delta.cli.context import Context, errors, open_context
from delta.cli.operations import register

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
    items = projects.list_projects(context, search, category)
    if json_output:
        import json

        typer.echo(json.dumps([p.model_dump(mode="json") for p in items], indent=2))
        return
    table = Table("ID", "Project", "Category", "Stage", "Copies", "Upstream")
    for project in items:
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
    with errors():
        count = index_projects(ctx.obj)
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
    with errors():
        item = projects.add_project(
            ctx.obj,
            name=name,
            category=category,
            upstream=upstream,
            path=path,
            tags=[t.strip() for t in tags.split(",") if t.strip()],
        )
        typer.echo(f"Added {item.id}: {item.name} ({item.category.value})")


@app.command("classify")
def classify_project(
    ctx: typer.Context,
    project: str,
    category: Category,
    declassify: bool = typer.Option(
        False, help="Explicitly remove an existing sensitive policy."
    ),
):
    with errors():
        item = projects.classify_project(ctx.obj, project, category, declassify)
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
    with errors():
        changes = dict(
            upstream=upstream,
            upstream_remote=remote,
            branch=branch,
            pin=pin,
            update=update,
            publication=publication,
            notes=notes,
        )
        changes = {key: value for key, value in changes.items() if value is not None}
        if tags is not None:
            changes["tags"] = [t.strip() for t in tags.split(",") if t.strip()]
        item = projects.edit_project(ctx.obj, project, changes)
        typer.echo(f"Updated metadata for {item.id}")


@app.command()
def location(
    ctx: typer.Context, project: str, path: str, machine: str = typer.Option("")
):
    """Register another checkout without moving or cloning it."""
    with errors():
        item = projects.add_location(ctx.obj, project, path, machine)
        typer.echo(f"Registered checkout for {item.id}")


@app.command()
def show(ctx: typer.Context, project: str):
    with errors():
        typer.echo(
            yaml.safe_dump(
                ctx.obj.store.find(project).model_dump(mode="json"), sort_keys=False
            )
        )


@app.command()
def export(ctx: typer.Context, path: Path, overwrite: bool = typer.Option(False)):
    """Export classified, nonsensitive entries; omit device paths and notes."""
    with errors():
        projects.export_projects(ctx.obj, path, overwrite)
        typer.echo(
            "Exported portable metadata; sensitive/unclassified entries and device paths were omitted."
        )


@app.command("import")
def import_projects(ctx: typer.Context, path: Path):
    """Add new IDs from a portable export; preserve existing entries."""
    with errors():
        count = projects.import_projects(ctx.obj, path)
        typer.echo(
            f"Imported {count} new projects; register device checkout paths separately."
        )


@app.command()
def duplicates(ctx: typer.Context):
    groups = duplicate_candidates(ctx.obj.store.catalogue)
    for group in groups:
        typer.echo("Candidate group: " + ", ".join(f"{p.id} ({p.name})" for p in group))
    typer.echo(
        f"{len(groups)} candidate groups. Matching URLs do not prove identical history or files."
    )


register(app)
