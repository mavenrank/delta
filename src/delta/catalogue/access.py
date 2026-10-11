"""Catalogue-aware protections for shared Git stores and protected folder scopes."""
from __future__ import annotations

from pathlib import Path

from delta.catalogue.git_runner import common_dir
from delta.catalogue.models import Catalogue, Project, path_key
from delta.catalogue.policy import require


def protected_ids(catalogue: Catalogue) -> set[str]:
    sensitive = [(c.machine.casefold(), path_key(c.path), path_key(c.git_common_dir) if c.git_common_dir else "")
                 for p in catalogue.projects if p.sensitive for c in p.checkouts]
    blocked = {p.id for p in catalogue.projects if p.sensitive}
    for project in catalogue.projects:
        for checkout in project.checkouts:
            machine, path = checkout.machine.casefold(), path_key(checkout.path)
            common = path_key(checkout.git_common_dir) if checkout.git_common_dir else ""
            if any(machine == other_machine and (
                path == root or path.startswith(root.rstrip("/") + "/") or
                (common and other_common and common == other_common)
            ) for other_machine, root, other_common in sensitive):
                blocked.add(project.id)
    return blocked


def verify_access(catalogue: Catalogue, project: Project, machine: str,
                  action: str, path: str = "") -> None:
    require(project, "publish" if action == "publish-plan" else action)
    if project.id in protected_ids(catalogue):
        raise ValueError("project shares a sensitive folder or Git store; keep its operations local")
    paths = [path] if path else [
        c.path for c in project.checkouts if c.machine.casefold() == machine.casefold()
    ]
    for candidate in paths:
        resolved = Path(candidate).expanduser().resolve()
        common = common_dir(str(resolved))
        for sensitive in catalogue.projects:
            if not sensitive.sensitive:
                continue
            for checkout in sensitive.checkouts:
                if checkout.machine.casefold() != machine.casefold():
                    continue
                root = Path(checkout.path).expanduser().resolve()
                if resolved == root or resolved.is_relative_to(root):
                    raise ValueError("destination is inside a sensitive project; keep its operations local")
                protected_common = common_dir(checkout.path) or checkout.git_common_dir
                if common and protected_common and path_key(common) == path_key(protected_common):
                    raise ValueError("checkout shares Git history with a sensitive project; keep its operations local")
