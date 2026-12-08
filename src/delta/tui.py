"""Interactive terminal view: project table on the left, details on the right."""
from __future__ import annotations

import os
import subprocess
from typing import ClassVar

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import DataTable, Footer, Input, Static

from delta import config as config_mod
from delta.cli import detail
from delta.machines import load_projects
from delta.machines import save as save_snapshot
from delta.projects import HIDDEN, Project, ago
from delta.scan import scan


class DeltaApp(App):
    TITLE = "Delta"
    CSS = """
    #filter { dock: top; }
    #table { width: 3fr; }
    #side { width: 2fr; border-left: solid $panel; padding: 0 1; }
    """
    BINDINGS: ClassVar = [
        Binding("/", "focus_filter", "Filter"), Binding("r", "rescan", "Rescan"),
        Binding("a", "toggle('attention')", "Attention"), Binding("h", "toggle('hidden')", "Show archived"),
        Binding("o", "open_editor", "Open"), Binding("escape", "focus_table", show=False),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self) -> None:
        super().__init__()
        self.cfg = config_mod.load()
        self.projects: list[Project] = []
        self.attention = self.hidden = False

    def compose(self) -> ComposeResult:
        yield Input(placeholder="Filter by name, tag, path or status", id="filter")
        with Horizontal():
            yield DataTable(id="table", cursor_type="row", zebra_stripes=True)
            with VerticalScroll(id="side"):
                yield Static(id="detail")
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one(DataTable)
        table.add_columns("project", "status", "machines", "last", "flags")
        table.focus()
        self.reload()

    def reload(self) -> None:
        _, self.projects, snaps = load_projects(self.cfg)
        self.sub_title = " · ".join(snaps) or "no scan yet: press r"
        self.refill()

    def visible(self) -> list[Project]:
        q = self.query_one("#filter", Input).value.lower()
        return [p for p in self.projects
                if (self.hidden or p.status not in HIDDEN)
                and (not self.attention or set(p.flags()) - {"stash"})
                and (not q or q in " ".join([p.id, p.name.lower(), p.status, *(p.entry.tags if p.entry else []),
                                             *(c["path"].lower() for _, c in p.checkouts)]))]

    def refill(self) -> None:
        table = self.query_one(DataTable)
        table.clear()
        for p in self.visible():
            table.add_row(p.id, p.status or "-", ",".join(p.machines) or "none", ago(p.last_activity),
                          " ".join(p.flags()), key=p.id)
        self.show_detail()

    def selected(self) -> Project | None:
        table = self.query_one(DataTable)
        if not table.row_count:
            return None
        key = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
        return next((p for p in self.projects if p.id == key), None)

    def show_detail(self) -> None:
        p = self.selected()
        self.query_one("#detail", Static).update(detail(p) if p else "No projects match.")

    def on_data_table_row_highlighted(self, _event: DataTable.RowHighlighted) -> None:
        self.show_detail()

    def on_input_changed(self, _event: Input.Changed) -> None:
        self.refill()

    def action_focus_filter(self) -> None:
        self.query_one("#filter", Input).focus()

    def action_focus_table(self) -> None:
        self.query_one(DataTable).focus()

    def action_toggle(self, name: str) -> None:
        setattr(self, name, not getattr(self, name))
        self.refill()

    def action_rescan(self) -> None:
        self.notify("Scanning…")
        self.run_worker(self._rescan, thread=True, exclusive=True)

    def _rescan(self) -> None:
        catalogue, _, _ = load_projects(self.cfg)
        save_snapshot(self.cfg, scan(self.cfg), catalogue)
        self.call_from_thread(self.reload)
        self.call_from_thread(self.notify, "Scan complete")

    def action_open_editor(self) -> None:
        p = self.selected()
        here = [c for m, c in (p.checkouts if p else []) if m == self.cfg.machine_name]
        if not here:
            self.notify("No copy on this machine", severity="warning")
            return
        try:
            subprocess.Popen([self.cfg.editor, here[0]["path"]], shell=os.name == "nt")
        except OSError as exc:
            self.notify(str(exc), severity="error")
