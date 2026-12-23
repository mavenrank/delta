"""Remotes and accounts: who owns each remote, whether it is public or private, and whether every
copy is pushed to it.

Reading accounts is local: the gh CLI's hosts.yml plus `accounts` in the config. `check` is the only
part that uses the network, and only when asked (`delta remotes --check`, the app's Check button, or
the app's daily check). It asks the forge's API, signed in with each local gh account when there is
one, and falls back to `git ls-remote` (your SSH keys and aliases) to tell "private" from "gone".
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

import yaml

from delta.config import Config
from delta.gitstate import remote_key, ssh_alias

API = {"github.com": "https://api.github.com/repos/{path}",
       "codeberg.org": "https://codeberg.org/api/v1/repos/{path}",
       "gitlab.com": "https://gitlab.com/api/v4/projects/{quoted}"}
KNOWN = ("public", "private", "internal", "machine", "reachable")  # definite answers
# otherwise, most to least informative: "unreachable" (git was refused: deleted, renamed or no rights),
# "no access" (needs a sign-in this machine doesn't have), "unknown" (rate limit, network error)
_RANK = {"unreachable": 3, "no access": 2, "unknown": 1}
_SIGN_IN = ("could not read username", "authentication failed", "terminal prompts disabled",
            "permission denied (publickey", "host key verification failed")
_GIT_ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "LC_ALL": "C",
            "GIT_SSH_COMMAND": "ssh -o BatchMode=yes -o ConnectTimeout=8"}


def parse(key: str) -> dict:
    """host/owner/repo pieces of a remote key. `kind` is forge, machine (an SSH path on one of your
    machines) or other."""
    host, _, path = key.partition("/")
    owner, _, repo = path.rpartition("/")
    if ":" in path or host.endswith(".ts.net"):
        kind = "machine"
    else:
        kind = "forge" if host in API else "other"
    return {"key": key, "host": host, "owner": owner, "repo": repo, "kind": kind,
            "account": f"{host}/{owner}" if owner else host,
            "web": f"https://{key}" if kind != "machine" else ""}


# ---- accounts (local) ------------------------------------------------------------------------------
def _gh_hosts() -> Path:
    if folder := os.environ.get("GH_CONFIG_DIR"):
        return Path(folder) / "hosts.yml"
    if os.name == "nt":
        return Path(os.environ.get("APPDATA", "")) / "GitHub CLI" / "hosts.yml"
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "gh" / "hosts.yml"


def gh_accounts() -> list[str]:
    """host/user for each account the gh CLI is signed in to on this machine (no network)."""
    try:
        data = yaml.safe_load(_gh_hosts().read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return []
    out = []
    for host, entry in data.items() if isinstance(data, dict) else ():
        if isinstance(entry, dict):
            users = list(entry.get("users") or {}) or ([entry["user"]] if entry.get("user") else [])
            out += [f"{host}/{user}".lower() for user in users]
    return sorted(set(out))


def local_accounts(cfg: Config) -> list[str]:
    """Accounts this machine knows are yours: gh sign-ins plus `accounts` in the config."""
    declared = [a.strip().strip("/").lower() for a in cfg.accounts if a.strip()]
    return sorted(set(declared) | set(gh_accounts()))


# ---- per-copy state (local) ------------------------------------------------------------------------
def copy_state(checkout: dict, remote: str) -> dict:
    """How one copy stands against one of its remotes."""
    prefix = remote + "/"
    branches = checkout.get("branches", [])
    tracking = [b for b in branches if (b.get("upstream") or "").startswith(prefix)]
    loose = [b for b in branches if not b.get("upstream")]
    return {"tracking": len(tracking), "ahead": sum(b["ahead"] for b in tracking),
            "behind": sum(b["behind"] for b in tracking), "gone": sum(1 for b in tracking if b["gone"]),
            "matched": sum(1 for b in loose if prefix + b["name"] in (b.get("on_remote") or [])),
            "only_here": [b["name"] for b in loose if not b.get("on_remote")]}


def merge_info(snaps: dict[str, dict]) -> dict[str, dict]:
    """Every machine's check results; a definite answer beats a newer "couldn't tell"."""
    merged: dict[str, dict] = {}
    for snap in snaps.values():
        for key, info in (snap.get("remote_info") or {}).items():
            have = merged.get(key)
            if have is None or _rank(info) > _rank(have):
                merged[key] = info
    return merged


