"""Split detail panel completed from the user's saved TUI stash."""
from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.message import Message
from textual.widgets import Static

from delta.git_detail import get_branches, get_log
from delta.git_diff import get_diff_summary, get_diff_text
from delta.scanner import Repo
from delta.tui.project_render import policy_text, project_text


class ActivityLoaded(Message):
    def __init__(self, selection: int, text: str):
        super().__init__()
        self.selection, self.text = selection, text


class DetailPanel(VerticalScroll):
    DEFAULT_CSS = """
    DetailPanel { width: 42%; height: 1fr; border-left: solid #223643; scrollbar-size: 1 1; }
    .detail-title { height: auto; padding: 1 2; color: #8bb7d2; text-style: bold; background: #223643; }
    .detail-section { height: auto; padding: 1 2 0 2; color: #8bb7d2; text-style: bold; }
    .detail-body { height: auto; padding: 0 2 1 2; }
    #operation-policy { height: auto; padding: 1 2; color: #d7b56d; }
    """

    can_focus = True

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._selection = 0
        self._current_repo = object()
        self._pending = None
        self._active = False

    def compose(self) -> ComposeResult:
        yield Static("Select a repository", id="selected-title", classes="detail-title", markup=False)
        yield Static("", id="operation-policy", markup=False)
        yield Static("", id="project-metadata", classes="detail-body", markup=False)
        yield Static("Working copy", classes="detail-section", markup=False)
        yield Static("", id="working-summary", classes="detail-body", markup=False)
        yield Static("Activity", classes="detail-section", markup=False)
        yield Static("", id="selected-activity", classes="detail-body", markup=False)

    def show_repo(self, repo: Repo | None) -> None:
        if repo is self._current_repo:
            return
        self._current_repo = repo
        self._selection += 1
        selection = self._selection
        self.query_one("#selected-title", Static).update(
            f"{repo.name}\n{repo.path}" if repo else "Select a repository")
        self.query_one("#operation-policy", Static).update(policy_text(repo.project if repo else None))
        self.query_one("#project-metadata", Static).update(project_text(repo.project) if repo else "")
        self.query_one("#working-summary", Static).update(self._summary(repo) if repo else "")
        self.query_one("#selected-activity", Static).update("Loading local activity..." if repo else "")
        self._pending = (repo, selection) if repo else None
        if self._pending and not self._active:
            self._start_activity()

    def _start_activity(self) -> None:
        repo, selection = self._pending
        self._active = True
        self.run_worker(lambda: self._load_activity(repo, selection), thread=True,
                        group="activity", exit_on_error=False)

    def _load_activity(self, repo: Repo, selection: int) -> None:
        try:
            text = self._activity(repo)
        except Exception as exc:
            text = f"Could not read local activity: {exc}"
        self.post_message(ActivityLoaded(selection, text))

    def on_activity_loaded(self, message: ActivityLoaded) -> None:
        self._active = False
        if message.selection == self._selection:
            self.query_one("#selected-activity", Static).update(message.text)
        elif self._pending:
            self._start_activity()

    @staticmethod
    def _summary(repo: Repo) -> str:
        if repo.discovery_error:
            return repo.discovery_error
        if repo.is_bare:
            return "Bare Git repository; working-tree updates are unavailable."
        if not repo.is_git:
            return "Code folder without local Git tracking. Delta has not initialized a repository."
        info = repo.git_info
        if not info or info.error:
            return f"Git status unavailable: {info.error if info else 'not loaded'}"
        lines = [
            f"Branch: {info.branch}   Health: {info.health}",
            f"Ahead: {info.ahead}   Behind: {info.behind} (local cached refs)",
            f"Files: {info.status.modified} modified / {info.status.staged} staged / {info.status.untracked} untracked",
        ]
        if info.last_commit:
            lines.append(f"Last commit: {info.last_commit.relative_time()} â€” {info.last_commit.message}")
        lines.extend(["", "Remotes:"])
        lines.extend(f"{r.name} ({r.direction}): {r.url}" for r in info.remotes)
        if not info.remotes:
            lines.append("No remotes configured.")
        return "\n".join(lines)

    @staticmethod
    def _activity(repo: Repo) -> str:
        if not repo.is_git:
            return "No Git activity."
        lines = ["Recent commits:"]
        lines.extend(f"{entry.short_hash} {entry.relative_time()} {entry.message}" for entry in get_log(repo.path, 5))
        lines.extend(["", "Branches:"])
        lines.extend(f"{'*' if branch.is_current else ' '} {branch.name}" for branch in get_branches(repo.path)[:10])
        if not repo.is_bare:
            files = get_diff_summary(repo.path) + get_diff_summary(repo.path, staged=True)
            lines.append(f"\nChanged files: {len(files)}")
            lines.extend(f"{item.status} +{item.additions} -{item.deletions} {item.path}" for item in files[:10])
            diff = get_diff_text(repo.path, max_lines=12)
            if diff:
                lines.extend(["", diff])
        return "\n".join(lines)
