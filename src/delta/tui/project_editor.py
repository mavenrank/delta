from __future__ import annotations

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Checkbox, Input, Label, Select, Static, TextArea

from delta.application.context import Context, save_project
from delta.application.projects import validate_edit
from delta.catalogue.models import (
    REVIEW_ITEMS,
    Category,
    Project,
    Publication,
    PublishTarget,
    classify,
)
from delta.scanner import Repo


class ProjectEditor(ModalScreen[bool]):
    DEFAULT_CSS = """
    ProjectEditor { align: center middle; }
    #project-form { width: 92%; max-width: 100; height: 92%; border: solid #8bb7d2; background: #142430; }
    #project-fields { height: 1fr; padding: 1 2; }
    #project-fields Label { margin-top: 1; color: #8bb7d2; }
    #project-notes { height: 5; }
    #editor-error { height: auto; color: #d4868d; padding: 0 2; }
    #editor-buttons { height: 3; align: right middle; padding: 0 2; }
    """

    BINDINGS = [("escape", "cancel", "Cancel")]

    def __init__(
        self, context: Context, project: Project | None = None, repo: Repo | None = None
    ):
        super().__init__()
        self.context = context
        self.repo = repo
        existing = project or (
            context.store.by_path(repo.path, context.machine) if repo else None
        )
        self.project = (
            Project.model_validate(existing.model_dump())
            if existing
            else (
                Project(name=repo.name)
                if repo
                else classify(Project(name="New source"), Category.REFERENCE)
            )
        )
        if repo and not existing and repo.git_info:
            from delta.catalogue.models import validate_url

            remote = next(
                (r for r in repo.git_info.remotes if r.direction == "fetch"), None
            )
            candidate = remote.url if remote else ""
            self.project.upstream_remote = remote.name if remote else "origin"
            try:
                self.project.upstream = validate_url(candidate)
            except ValueError:
                pass

    def compose(self) -> ComposeResult:
        project = self.project
        with Vertical(id="project-form"):
            with VerticalScroll(id="project-fields"):
                yield Static("Project settings", markup=False)
                yield Label("Name")
                yield Input(project.name, id="project-name")
                yield Label("Category")
                yield Select(
                    [(c.value, c.value) for c in Category],
                    value=project.category.value,
                    allow_blank=False,
                    id="project-category",
                )
                if project.sensitive:
                    yield Checkbox(
                        "Explicitly remove sensitive restriction when changing category",
                        id="declassify",
                    )
                yield Label("Publication stage")
                yield Select(
                    [(p.value, p.value) for p in Publication],
                    value=project.publication.value,
                    allow_blank=False,
                    id="project-stage",
                )
                yield Static(
                    "Stage records your workflow; it does not change a hosted repository's visibility.",
                    markup=False,
                )
                yield Label("Upstream URL")
                yield Input(project.upstream, id="project-upstream")
                yield Label("Upstream remote name")
                yield Input(project.upstream_remote, id="project-remote")
                yield Label("Source branch (optional)")
                yield Input(project.branch, id="project-branch")
                yield Label("Pinned tag or commit (optional)")
                yield Input(project.pin, id="project-pin")
                yield Checkbox(
                    "Include clean, unpinned source copies in update-all",
                    value=project.update.value == "ff-only",
                    id="project-auto",
                )
                yield Label("Tags (comma-separated)")
                yield Input(", ".join(project.tags), id="project-tags")
                yield Label("Notes")
                yield TextArea(project.notes, id="project-notes")
                yield Label("Publication review for adopted projects")
                for item in REVIEW_ITEMS:
                    yield Checkbox(
                        item.capitalize(),
                        value=project.review[item],
                        id=f"review-{item}",
                    )
                yield Label("Add or update a publication destination (optional)")
                yield Input(
                    "",
                    placeholder="Destination label, e.g. github-personal",
                    id="target-name",
                )
                yield Input(
                    "", placeholder="Git remote name, e.g. github", id="target-remote"
                )
                yield Input("", placeholder="Reviewed push URL", id="target-url")
                yield Input(
                    "", placeholder="Intended account label", id="target-account"
                )
                yield Static(
                    "Existing destinations: "
                    + (", ".join(t.name for t in project.targets) or "none"),
                    markup=False,
                )
            yield Static("", id="editor-error", markup=False)
            with Horizontal(id="editor-buttons"):
                yield Button("Cancel", id="cancel")
                yield Button("Save changes", id="save", variant="primary")

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id != "project-category" or event.value is Select.BLANK:
            return
        category = Category(event.value)
        stage = self.query_one("#project-stage", Select)
        if category != self.project.category:
            if category == Category.PUBLIC:
                stage.value = Publication.PLANNED.value
            elif category == Category.ADOPTED:
                stage.value = Publication.REVIEW.value
            else:
                stage.value = Publication.LOCAL.value
        auto = self.query_one("#project-auto", Checkbox)
        auto.disabled = category != Category.REFERENCE
        if auto.disabled:
            auto.value = False

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "cancel":
            self.dismiss(False)
            return
        if event.button.id != "save":
            return
        try:
            category = Category(self.query_one("#project-category", Select).value)
            declassify = (
                self.query_one("#declassify", Checkbox).value
                if self.project.sensitive
                else False
            )
            project = classify(self.project, category, declassify)
            data = project.model_dump()
            for field, widget in (
                ("name", "project-name"),
                ("upstream", "project-upstream"),
                ("upstream_remote", "project-remote"),
                ("branch", "project-branch"),
                ("pin", "project-pin"),
            ):
                data[field] = self.query_one(f"#{widget}", Input).value
            data["publication"] = self.query_one("#project-stage", Select).value
            data["update"] = (
                "ff-only"
                if self.query_one("#project-auto", Checkbox).value
                else "manual"
            )
            data["tags"] = [
                t.strip()
                for t in self.query_one("#project-tags", Input).value.split(",")
                if t.strip()
            ]
            data["notes"] = self.query_one("#project-notes", TextArea).text
            data["review"] = {
                item: self.query_one(f"#review-{item}", Checkbox).value
                for item in REVIEW_ITEMS
            }
            target_name = self.query_one("#target-name", Input).value.strip()
            if target_name:
                if data["sensitive"]:
                    raise ValueError(
                        "sensitive projects cannot add publication destinations"
                    )
                target = PublishTarget(
                    name=target_name,
                    remote=self.query_one("#target-remote", Input).value,
                    url=self.query_one("#target-url", Input).value,
                    account=self.query_one("#target-account", Input).value,
                )
                data["targets"] = [
                    t.model_dump() for t in project.targets if t.name != target_name
                ] + [target.model_dump()]
            changes = {
                key: value
                for key, value in data.items()
                if key not in {"id", "checkouts", "sensitive", "kind", "publication"}
            }
            changes["publication"] = data["publication"]
            project = validate_edit(
                self.project, changes, category=category, declassify=declassify
            )
            if self.repo:
                self.context.store.add_location(
                    project, self.repo.path, self.context.machine
                )
            save_project(self.context, project)
        except (ValueError, OSError) as exc:
            self.query_one("#editor-error", Static).update(str(exc))
            return
        self.dismiss(True)

    def action_cancel(self) -> None:
        self.dismiss(False)
