from __future__ import annotations

from pathlib import Path

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Select, Static

from delta.application.context import Context
from delta.application.operations import OperationRequest, run_operation
from delta.catalogue.operations import Outcome
from delta.catalogue.source import source_path


class OperationFinished(Message):
    def __init__(
        self, generation: int, apply: bool, outcome: Outcome | None, error: str
    ):
        super().__init__()
        self.generation, self.apply, self.outcome, self.error = (
            generation,
            apply,
            outcome,
            error,
        )


class OperationScreen(ModalScreen[bool]):
    DEFAULT_CSS = """
    OperationScreen { align: center middle; }
    #operation-form { width: 92%; max-width: 100; height: auto; max-height: 90%; padding: 1 2; border: solid #8bb7d2; background: #142430; }
    #operation-result { height: auto; max-height: 18; overflow-y: auto; padding: 1 0; }
    #operation-buttons { height: 3; align: right middle; }
    """

    BINDINGS = [("escape", "close", "Back")]

    def __init__(self, context: Context, project_id: str, action: str):
        super().__init__()
        self.context, self.project_id, self.action = context, project_id, action
        self._generation = 0
        self._applying = False
        self.changed = False

    def compose(self) -> ComposeResult:
        project = self.context.store.find(self.project_id)
        labels = {
            "clone": "Download source",
            "fetch": "Fetch history",
            "update": "Update source files",
            "publish-plan": "Prepare publication plan",
        }
        with Vertical(id="operation-form"):
            yield Static(f"{labels[self.action]} — {project.name}", markup=False)
            if self.action == "clone":
                current = project.checkout(self.context.machine)
                destination = (
                    current.path
                    if current and not Path(current.path).exists()
                    else str(
                        source_path(
                            self.context.config.source_root,
                            project.upstream,
                            project.name,
                        )
                    )
                )
                yield Input(destination, id="operation-path")
            else:
                paths = [
                    (c.path, c.path)
                    for c in project.checkouts
                    if c.machine.casefold() == self.context.machine.casefold()
                ]
                yield Select(
                    paths or [("No checkout on this device", "")],
                    allow_blank=False,
                    value=paths[0][1] if paths else "",
                    id="operation-checkout",
                )
            if self.action == "publish-plan":
                targets = [(t.name, t.name) for t in project.targets]
                yield Select(
                    targets or [("No saved publication target", "")],
                    allow_blank=False,
                    value=targets[0][1] if targets else "",
                    id="operation-target",
                )
            yield Static(
                "Reading current policy and local state...",
                id="operation-result",
                markup=False,
            )
            with Horizontal(id="operation-buttons"):
                yield Button("Back", id="operation-close")
                yield Button("Preview", id="operation-preview")
                if self.action != "publish-plan":
                    yield Button(
                        labels[self.action],
                        id="operation-run",
                        variant="primary",
                        disabled=True,
                    )

    def on_mount(self) -> None:
        self._start(False)

    def _start(self, apply: bool) -> None:
        if self._applying:
            return
        self._generation += 1
        generation = self._generation
        path = (
            self.query_one("#operation-path", Input).value
            if self.action == "clone"
            else str(self.query_one("#operation-checkout", Select).value)
        )
        target = (
            str(self.query_one("#operation-target", Select).value)
            if self.action == "publish-plan"
            else ""
        )
        self._applying = apply
        self.query_one("#operation-result", Static).update(
            "Performing operation..." if apply else "Checking local state..."
        )
        if self.action != "publish-plan":
            self.query_one("#operation-run", Button).disabled = True
        self.query_one("#operation-close", Button).disabled = apply
        self.query_one("#operation-preview", Button).disabled = apply
        self.run_worker(
            lambda: self._perform(path, target, generation, apply),
            thread=True,
            group="operation",
            exclusive=True,
            exit_on_error=False,
        )

    def _perform(self, path: str, target: str, generation: int, apply: bool) -> None:
        outcome = None
        error = ""
        try:
            result = run_operation(
                self.context,
                OperationRequest(
                    action=self.action,
                    project=self.project_id,
                    path=path,
                    target=target,
                ),
                apply=apply,
            )
            outcome = result.outcome
        except (ValueError, OSError) as exc:
            error = str(exc)
        self.post_message(OperationFinished(generation, apply, outcome, error))

    def on_operation_finished(self, event: OperationFinished) -> None:
        if event.generation != self._generation:
            return
        self._applying = False
        self.query_one("#operation-close", Button).disabled = False
        self.query_one("#operation-preview", Button).disabled = False
        if event.error:
            message = f"Blocked: {event.error}"
        else:
            message = f"{event.outcome.state}: {event.outcome.message}"
            if not event.apply and self.action != "publish-plan":
                message += (
                    "\n\nPreview only. Use the action button to perform this operation."
                )
            self.changed |= event.apply and event.outcome.state != "blocked"
        self.query_one("#operation-result", Static).update(message)
        if self.action != "publish-plan":
            self.query_one("#operation-run", Button).disabled = bool(
                event.error or event.apply
            )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.id == "operation-close":
            self.action_close()
        elif event.button.id == "operation-preview":
            self._start(False)
        elif event.button.id == "operation-run":
            self._start(True)

    def action_close(self) -> None:
        if not self._applying:
            self.dismiss(self.changed)
