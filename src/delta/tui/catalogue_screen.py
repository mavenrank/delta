from __future__ import annotations

from pathlib import Path

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import VerticalScroll
from textual.screen import Screen
from textual.widgets import DataTable, Footer, Input, Select, Static

from delta.application.context import open_context
from delta.application.folders import index_projects
from delta.catalogue.models import Category, Project
from delta.catalogue.store import duplicate_candidates
from delta.config import Config
from delta.tui.operation_screen import OperationScreen
from delta.tui.project_editor import ProjectEditor
from delta.tui.project_render import policy_text, project_text


class CatalogueScreen(Screen):
    DEFAULT_CSS = """
    CatalogueScreen { background: #142430; color: #d9e2e7; }
    #catalogue-title { height: 2; padding: 0 2; color: #8bb7d2; text-style: bold; }
    #catalogue-table { height: 1fr; }
    #catalogue-details { height: 10; border-top: solid #223643; padding: 0 2; }
    #catalogue-status { height: auto; padding: 0 2; color: #d7b56d; }
    """
    BINDINGS = [
        ("escape", "back", "Back"),
        ("m", "edit", "Edit"),
        ("n", "new", "Add source"),
        ("i", "index", "Index folders"),
        ("d", "duplicates", "Duplicates"),
        ("f", "fetch", "Fetch"),
        ("u", "update", "Update"),
        ("x", "clone", "Download"),
        ("p", "publication", "Publication plan"),
    ]

    def __init__(self, config: Config, config_path: str):
        super().__init__()
        self.config, self.config_path = config, config_path
        self.projects: dict[str, Project] = {}
        self.duplicates_only = False

    def compose(self) -> ComposeResult:
        yield Static(
            "Saved project catalogue — local entries and source URLs",
            id="catalogue-title",
            markup=False,
        )
        yield Input(
            placeholder="Search names, tags, accounts, upstreams and notes",
            id="catalogue-search",
        )
        yield Select(
            [("All categories", "")] + [(c.value, c.value) for c in Category],
            allow_blank=False,
            value="",
            id="catalogue-category",
        )
        yield DataTable(id="catalogue-table", cursor_type="row")
        yield VerticalScroll(
            Static("", id="catalogue-details-text", markup=False),
            id="catalogue-details",
        )
        yield Static("", id="catalogue-status", markup=False)
        yield Footer()

    def on_mount(self) -> None:
        table = self.query_one("#catalogue-table", DataTable)
        table.add_columns(
            "Project", "Category", "Stage", "This device", "Copies", "Upstream"
        )
        self.reload()
        table.focus()

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool | None:
        if action == "back":
            return True
        return isinstance(self.focused, DataTable)

    def reload(self, changed: bool = False) -> None:
        try:
            self.context = open_context(self.config_path)
            self.projects = {p.id: p for p in self.context.store.catalogue.projects}
            self.render_rows()
        except (ValueError, OSError) as exc:
            self.query_one("#catalogue-status", Static).update(str(exc))
            return
        if changed:
            self.app.start_scan()

    def render_rows(self) -> None:
        search = self.query_one("#catalogue-search", Input).value.casefold()
        category = str(self.query_one("#catalogue-category", Select).value)
        candidates = {
            p.id
            for group in duplicate_candidates(self.context.store.catalogue)
            for p in group
        }
        table = self.query_one("#catalogue-table", DataTable)
        previous = self.selected()
        selected_row = 0
        table.clear()
        for project in sorted(self.projects.values(), key=lambda p: p.name.casefold()):
            if search not in project.search_text() or (
                category and project.category.value != category
            ):
                continue
            if self.duplicates_only and project.id not in candidates:
                continue
            locations = [
                c
                for c in project.checkouts
                if c.machine.casefold() == self.context.machine.casefold()
            ]
            status = (
                "not downloaded"
                if not locations
                else (
                    "available"
                    if any(Path(c.path).is_dir() for c in locations)
                    else "missing folder"
                )
            )
            if project.id in candidates:
                status += " / candidate"
            if previous and project.id == previous.id:
                selected_row = table.row_count
            table.add_row(
                Text(project.name),
                Text(project.category.value),
                Text(project.publication.value),
                Text(status),
                str(len(project.checkouts)),
                Text(project.upstream),
                key=project.id,
            )
        if table.row_count:
            table.move_cursor(row=selected_row)
        message = f"{table.row_count} entries"
        if self.duplicates_only:
            message += (
                " — duplicate candidates; histories and files have not been compared"
            )
        if not self.projects:
            message += " — press i to index scanned folders or n to add a source URL"
        self.query_one("#catalogue-status", Static).update(message)
        if not table.row_count:
            self.query_one("#catalogue-details-text", Static).update(
                "No matching projects."
            )

    def selected(self) -> Project | None:
        table = self.query_one("#catalogue-table", DataTable)
        if not table.row_count:
            return None
        return self.projects.get(
            str(table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value)
        )

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        project = self.projects.get(str(event.row_key.value))
        if project:
            self.query_one("#catalogue-details-text", Static).update(
                f"{project.name} / {project.id}\n{policy_text(project)}\n{project_text(project)}"
            )

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        self.action_edit()

    def on_input_changed(self, event: Input.Changed) -> None:
        if event.input.id == "catalogue-search" and hasattr(self, "context"):
            self.render_rows()

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id == "catalogue-category" and hasattr(self, "context"):
            self.render_rows()

    def action_edit(self) -> None:
        project = self.selected()
        if project:
            try:
                context = open_context(self.config_path)
                self.app.push_screen(
                    ProjectEditor(context, project=context.store.find(project.id)),
                    self.reload,
                )
            except (ValueError, OSError) as exc:
                self.query_one("#catalogue-status", Static).update(str(exc))

    def action_new(self) -> None:
        try:
            self.app.push_screen(
                ProjectEditor(open_context(self.config_path)), self.reload
            )
        except (ValueError, OSError) as exc:
            self.query_one("#catalogue-status", Static).update(str(exc))

    def action_index(self) -> None:
        if self.app.scanning:
            self.query_one("#catalogue-status", Static).update(
                "Wait for the local scan to finish, then index folders."
            )
            return
        try:
            context = open_context(self.config_path)
            count = index_projects(context, list(self.app.repos))
            self.reload(changed=True)
            self.query_one("#catalogue-status", Static).update(
                f"Indexed {count} new entries; assign their categories explicitly."
            )
        except (ValueError, OSError) as exc:
            self.query_one("#catalogue-status", Static).update(str(exc))

    def action_duplicates(self) -> None:
        self.duplicates_only = not self.duplicates_only
        self.render_rows()

    def _operation(self, action: str) -> None:
        project = self.selected()
        if project:
            try:
                self.app.push_screen(
                    OperationScreen(open_context(self.config_path), project.id, action),
                    self.reload,
                )
            except (ValueError, OSError) as exc:
                self.query_one("#catalogue-status", Static).update(str(exc))

    def action_fetch(self) -> None:
        self._operation("fetch")

    def action_update(self) -> None:
        self._operation("update")

    def action_clone(self) -> None:
        self._operation("clone")

    def action_publication(self) -> None:
        self._operation("publish-plan")

    def action_back(self) -> None:
        self.app.pop_screen()