def _rank(info: dict) -> tuple:
    vis = info.get("visibility", "")
    return (4 if vis in KNOWN else _RANK.get(vis, 0), info.get("checked_at", ""))


def describe(checkouts: list[tuple[str, dict]], info: dict[str, dict], accounts: set[str]) -> list[dict]:
    """One entry per remote of a project: owner, visibility, and every copy's state against it."""
    by_key: dict[str, dict] = {}
    for machine, c in checkouts:
        for name, url in (c.get("remotes") or {}).items():
            if not (key := remote_key(url)):
                continue
            entry = by_key.setdefault(key, {**parse(key), "names": [], "copies": []})
            entry["names"] = sorted(set(entry["names"]) | {name})
            entry["copies"].append({"machine": machine, "path": c["path"], "remote": name, **copy_state(c, name)})
    out = []
    for key, entry in by_key.items():
        found = info.get(key, {})
        entry.update({k: v for k, v in found.items() if k != "key"})
        entry["mine"] = entry["account"] in accounts or bool(found.get("can_push"))
        entry.setdefault("visibility", "")
        out.append(entry)
    # yours first, then the remote most copies track (origin), then by name
    out.sort(key=lambda e: (not e["mine"], e["kind"] != "forge", -sum(c["tracking"] > 0 for c in e["copies"]), e["key"]))
    return out


# ---- the network check (explicit) ------------------------------------------------------------------
def _gh_tokens() -> list[tuple[str, str]]:
    """(user, token) for each github.com account gh is signed in to. Tokens stay in memory."""
    gh = shutil.which("gh")
    if not gh:
        return []
    out = []
    for account in gh_accounts():
        host, user = account.split("/", 1)
        if host != "github.com":
            continue
        try:
            result = subprocess.run([gh, "auth", "token", "--hostname", host, "--user", user],
                                    capture_output=True, text=True, timeout=15, check=False)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0 and result.stdout.strip():
            out.append((user, result.stdout.strip()))
    return out


def _get(url: str, token: str | None) -> tuple[int, dict]:
    headers = {"Accept": "application/json", "User-Agent": "delta-project-tracker"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=15) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, {}
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return 0, {"error": str(exc)[:200]}


def _read_api(host: str, data: dict) -> dict:
    if host == "gitlab.com":
        parent = (data.get("forked_from_project") or {}).get("path_with_namespace", "")
        return {"visibility": data.get("visibility", "unknown"), "archived": bool(data.get("archived")),
                "fork": bool(parent), "parent": f"{host}/{parent}".lower() if parent else "",
                "default_branch": data.get("default_branch") or "", "pushed_at": data.get("last_activity_at") or ""}
    perms = data.get("permissions") or {}
    parent = (data.get("parent") or {}).get("full_name", "")
    return {"visibility": "private" if data.get("private") else "public", "archived": bool(data.get("archived")),
            "fork": bool(data.get("fork")), "parent": f"{host}/{parent}".lower() if parent else "",
            "default_branch": data.get("default_branch") or "",
            "pushed_at": data.get("pushed_at") or data.get("updated_at") or "",
            "can_push": bool(perms.get("push") or perms.get("admin"))}


