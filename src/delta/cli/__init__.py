from __future__ import annotations

import typer

from delta import __version__
from delta import config as cfg_mod
from delta.application.context import open_context
from delta.application.folders import discovery_roots
from delta.cli.catalogue import app as catalogue_app
from delta.cli.configuration import app as config_app
from delta.cli.context import errors
from delta.cli.gui import register as register_gui
from delta.scanner import scan_folders, scan_folders_with_git_info

app = typer.Typer(
    name="delta",
    help="Manage a local project catalogue through the CLI, TUI or browser.",
    no_args_is_help=True,
)
app.add_typer(config_app, name="config")
app.add_typer(catalogue_app, name="catalogue")
register_gui(app)


@app.command()
def tui(
    config_path: str = typer.Option("", "--config", "-c", help="Path to config file"),
) -> None:
    """Open the interactive TUI."""
    with errors():
        cfg = cfg_mod.load(config_path)
        resolved = config_path or cfg_mod.default_path()
        from delta.tui.app import DeltaApp

        DeltaApp(cfg, resolved).run()


@app.command()
def scan(
    config_path: str = typer.Option("", "--config", "-c", help="Path to config file"),
    detail: bool = typer.Option(False, "--detail", "-d", help="Show git details"),
) -> None:
    """Scan folders and print results."""
    with errors():
        folders = discovery_roots(open_context(config_path))
        if not folders:
            typer.echo(
                "No scan folders configured. Use 'delta config add <path>' to add folders."
            )
            raise typer.Exit(1)
        repos = scan_folders_with_git_info(folders) if detail else scan_folders(folders)
        typer.echo(f"found {len(repos)} repos")
        for repo in repos:
            if detail and repo.git_info:
                gi = repo.git_info
                typer.echo(
                    f"  {repo.name:30s}  branch={gi.branch:12s}  health={gi.health!s:10s}  remote={gi.remote_summary():20s}  ({repo.path})"
                )
            else:
                typer.echo(f"  {repo.name} ({repo.path})")


@app.command()
def version() -> None:
    """Show version information."""
    typer.echo(f"delta v{__version__}")
