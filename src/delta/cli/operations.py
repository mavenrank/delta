from __future__ import annotations

from pathlib import Path

import typer

from delta.catalogue.access import verify_access
from delta.catalogue.models import REVIEW_ITEMS, Project, PublishTarget, UpdateMode
from delta.catalogue.operations import clone, fetch, record, update
from delta.catalogue.publication import publication_plan
from delta.catalogue.source import source_path
from delta.cli.context import Context, errors, open_context, save_project


def register(app: typer.Typer) -> None:
    @app.command("clone")
    def clone_project(
        ctx: typer.Context,
        project: str,
        path: str = typer.Option(""),
        apply: bool = typer.Option(False, help="Perform the displayed operation."),
    ):
        context: Context = ctx.obj
        with errors():
            item = context.store.find(project)
            destination = (
                Path(path).expanduser().absolute()
                if path
                else source_path(context.config.source_root, item.upstream, item.name)
            )
            context.store.check_location(item, str(destination), context.machine)
            verify_access(
                context.store.catalogue,
                item,
                context.machine,
                "clone",
                str(destination),
            )
            outcome = clone(item, destination, apply)
            if apply:
                context.store.add_location(item, str(destination), context.machine)
                record(item, context.machine, outcome)
                save_project(context, item)
            typer.echo(f"{outcome.state}: {outcome.message}")
            if not apply:
                typer.echo("Preview only. Add --apply to clone.")

    def managed(
        ctx: typer.Context,
        action: str,
        project: str | None,
        all_projects: bool,
        path: str,
        apply: bool,
    ) -> None:
        context: Context = ctx.obj
        if bool(project) == all_projects:
            raise typer.BadParameter("select a project or --all")
        with errors():
            items = (
                context.store.catalogue.projects
                if all_projects
                else [context.store.find(project)]
            )
            failures = 0
            for item in items:
                if (
                    action == "update"
                    and all_projects
                    and item.update != UpdateMode.FF_ONLY
                ):
                    typer.echo(f"{item.id}: skipped (batch update not enabled)")
                    continue
                try:
                    current = (
                        open_context(context.config_path, str(context.store.path))
                        if apply
                        else context
                    )
                    item = current.store.find(item.id)
                    if (
                        action == "update"
                        and all_projects
                        and item.update != UpdateMode.FF_ONLY
                    ):
                        typer.echo(
                            f"{item.id}: skipped (batch update no longer enabled)"
                        )
                        continue
                    verify_access(
                        current.store.catalogue, item, current.machine, action, path
                    )
                    outcome = (fetch if action == "fetch" else update)(
                        item, current.machine, path, apply
                    )
                    if apply:
                        record(item, current.machine, outcome)
                        save_project(current, item)
                    typer.echo(f"{item.id}: {outcome.state}: {outcome.message}")
                    failures += outcome.state == "blocked"
                except ValueError as exc:
                    failures += 1
                    typer.echo(f"{item.id}: blocked: {exc}")
            if not apply:
                typer.echo(
                    "Preview only; cached state may change after fetching. Add --apply to perform operations."
                )
            if failures:
                raise typer.Exit(1)

    @app.command("fetch")
    def fetch_projects(
        ctx: typer.Context,
        project: str | None = typer.Argument(None),
        all_projects: bool = typer.Option(False, "--all"),
        path: str = typer.Option(""),
        apply: bool = typer.Option(False),
    ):
        """Fetch a selected upstream; never publish or modify checked-out files."""
        managed(ctx, "fetch", project, all_projects, path, apply)

    @app.command("update")
    def update_projects(
        ctx: typer.Context,
        project: str | None = typer.Argument(None),
        all_projects: bool = typer.Option(False, "--all"),
        path: str = typer.Option(""),
        apply: bool = typer.Option(False),
    ):
        """Advance clean source-library branches with --ff-only."""
        managed(ctx, "update", project, all_projects, path, apply)

    @app.command("review")
    def review_project(
        ctx: typer.Context,
        project: str,
        checkpoint: str,
        done: bool = typer.Option(True, "--done/--pending"),
    ):
        context: Context = ctx.obj
        with errors():
            if checkpoint not in REVIEW_ITEMS:
                raise ValueError(
                    "checkpoint must be one of: " + ", ".join(REVIEW_ITEMS)
                )
            item = context.store.find(project)
            data = item.model_dump()
            data["review"][checkpoint] = done
            save_project(context, Project.model_validate(data))
            typer.echo(f"{checkpoint}: {'complete' if done else 'pending'}")

    @app.command("target")
    def add_target(
        ctx: typer.Context,
        project: str,
        name: str,
        url: str = typer.Option(...),
        account: str = typer.Option(
            ..., help="Intended account label; credentials stay in Git."
        ),
        remote: str = typer.Option("origin"),
    ):
        context: Context = ctx.obj
        with errors():
            item = context.store.find(project)
            if item.sensitive:
                raise ValueError("sensitive projects do not accept publication targets")
            target = PublishTarget(name=name, url=url, account=account, remote=remote)
            data = item.model_dump()
            data["targets"] = [
                t.model_dump() for t in item.targets if t.name != name
            ] + [target.model_dump()]
            save_project(context, Project.model_validate(data))
            typer.echo(f"Saved reviewed destination {name}; no Git remote was changed.")

    @app.command("publish-plan")
    def plan(
        ctx: typer.Context,
        project: str,
        target: str = typer.Option(...),
        path: str = typer.Option(""),
    ):
        """Prepare a reviewed manual command; do not create or push a hosted repository."""
        context: Context = ctx.obj
        with errors():
            item = context.store.find(project)
            verify_access(
                context.store.catalogue, item, context.machine, "publish-plan", path
            )
            typer.echo(publication_plan(item, target, context.machine, path))
