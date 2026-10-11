from __future__ import annotations

import hashlib
import json
import re
import threading
from dataclasses import asdict
from pathlib import Path
from urllib.parse import urlsplit

from delta.catalogue.access import protected_ids, verify_access
from delta.catalogue.discovery import index_repos
from delta.catalogue.git_runner import fetch_url, root_check, run
from delta.catalogue.models import (
    BranchNote,
    Category,
    FolderRule,
    Project,
    classify,
    machine_id,
    path_key,
)
from delta.catalogue.operations import (
    checkout_path,
    clone,
    fetch,
    record,
    stamp,
    update,
)
from delta.catalogue.source import source_path
from delta.catalogue.store import Store, catalogue_path, duplicate_candidates
from delta.config import load
from delta.scanner import scan_folders_with_git_info
from delta.web.evidence import inspect, optional, read_file
from delta.web.jobs import Queue
from delta.web.state import State


def revision(project):
    return hashlib.sha256(
        json.dumps(project.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()


class Service:
    def __init__(self, config_path, catalogue_override="", state_dir=""):
        self.config_path = config_path
        self.catalogue_override = catalogue_override
        self.lock = threading.RLock()
        cfg = load(config_path)
        self.path = (
            Path(catalogue_override)
            if catalogue_override
            else catalogue_path(cfg, config_path)
        )
        self.state = State(
            Path(state_dir) / "web.sqlite3"
            if state_dir
            else self.path.parent / ".delta-state" / "web.sqlite3"
        )
        self.queue = Queue(self.state, self.execute, self.host)

    def context(self):
        cfg = load(self.config_path)
        return cfg, Store(self.path), cfg.machine or machine_id()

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
        rows = [r.model_dump() for r in store.catalogue.folder_rules]
        registered = {
            path_key(r["path"])
            for r in rows
            if r["machine"].casefold() == machine.casefold()
        }
        rows += [
            dict(
                id="",
                path=p,
                label=Path(p).name,
                machine=machine,
                privacy="standard",
                exclude_export=False,
                legacy=True,
            )
            for p in cfg.scan_folders
            if path_key(p) not in registered
        ]
        return rows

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
            cfg, store, machine = self.context()
            project = store.find(project_id)
            store.add_location(
                project,
                data.path,
                data.machine or machine,
                local=not data.machine or data.machine.casefold() == machine.casefold(),
            )
            store.replace(project)
            store.save()
            return dict(id=project.id)

    def source_root(self, path):
        from delta.config import save

        with self.lock:
            cfg = load(self.config_path)
            cfg.source_root = str(Path(path).expanduser().absolute())
            save(cfg, self.config_path)
            return dict(source_root=cfg.source_root)

    def add_project(self, data):
        with self.lock:
            cfg, store, machine = self.context()
            project = classify(
                Project(
                    name=data.name,
                    upstream=data.upstream,
                    notes=data.notes,
                    tags=data.tags,
                ),
                data.category,
            )
            if data.path:
                store.add_location(
                    project,
                    data.path,
                    data.machine or machine,
                    local=not data.machine
                    or data.machine.casefold() == machine.casefold(),
                )
            store.replace(project)
            store.save()
            return dict(id=project.id)

    def edit_project(self, project_id, data):
        with self.lock:
            cfg, store, machine = self.context()
            project = store.find(project_id)
            if data.revision != revision(project):
                raise ValueError(
                    "project changed since the form opened; refresh before saving"
                )
            project = classify(project, data.category, data.declassify)
            values = project.model_dump()
            values.update(
                data.model_dump(exclude={"category", "declassify", "revision"})
            )
            updated = Project.model_validate(values)
            if updated.category != data.category or (
                data.category
                in {
                    Category.LOCAL,
                    Category.SENSITIVE,
                    Category.UNCLASSIFIED,
                    Category.REFERENCE,
                }
                and updated.publication.value != "local"
            ):
                raise ValueError(
                    "publication stage conflicts with the explicit classification; choose the intended category"
                )
            if updated.sensitive and updated.targets:
                raise ValueError(
                    "remove publication targets before making this entry sensitive"
                )
            store.replace(updated)
            store.save()
            return dict(id=updated.id)

    def add_folder(self, data, rule_id=""):
        with self.lock:
            cfg, store, machine = self.context()
            path = str(Path(data.path).expanduser().absolute())
            old = next(
                (r for r in store.catalogue.folder_rules if r.id == rule_id), None
            )
            if rule_id and not old:
                raise ValueError("folder rule is missing")
            if old and (
                old.path != path or old.machine.casefold() != machine.casefold()
            ):
                raise ValueError(
                    "edit restrictions in place; add a separate rule for another folder/device"
                )
            privacy = data.privacy or (
                "local" if Path(path).name.casefold() == "non-git-code" else "standard"
            )
            exclude = (
                data.exclude_export
                if data.exclude_export is not None
                else privacy in {"local", "sensitive"}
            )
            levels = {"standard": 0, "local": 1, "sensitive": 2}
            if (
                old
                and (
                    levels[privacy] < levels[old.privacy]
                    or (old.exclude_export and not exclude)
                )
                and not data.review_relax
            ):
                raise ValueError(
                    "explicit review is required to lower folder restrictions"
                )
            if any(
                r.id != rule_id
                and r.machine.casefold() == machine.casefold()
                and path_key(r.path) == path_key(path)
                for r in store.catalogue.folder_rules
            ):
                raise ValueError("folder already has a rule")
            rule = FolderRule(
                path=path,
                label=data.label or Path(path).name,
                privacy=privacy,
                exclude_export=exclude,
                machine=machine,
                **({"id": rule_id} if old else {}),
            )
            store.catalogue.folder_rules = [
                r for r in store.catalogue.folder_rules if r.id != rule_id
            ] + [rule]
            store.save()
            return rule.model_dump()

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

    def job_path(self, data):
        cfg, store, machine = self.context()
        project = store.find(data.project_id)
        if data.action == "clone":
            selected = (
                str(Path(data.path).expanduser().absolute())
                if data.path
                else str(source_path(cfg.source_root, project.upstream, project.name))
            )
            allowed_roots = [
                str(Path(cfg.source_root).expanduser().absolute()),
                *cfg.scan_folders,
                *(
                    r.path
                    for r in store.catalogue.folder_rules
                    if r.machine.casefold() == machine.casefold()
                ),
            ]
            if not any(
                Path(selected).resolve().is_relative_to(Path(r).expanduser().resolve())
                for r in allowed_roots
            ):
                raise ValueError(
                    "clone destination must be under a registered folder or the source-library root"
                )
        else:
            selected = checkout_path(project, machine, data.path)
        return cfg, store, machine, project, selected

    def preview(self, data):
        if data.action in {"refresh", "index"}:
            return dict(
                state="planned",
                message="read local state and index only when requested",
            )
        cfg, store, machine, project, path = self.job_path(data)
        verify_access(store.catalogue, project, machine, data.action, path)
        if data.action == "check-remote":
            root_check(path)
            url = fetch_url(path, data.remote or project.upstream_remote)
            return dict(
                state="planned",
                message=f"list branches advertised by {data.remote or project.upstream_remote}: {url}",
            )
        outcome = (
            clone(project, Path(path))
            if data.action == "clone"
            else (fetch if data.action == "fetch" else update)(project, machine, path)
        )
        return asdict(outcome)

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
                roots = list(
                    dict.fromkeys(
                        cfg.scan_folders
                        + [
                            r.path
                            for r in store.catalogue.folder_rules
                            if r.machine.casefold() == machine.casefold()
                        ]
                    )
                )
                repos = scan_folders_with_git_info(roots)
                with self.lock:
                    cfg, store, machine = self.context()
                    count = index_repos(store, repos, machine)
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

        data = SimpleNamespace(**job)
        cfg, store, machine, project, path = self.job_path(data)
        verify_access(store.catalogue, project, machine, action, path)
        current_url = (
            project.upstream
            if action == "clone"
            else fetch_url(path, job["remote"] or project.upstream_remote)
        )
        if current_url != job.get("expected_url"):
            raise ValueError(
                "remote endpoint changed while queued; review and resubmit the action"
            )
        before = (
            optional(path, "rev-parse", "--verify", "HEAD")
            if Path(path).exists()
            else ""
        )
        if action == "check-remote":
            root_check(path)
            remote = job["remote"] or project.upstream_remote
            url = fetch_url(path, remote)
            output = run(path, "ls-remote", "--heads", "--", remote, timeout=120)
            branches = {}
            for line in output.splitlines():
                tip, ref = line.split("\t", 1)
                if not re.fullmatch(r"[0-9a-f]{40,64}", tip) or not ref.startswith(
                    "refs/heads/"
                ):
                    raise ValueError("remote returned an invalid branch listing")
                branches[ref.removeprefix("refs/heads/")] = tip
            if len(branches) > 2000:
                raise ValueError(
                    "remote has more than 2000 branches; listing was not cached"
                )
            self.state.set(
                f"advertised:{project.id}:{path_key(path)}:{remote}",
                dict(
                    url=url, branches=branches, checked=stamp(), command_completed=True
                ),
            )
            return dict(
                state="done",
                message=f"listed {len(branches)} advertised branches; no objects or files downloaded",
                before=before,
                after=before,
            )
        outcome = (
            clone(project, Path(path), True)
            if action == "clone"
            else (fetch if action == "fetch" else update)(project, machine, path, True)
        )
        # Merge only operation timestamps into freshly loaded metadata; never overwrite a concurrent classification.
        with self.lock:
            cfg, store, machine = self.context()
            fresh = store.find(project.id)
            if action == "clone":
                store.add_location(fresh, path, machine)
            record(fresh, machine, outcome)
            store.replace(fresh)
            store.save()
        try:
            self.refresh_one(project.id, path)
        except (ValueError, OSError):
            outcome.message += "; local preview unavailable, inspect the copy"
        return dict(
            **asdict(outcome),
            before=before,
            after=optional(path, "rev-parse", "--verify", "HEAD"),
        )

    def file(self, project_id, path, relative):
        _, _, _, _, selected = self.project(project_id, path)
        return read_file(selected, relative)

    def close(self):
        self.queue.close()
        self.state.close()
