from __future__ import annotations

from textual.containers import VerticalScroll
from textual.widgets import Static

from delta.config import Config
from delta.scanner import Repo
from delta.tui.repo_item import RepoItem
from delta.tui.renderer import format_header, format_repo_row


class RepoList(VerticalScroll):
    DEFAULT_CSS = """
    RepoList {
        width: 1fr;
        height: 1fr;
        padding: 0;
        scrollbar-size: 1 1;
    }
    .repo-header {
        background: $boost;
        color: $accent;
        text-style: bold;
        padding: 0 1;
        width: 100%;
        height: 1;
    }
    .repo-divider {
        color: $text-muted;
        padding: 0 1;
        width: 100%;
        height: 1;
    }
    """

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._repos: list[Repo] = []
        self._all_repos: list[Repo] = []
        self._config: Config | None = None
        self._cursor = 0

    def show_loading(self) -> None:
        self.remove_children()
        self._repos = []
        self._all_repos = []
        self._cursor = 0
        self.mount(Static("  Scanning folders...", classes="repo-header"))

    def init_table(self, config: Config) -> None:
        self.remove_children()
        self._repos = []
        self._all_repos = []
        self._config = config
        self._cursor = 0
        self.mount(Static(format_header(), classes="repo-header"))
        self.mount(Static("  " + "-" * 120, classes="repo-divider"))

    def add_repo(self, repo: Repo, all_repos: list[Repo]) -> None:
        self.add_repos([repo], all_repos)

    def add_repos(self, repos: list[Repo], all_repos: list[Repo]) -> None:
        self._repos.extend(repos)
        self._all_repos = all_repos
        items = [
            RepoItem(
                repo=repo,
                display_text=format_repo_row(repo, all_repos, self._config),
            )
            for repo in repos
        ]
        self.mount(*items)
        self._update_selection()

    def set_repos(self, repos: list[Repo], config: Config) -> None:
        self.remove_children()
        self._repos = repos
        self._all_repos = repos
        self._config = config
        self._cursor = 0

        self.mount(Static(format_header(), classes="repo-header"))
        self.mount(Static("  " + "-" * 120, classes="repo-divider"))

        if not repos:
            self.mount(Static("  No repos found. Press 'a' to add a scan folder."))
            return

        self.scroll_y = 0
        for repo in repos:
            row_text = format_repo_row(repo, repos, config)
            self.mount(RepoItem(repo=repo, display_text=row_text))

        self._update_selection()

    def on_scroll_up(self, event) -> None:
        event.prevent_default()
        event.stop()
        self.move_cursor(-1)

    def on_scroll_down(self, event) -> None:
        event.prevent_default()
        event.stop()
        self.move_cursor(1)

    def move_cursor(self, delta: int) -> None:
        if not self._repos:
            return
        new_pos = self._cursor + delta
        if new_pos < 0:
            new_pos = 0
        if new_pos >= len(self._repos):
            new_pos = len(self._repos) - 1
        if new_pos == self._cursor:
            return

        self._cursor = new_pos
        self._update_selection()
        self._scroll_to_cursor()

    def _scroll_to_cursor(self) -> None:
        items = list(self.query(RepoItem))
        if not items or self._cursor >= len(items):
            return
        target_item = items[self._cursor]
        self.scroll_to_widget(target_item, animate=False)

    def _update_selection(self) -> None:
        items = list(self.query(RepoItem))
        for i, item in enumerate(items):
            item.selected = (i == self._cursor)

    def get_selected_repo(self) -> Repo | None:
        if 0 <= self._cursor < len(self._repos):
            return self._repos[self._cursor]
        return None
