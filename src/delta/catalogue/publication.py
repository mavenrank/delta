from __future__ import annotations

import subprocess

from delta.catalogue.git_runner import clean_branch, run
from delta.catalogue.models import Project, machine_id
from delta.catalogue.operations import checkout_path
from delta.catalogue.policy import require


def publication_plan(project: Project, target_name: str, machine: str = "", path: str = "") -> str:
    require(project, "publish")
    target = next((t for t in project.targets if t.name == target_name), None)
    if not target:
        raise ValueError("select a saved publication target")
    path = checkout_path(project, machine or machine_id(), path)
    branch, _ = clean_branch(path)
    actual = run(path, "remote", "get-url", "--push", "--all", target.remote).splitlines()
    if actual != [target.url]:
        raise ValueError("Git push URLs differ from the reviewed target; inspect them before publication")
    command = subprocess.list2cmdline(["git", "-C", path, "push", target.remote, f"HEAD:refs/heads/{branch}"])
    return (
        f"Project: {project.name}\nTarget: {target.name}\nAccount label: {target.account}\n"
        f"Push URL: {target.url}\nBranch: {branch}\n\n"
        f"Manual command after confirming Git authenticates as the intended account:\n{command}\n\n"
        "No repository was created, pushed or made public by Delta."
    )
