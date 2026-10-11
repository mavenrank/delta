"""Terminal error translation and compatibility re-exports of shared context."""

from contextlib import contextmanager

import typer

from delta.application.context import Context, open_context, save_project

__all__ = ["Context", "errors", "open_context", "save_project"]


@contextmanager
def errors():
    try:
        yield
    except (ValueError, OSError) as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(2) from exc
