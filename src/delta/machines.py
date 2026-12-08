"""Machine snapshots: data_dir/machines/<machine>.json (shared) and a full local cache."""
from __future__ import annotations

import json
import os
from pathlib import Path

from delta.config import Config
from delta.projects import Catalogue, Project, build


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _read(path: Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def shared_path(cfg: Config) -> Path:
    return cfg.data / "machines" / f"{cfg.machine_name}.json"


def local_path(cfg: Config) -> Path:
    return cfg.cache / f"{cfg.machine_name}.json"


def load_all(cfg: Config) -> dict[str, dict]:
    """Every machine's shared snapshot, with this machine's full local cache in place of its own."""
    snaps = {}
    for path in sorted((cfg.data / "machines").glob("*.json")):
        if (snap := _read(path)) is not None:
            snaps[snap.get("machine") or path.stem] = snap
    if (own := _read(local_path(cfg))) is not None:
        snaps[cfg.machine_name] = own
    return snaps


def save(cfg: Config, snap: dict, catalogue: Catalogue) -> None:
    """Store the full scan locally; share it without private checkouts or private threads."""
    projects = build(catalogue, {snap["machine"]: snap})
    private_paths = {c["path"] for p in projects if p.private for _, c in p.checkouts}
    for checkout in snap["checkouts"]:
        if checkout["path"] in private_paths:
            checkout["private"] = True
    _write(local_path(cfg), snap)
    shared_threads = _private_free_threads(projects, snap.get("threads", []))
    shared = {**snap, "checkouts": [c for c in snap["checkouts"] if not c.get("private")], "threads": shared_threads}
    _write(shared_path(cfg), shared)


def _private_free_threads(projects: list[Project], threads: list[dict]) -> list[dict]:
    private = {(t.get("id")) for p in projects if p.private for t in p.threads}
    return [t for t in threads if t.get("id") not in private]


def load_projects(cfg: Config) -> tuple[Catalogue, list[Project], dict[str, dict]]:
    catalogue = Catalogue.load(cfg.data)
    snaps = load_all(cfg)
    return catalogue, build(catalogue, snaps), snaps


def sync(cfg: Config) -> list[str]:
    """Commit this machine's snapshot and the catalogue, then pull --rebase and push (if a remote exists)."""
    from delta.gitstate import GitError, git

    data, log = cfg.data, []
    if not (data / ".git").exists():
        raise GitError(f"{data} is not a Git repository. Create one with a private remote "
                       f"(git -C \"{data}\" init; git -C \"{data}\" remote add origin <url>), "
                       "or sync the folder with Syncthing/Fleet instead.")
    paths = [p for p in ("projects.yaml", f"machines/{cfg.machine_name}.json") if (data / p).exists()]
    if paths:
        git(data, "add", "--", *paths)
    if git(data, "diff", "--cached", "--name-only").strip():
        git(data, "-c", "user.name=delta", "-c", "user.email=delta@localhost", "commit", "-q",
            "-m", f"delta: {cfg.machine_name} snapshot")
        log.append("committed")
    remotes = git(data, "remote").split()
    if remotes and git(data, "rev-list", "-n1", "--all").strip():
        remote = "origin" if "origin" in remotes else remotes[0]
        branch = git(data, "symbolic-ref", "--short", "HEAD").strip()
        if git(data, "ls-remote", "--heads", remote, branch, timeout=60).strip():
            try:
                git(data, "pull", "-q", "--rebase", remote, branch, timeout=120)
            except GitError:
                try:
                    git(data, "rebase", "--abort")
                except GitError:
                    pass
                raise
            log.append("pulled")
        git(data, "push", "-q", "-u", remote, "HEAD", timeout=120)
        log.append("pushed")
    return log
