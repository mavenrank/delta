"""Command line interface."""
from __future__ import annotations

import json
import sys

import typer
from rich.console import Console
from rich.table import Table

from delta import __version__
from delta import config as config_mod
from delta.gitstate import unpushed
from delta.machines import load_projects, shared_path
from delta.machines import save as save_snapshot
from delta.projects import HIDDEN, Project, ago, find, iso_epoch
from delta.scan import scan as run_scan

app = typer.Typer(no_args_is_help=False, add_completion=False, help="Delta: every project, on every machine.")
config_app = typer.Typer(help="Show or change configuration.")
app.add_typer(config_app, name="config")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
out = Console(highlight=False)

FLAG_STYLE = {"dirty": "yellow", "unpushed": "magenta", "behind": "cyan", "stash": "blue",
              "error": "red", "desync": "bright_red"}


def _cfg() -> config_mod.Config:
    return config_mod.load()


def _fail(message: str) -> None:
    out.print(f"[red]{message}[/red]")
    raise typer.Exit(1)


def _project(query: str) -> tuple:
    cfg = _cfg()
    catalogue, projects, _ = load_projects(cfg)
    try:
        return cfg, catalogue, projects, find(projects, query)
    except LookupError as exc:
        _fail(str(exc))


def _flags(project: Project) -> str:
    return " ".join(f"[{FLAG_STYLE.get(f, 'white')}]{f}[/]" for f in project.flags())


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        list_projects(status=None, machine=None, attention=False, all_=False, as_json=False)


@app.command()
def scan(quiet: bool = typer.Option(False, "--quiet", "-q")) -> None:
    """Inspect this machine's checkouts (read-only) and update its snapshot."""
    cfg = _cfg()
    snap = run_scan(cfg)
    catalogue, _, _ = load_projects(cfg)
    save_snapshot(cfg, snap, catalogue)
    if quiet:
        return
    cs = snap["checkouts"]
    out.print(f"[bold]{cfg.machine_name}[/]: {len(cs)} checkouts "
              f"({sum(1 for c in cs if c.get('changed') or c.get('untracked'))} dirty, "
              f"{sum(1 for c in cs if unpushed(c))} unpushed, "
              f"{sum(1 for c in cs if c.get('private'))} private kept local)")
    out.print(f"Snapshot: {shared_path(cfg)}")


