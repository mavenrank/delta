from __future__ import annotations

import typer

from delta.application.operations import OperationRequest, run_operation
from delta.application.projects import set_review, set_target
from delta.catalogue.models import UpdateMode
from delta.cli.context import Context, errors


def register(app: typer.Typer) -> None:
    @app.command("clone")
    def clone_project(
        ctx: typer.Context,
        project: str,
        path: str = typer.Option(""),
        apply: bool = typer.Option(False, help="Perform the displayed operation."),
    ):
        with errors():
            result = run_operation(
                ctx.obj,
                OperationRequest(action="clone", project=project, path=path),
                apply=apply,
            )
            typer.echo(f"{result.outcome.state}: {result.outcome.message}")
            if not apply:
                typer.echo("Preview only. Add --apply to clone.")
            if not result.metadata_recorded:
                raise typer.Exit(1)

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
                    result = run_operation(
                        context,
                        OperationRequest(action=action, project=item.id, path=path),
                        apply=apply,
                        require_batch_opt_in=action == "update" and all_projects,
                    )
                    typer.echo(
                        f"{item.id}: {result.outcome.state}: {result.outcome.message}"
                    )
                    failures += (
                        result.outcome.state == "blocked"
                        or not result.metadata_recorded
                    )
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
        with errors():
            set_review(ctx.obj, project, checkpoint, done)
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
        with errors():
            set_target(
                ctx.obj, project, name=name, url=url, account=account, remote=remote
            )
            typer.echo(f"Saved reviewed destination {name}; no Git remote was changed.")

    @app.command("publish-plan")
    def plan(
        ctx: typer.Context,
        project: str,
        target: str = typer.Option(...),
        path: str = typer.Option(""),
    ):
        """Prepare a reviewed manual command; do not create or push a hosted repository."""
        with errors():
            result = run_operation(
                ctx.obj,
                OperationRequest(
                    action="publish-plan", project=project, path=path, target=target
                ),
            )
            typer.echo(result.outcome.message)
