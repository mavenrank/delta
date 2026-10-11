from __future__ import annotations

from textual.containers import VerticalScroll
from textual.message import Message
from textual.widgets import Static

from delta.config import Config
from delta.scanner import Repo
from delta.tui.repo_item import RepoItem
from delta.tui.renderer import format_header, format_repo_row


class RepoCursorChanged(Message):
    def __init__(self, repo: Repo | None) -> None:
        super().__init__()
        self.repo = repo


class RepoList(VerticalScroll):
    can_focus = True
    DEFAULT_CSS = """
    RepoList { width: 58%; height: 1fr; padding: 0; scrollbar-size: 1 1; }
    .repo-header { background: #223643; color: #8bb7d2; text-style: bold; padding: 0 1; width: 100%; height: 1; }
    """

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._repos: list[Repo] = []
        self._cursor = 0

    def show_loading(self) -> None:
        self.remove_children()
        self._repos = []
        self._cursor = 0
        self.mount(Static("Scanning folders...", classes="repo-header", markup=False))

    def set_repos(self, repos: list[Repo], config: Config) -> None:
        previous = self.get_selected_repo()
        selected_path = previous.path if previous else ""
        self.remove_children()
        self._repos = list(repos)
        self._cursor = next((i for i, repo in enumerate(repos) if repo.path == selected_path), 0)
        self.mount(Static(format_header(), classes="repo-header", markup=False))
        if not repos:
            self.mount(Static("No matches. Press a to add a folder, or c to open the saved catalogue.", markup=False))
        else:
            self.mount(*[RepoItem(repo=repo, display_text=format_repo_row(repo, repos, config)) for repo in repos])
        self.call_after_refresh(self._update_selection)

    def move_cursor(self, delta: int) -> None:
        if not self._repos:
            return
        self._cursor = max(0, min(len(self._repos) - 1, self._cursor + delta))
        self._update_selection()
        self._scroll_to_cursor()

    def select_repo(self, repo: Repo) -> None:
        self._cursor = next((i for i, item in enumerate(self._repos) if item.path == repo.path), 0)
        self._update_selection()

    def _scroll_to_cursor(self) -> None:
        items = list(self.query(RepoItem))
        if self._cursor < len(items):
            self.scroll_to_widget(items[self._cursor], animate=False)

    def _update_selection(self) -> None:
        for index, item in enumerate(self.query(RepoItem)):
            item.selected = index == self._cursor
        self.post_message(RepoCursorChanged(self.get_selected_repo()))

    def get_selected_repo(self) -> Repo | None:
        return self._repos[self._cursor] if self._repos else None
