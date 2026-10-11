from __future__ import annotations

import re
import threading
from pathlib import Path
from urllib.parse import urlsplit

from delta.application.context import Context, open_context
from delta.application.folders import (
    folder_listing,
    index_projects,
    save_folder,
    set_source_root,
)
from delta.application.operations import (
    OperationRequest,
    prepare_operation,
    run_operation,
)
from delta.application.projects import add_location, add_project, edit_project, revision
from delta.catalogue.access import protected_ids, verify_access
from delta.catalogue.git_runner import fetch_url, run
from delta.catalogue.models import BranchNote, path_key
from delta.catalogue.operations import checkout_path, stamp
from delta.catalogue.store import duplicate_candidates
from delta.web.evidence import inspect, optional, read_file
from delta.web.jobs import Queue
from delta.web.state import State


class Service:
    def __init__(self, config_path, catalogue_override="", state_dir=""):
        self.config_path = config_path
        self.catalogue_override = catalogue_override
        self.lock = threading.RLock()
        self.path = open_context(config_path, catalogue_override).store.path
        self.state = State(
            Path(state_dir) / "web.sqlite3"
            if state_dir
            else self.path.parent / ".delta-state" / "web.sqlite3"
        )
        self.queue = Queue(self.state, self.execute, self.host)

    def application_context(self):
        return open_context(self.config_path, str(self.path))

    def context(self):
        context = self.application_context()
        return context.config, context.store, context.machine

    def snapshot_key(self, project, path):
        return f"snapshot:{project.id}:{path_key(path)}"

    def project(self, project_id, path=""):
        cfg, store, machine = self.context()
        project = store.find(project_id)
        selected = checkout_path(project, machine, path)
        return cfg, store, machine, project, selected

    def listing(self):
        cfg, store, machine = self.context()
        blocked = protected_ids(store.catalogue)
        duplicates = {
            p.id for group in duplicate_candidates(store.catalogue) for p in group
        }
        rows = []
        for project in store.catalogue.projects:
            copies = []
            for checkout in project.checkouts:
                here = checkout.machine.casefold() == machine.casefold()
                present = Path(checkout.path).is_dir() if here else None
                cached = (
                    self.state.get(self.snapshot_key(project, checkout.path), {})
                    if here
                    else {}
                )
                copies.append(
                    dict(
                        **checkout.model_dump(),
                        here=here,
                        present=present,
                        status=cached.get("status"),
                        inspected=cached.get("inspected", ""),
                    )
                )
            rows.append(
                dict(
                    **project.model_dump(mode="json"),
                    category=project.category.value,
                    copies=copies,
                    protected=project.id in blocked,
                    duplicate=project.id in duplicates,
                    revision=revision(project),
                )
            )
        return dict(
            projects=rows,
            machine=machine,
            session_label=cfg.session_label,
            folders=self.folders(cfg, store, machine),
            queue=self.queue.settings(),
            version=__import__("delta").__version__,
        )

    def folders(self, cfg, store, machine):
        return folder_listing(Context(store, cfg, self.config_path, machine))

    def refresh_one(self, project_id, path=""):
        cfg, store, machine, project, selected = self.project(project_id, path)
        evidence = inspect(selected, self.state.get("host_mappings", {}))
        evidence["inspected"] = stamp()
        self.state.set(self.snapshot_key(project, selected), evidence)
        return evidence

    def detail(self, project_id, path="", remote=""):
        cfg, store, machine = self.context()
        project = store.find(project_id)
        copies = [
            c for c in project.checkouts if c.machine.casefold() == machine.casefold()
        ]
        selected = checkout_path(project, machine, path) if copies else ""
        try:
            evidence = (
                self.refresh_one(project_id, selected)
                if selected and Path(selected).is_dir()
                else {}
            )
        except ValueError as exc:
            from delta.web.evidence import files

            evidence = dict(
                git=False,
                status=dict(branch="unknown", health="unreadable", error=str(exc)),
                files=files(selected) if selected else [],
                refs=[],
                remotes=[],
                history=[],
            )
        # Policy can change during inspection; reload before presenting actions.
        cfg, store, machine = self.context()
        project = store.find(project_id)
        allowed, reason = False, ""
        try:
            verify_access(store.catalogue, project, machine, "fetch", selected)
            allowed = True
        except ValueError as exc:
            reason = str(exc)
        selected_remote = remote or project.upstream_remote
        url = next(
            (
                r["url"]
                for r in evidence.get("remotes", [])
                if r["name"] == selected_remote and r["direction"] == "fetch"
            ),
            "",
        )
        advertisement = self.state.get(
            f"advertised:{project.id}:{path_key(selected)}:{selected_remote}", {}
        )
        if advertisement.get("url") != url:
            advertisement = {}  # endpoint change invalidates the old evidence
        refs = evidence.get("refs", [])
        local = {r["name"]: r for r in refs if r["local"]}
        cached = {}
        # Resolve cached branch identity from the selected remote's actual fetch refspecs.
        # A custom destination such as refs/archive/* is not an absent cached branch.
        refspecs = (
            optional(
                selected, "config", "--get-all", f"remote.{selected_remote}.fetch"
            ).splitlines()
            if selected
            else []
        )
        for spec in refspecs:
            if spec.startswith("^") or ":" not in spec:
                continue
            source, destination = spec.lstrip("+").split(":", 1)
            if not source.startswith("refs/heads/"):
                continue
            pattern = "^" + re.escape(destination).replace(r"\*", "(.*)") + "$"
            for ref in refs:
                match = re.match(pattern, ref["ref"])
                if match:
                    branch = source.removeprefix("refs/heads/")
                    if "*" in branch and match.groups():
                        branch = branch.replace("*", match.group(1))
                    cached[branch] = ref

        advertised = advertisement.get("branches", {})
        available = set()
        tips = sorted(set(advertised.values()))
        if tips and selected:
            result = run(
                selected,
                "cat-file",
                "--batch-check=%(objectname) %(objecttype)",
                input=("\n".join(tips) + "\n").encode(),
                timeout=10,
            )
            available = {
                line.split()[0]
                for line in result.splitlines()
                if line.endswith(" commit")
            }
        rows = []
        for name in sorted(set(local) | set(cached) | set(advertised)):
            local_ref, cached_ref, tip = (
                local.get(name),
                cached.get(name),
                advertised.get(name, ""),
            )
            stored_tip = tip in available
            key = (
                f"branch:{project.id}:{machine}:{path_key(selected)}:refs/heads/{name}"
            )
            note = self.state.get(key, BranchNote().model_dump())
            rows.append(
                dict(
                    name=name,
                    local=local_ref,
                    cached=cached_ref,
                    advertised=tip or None,
                    tip_present=stored_tip,
                    **note,
                )
            )
        evidence["branches"] = rows
        evidence["advertisement"] = advertisement
        evidence["selected_remote"] = selected_remote
        evidence["fetch_refspecs"] = refspecs
        if not allowed:
            for r in evidence.get("remotes", []):
                r["web_url"] = ""
            for c in evidence.get("history", []):
                c["web_url"] = ""
        return dict(
            project=project.model_dump(mode="json"),
            category=project.category.value,
            revision=revision(project),
            selected_path=selected,
            machine=machine,
            evidence=evidence,
            network_allowed=allowed,
            reason=reason,
        )

    def add_location(self, project_id, data):
        with self.lock:
            project = add_location(
                self.application_context(), project_id, data.path, data.machine
            )
            return dict(id=project.id)

    def source_root(self, path):
        with self.lock:
            return dict(source_root=set_source_root(self.application_context(), path))

    def add_project(self, data):
        with self.lock:
            project = add_project(self.application_context(), **data.model_dump())
            return dict(id=project.id)

    def edit_project(self, project_id, data):
        with self.lock:
            project = edit_project(
                self.application_context(),
                project_id,
                data.model_dump(exclude={"category", "declassify", "revision"}),
                category=data.category,
                declassify=data.declassify,
                expected_revision=data.revision,
            )
            return dict(id=project.id)

    def add_folder(self, data, rule_id=""):
        with self.lock:
            return save_folder(
                self.application_context(), **data.model_dump(), rule_id=rule_id
            ).model_dump()

    def branch_note(self, project_id, path, name, note):
        cfg, store, machine, project, selected = self.project(project_id, path)
        if (
            not name
            or name.startswith("-")
            or any(c in name for c in ("\n", "\r", "\0"))
        ):
            raise ValueError("invalid branch name")
        # Labels apply to a full local ref identity, never to ambiguous remote branch names.
        if optional(selected, "show-ref", "--verify", f"refs/heads/{name}") == "":
            raise ValueError("lifecycle labels require an existing local branch")
        self.state.set(
            f"branch:{project.id}:{machine}:{path_key(selected)}:refs/heads/{name}",
            note.model_dump(),
        )
        return note.model_dump()

    def operation_request(self, data):
        return OperationRequest(
            action=data.action,
            project=data.project_id,
            path=data.path,
            remote=data.remote,
        )

    def job_path(self, data):
        context = self.application_context()
        if data.action == "refresh":
            project = context.store.find(data.project_id)
            selected = checkout_path(project, context.machine, data.path)
        else:
            prepared = prepare_operation(
                context, self.operation_request(data), confine_clone=True
            )
            project, selected = prepared.project, prepared.path
        return context.config, context.store, context.machine, project, selected

    def preview(self, data):
        if data.action in {"refresh", "index"}:
            return dict(
                state="planned",
                message="read local state and index only when requested",
            )
        return run_operation(
            self.application_context(), self.operation_request(data), confine_clone=True
        ).payload()

    def submit(self, data):
        self.preview(data)
        expected_url = ""
        if data.project_id:
            _, _, _, project, path = self.job_path(data)
            if data.action not in {"refresh", "index"}:
                expected_url = (
                    project.upstream
                    if data.action == "clone"
                    else fetch_url(path, data.remote or project.upstream_remote)
                )
        else:
            path = ""
        return self.queue.submit(
            data.action, data.project_id, path, data.remote, expected_url
        )

    def host(self, job):
        if job["action"] in {"refresh", "index"}:
            return ""
        cfg, store, machine = self.context()
        project = store.find(job["project_id"])
        url = (
            project.upstream
            if job["action"] == "clone"
            else fetch_url(job["path"], job["remote"] or project.upstream_remote)
        )
        parsed = urlsplit(url)
        if parsed.hostname:
            return parsed.hostname.casefold()
        if "@" in url and ":" in url:
            return url.split("@", 1)[1].split(":", 1)[0].casefold()
        return "local-file"

    def execute(self, job):
        action = job["action"]
        if action in {"refresh", "index"}:
            cfg, store, machine = self.context()
            if action == "index":
                with self.lock:
                    count = index_projects(self.application_context())
                return dict(
                    state="done",
                    message=f"indexed {count} new entries in place; classify them before remote actions",
                )
            inspected, skipped = 0, 0
            for project in (
                [store.find(job["project_id"])]
                if job["project_id"]
                else store.catalogue.projects
            ):
                choices = [
                    c
                    for c in project.checkouts
                    if c.machine.casefold() == machine.casefold()
                    and (not job["path"] or path_key(c.path) == path_key(job["path"]))
                ]
                for c in choices:
                    try:
                        self.refresh_one(project.id, c.path)
                        inspected += 1
                    except (ValueError, OSError) as exc:
                        skipped += 1
                        self.state.set(
                            self.snapshot_key(project, c.path),
                            dict(
                                inspected=stamp(),
                                status=dict(
                                    branch="unknown", health="unknown", error=str(exc)
                                ),
                            ),
                        )
            return dict(
                state="done",
                message=f"refreshed {inspected} local copies; {skipped} unavailable or unreadable; no network",
            )
        from types import SimpleNamespace

        request = self.operation_request(SimpleNamespace(**job))
        result = run_operation(
            self.application_context(),
            request,
            apply=True,
            expected_url=job.get("expected_url"),
            confine_clone=True,
        )
        path = result.outcome.path
        if result.advertisement is not None:
            advertisement = result.advertisement
            remote = advertisement["remote"]
            self.state.set(
                f"advertised:{job['project_id']}:{path_key(path)}:{remote}",
                advertisement,
            )
        else:
            try:
                self.refresh_one(job["project_id"], path)
            except (ValueError, OSError):
                result.outcome.message += (
                    "; local preview unavailable, inspect the copy"
                )
        return result.payload()

    def file(self, project_id, path, relative):
        _, _, _, _, selected = self.project(project_id, path)
        return read_file(selected, relative)

    def close(self):
        self.queue.close()
        self.state.close()