def _ls_remote(url: str) -> tuple[bool, str]:
    try:
        result = subprocess.run(["git", "-c", "credential.interactive=never", "ls-remote", url, "HEAD"],
                                capture_output=True, text=True, timeout=30, check=False, env=_GIT_ENV,
                                stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace")
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)[:200]
    lines = [line.strip() for line in result.stderr.splitlines() if line.strip()]
    useful = [line for line in lines if line.lower().startswith(("error", "fatal", "remote:", "ssh:"))]
    return result.returncode == 0, ((useful or lines or [""])[0])[:200]


class _Limits:
    """Shared across one check's threads: once a forge rate-limits us, stop asking it."""

    def __init__(self) -> None:
        self.limited: set[str] = set()


def check_one(key: str, tokens: list[tuple[str, str]], url: str | None, machine: str,
              limits: _Limits | None = None) -> dict:
    piece = parse(key)
    info = {"checked_at": datetime.now(UTC).isoformat(timespec="seconds"), "checked_from": machine}
    if piece["kind"] == "machine":
        return {**info, "visibility": "machine"}
    limits = limits or _Limits()
    if piece["kind"] == "forge" and piece["host"] not in limits.limited:
        path = key.split("/", 1)[1]
        api = API[piece["host"]].format(path=path, quoted=urllib.parse.quote(path, safe=""))
        attempts = [(user, token) for user, token in tokens] if piece["host"] == "github.com" else []
        for user, token in attempts or [("", None)]:
            code, data = _get(api, token)
            if code == 200:
                return {**info, **_read_api(piece["host"], data), "seen_by": user}
            if code == 429 or (code == 403 and not token):
                limits.limited.add(piece["host"])
                info["error"] = f"{piece['host']} rate limit (HTTP {code}); sign in with gh to check more"
                break
            if code not in (401, 403, 404):
                info["error"] = data.get("error") or f"HTTP {code}"
                break
    if url and (alias := ssh_alias(url)):  # deploy-key aliases are never used by Delta
        return {**info, "visibility": "unknown" if info.get("error") else "no access",
                "error": info.get("error") or f"not checked with git: the remote uses the SSH alias {alias}"}
    if url:  # the API can't see it: can your git credentials?
        ok, detail = _ls_remote(url)
        if ok:
            return {**info, "visibility": "private" if piece["kind"] == "forge" else "reachable", "via": "git"}
        info["error"] = detail or info.get("error", "")
        signed_out = any(s in detail.lower() for s in _SIGN_IN)
        return {**info, "visibility": "no access" if signed_out else "unreachable"}
    return {**info, "visibility": "unknown" if info.get("error") else "no access"}


def check(cfg: Config, snaps: dict[str, dict], keys: list[str] | None = None) -> dict[str, dict]:
    """Ask the forges (and git) about every remote any machine has, or just `keys`."""
    urls: dict[str, str] = {}
    # Remotes of private or excluded copies (on any machine) are never contacted: no API call, no ls-remote.
    blocked = {k for s in snaps.values() for c in s.get("checkouts", [])
               if c.get("private") or cfg.is_excluded_checkout(c)
               for u in (c.get("remotes") or {}).values() if (k := remote_key(u))}
    for checkout in (snaps.get(cfg.machine_name) or {}).get("checkouts", []):
        for url in (checkout.get("remotes") or {}).values():
            if key := remote_key(url):
                urls.setdefault(key, url)
    tokens = _gh_tokens()
    # Without a token, anonymous API calls are scarce (60 an hour on GitHub): check only this
    # machine's own remotes. Signed in, check every machine's, so laptops that are off get answers.
    pool_keys = ({k for s in snaps.values() for c in s.get("checkouts", [])
                  for u in (c.get("remotes") or {}).values() if (k := remote_key(u))} if tokens else set(urls))
    wanted = sorted(k for k in pool_keys - blocked if keys is None or k in keys)
    limits = _Limits()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = pool.map(lambda k: check_one(k, tokens, urls.get(k), cfg.machine_name, limits), wanted)
        return dict(zip(wanted, results, strict=True))