@app.command("ls")
def list_projects(
    status: str | None = typer.Option(None, "--status", "-s", help="Only this status."),
    machine: str | None = typer.Option(None, "--machine", "-m", help="Only projects on this machine."),
    attention: bool = typer.Option(False, "--attention", "-a", help="Only dirty/unpushed/behind/differing."),
    all_: bool = typer.Option(False, "--all", help="Include done, deprecated and archived."),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """List projects across all machines, most recent first."""
    cfg = _cfg()
    _, projects, snaps = load_projects(cfg)
    shown = [p for p in projects
             if (all_ or status or p.status not in HIDDEN)
             and (not status or p.status == status)
             and (not machine or machine in p.machines)
             and (not attention or set(p.flags()) - {"stash"})]
    if as_json:
        print(json.dumps([p.summary() for p in shown], indent=1, ensure_ascii=False))
        return
    table = Table(box=None, pad_edge=False, header_style="bold dim")
    for column in ("project", "status", "machines", "branch", "last", "threads"):
        table.add_column(column, overflow="ellipsis", max_width=28)
    table.add_column("flags", no_wrap=True)
    for p in shown:
        branch = p.checkouts[0][1].get("branch") or "" if p.checkouts else ""
        status_text = p.status or "[dim]-[/]"
        if p.is_stale(cfg.stale_days) and p.status in ("", "active"):
            status_text += " [dim](stale)[/]"
        table.add_row(p.id + (" [dim](private)[/]" if p.private else ""), status_text, ",".join(p.machines) or "[dim]none[/]",
                      branch, ago(p.last_activity), str(len(p.threads) or ""), _flags(p))
    out.print(table)
    out.print(f"[dim]{len(shown)} of {len(projects)} projects - machines: "
              + ", ".join(f"{m} ({ago(_epoch(s.get('taken_at')))})" for m, s in snaps.items()) + "[/]")


def _epoch(iso: str | None) -> int:
    return iso_epoch(iso or "")


@app.command()
def show(project: str) -> None:
    """Everything known about one project: copies, branches, threads, notes."""
    _, _, _, p = _project(project)
    e = p.entry
    out.print(f"[bold]{p.name}[/] [dim]({p.id})[/]  {p.status or 'untracked'}{'  private' if p.private else ''}  {_flags(p)}")
    if e and e.description:
        out.print(e.description)
    for label, value in (("tags", ", ".join(e.tags) if e else ""), ("successor", e.successor if e else ""),
                         ("remotes", ", ".join(k for k in p.keys if not k.startswith("name:")))):
        if value:
            out.print(f"[dim]{label}:[/] {value}")
    for machine, c in p.checkouts:
        out.print(f"\n[bold cyan]{machine}[/] {c['path']}")
        if not c.get("git"):
            out.print(f"  not a Git repository - modified {ago(c.get('last_commit', 0))}")
            continue
        if c.get("error"):
            out.print(f"  [red]{c['error'].splitlines()[0]}[/]")
            continue
        out.print(f"  on [bold]{c.get('branch') or 'detached'}[/] - {ago(c.get('last_commit', 0))} - {c.get('subject', '')}")
        state = [f"{c[k]} {k}" for k in ("changed", "untracked", "stashes") if c.get(k)]
        if c.get("ahead") or c.get("behind"):
            state.append(f"+{c.get('ahead', 0)}/-{c.get('behind', 0)} vs {c.get('upstream')}")
        out.print("  " + (", ".join(state) or "clean"))
        for b in c.get("branches", []):
            if b["gone"]:
                track = "upstream deleted"
            elif b["upstream"]:
                track = f"+{b['ahead']}/-{b['behind']} {b['upstream']}"
            else:
                track = f"no upstream (also on {', '.join(b['on_remote'])})" if b.get("on_remote") else "local only"
            out.print(f"  [dim]branch[/] {b['name']}  [dim]{track}[/]")
        for r in c.get("remote_only", []):
            out.print(f"  [dim]remote only[/] {r}")
    if p.threads:
        out.print("\n[bold]Threads[/]")
        for t in sorted(p.threads, key=lambda t: t.get("updated_at", ""), reverse=True):
            out.print(f"  {t.get('updated_at', '')[:10]}  [dim]{t['machine']}[/]  {t.get('title', '')}")
    if e and (e.links or e.notes):
        out.print("\n[bold]Notes & links[/]")
        for link in e.links:
            out.print(f"  {link}")
        if e.notes:
            out.print("  " + e.notes.replace("\n", "\n  "))


@app.command()
def version() -> None:
    """Print the version."""
    out.print(f"delta {__version__}")


@config_app.command("show")
def config_show() -> None:
    cfg = _cfg()
    out.print(f"[dim]file:[/] {config_mod.config_path()}")
    for key, value in vars(cfg).items():
        out.print(f"{key}: {value}")
    out.print(f"[dim]machine name in use:[/] {cfg.machine_name}")


@config_app.command("path")
def config_path() -> None:
    out.print(str(config_mod.config_path()))


@config_app.command("init")
def config_init() -> None:
    """Write the config file with all settings (keeps existing values)."""
    out.print(f"Wrote {config_mod.save(_cfg())}")


@config_app.command("add")
def config_add(folder: str, private: bool = typer.Option(False, "--private", help="Add as a private folder.")) -> None:
    """Add a scan folder (or a private folder)."""
    cfg = _cfg()
    target = cfg.private_folders if private else cfg.scan_folders
    if folder not in target:
        target.append(folder)
    config_mod.save(cfg)
    out.print(f"Added {folder} to {'private_folders' if private else 'scan_folders'}")
