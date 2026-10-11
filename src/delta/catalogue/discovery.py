from __future__ import annotations

from delta.catalogue.models import Project, validate_url
from delta.catalogue.store import Store
from delta.scanner import Repo


def index_repos(store: Store, repos: list[Repo], machine: str) -> int:
    count = 0
    for repo in repos:
        if store.by_path(repo.path, machine):
            continue
        upstream = ""
        remote_name = "origin"
        if repo.git_info:
            remote = next((r for r in repo.git_info.remotes if r.direction == "fetch"), None)
            candidate = remote.url if remote else ""
            remote_name = remote.name if remote else "origin"
            try:
                upstream = validate_url(candidate)
            except ValueError:
                pass
        project = Project(name=repo.name, upstream=upstream, upstream_remote=remote_name, notes=repo.discovery_error)
        store.add_location(project, repo.path, machine)
        store.replace(project)
        count += 1
    if count:
        store.save()
    return count
