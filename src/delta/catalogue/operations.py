from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from delta.catalogue.git_runner import clean_branch, fetch_url, root_check, run
from delta.catalogue.models import Project, machine_id
from delta.catalogue.policy import require
from delta.core.runtime import operation_lock


@dataclass
class Outcome:
    action: str
    state: str
    message: str
    path: str = ""
    fetched: bool = False


def stamp() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def checkout_path(project: Project, machine: str, path: str = "") -> str:
    choices = [c for c in project.checkouts if c.machine.casefold() == machine.casefold()]
    if path:
        requested = Path(path).expanduser().absolute()
        if not any(Path(c.path).expanduser().absolute() == requested for c in choices):
            raise ValueError("requested checkout is not registered to this project on this device")
        return str(requested)
    if len(choices) != 1:
        raise ValueError("select a checkout path when the device has zero or multiple copies")
    return choices[0].path


def _fetch(project: Project, machine: str = "", path: str = "", apply: bool = False) -> Outcome:
    require(project, "fetch")
    path = checkout_path(project, machine or machine_id(), path)
    root_check(path)
    url = fetch_url(path, project.upstream_remote, project.upstream)
    if not apply:
        return Outcome("fetch", "planned", f"fetch {project.upstream_remote}: {url}", path)
    run(path, "fetch", "--no-recurse-submodules", "--", project.upstream_remote, timeout=120)
    return Outcome("fetch", "done", f"fetched {project.upstream_remote}", path, fetched=True)


def _update(project: Project, machine: str = "", path: str = "", apply: bool = False) -> Outcome:
    require(project, "update")
    if project.pin:
        raise ValueError("pinned source copies are not advanced automatically")
    path = checkout_path(project, machine or machine_id(), path)
    branch, original = clean_branch(path)
    if project.branch and project.branch != branch:
        raise ValueError("checked-out branch differs from the saved source branch")
    tracking_remote = run(path, "config", "--get", f"branch.{branch}.remote")
    if tracking_remote != project.upstream_remote:
        raise ValueError("branch tracks a different remote than the selected upstream")
    upstream = run(path, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    fetch_url(path, project.upstream_remote, project.upstream)
    if not apply:
        return Outcome("update", "planned", f"fetch {project.upstream_remote}; advance {branch} to {upstream} with --ff-only", path)
    fetched = _fetch(project, machine, path, apply=True)
    try:
        branch_now, head_now = clean_branch(path)
        if branch_now != branch or head_now != original:
            raise ValueError("checkout changed during fetch; review before retrying")
        target = run(path, "rev-parse", "--verify", upstream)
        if target == original:
            return Outcome("update", "current", "source checkout is already current", path, fetched=True)
        run(path, "merge-base", "--is-ancestor", original, target)
        run(path, "merge", "--ff-only", target, timeout=120)
    except ValueError as exc:
        return Outcome("update", "blocked", f"fetched history; could not advance safely: {exc}", path, fetched=fetched.fetched)
    return Outcome("update", "done", "source checkout advanced without a merge commit", path, fetched=True)


def clone(project: Project, path: Path, apply: bool = False) -> Outcome:
    require(project, "clone")
    if not project.upstream:
        raise ValueError("save an upstream URL before cloning")
    path = path.expanduser().absolute()
    if path.exists():
        raise ValueError("destination already exists; existing folders are never overwritten")
    if not apply:
        return Outcome("clone", "planned", f"clone {project.upstream} into {path}", str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.mkdir()
    except FileExistsError as exc:
        raise ValueError("destination appeared during clone preparation; it was not overwritten") from exc
    args = ["clone", "--origin", project.upstream_remote]
    if project.branch:
        args += ["--branch", project.branch]
    args += ["--", project.upstream, str(path)]
    try:
        run(None, *args, timeout=180)
        if project.pin:
            commit = run(path, "rev-parse", "--verify", "--end-of-options", f"{project.pin}^{{commit}}")
            run(path, "checkout", "--detach", commit)
    except ValueError as exc:
        raise ValueError(f"clone was not completed: {exc}; inspect any files left in {path}") from exc
    return Outcome("clone", "done", "source cloned; existing folders were not touched", str(path), fetched=True)


def record(project: Project, machine: str, outcome: Outcome) -> None:
    checkout = next((c for c in project.checkouts if c.machine.casefold() == machine.casefold()
                     and Path(c.path).absolute() == Path(outcome.path).absolute()), None)
    if not checkout:
        return
    if outcome.fetched:
        checkout.last_fetch = stamp()
    if outcome.action == "update" and outcome.state in {"done", "current"}:
        checkout.last_update = stamp()
    checkout.last_error = outcome.message if outcome.state == "blocked" else ""


def fetch(project: Project, machine: str = "", path: str = "", apply: bool = False) -> Outcome:
    selected = checkout_path(project, machine or machine_id(), path)
    if not apply:
        return _fetch(project, machine, selected, False)
    with operation_lock(selected):
        return _fetch(project, machine, selected, True)


def update(project: Project, machine: str = "", path: str = "", apply: bool = False) -> Outcome:
    selected = checkout_path(project, machine or machine_id(), path)
    if not apply:
        return _update(project, machine, selected, False)
    with operation_lock(selected):
        return _update(project, machine, selected, True)
