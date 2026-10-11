"""Compatibility import; shared context no longer depends on terminal commands."""

from delta.application.context import Context, open_context, save_project

__all__ = ["Context", "open_context", "save_project", "errors"]


def errors():
    # Retain the old optional terminal helper without importing CLI for native context users.
    from delta.cli.context import errors as terminal_errors

    return terminal_errors()
