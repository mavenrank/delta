from __future__ import annotations

import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

from delta.application.context import Context, save_project
from delta.application.folders import discovery_roots
from delta.catalogue.access import verify_access
from delta.catalogue.git_runner import fetch_url, root_check, run
from delta.catalogue.models import Project, UpdateMode, path_key
from delta.catalogue.operations import (
    Outcome,
    checkout_path,
    clone,
    fetch,
    record,
    stamp,
    update,
)
from delta.catalogue.publication import publication_plan
from delta.catalogue.source import source_path
from delta.catalogue.store import CatalogueChangedError, CatalogueLockedError


class OperationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["clone", "fetch", "update", "check-remote", "publish-plan"]
    project: str
    path: str = ""
    remote: str = ""
    target: str = ""

    @field_validator("remote")
    @classmethod
    def valid_remote(cls, value):
        return Project.safe_argument(value)

    @model_validator(mode="after")
    def supported_options(self):
        if self.remote and self.action != "check-remote":
            raise ValueError(
                "remote selection is only supported for check-remote; fetch/update use the saved upstream"
            )
        if self.target and self.action != "publish-plan":
            raise ValueError("target selection is only supported for publish-plan")
        if self.action == "publish-plan" and not self.target:
            raise ValueError("select a publication target")
        if not self.project:
            raise ValueError("select a project")
        return self


@dataclass
class PreparedOperation:
    project: Project
    path: str
    remote: str = ""
    url: str = ""


@dataclass
class OperationResult:
    outcome: Outcome
    before: str = ""
    after: str = ""
    advertisement: dict | None = None
    metadata_recorded: bool = True

    def payload(self) -> dict:
        return {
            **asdict(self.outcome),
            "before": self.before,
            "after": self.after,
            "metadata_recorded": self.metadata_recorded,
        }


def prepare_operation(
    context: Context, request: OperationRequest, *, confine_clone: bool = False
) -> PreparedOperation:
    project = context.store.find(request.project)
    if request.action == "clone":
        selected = (
            str(Path(request.path).expanduser().absolute())
            if request.path
            else str(
                source_path(context.config.source_root, project.upstream, project.name)
            )
        )
        if confine_clone:
            roots = [context.config.source_root, *discovery_roots(context)]
            if not any(
                Path(selected).resolve().is_relative_to(Path(r).expanduser().resolve())
                for r in roots
            ):
                raise ValueError(
                    "clone destination must be under a registered folder or the source-library root"
                )
        context.store.check_location(project, selected, context.machine)
    else:
        selected = checkout_path(project, context.machine, request.path)
    verify_access(
        context.store.catalogue, project, context.machine, request.action, selected
    )
    remote = request.remote or project.upstream_remote
    url = ""
    if request.action == "clone":
        url = project.upstream
    elif request.action != "publish-plan":
        root_check(selected)
        url = fetch_url(selected, remote)
    return PreparedOperation(project, selected, remote, url)


def _head(path: str) -> str:
    try:
        return (
            run(path, "rev-parse", "--verify", "HEAD", timeout=10)
            if Path(path).exists()
            else ""
        )
    except (ValueError, OSError):
        return ""


def _record_result(context: Context, project_id: str, outcome: Outcome) -> bool:
    # Only catalogue writes retry. Never repeat a completed Git mutation.
    for attempt in range(3):
        try:
            fresh = context.reload()
            if fresh.machine.casefold() != context.machine.casefold():
                raise ValueError(
                    "device identity changed; inspect the completed checkout"
                )
            project = fresh.store.find(project_id)
            if outcome.action == "clone":
                fresh.store.add_location(project, outcome.path, fresh.machine)
            elif not any(
                c.machine.casefold() == context.machine.casefold()
                and path_key(c.path) == path_key(outcome.path)
                for c in project.checkouts
            ):
                raise ValueError("checkout registration changed during the operation")
            record(project, context.machine, outcome)
            save_project(fresh, project)
            return True
        except (CatalogueChangedError, CatalogueLockedError) as exc:
            if attempt < 2:
                time.sleep(0.02 * (attempt + 1))
                continue
            error = exc
        except (ValueError, OSError) as exc:
            error = exc
        outcome.message += f"; Git operation finished but catalogue result was not recorded: {error}; inspect before retrying"
        return False
    return False


def run_operation(
    context: Context,
    request: OperationRequest,
    *,
    apply: bool = False,
    expected_url: str | None = None,
    confine_clone: bool = False,
    require_batch_opt_in: bool = False,
) -> OperationResult:
    current = context.reload()
    if (
        require_batch_opt_in
        and current.store.find(request.project).update != UpdateMode.FF_ONLY
    ):
        return OperationResult(
            Outcome(request.action, "skipped", "batch update no longer enabled")
        )
    prepared = prepare_operation(current, request, confine_clone=confine_clone)
    project, path = prepared.project, prepared.path
    if expected_url is not None and prepared.url != expected_url:
        raise ValueError(
            "remote endpoint changed while queued; review and resubmit the action"
        )
    if request.action == "publish-plan":
        return OperationResult(
            Outcome(
                "publish-plan",
                "planned",
                publication_plan(project, request.target, current.machine, path),
                path,
            )
        )
    if request.action == "check-remote":
        if not apply:
            return OperationResult(
                Outcome(
                    "check-remote",
                    "planned",
                    f"list branches advertised by {prepared.remote}: {prepared.url}",
                    path,
                )
            )
        before = _head(path)
        output = run(path, "ls-remote", "--heads", "--", prepared.remote, timeout=120)
        branches = {}
        for line in output.splitlines():
            fields = line.split("\t", 1)
            if (
                len(fields) != 2
                or not re.fullmatch(r"[0-9a-f]{40,64}", fields[0])
                or not fields[1].startswith("refs/heads/")
            ):
                raise ValueError("remote returned an invalid branch listing")
            branches[fields[1].removeprefix("refs/heads/")] = fields[0]
        if len(branches) > 2000:
            raise ValueError(
                "remote has more than 2000 branches; listing was not cached"
            )
        return OperationResult(
            Outcome(
                "check-remote",
                "done",
                f"listed {len(branches)} advertised branches; no objects or files downloaded",
                path,
            ),
            before,
            before,
            dict(
                url=prepared.url,
                remote=prepared.remote,
                branches=branches,
                checked=stamp(),
                command_completed=True,
            ),
        )
    before = _head(path) if apply else ""
    outcome = (
        clone(project, Path(path), apply)
        if request.action == "clone"
        else (fetch if request.action == "fetch" else update)(
            project, current.machine, path, apply
        )
    )
    recorded = _record_result(current, project.id, outcome) if apply else True
    return OperationResult(
        outcome, before, _head(path) if apply else "", metadata_recorded=recorded
    )
