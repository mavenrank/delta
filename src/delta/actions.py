"""Explicit network actions on this machine's checkouts: fetch, and fast-forward-only pull."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from delta.gitstate import GitError, git, inspect
from delta.projects import Project


def _blocked(project: Project, c: dict, pull: bool) -> str | None:
    if project.private or c.get("private"):
        return "private"
    if not c.get("git") or c.get("error"):
        return "not a working Git checkout"
    if not c.get("remotes"):
        return "no remotes"
    if pull:
        if c.get("detached") or not c.get("upstream"):
            return "no upstream branch"
        if c.get("changed"):
            return "uncommitted changes"
        if c.get("ahead"):
            return "local commits not pushed (would not fast-forward)"
    return None


def run(projects: list[Project], machine: str, pull: bool = False, workers: int = 2) -> list[tuple[str, str, str]]:
    """Return (project, path, outcome) for every checkout on this machine."""
    jobs, results = [], []
    for p in projects:
        for m, c in p.checkouts:
            if m != machine:
                continue
            if c.get("git") and not (p.private or c.get("private")):
                c = {**inspect(c["path"]), "private": c.get("private")}  # never act on a stale snapshot
            reason = _blocked(p, c, pull)
            if reason:
                results.append((p.id, c["path"], f"skipped: {reason}"))
            else:
                jobs.append((p.id, c))

    def work(job: tuple[str, dict]) -> tuple[str, str, str]:
        pid, c = job
        try:
            if pull:
                before = git(c["path"], "rev-parse", "HEAD").strip()
                git(c["path"], "pull", "--ff-only", "--quiet", timeout=180)
                after = git(c["path"], "rev-parse", "HEAD").strip()
                return pid, c["path"], "updated" if before != after else "up to date"
            git(c["path"], "fetch", "--all", "--prune", "--quiet", timeout=180)
            return pid, c["path"], "fetched"
        except GitError as exc:
            return pid, c["path"], "failed: " + str(exc).splitlines()[0][:160]

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        results += list(pool.map(work, jobs))
    return results
