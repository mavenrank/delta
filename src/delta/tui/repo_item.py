from __future__ import annotations

from textual.widgets import Static
from textual.reactive import reactive
from textual.message import Message

from delta.scanner import Repo


class RepoSelected(Message):
    def __init__(self, repo: Repo) -> None:
        super().__init__()
        self.repo = repo


class RepoItem(Static):
    DEFAULT_CSS = """
    RepoItem {
        padding: 0 1;
        margin: 0;
        width: 100%;
        height: 1;
    }
    RepoItem.--selected {
        background: $primary;
        color: $text;
        text-style: bold;
    }
    """

    selected = reactive(False)

    def __init__(self, repo: Repo, display_text: str, **kwargs) -> None:
        super().__init__(markup=False, **kwargs)
        self.repo = repo
        self.display_text = display_text

    def render(self) -> str:
        return self.display_text

    def watch_selected(self, value: bool) -> None:
        if value:
            self.add_class("--selected")
        else:
            self.remove_class("--selected")

    def on_click(self) -> None:
        self.post_message(RepoSelected(self.repo))
