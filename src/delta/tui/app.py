from __future__ import annotations

from typing import Optional

from textual.app import App, ComposeResult
from textual.widgets import Static
from textual.binding import Binding

from delta.config import Config
from delta.scanner import Repo
from delta.tui.footer import render_header, render_footer, render_scanning
from delta.tui.input_handler import handle_filter_key, handle_add_key, handle_main_key
from delta.tui.repo_list import RepoList
from delta.tui.scanner_worker import RepoBatchMsg, ScanCompleteMsg, run_scan_streaming


class DeltaApp(App):
    DEFAULT_CSS = """
    Screen {
        layout: vertical;
        background: $surface;
    }
    #header {
        height: 1;
        padding: 0 1;
        background: $boost;
        color: $accent;
        text-style: bold;
    }
    #footer {
        height: 3;
        dock: bottom;
        padding: 0 1;
        background: $boost;
        color: $text-muted;
    }
    """

    BINDINGS = [
        Binding("q", "quit", "quit"),
        Binding("r", "refresh", "refresh"),
        Binding("a", "add_folder", "add folder"),
        Binding("slash", "filter", "filter"),
    ]

    def __init__(self, config: Config, config_path: str) -> None:
        super().__init__()
        self.config = config
        self.config_path = config_path
        self.repos: list[Repo] = []
        self.filtered: list[Repo] = []
        self.filtering = False
        self.filter_text = ""
        self.adding = False
        self.add_text = ""
        self.scan_time: float = 0.0
        self.error: Optional[str] = None
        self.scanning = False

    def compose(self) -> ComposeResult:
        yield Static(render_header(), id="header", markup=False)
        yield RepoList(id="repo-list")
        yield Static(render_scanning(), id="footer", markup=False)

    def on_mount(self) -> None:
        self.start_scan()

    def on_resize(self, event) -> None:
        if self.repos and not self.scanning:
            self._reload_table()

    def start_scan(self) -> None:
        self.scanning = True
        self.error = None
        self.repos = []
        self.filtered = []
        self._update_footer(render_scanning())
        repo_list = self.query_one("#repo-list", RepoList)
        repo_list.show_loading()
        self.run_worker(
            lambda: run_scan_streaming(self.config, self.post_message),
            thread=True,
        )

    def on_repo_batch_msg(self, event: RepoBatchMsg) -> None:
        first_batch = not self.repos
        self.repos.extend(event.repos)
        self.filtered = self.repos
        repo_list = self.query_one("#repo-list", RepoList)
        if first_batch:
            repo_list.init_table(self.config)
        repo_list.add_repos(event.repos, self.repos)
        self._update_footer(f"  Scanning... found {event.total_found} repos")

    def on_scan_complete_msg(self, event: ScanCompleteMsg) -> None:
        self.scanning = False
        self.scan_time = event.elapsed
        self.error = event.error
        self.update_footer()

    def _reload_table(self) -> None:
        repo_list = self.query_one("#repo-list", RepoList)
        repo_list.set_repos(self.filtered, self.config)
        self.update_footer()

    def apply_filter(self) -> None:
        if not self.filter_text:
            self.filtered = self.repos
        else:
            lower = self.filter_text.lower()
            self.filtered = [r for r in self.repos if lower in r.name.lower()]
        self._reload_table()

    def update_footer(self) -> None:
        self._update_footer(render_footer(
            len(self.filtered), len(self.repos), self.scan_time,
            self.error, self.filtering, self.filter_text,
            self.adding, self.add_text,
        ))

    def _update_footer(self, text: str) -> None:
        try:
            self.query_one("#footer", Static).update(text)
        except Exception:
            pass

    def action_refresh(self) -> None:
        self.start_scan()

    def action_filter(self) -> None:
        self.filtering = True
        self.filter_text = ""
        self.update_footer()

    def action_add_folder(self) -> None:
        self.adding = True
        self.add_text = ""
        self.update_footer()

    def action_cancel_input(self) -> None:
        if not self.filtering and not self.adding:
            return
        self.filtering = False
        self.filter_text = ""
        self.adding = False
        self.add_text = ""
        self.filtered = self.repos
        self._reload_table()

    def on_key(self, event) -> None:
        if self.filtering:
            handle_filter_key(self, event)
        elif self.adding:
            handle_add_key(self, event)
        else:
            handle_main_key(self, event)
