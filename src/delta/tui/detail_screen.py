from __future__ import annotations

from textual.app import ComposeResult
from textual.screen import Screen
from textual.widgets import Static, DataTable, Header, Footer
from textual.containers import VerticalScroll
from textual.binding import Binding

from delta.scanner import Repo
from delta.git_info import Info
from delta.tui.project_render import policy_text, project_text
from delta.git_detail import get_stash, StashEntry
from delta.tui.detail_render import (
    render_header, render_remotes, render_diff, render_stash,
    populate_log_table, populate_branch_table,
)


class DetailScreen(Screen):
    DEFAULT_CSS = """
    DetailScreen {
        background: $surface;
    }
    #detail-header {
        height: auto;
        max-height: 6;
        padding: 1 2;
        background: $boost;
        color: $text;
    }
    #detail-scroll {
        height: 1fr;
    }
    .section-title {
        text-style: bold;
        color: $accent;
        padding: 1 2 0 2;
    }
    .section-content {
        padding: 0 2;
    }
    """

    BINDINGS = [
        Binding("escape", "pop_screen", "back"),
        Binding("q", "pop_screen", "back"),
    ]

    def __init__(self, repo: Repo, **kwargs) -> None:
        super().__init__(**kwargs)
        self.repo = repo
        self.gi: Info | None = repo.git_info

    def compose(self) -> ComposeResult:
        yield Header(show_clock=False)
        yield VerticalScroll(id="detail-scroll")
        yield Footer()

    def on_mount(self) -> None:
        scroll = self.query_one("#detail-scroll", VerticalScroll)
        scroll.mount(Static(render_header(self.repo, self.gi), id="detail-header", markup=False))
        scroll.mount(Static(policy_text(self.repo.project), classes="section-title", markup=False))
        scroll.mount(Static(project_text(self.repo.project), classes="section-content", markup=False))

        if not self.gi:
            scroll.mount(Static("  No git information available."))
            return

        scroll.mount(Static("  Remotes", classes="section-title"))
        scroll.mount(Static(render_remotes(self.gi), classes="section-content", markup=False))

        scroll.mount(Static("  Recent Commits", classes="section-title"))
        log_table = DataTable(id="log-table", cursor_type="row")
        log_table.add_column("Hash", width=8)
        log_table.add_column("Message", width=50)
        log_table.add_column("Author", width=15)
        log_table.add_column("When", width=10)
        log_table.add_column("Refs", width=20)
        scroll.mount(log_table)

        scroll.mount(Static("  Branches", classes="section-title"))
        branch_table = DataTable(id="branch-table", cursor_type="row")
        branch_table.add_column("", width=2)
        branch_table.add_column("Branch", width=25)
        branch_table.add_column("Tracking", width=20)
        branch_table.add_column("Status", width=15)
        scroll.mount(branch_table)

        scroll.mount(Static("  Changes (unstaged)", classes="section-title"))
        scroll.mount(Static(render_diff(self.repo.path, staged=False), classes="section-content", markup=False))

        scroll.mount(Static("  Changes (staged)", classes="section-title"))
        scroll.mount(Static(render_diff(self.repo.path, staged=True), classes="section-content", markup=False))

        stash = get_stash(self.repo.path)
        if stash:
            scroll.mount(Static("  Stash", classes="section-title"))
            scroll.mount(Static(render_stash(stash), classes="section-content", markup=False))

        populate_log_table(log_table, self.repo.path)
        populate_branch_table(branch_table, self.repo.path)
