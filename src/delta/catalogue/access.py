"""Effective folder and shared-store policy used by every Delta interface."""
from __future__ import annotations

from pathlib import Path
from delta.catalogue.git_runner import common_dir
from delta.catalogue.models import Catalogue, Project, path_key
from delta.catalogue.policy import require


def within(path: str, root: str) -> bool:
    path, root = path_key(path), path_key(root)
    return path == root or path.startswith(root.rstrip("/") + "/")


def protected_ids(catalogue: Catalogue, for_export: bool = False) -> set[str]:
    scopes = [(r.machine.casefold(), r.path) for r in catalogue.folder_rules
              if r.privacy == "sensitive" or (r.exclude_export if for_export else r.privacy == "local")]
    blocked = {p.id for p in catalogue.projects if p.sensitive}
    blocked.update(p.id for p in catalogue.projects for c in p.checkouts
                   if any(c.machine.casefold() == m and within(c.path, root) for m, root in scopes))
    # Protection propagates across known aliases, including multiple checkouts per project.
    while True:
        protected = [(c.machine.casefold(), c.path, path_key(c.git_common_dir) if c.git_common_dir else "")
                     for p in catalogue.projects if p.id in blocked for c in p.checkouts]
        extra = {p.id for p in catalogue.projects for c in p.checkouts
                 if any(c.machine.casefold() == m and (within(c.path, root) or
                        (common and c.git_common_dir and path_key(c.git_common_dir) == common))
                        for m, root, common in protected)}
        if extra.issubset(blocked):
            return blocked
        blocked |= extra


def verify_access(catalogue: Catalogue, project: Project, machine: str,
                  action: str, path: str = "") -> None:
    require(project, "publish" if action == "publish-plan" else action)
    if project.id in protected_ids(catalogue):
        raise ValueError("project has a sensitive/local folder or protected shared Git store; keep its operations local")
    paths = [path] if path else [c.path for c in project.checkouts if c.machine.casefold() == machine.casefold()]
    roots = [Path(r.path).expanduser().resolve() for r in catalogue.folder_rules
             if r.machine.casefold() == machine.casefold() and r.privacy in {"local", "sensitive"}]
    protected = protected_ids(catalogue)
    for p in catalogue.projects:
        if p.id in protected:
            roots.extend(Path(c.path).expanduser().resolve() for c in p.checkouts
                         if c.machine.casefold() == machine.casefold())
    stores = {path_key(common_dir(str(root))) for root in roots if common_dir(str(root))}
    for candidate in paths:
        resolved = Path(candidate).expanduser().resolve()
        if any(resolved == root or resolved.is_relative_to(root) for root in roots):
            raise ValueError("destination is inside a sensitive/local folder; keep its operations local")
        common = common_dir(str(resolved))
        if common and path_key(common) in stores:
            raise ValueError("checkout shares Git history with a protected project; keep its operations local")
