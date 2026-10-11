from __future__ import annotations

import os

import typer

from delta import config as cfg_mod
from delta.application.context import open_context
from delta.application.folders import discovery_roots, folder_listing
from delta.cli.context import errors

app = typer.Typer(name="config", help="Manage delta configuration.")


@app.command("show")
def config_show(
    config_path: str = typer.Option("", "--config", "-c", help="Path to config file"),
) -> None:
    """Show current configuration and effective discovery scope."""
    with errors():
        context = open_context(config_path)
        cfg = context.config
        typer.echo(f"Config file: {config_path or cfg_mod.default_path()}")
        typer.echo(f"Scan folders ({len(cfg.scan_folders)}):")
        for folder in cfg.scan_folders:
            typer.echo(f"  - {folder}")
        typer.echo(f"Editor: {cfg.editor}")
        typer.echo(f"Path mode: {cfg.columns.path}")
        typer.echo(
            f"Stale detection: {'on' if cfg.stale.enabled else 'off'} ({cfg.stale.threshold_days} days)"
        )
        typer.echo(f"Device: {context.machine}")
        typer.echo(f"Catalogue: {context.store.path}")
        typer.echo(f"Source library: {cfg.source_root}")
        typer.echo(f"Session label: {cfg.session_label}")
        roots = discovery_roots(context)
        typer.echo(f"Effective scan folders ({len(roots)}):")
        for folder in roots:
            typer.echo(f"  - {folder}")
        for rule in folder_listing(context):
            if rule[
                "machine"
            ].casefold() == context.machine.casefold() and not rule.get("legacy"):
                typer.echo(
                    f"  Rule: {rule['path']} privacy={rule['privacy']} exclude_export={rule['exclude_export']}"
                )


@app.command("add")
def config_add(
    folder: str = typer.Argument(..., help="Folder path to add to scan list"),
    config_path: str = typer.Option("", "--config", "-c", help="Path to config file"),
) -> None:
    """Add a legacy discovery root; privacy rules are managed in Folders & rules."""
    try:
        cfg = cfg_mod.load(config_path)
        cfg_mod.add_folder(cfg, folder)
        cfg_mod.save(cfg, config_path or cfg_mod.default_path())
        typer.echo(f"Added: {folder}")
    except (ValueError, OSError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1) from exc


@app.command("path")
def config_path_cmd(
    config_path: str = typer.Option("", "--config", "-c", help="Path to config file"),
) -> None:
    """Show the config file path."""
    typer.echo(config_path or cfg_mod.default_path())


@app.command("init")
def config_init(
    config_path: str = typer.Option("", "--config", "-c", help="Path to config file"),
) -> None:
    """Create a default config file if it doesn't exist."""
    with errors():
        resolved = config_path or cfg_mod.default_path()
        if os.path.exists(os.path.expanduser(resolved)):
            typer.echo(f"Config already exists: {resolved}")
        else:
            cfg_mod.save(cfg_mod.Config(), resolved)
            typer.echo(f"Created: {resolved}")
