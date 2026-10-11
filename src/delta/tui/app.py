from __future__ import annotations

from typing import Optional

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal
from textual.widgets import Static

from delta.catalogue.cli_context import open_context
from delta.catalogue.models import Category
from delta.config import Config
from delta.scanner import Repo
from delta.tui.detail_panel import DetailPanel
from delta.tui.footer import render_footer, render_header, render_scanning
from delta.tui.input_handler import handle_add_key, handle_filter_key, handle_main_key
from delta.tui.repo_list import RepoCursorChanged, RepoList
from delta.tui.scanner_worker import RepoBatchMsg, ScanCompleteMsg, run_scan_streaming
from delta.tui.sorting import next_sort_mode, sort_repos


class DeltaApp(App):
    DEFAULT_CSS = """
    Screen { layout: vertical; background: #142430; color: #d9e2e7; }
    #header { height: 1; padding: 0 1; background: #223643; color: #8bb7d2; text-style: bold; }
    #workspace { height: 1fr; }
    #footer { height: auto; min-height: 3; max-height: 5; dock: bottom; padding: 0 1; background: #223643; color: #d9e2e7; }
    """
    BINDINGS = [Binding("ctrl+q", "quit", "Quit", priority=True)]

    def __init__(self, config: Config, config_path: str) -> None:
        super().__init__()
        self.config, self.config_path = config, config_path
        self.repos: list[Repo] = []
        self.filtered: list[Repo] = []
        self.filtering = False
        self.filter_text = ""
        self.adding = False
        self.add_text = ""
        self.scan_time = 0.0
        self.error: Optional[str] = None
        self.scanning = False
        self.sort_mode = "name"
        self.category_filter: Category | None = None
        self._generation = 0
        self._home_screen = None
        self.repo_list = RepoList(id="repo-list")
        self.detail_panel = DetailPanel(id="detail-panel")

    def compose(self) -> ComposeResult:
        yield Static(render_header(), id="header", markup=False)
        with Horizontal(id="workspace"):
            yield self.repo_list
            yield self.detail_panel
        yield Static(render_scanning(), id="footer", markup=False)

    def on_mount(self) -> None:
        self._home_screen = self.screen
        self._layout_width(self.size.width)
        self.start_scan()

    def on_resize(self, event) -> None:
        if self._home_screen:
            self._layout_width(event.size.width)

    def _layout_width(self, width: int) -> None:
        self.detail_panel.display = width >= 130
        self.repo_list.styles.width = "58%" if width >= 130 else "1fr"

    def start_scan(self) -> None:
        self._generation += 1
        generation = self._generation
        self.scanning = True
        self.error = None
        self.repos = []
        self.filtered = []
        self._home_screen.query_one("#footer", Static).update(render_scanning())
        self.repo_list.show_loading()
        self.detail_panel.show_repo(None)
        self.run_worker(
            lambda: run_scan_streaming(self.config, self.post_message, generation, self.config_path),
            thread=True, group="scan", exclusive=True, exit_on_error=False,
        )

    def on_repo_batch_msg(self, event: RepoBatchMsg) -> None:
        if event.generation != self._generation:
            return
        known = {repo.path for repo in self.repos}
        self.repos.extend(repo for repo in event.repos if repo.path not in known)
        self.apply_filter()

    def on_scan_complete_msg(self, event: ScanCompleteMsg) -> None:
        if event.generation != self._generation:
            return
        self.scanning = False
        self.scan_time = event.elapsed
        self.error = event.error
        self.apply_filter()

    def on_repo_cursor_changed(self, event: RepoCursorChanged) -> None:
        self.detail_panel.show_repo(event.repo)

    def on_repo_selected(self, event) -> None:
        self.repo_list.select_repo(event.repo)

    def _reload_table(self) -> None:
        self.repo_list.set_repos(self.filtered, self.config)
        self.update_footer()

    def apply_filter(self) -> None:
        query = self.filter_text.casefold()
        selected = []
        for repo in self.repos:
            category = repo.project.category if repo.project else Category.UNCLASSIFIED
            if self.category_filter and self.category_filter != category:
                continue
            fields = [repo.name, repo.path, repo.project.search_text() if repo.project else category.value]
            if repo.git_info:
                fields.extend([str(repo.git_info.health), *(r.url for r in repo.git_info.remotes)])
            if query in " ".join(fields).casefold():
                selected.append(repo)
        self.filtered = sort_repos(selected, self.sort_mode)
        self._reload_table()

    def update_footer(self) -> None:
        text = render_footer(
            len(self.filtered), len(self.repos), self.scan_time, self.error,
            self.filtering, self.filter_text, self.adding, self.add_text,
            self.sort_mode, self.category_filter.value if self.category_filter else "all",
        )
        if self.scanning:
            text = "Scanning locally...  " + text
        self._update_footer(text)

    def _update_footer(self, text: str) -> None:
        self._home_screen.query_one("#footer", Static).update(text)

    def action_refresh(self) -> None:
        self.start_scan()

    def action_sort(self) -> None:
        self.sort_mode = next_sort_mode(self.sort_mode)
        self.apply_filter()

    def action_category(self) -> None:
        choices = [None, *Category]
        self.category_filter = choices[(choices.index(self.category_filter) + 1) % len(choices)]
        self.apply_filter()

    def action_filter(self) -> None:
        self.filtering = True
        self.adding = False
        self.filter_text = ""
        self.update_footer()

    def action_add_folder(self) -> None:
        self.adding = True
        self.filtering = False
        self.add_text = ""
        self.update_footer()

    def action_catalogue(self) -> None:
        from delta.tui.catalogue_screen import CatalogueScreen
        self.push_screen(CatalogueScreen(self.config, self.config_path))

    def action_manage(self) -> None:
        from delta.tui.project_editor import ProjectEditor
        repo = self.repo_list.get_selected_repo()
        if not repo:
            return
        try:
            self.push_screen(ProjectEditor(open_context(self.config_path), repo=repo),
                             lambda saved: self.start_scan() if saved else None)
        except (ValueError, OSError) as exc:
            self.error = str(exc)
            self.update_footer()

    def action_cancel_input(self) -> None:
        self.filtering = self.adding = False
        self.filter_text = self.add_text = ""
        self.apply_filter()

    def on_key(self, event) -> None:
        if self.screen is not self._home_screen:
            return
        if self.filtering:
            handle_filter_key(self, event)
        elif self.adding:
            handle_add_key(self, event)
        else:
            handle_main_key(self, event)

    def on_paste(self, event) -> None:
        if self.screen is not self._home_screen:
            return
        if self.filtering:
            self.filter_text += event.text.replace("\n", " ")
            self.apply_filter()
        elif self.adding:
            self.add_text += event.text.strip()
            self.update_footer()
        else:
            return
        event.stop()
