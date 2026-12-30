"""Command line interface."""
from __future__ import annotations

import json
import os
import sys

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from delta import __version__
from delta import config as config_mod
from delta.gitstate import unpushed
from delta.machines import load_projects, scan_and_save, shared_path
from delta.projects import (
    HIDDEN,
    STATUSES,
    Entry,
    Project,
    ago,
    entry_for,
    find,
    iso_epoch,
    similar,
    slug,
)

app = typer.Typer(no_args_is_help=False, add_completion=False, help="Delta: every project, on every machine.")
config_app = typer.Typer(help="Show or change configuration.")
app.add_typer(config_app, name="config")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(errors="replace")
out = Console(highlight=False)

FLAG_STYLE = {"dirty": "yellow", "unpushed": "magenta", "behind": "cyan", "stash": "blue", "no remote": "bright_black",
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


def _pull_if_stale(cfg: config_mod.Config) -> None:
    """Pull on look: if this machine hasn't synced for a while, refresh in the background (never blocks)."""
    import subprocess

    from delta import gate
    if not cfg.peers or not gate.stale(cfg) or os.environ.get("DELTA_NO_PULL"):
        return
    kwargs: dict = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    try:
        subprocess.Popen([sys.executable, "-m", "delta.gate", "--pull-if-stale"], **kwargs)
    except OSError:
        pass


def _flags(project: Project) -> str:
    return " ".join(f"[{FLAG_STYLE.get(f, 'white')}]{f}[/]" for f in project.flags())


@app.callback(invoke_without_command=True)
def main(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        from delta.tui import DeltaApp
        DeltaApp().run()


@app.command()
def scan(quiet: bool = typer.Option(False, "--quiet", "-q")) -> None:
    """Inspect this machine's checkouts (read-only) and update its snapshot."""
    cfg = _cfg()
    snap = scan_and_save(cfg)
    if quiet:
        return
    cs = snap["checkouts"]
    out.print(f"[bold]{cfg.machine_name}[/]: {len(cs)} checkouts "
              f"({sum(1 for c in cs if c.get('changed') or c.get('untracked'))} dirty, "
              f"{sum(1 for c in cs if unpushed(c))} unpushed, "
              f"{sum(1 for c in cs if c.get('private'))} private kept local)")
    out.print(f"Snapshot: {shared_path(cfg)}")


@app.command()
def sync(
    skip_scan: bool = typer.Option(False, "--no-scan", help="Sync without rescanning first."),
    if_changed: bool = typer.Option(False, "--if-changed", help="Only if something changed (what the schedule runs)."),
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Print only failures."),
) -> None:
    """Scan, then exchange snapshots and the catalogue with every peer (SSH over Tailscale, or a folder)."""
    from delta import gate
    from delta import quiet as calm

    if if_changed:  # the scheduled form: same priority and game rules as delta-gate
        calm.lower_priority()
    cfg = _cfg()
    try:
        reason, results = gate.run(cfg, None if if_changed else "manual", scan=not skip_scan,
                                   busy=calm.busy if if_changed else None)
    except gate.Busy:
        if not quiet:
            out.print("Another sync is running; this one was skipped.")
        return
    if reason is None:
        if not quiet:
            out.print("Nothing changed since the last sync.")
        return
    if not cfg.peers:
        if not quiet:
            out.print("Scanned. No peers configured, so other machines must sync with this one "
                      "(add one with: delta config peer user@host).")
        return
    for peer, outcome in results:
        if not quiet or outcome.startswith("failed"):
            out.print(f"[{'red' if outcome.startswith('failed') else 'green'}]{escape(peer)}[/] {escape(outcome)}")
    if all(o.startswith("failed") for _, o in results):
        raise typer.Exit(1)


@app.command()
def autosync(
    every: int = typer.Option(5, "--every", help="Minutes between change checks (a sync runs only after changes)."),
    off: bool = typer.Option(False, "--off", help="Remove the scheduled sync."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Show what would be registered."),
) -> None:
    """Schedule the change check (`delta-gate`) with the OS scheduler (Task Scheduler, launchd or cron)."""
    from delta import schedule

    if dry_run:
        system, commands, plist = schedule.plan(every, off)
        out.print(f"[dim]{system}[/]")
        for command in commands:
            out.print(escape(" ".join(command)))
        if plist:
            out.print(escape(str(plist)))
        return
    try:
        system = schedule.apply(every, off)
    except (RuntimeError, OSError) as exc:
        _fail(str(exc))
    out.print("Scheduled sync removed." if off else
              f"Change check every {every} min ({system}); it syncs only after changes. Log: {_cfg().cache / 'sync.log'}")


@app.command("projects")
def projects_cmd(as_json: bool = typer.Option(True, "--json", help="Print JSON (the only format).")) -> None:
    """Projects and the folders they live in on every machine, as JSON for other apps (CCS).

    The same body as the app's GET /api/projects; works without the app running, never uses the network."""
    from delta import bridge

    sys.stdout.flush()
    sys.stdout.buffer.write(json.dumps(bridge.export(_cfg()), ensure_ascii=False).encode("utf-8") + b"\n")
    sys.stdout.buffer.flush()


@app.command("ls")
def list_projects(
    status: str | None = typer.Option(None, "--status", "-s", help="Only this status."),
    machine: str | None = typer.Option(None, "--machine", "-m", help="Only projects on this machine."),
    attention: bool = typer.Option(False, "--attention", "-a", help="Only dirty/unpushed/behind/differing."),
    at_risk: bool = typer.Option(False, "--at-risk", help="Only work left uncommitted or unpushed for over a day."),
    all_: bool = typer.Option(False, "--all", help="Include done, deprecated and archived."),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """List projects across all machines, most recent first."""
    cfg = _cfg()
    _pull_if_stale(cfg)
    _, projects, snaps = load_projects(cfg)
    shown = [p for p in projects
             if (all_ or status or p.status not in HIDDEN)
             and (not status or p.status == status)
             and (not machine or machine in p.machines)
             and (not attention or p.needs_attention())
             and (not at_risk or p.at_risk())]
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


def detail(p: Project) -> str:
    """Rich markup describing one project; shared by `show` and the TUI."""
    e, x, lines = p.entry, escape, []
    lines.append(f"[bold]{x(p.name)}[/] [dim]({p.id})[/]  {p.status or 'untracked'}"
                 f"{'  private' if p.private else ''}  {_flags(p)}")
    if e and e.description:
        lines.append(x(e.description))
    for label, value in (("tags", ", ".join(e.tags) if e else ""), ("successor", e.successor if e else ""),
                         ("remotes", ", ".join(k for k in p.keys if not k.startswith("name:")))):
        if value:
            lines.append(f"[dim]{label}:[/] {x(value)}")
    for machine, c in p.checkouts:
        lines.append(f"\n[bold cyan]{x(machine)}[/] {x(c['path'])}")
        if not c.get("git"):
            lines.append(f"  not a Git repository - modified {ago(c.get('last_commit', 0))}")
            continue
        if c.get("error"):
            lines.append(f"  [red]{x(c['error'].splitlines()[0])}[/]")
            continue
        lines.append(f"  on [bold]{x(c.get('branch') or 'detached')}[/] - {ago(c.get('last_commit', 0))}"
                     f" - {x(c.get('subject', ''))}")
        state = [f"{c[k]} {k}" for k in ("changed", "untracked", "stashes") if c.get(k)]
        if c.get("ahead") or c.get("behind"):
            state.append(f"+{c.get('ahead', 0)}/-{c.get('behind', 0)} vs {c.get('upstream')}")
        lines.append("  " + x(", ".join(state) or "clean"))
        for b in c.get("branches", []):
            if b["gone"]:
                track = "upstream deleted"
            elif b["upstream"]:
                track = f"+{b['ahead']}/-{b['behind']} {b['upstream']}"
            else:
                track = f"no upstream (also on {', '.join(b['on_remote'])})" if b.get("on_remote") else "local only"
            lines.append(f"  [dim]branch[/] {x(b['name'])}  [dim]{x(track)}[/]")
        lines += [f"  [dim]remote only[/] {x(r)}" for r in c.get("remote_only", [])]
    if p.threads:
        lines.append("\n[bold]Threads[/]")
        for t in sorted(p.threads, key=lambda t: t.get("updated_at", ""), reverse=True):
            lines.append(f"  {t.get('updated_at', '')[:10]}  [dim]{x(t['machine'])}[/]  {x(t.get('title', ''))}"
                         + (f"  [dim]{x(t['link'])}[/]" if t.get("link") else ""))
    if e and (e.links or e.notes):
        lines.append("\n[bold]Notes & links[/]")
        lines += [f"  {x(link)}" for link in e.links]
        if e.notes:
            lines.append("  " + x(e.notes).replace("\n", "\n  "))
    return "\n".join(lines)


@app.command()
def show(project: str) -> None:
    """Everything known about one project: copies, branches, threads, notes."""
    _, _, _, p = _project(project)
    out.print(detail(p))


def _check_status(status: str | None) -> None:
    if status and status not in STATUSES:
        _fail(f"Status must be one of: {', '.join(STATUSES)}")


@app.command()
def new(
    name: str,
    description: str = typer.Option("", "--description", "-d"),
    tag: list[str] = typer.Option([], "--tag", "-t"),
    status: str = typer.Option("idea", "--status", "-s"),
    force: bool = typer.Option(False, "--force", help="Add even if similar projects exist."),
) -> None:
    """Record a new project idea (warns about near-duplicates first)."""
    _check_status(status)
    cfg = _cfg()
    catalogue, projects, _ = load_projects(cfg)
    pid = slug(name)
    if any(p.id == pid for p in projects):
        _fail(f"'{pid}' already exists: delta show {pid}")
    near = similar(projects, name)
    if near and not force:
        _fail(f"Similar projects exist: {', '.join(near)}. Check them with 'delta show', or add --force.")
    entry = Entry(id=pid, name=name, status=status, description=description, tags=list(tag))
    entry.touch()
    catalogue.entries.append(entry)
    catalogue.save()
    out.print(f"Added [bold]{pid}[/] ({status})")


@app.command("set")
def set_fields(
    project: str,
    status: str | None = typer.Option(None, "--status", "-s", help=f"One of: {', '.join(STATUSES)}"),
    name: str | None = typer.Option(None, "--name"),
    description: str | None = typer.Option(None, "--description", "-d"),
    tag: list[str] = typer.Option([], "--tag", "-t", help="Add a tag."),
    untag: list[str] = typer.Option([], "--untag", help="Remove a tag."),
    private: bool | None = typer.Option(None, "--private/--public", help="Keep out of shared snapshots."),
    successor: str | None = typer.Option(None, "--successor", help="Project that replaces this one."),
    note: str | None = typer.Option(None, "--note", "-n", help="Append a dated note."),
    t3: list[str] = typer.Option([], "--t3", help="Claim every thread of this T3 project (by title)."),
) -> None:
    """Change a project's status, description, tags, privacy, successor or notes."""
    _check_status(status)
    _, catalogue, _, p = _project(project)
    entry = entry_for(catalogue, p)
    for field_name, value in (("status", status), ("name", name), ("description", description),
                              ("private", private), ("successor", successor)):
        if value is not None:
            setattr(entry, field_name, value)
    entry.tags = [t for t in dict.fromkeys(entry.tags + list(tag)) if t not in untag]
    entry.t3_projects = list(dict.fromkeys(entry.t3_projects + list(t3)))
    if note:
        from datetime import date
        entry.notes = (entry.notes + "\n" if entry.notes else "") + f"{date.today().isoformat()}: {note}"
    entry.touch()
    catalogue.save()
    out.print(f"Updated [bold]{entry.id}[/]" + (f" -> {entry.status}" if status else ""))


@app.command()
def link(project: str, ref: str, remove: bool = typer.Option(False, "--remove")) -> None:
    """Attach a URL, thread link or note reference to a project."""
    _, catalogue, _, p = _project(project)
    entry = entry_for(catalogue, p)
    if remove:
        entry.links = [x for x in entry.links if x != ref]
    elif ref not in entry.links:
        entry.links.append(ref)
    entry.touch()
    catalogue.save()
    out.print(f"{'Removed' if remove else 'Linked'} {ref} {'from' if remove else 'to'} [bold]{entry.id}[/]")


IDEA_STATUS = {"concept": "idea", "in-progress": "active", "existing": "active", "done": "done", "archived": "archived"}


@app.command("import-ideas")
def import_ideas(folder: str = typer.Argument("~/project_ideas", help="Folder holding projects.json.")) -> None:
    """Import the old project_ideas catalogue as ideas (existing ids are skipped)."""
    path = config_mod.expand(folder) / "projects.json"
    if not path.exists():
        _fail(f"Not found: {path}")
    cfg = _cfg()
    catalogue, projects, _ = load_projects(cfg)
    known = {p.id for p in projects}
    added = []
    for item in json.loads(path.read_text(encoding="utf-8")).get("projects", []):
        pid = slug(item.get("id") or item.get("name", ""))
        if pid in known:
            continue
        notes = "; ".join(f"{label}: {', '.join(item[key])}" for key, label in
                          (("dependencies", "depends on"), ("enables", "enables")) if item.get(key))
        catalogue.entries.append(Entry(
            id=pid, name=item.get("name", ""), description=item.get("description", ""),
            status=IDEA_STATUS.get(item.get("status", ""), "idea"), notes=notes,
            tags=[f"layer-{item['layer']}"] if item.get("layer") else [],
        ))
        catalogue.entries[-1].touch()
        known.add(pid)
        added.append(pid)
    catalogue.save()
    out.print(f"Imported {len(added)} ideas" + (f": {', '.join(added)}" if added else ""))


@app.command()
def threads(
    unlinked: bool = typer.Option(False, "--unlinked", "-u", help="Only threads not inside any checkout."),
    limit: int = typer.Option(30, "--limit", "-n"),
) -> None:
    """Recent T3 threads on every machine, with the project each belongs to."""
    _, projects, snaps = load_projects(_cfg())
    owner = {(t["machine"], t["id"]): p.id for p in projects for t in p.threads}
    rows = [(m, t) for m, s in snaps.items() for t in s.get("threads", []) if not t.get("archived")]
    rows = [(m, t) for m, t in rows if not unlinked or (m, t["id"]) not in owner]
    rows.sort(key=lambda mt: mt[1].get("updated_at", ""), reverse=True)
    table = Table(box=None, pad_edge=False, header_style="bold dim")
    for column in ("updated", "machine", "project", "thread"):
        table.add_column(column, overflow="ellipsis", no_wrap=True)
    for machine, t in rows[:limit]:
        project = owner.get((machine, t["id"]))
        table.add_row(t.get("updated_at", "")[:10], machine, project or f"[dim]{t.get('t3_project') or '-'}[/]", t["title"])
    out.print(table)


def _network(names: list[str], everything: bool, pull: bool, workers: int) -> None:
    from delta.actions import run

    cfg = _cfg()
    _, projects, _ = load_projects(cfg)
    if not names and not everything:
        _fail("Name the projects to act on, or pass --all for every open project on this machine.")
    try:
        chosen = [find(projects, n) for n in names] if names else [p for p in projects if p.status not in HIDDEN]
    except LookupError as exc:
        _fail(str(exc))
    results = run(chosen, cfg.machine_name, pull=pull, workers=workers)
    for pid, path, outcome in results:
        color = "red" if outcome.startswith("failed") else "dim" if outcome.startswith(("skipped", "up to")) else "green"
        out.print(f"[{color}]{outcome:<12}[/] {pid}  [dim]{escape(path)}[/]")
    scan(quiet=True)
    if any(o.startswith("failed") for _, _, o in results):
        raise typer.Exit(1)


@app.command()
def fetch(
    projects: list[str] = typer.Argument(None, help="Project ids (default: none; see --all)."),
    everything: bool = typer.Option(False, "--all", help="Every open project on this machine."),
    workers: int = typer.Option(2, "--workers", "-w", help="Parallel Git processes."),
) -> None:
    """Download remote history (never changes your files). Skips private projects."""
    _network(projects or [], everything, pull=False, workers=workers)


@app.command()
def pull(
    projects: list[str] = typer.Argument(None, help="Project ids (default: none; see --all)."),
    everything: bool = typer.Option(False, "--all", help="Every open project on this machine."),
    workers: int = typer.Option(2, "--workers", "-w", help="Parallel Git processes."),
) -> None:
    """Fast-forward clean checkouts to their upstream. Skips dirty, ahead, detached and private copies."""
    _network(projects or [], everything, pull=True, workers=workers)


VIS_STYLE = {"public": "green", "private": "magenta", "internal": "magenta", "unreachable": "red",
             "no access": "yellow", "unknown": "yellow", "machine": "cyan", "reachable": "cyan"}


def copy_label(copy: dict) -> str:
    """One copy against one remote, e.g. 'fjora 3 to push'."""
    if copy["tracking"]:
        parts = [f"{copy['ahead']} to push" if copy["ahead"] else "", f"{copy['behind']} to pull" if copy["behind"] else "",
                 "branch deleted on remote" if copy["gone"] else ""]
        state = ", ".join(x for x in parts if x) or "in sync"
    else:
        state = "on remote, not tracked" if copy.get("matched") else "not tracking"
    if only := copy.get("only_here"):
        state += f", {len(only)} branch{'es' if len(only) > 1 else ''} only here"
    return f"{copy['machine']} {state}"


@app.command()
def remotes(
    check: bool = typer.Option(False, "--check", help="Ask GitHub/Codeberg/GitLab (and git) first. Uses the network."),
    account: str | None = typer.Option(None, "--account", "-a", help="Only this owner, e.g. mavenrank or github.com/mavenrank."),
    mine: bool = typer.Option(False, "--mine", help="Only remotes under your accounts."),
    visibility: str | None = typer.Option(None, "--visibility", "-v", help="public, private, unreachable, no access ..."),
    as_json: bool = typer.Option(False, "--json"),
) -> None:
    """Every remote: whose account, public or private, and whether each machine's copy is pushed."""
    cfg = _cfg()
    if check:
        from delta.machines import check_remotes

        with out.status("Checking remotes..."):
            results = check_remotes(cfg)
        out.print(f"Checked {len(results)} remotes from {cfg.machine_name}.")
    _, projects, snaps = load_projects(cfg)
    rows = [(p, r) for p in projects for r in p.remotes
            if (not mine or r["mine"]) and (not visibility or r.get("visibility") == visibility)
            and (not account or account.lower() in (r["account"], r["owner"]))]
    if as_json:
        out.print_json(json.dumps([{"project": p.id, **r} for p, r in rows]))
        return
    table = Table(box=None, header_style="bold")
    for column in ("project", "remote", "visibility", "copies"):
        table.add_column(column)
    for p, r in rows:
        vis = r.get("visibility") or "not checked"
        owner = f"[bold]{escape(r['account'])}[/]" if r["mine"] else f"[dim]{escape(r['account'])}[/]"
        extra = " archived" if r.get("archived") else ""
        extra += " fork" if r.get("fork") else ""
        table.add_row(p.id, f"{owner}/{escape(r['repo'])}", f"[{VIS_STYLE.get(vis, 'white')}]{vis}[/]{extra}",
                      "; ".join(copy_label(c) for c in r["copies"]))
    out.print(table)
    accounts = sorted({a for s in snaps.values() for a in s.get("accounts") or []} | {a.lower() for a in cfg.accounts})
    out.print(f"[dim]Your accounts: {', '.join(accounts) or 'none (sign in with gh, or delta config account host/owner)'}[/]")


@app.command()
def report(
    output: str | None = typer.Option(None, "--out", "-o", help="Where to write the HTML file."),
    open_: bool = typer.Option(False, "--open", help="Open it in the browser."),
) -> None:
    """Write a self-contained HTML dashboard (kept out of the shared data folder)."""
    from delta import report as report_mod

    cfg = _cfg()
    _, projects, snaps = load_projects(cfg)
    path = config_mod.expand(output) if output else cfg.cache / "delta.html"
    report_mod.write(path, report_mod.render(projects, snaps, cfg.stale_days))
    out.print(f"Wrote {path}")
    if open_:
        import webbrowser
        webbrowser.open(path.resolve().as_uri())


@app.command("app")
def app_window(
    port: int = typer.Option(8765, "--port", help="Local port (127.0.0.1 only)."),
    every: int = typer.Option(10, "--every", help="Minutes between automatic syncs while the app runs (0 = off)."),
    foreground: bool = typer.Option(False, "--foreground", help="Run the server in this terminal (Ctrl+C stops it)."),
    no_window: bool = typer.Option(False, "--no-window", help="Don't open a window."),
    serve_only: bool = typer.Option(False, "--serve", hidden=True),
) -> None:
    """Open the live app: every machine's projects, syncing in the background."""
    from delta import server

    url = f"http://127.0.0.1:{port}/"
    if serve_only:
        server.serve(port, every)
        return
    if foreground:
        if not no_window:
            import threading
            threading.Timer(0.8, server.open_window, args=(url,)).start()
        server.serve(port, every, idle_exit=0)
        return
    if not server.running(port):
        try:
            server.start_background(port, every, _cfg().cache / "app.log")
        except (RuntimeError, OSError) as exc:
            _fail(str(exc))
    if not no_window:
        server.open_window(url)
    out.print(f"Delta is running at {url} (it stops by itself a couple of minutes after the window closes).")


@app.command()
def version() -> None:
    """Print the version."""
    out.print(f"delta {__version__}")


@app.command()
def keygen() -> None:
    """Create this machine's Delta-only SSH key (~/.ssh/delta_ed25519) if missing, and print it."""
    import subprocess

    cfg = _cfg()
    key = config_mod.expand(cfg.ssh_key)
    if not key.exists():
        key.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", f"delta@{cfg.machine_name}",
                        "-f", str(key)], check=True)
        out.print(f"Created {key}")
    pub = key.with_name(key.name + ".pub")
    finger = subprocess.run(["ssh-keygen", "-lf", str(pub)], capture_output=True, text=True, check=False).stdout
    out.print(pub.read_text(encoding="utf-8").strip(), soft_wrap=True)
    out.print(f"[dim]{escape(finger.strip())}[/]")


@app.command("hub-line")
def hub_line(
    pubkey: str = typer.Argument(..., help="The peer's delta_ed25519.pub file, or the key text itself."),
    peer: str = typer.Option(..., "--peer", help="The peer's machine name (as in its snapshots)."),
    python: str = typer.Option("", "--python", help="Interpreter for the endpoint (default: this Delta's)."),
    share: str = typer.Option("", "--share", help="The shared data folder (default: data_dir)."),
    hub: str = typer.Option("", "--hub", help="This hub's machine name (default: this machine)."),
) -> None:
    """Print the authorized_keys line that lets a peer's Delta key run only the sync endpoint."""
    import re

    from delta.bundle import MACHINE

    cfg = _cfg()
    path = config_mod.expand(pubkey)
    text = path.read_text(encoding="utf-8").strip() if path.is_file() else pubkey.strip()
    match = re.fullmatch(r"(ssh-ed25519 [A-Za-z0-9+/]+={0,3})(?: (\S+))?", text)
    if not match:
        _fail("Expected one ssh-ed25519 public key.")
    hub = hub or cfg.machine_name
    if not (MACHINE.match(peer) and MACHINE.match(hub)):
        _fail("Machine names are lowercase letters, digits and dashes (up to 32).")
    python, share = python or sys.executable, share or str(cfg.data)
    if any(c in python + share for c in '" \n'):
        _fail("The interpreter and share paths must not contain spaces or quotes.")
    command = f"{python} -I -m delta.endpoint --share {share} --hub {hub} --peer {peer}"
    out.print(f'restrict,command="{command}" {match.group(1)} delta@{peer}', soft_wrap=True)


@app.command()
def backup(list_only: bool = typer.Option(False, "--list", help="Only list the backups.")) -> None:
    """Take today's backup of the shared data now (the schedule does this daily), and list backups."""
    from delta import backup as backup_mod

    cfg = _cfg()
    try:
        if not list_only:
            made = backup_mod.daily(cfg)
            out.print(f"Saved {made}" if made else "Today's backup exists already.")
        for item in backup_mod.available(cfg):
            out.print(f"{item['name']}  {len(item['machines'])} machines"
                      f"{'' if item['catalogue'] else '  (no catalogue)'}  [dim]{escape(item['path'])}[/]")
    except backup_mod.BackupError as exc:
        _fail(str(exc))


@app.command()
def restore(
    name: str = typer.Argument("", help="A backup: YYYY-MM-DD, or pre-restore-... to undo a restore."),
    catalogue_only: bool = typer.Option(False, "--catalogue-only", help="Leave machines/ as it is."),
) -> None:
    """Put a backup of projects.yaml and machines/ back. The state before is kept, so it can be undone."""
    from delta import backup as backup_mod

    cfg = _cfg()
    try:
        if not name:
            for item in backup_mod.available(cfg):
                out.print(f"{item['name']}  {len(item['machines'])} machines")
            out.print("[dim]Restore one with: delta restore <name>[/]")
            return
        done = backup_mod.restore(cfg, name, catalogue_only)
    except backup_mod.BackupError as exc:
        _fail(str(exc))
    out.print(f"Restored {done['restored']}: {done['entries']} catalogue entries"
              f"{', machines ' + ', '.join(done['machines']) if done['machines'] else ''}.")
    out.print(f"Undo with: delta restore {done['undo']}   (other machines get it at the next sync)")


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


@config_app.command("peer")
def config_peer(spec: str, remove: bool = typer.Option(False, "--remove")) -> None:
    """Add a sync peer: user@host[:data_dir] over SSH (Tailscale names work), or a folder path."""
    cfg = _cfg()
    if remove:
        cfg.peers = [p for p in cfg.peers if p != spec]
    elif spec not in cfg.peers:
        cfg.peers.append(spec)
    config_mod.save(cfg)
    out.print(f"Peers: {', '.join(cfg.peers) or 'none'}")


@config_app.command("account")
def config_account(account: str, remove: bool = typer.Option(False, "--remove")) -> None:
    """Mark an owner as yours (host/owner, e.g. github.com/purpledogg-89). gh sign-ins count already."""
    cfg = _cfg()
    account = account.strip().strip("/").lower()
    if account.count("/") != 1:
        _fail("Use host/owner, e.g. github.com/purpledogg-89")
    cfg.accounts = [a for a in cfg.accounts if a.lower() != account] + ([] if remove else [account])
    config_mod.save(cfg)
    scan_and_save(cfg)
    out.print(f"Accounts declared here: {', '.join(cfg.accounts) or 'none'}")


@config_app.command("data-dir")
def config_data_dir(folder: str) -> None:
    """Point Delta at another shared data folder (copy projects.yaml and machines/ there first)."""
    cfg = _cfg()
    cfg.data_dir = folder
    config_mod.save(cfg)
    out.print(f"data_dir: {cfg.data}")


@config_app.command("add")
def config_add(folder: str, private: bool = typer.Option(False, "--private", help="Add as a private folder.")) -> None:
    """Add a scan folder (or a private folder)."""
    cfg = _cfg()
    target = cfg.private_folders if private else cfg.scan_folders
    if folder not in target:
        target.append(folder)
    config_mod.save(cfg)
    out.print(f"Added {folder} to {'private_folders' if private else 'scan_folders'}")
