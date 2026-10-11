from __future__ import annotations

import typer

from delta.cli.context import errors


def register(app):
    @app.command()
    def gui(
        config: str = typer.Option("", "--config", "-c"),
        catalogue: str = typer.Option("", "--catalogue"),
        state_dir: str = typer.Option("", "--state-dir"),
        port: int = typer.Option(8877, min=1024, max=65535),
        dev: bool = typer.Option(
            False, help="Allow the loopback Vite development origin."
        ),
        open_browser: bool = typer.Option(False, "--open"),
    ):
        """Serve the optional browser UI on this device's loopback interface."""
        try:
            import uvicorn

            from delta.web.api import create_app
        except ImportError as exc:
            typer.echo("Install web dependencies first: uv sync --extra web", err=True)
            raise typer.Exit(2) from exc
        url = f"http://127.0.0.1:{port}"
        typer.echo(f"Delta GUI: {url} (this device only)")
        with errors():
            api = create_app(
                config,
                catalogue,
                state_dir,
                port,
                "http://127.0.0.1:5173" if dev else "",
            )
        if open_browser:
            import threading
            import webbrowser

            timer = threading.Timer(1, lambda: webbrowser.open(url))
            timer.daemon = True
            timer.start()
        uvicorn.run(api, host="127.0.0.1", port=port, log_level="warning")
