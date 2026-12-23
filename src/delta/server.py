"""`delta app`: a small local web app with live updates (stdlib only, no build step).

One process serves 127.0.0.1. Work (scan, sync, fetch, pull) goes through a single background
queue, so the UI never blocks and Git never floods the machine. A watcher pushes a new version to
open windows (Server-Sent Events) whenever snapshots or the catalogue change on disk, including
changes made by the scheduled sync or the CLI. The server exits on its own once no window has been
open for a while.
"""
from __future__ import annotations

import json
import os
import queue
import secrets
import shutil
import subprocess
import sys
import threading
import time
from datetime import UTC, date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from delta import __version__, bridge
from delta import config as config_mod
from delta.gitstate import GitError, git
from delta.machines import check_remotes, load_projects, local_path, scan_and_save
from delta.projects import (
    HIDDEN,
    STATUSES,
    Catalogue,
    Entry,
    entry_for,
    find,
    similar,
    slug,
)

PORT = 8765
JOB_KINDS = ("scan", "sync", "fetch", "pull", "remotes")
REMOTE_CHECK_EVERY = 24 * 3600  # the app re-checks remotes (visibility, existence) once a day
EDIT_PUSH_AFTER = 10  # seconds after an edit before it is shared (edits in a burst go out together)


class Hub:
    """Shared state: the job queue, the change counter and the connected windows."""

    def __init__(self, sync_every: int = 10, idle_exit: int = 120):
        self.token = secrets.token_urlsafe(24)
        self.version, self.clients, self.last_seen = 1, 0, time.time()
        self.changed = threading.Condition()
        self.write_lock = threading.RLock()  # catalogue edits vs. sync merges
        self.jobs: list[dict] = []
        self.job_ids = 0
        self.queue: queue.Queue[dict] = queue.Queue()
        self.sync_every, self.idle_exit = sync_every, idle_exit
        self.stop = threading.Event()
        self.data_version = 1  # bumps only when projects/snapshots change (jobs alone don't)
        self.edited_at = 0.0  # last catalogue edit in this window: shared EDIT_PUSH_AFTER seconds later
        self._cfg: tuple[float, config_mod.Config] | None = None
        self._state: tuple[int, int, dict] | None = None
        self._export: tuple[int, bytes, str] | None = None
        self._chats: bridge.Chats | None = None

    def cfg(self) -> config_mod.Config:
        """The config, re-read only when its file changes (the CLI may edit it while the app runs)."""
        path = config_mod.config_path()
        mtime = path.stat().st_mtime if path.exists() else 0.0
        if self._cfg is None or self._cfg[0] != mtime:
            self._cfg = (mtime, config_mod.load())
        return self._cfg[1]

    def data_changed(self) -> None:
        self.data_version += 1
        self.bump()

    def bump(self) -> None:
        with self.changed:
            self.version += 1
            self.changed.notify_all()

    # ---- jobs -------------------------------------------------------------------------------
    def submit(self, kind: str, projects: list[str] | None = None, label: str = "", reason: str = "") -> dict:
        busy = next((j for j in self.jobs if j["kind"] == kind and j["state"] in ("queued", "running")
                     and j["projects"] == (projects or [])), None)
        if busy:
            return busy  # same request already waiting: don't stack duplicates
        self.job_ids += 1
        job = {"id": self.job_ids, "kind": kind, "projects": projects or [], "label": label or kind, "reason": reason,
               "state": "queued", "lines": [], "queued": time.time(), "finished": 0}
        self.jobs.append(job)
        del self.jobs[:-40]
        self.queue.put(job)
        self.bump()
        return job

    def worker(self) -> None:
        while not self.stop.is_set():
            try:
                job = self.queue.get(timeout=1)
            except queue.Empty:
                continue
            job["state"] = "running"
            self.bump()
            try:
                job["lines"] = self.run(job)
                job["state"] = "failed" if any(line.startswith("failed") for line in job["lines"]) else "done"
            except Exception as exc:  # noqa: BLE001 - one bad job must not stop the queue
                job["state"], job["lines"] = "failed", [f"failed: {exc}"]
            job["finished"] = time.time()
            self.data_changed()  # jobs write snapshots; don't wait for the watcher

    def run(self, job: dict) -> list[str]:
        cfg = self.cfg()
        if job["kind"] == "scan":
            snap = scan_and_save(cfg)
            return [f"scanned {len(snap['checkouts'])} checkouts on {cfg.machine_name}"]
        if job["kind"] == "sync":
            from delta import gate

            try:
                with self.write_lock:
                    _, results = gate.run(cfg, job.get("reason") or "manual")
            except gate.Busy:
                return ["a scheduled sync was already running; it shares the same changes"]
            if not cfg.peers:
                return [f"scanned {cfg.machine_name}", "no peers configured: other machines sync with this one"]
            return [f"{peer}: {outcome}" for peer, outcome in results]
        if job["kind"] == "remotes":
            keys = None
            if job["projects"]:
                _, projects, _ = load_projects(cfg)
                keys = [r["key"] for p in projects if p.id in job["projects"] for r in p.remotes]
            results = check_remotes(cfg, keys)
            counts: dict[str, int] = {}
            for info in results.values():
                counts[info.get("visibility", "unknown")] = counts.get(info.get("visibility", "unknown"), 0) + 1
            return [f"checked {len(results)} remotes: " + ", ".join(f"{n} {v}" for v, n in sorted(counts.items()))]
        from delta.actions import run

        _, projects, _ = load_projects(cfg)
        chosen = [p for p in projects if p.id in job["projects"]] if job["projects"] else \
            [p for p in projects if p.status not in HIDDEN]
        results = run(chosen, cfg.machine_name, pull=job["kind"] == "pull")
        scan_and_save(cfg)
        return [f"{outcome}: {pid} ({path})" for pid, path, outcome in results] or ["nothing on this machine"]

    # ---- background loops ---------------------------------------------------------------------
    def watcher(self, server: ThreadingHTTPServer) -> None:
        """Bump the version when files change on disk; queue periodic syncs; exit when idle."""
        last_sig, started, opened = None, time.time(), False
        while not self.stop.wait(2):
            cfg = self.cfg()
            files = [cfg.data / "projects.yaml", local_path(cfg), *(cfg.data / "machines").glob("*.json")]
            sig = tuple(sorted((str(f), f.stat().st_mtime_ns) for f in files if f.exists()))
            if sig != last_sig:
                if last_sig is not None:
                    self.data_changed()
                last_sig = sig
            if self.sync_every and not opened and time.time() - started < 10:
                opened = True
                from delta import gate
                if gate.stale(cfg):  # pull on look
                    self.submit("sync", label="catch up", reason="look")
            if self.edited_at and time.time() - self.edited_at >= EDIT_PUSH_AFTER:
                self.edited_at = 0.0
                if self.sync_every:
                    self.submit("sync", label="share edits", reason="edit")
            if self.sync_every and self._remotes_due(cfg):
                self.submit("remotes", label="daily remote check")
            idle = self.clients == 0 and time.time() - self.last_seen > self.idle_exit
            working = any(j["state"] in ("queued", "running") for j in self.jobs)
            if self.idle_exit and idle and not working:
                self._final_sync(cfg)
                self.stop.set()
                server.shutdown()

    def _final_sync(self, cfg: config_mod.Config) -> None:
        """Before exiting, share anything not yet shared (an edit, or a sync that reached no peer)."""
        from delta import gate
        if not self.sync_every:
            return
        try:
            gate.run(cfg)  # only if something is due
        except gate.Busy:
            return
        except Exception as exc:  # noqa: BLE001 - exiting anyway; the scheduled check retries
            print(f"final sync failed: {exc}", flush=True)

    def _remotes_due(self, cfg: config_mod.Config) -> bool:
        if any(j["kind"] == "remotes" for j in self.jobs):
            return False  # at most once per app run unless asked
        try:
            snap = json.loads(local_path(cfg).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        if not any(c.get("remotes") for c in snap.get("checkouts", [])):
            return False
        newest = max((i.get("checked_at", "") for i in (snap.get("remote_info") or {}).values()), default="")
        try:
            age = time.time() - datetime.fromisoformat(newest).timestamp()
        except ValueError:
            age = float("inf")
        return age > REMOTE_CHECK_EVERY

    def account(self, body: dict) -> dict:
        """Mark an owner (host/owner) as one of your accounts, or unmark it. Stored in this machine's
        config; every machine learns it from this machine's snapshot."""
        account = str(body.get("account", "")).strip().strip("/").lower()
        if account.count("/") < 1 or " " in account:
            raise ValueError("account must look like github.com/owner")
        cfg = config_mod.load()
        mine = [a for a in cfg.accounts if a.lower() != account]
        cfg.accounts = mine + [account] if body.get("mine", True) else mine
        config_mod.save(cfg)
        scan_and_save(self.cfg())
        self.data_changed()
        return {"accounts": cfg.accounts}

    # ---- read model ---------------------------------------------------------------------------
    def state(self, since: int = 0) -> dict:
        """Everything the window shows. Projects are omitted when the caller already has this data version."""
        cfg = self.cfg()
        if self._state is None or self._state[0] != self.data_version:
            version = self.data_version
            _, projects, snaps = load_projects(cfg)
            self._state = (version, 0, {
                "machine": cfg.machine_name, "peers": cfg.peers, "staleDays": cfg.stale_days,
                "machines": {m: {"taken_at": s.get("taken_at", ""), "os": s.get("os", ""), "delta": s.get("delta", ""),
                                 "checkouts": len(s.get("checkouts", [])), "accounts": s.get("accounts") or []}
                             for m, s in snaps.items()},
                "accounts": sorted({a.lower() for a in cfg.accounts} | {a for s in snaps.values() for a in s.get("accounts") or []}),
                "projects": [p.summary() for p in projects],
            })
        data = dict(self._state[2])
        if since == self._state[0]:
            data.pop("projects")
        from delta import gate
        return {**data, "version": self.version, "dataVersion": self._state[0], "app": __version__, "sync": gate.summary(cfg),
                "statuses": STATUSES, "hidden": HIDDEN, "jobs": [dict(j) for j in reversed(self.jobs)]}

    def projects_export(self) -> tuple[bytes, str]:
        """`/api/projects` for other local apps (CCS): the body and its content ETag, per data version."""
        if self._export is None or self._export[0] != self.data_version:
            version = self.data_version
            data = bridge.export(self.cfg())
            self._export = (version, json.dumps(data, ensure_ascii=False).encode("utf-8"), bridge.etag(data))
        return self._export[1], self._export[2]

    def chats(self) -> dict:
        if self._chats is None:
            self._chats = bridge.Chats(self.cfg())
        return self._chats.get(self.cfg())

    def local_checkout(self, path: str) -> str:
        """Only paths this machine reported may be inspected or opened."""
        cfg = self.cfg()
        snap = json.loads(local_path(cfg).read_text(encoding="utf-8")) if local_path(cfg).exists() else {}
        norm = os.path.normcase(os.path.abspath(path))
        for c in snap.get("checkouts", []):
            if os.path.normcase(os.path.abspath(c["path"])) == norm:
                return c["path"]
        raise LookupError("not a checkout on this machine")

    def history(self, path: str) -> dict:
        path = self.local_checkout(path)
        try:
            graph = git(path, "log", "--graph", "--branches", "--remotes", "--tags", "-n", "80",
                        "--date=relative", "--format=%h%d %s  (%ad, %an)")
            status = git(path, "status", "--porcelain=v1", "--untracked-files=normal")
            stashes = git(path, "stash", "list", "--format=%gd %s")
        except GitError as exc:
            return {"error": str(exc).splitlines()[0] if str(exc) else "git failed"}
        return {"graph": graph, "status": status.splitlines()[:200], "stashes": stashes.splitlines()}

    # ---- edits ----------------------------------------------------------------------------------
    def edit(self, body: dict) -> dict:
        cfg = self.cfg()
        with self.write_lock:
            catalogue, projects, _ = load_projects(cfg)
            if body.get("new"):
                return self._new(catalogue, projects, body)
            project = find(projects, str(body.get("id", "")))
            entry = entry_for(catalogue, project)
            if "status" in body and body["status"] not in STATUSES:
                raise ValueError(f"status must be one of {', '.join(STATUSES)}")
            for key in ("status", "name", "description", "successor"):
                if key in body:
                    setattr(entry, key, str(body[key]).strip())
            if "private" in body:
                entry.private = bool(body["private"])
            if "tags" in body:
                entry.tags = list(dict.fromkeys(t.strip() for t in body["tags"] if str(t).strip()))
            if "links" in body:
                entry.links = list(dict.fromkeys(str(x).strip() for x in body["links"] if str(x).strip()))
            if body.get("note"):
                entry.notes = (entry.notes + "\n" if entry.notes else "") + f"{date.today().isoformat()}: {body['note']}"
            if "notes" in body:
                entry.notes = str(body["notes"])
            entry.touch()
            catalogue.save()
        self.edited_at = time.time()
        self.data_changed()
        return {"id": entry.id}

    def _new(self, catalogue: Catalogue, projects: list, body: dict) -> dict:
        name = str(body.get("name", "")).strip()
        pid = slug(name)
        if not pid:
            raise ValueError("give the idea a name")
        if any(p.id == pid for p in projects):
            raise ValueError(f"'{pid}' already exists")
        near = similar(projects, name)
        if near and not body.get("force"):
            return {"similar": near}
        status = body.get("status") or "idea"
        if status not in STATUSES:
            raise ValueError(f"status must be one of {', '.join(STATUSES)}")
        entry = Entry(id=pid, name=name, status=status, description=str(body.get("description", "")).strip(),
                      tags=[t.strip() for t in body.get("tags", []) if str(t).strip()])
        entry.touch()
        catalogue.entries.append(entry)
        catalogue.save()
        self.edited_at = time.time()
        self.data_changed()
        return {"id": pid}

    def open_path(self, path: str, how: str) -> None:
        path = self.local_checkout(path)
        if how == "editor":
            subprocess.Popen([self.cfg().editor, path], shell=os.name == "nt")
        elif os.name == "nt":
            os.startfile(path)
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


STATIC = {"Geist-Variable.woff2": "font/woff2", "GeistMono-Variable.woff2": "font/woff2"}


def _page(token: str) -> bytes:
    html = resources.files("delta").joinpath("app.html").read_text(encoding="utf-8")
    return html.replace("__TOKEN__", token).encode("utf-8")


def make_handler(hub: Hub, port: int) -> type[BaseHTTPRequestHandler]:
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args) -> None:  # quiet
            pass

        def _send(self, code: int, body: bytes, kind: str = "application/json", cache: str = "no-store",
                  etag: str = "") -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind if kind.startswith("font/") else kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-cache" if etag else cache)
            if etag:
                self.send_header("ETag", etag)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data: object, code: int = 200) -> None:
            self._send(code, json.dumps(data, ensure_ascii=False).encode("utf-8"))

        def _allowed(self, write: bool) -> bool:
            # Host check blocks DNS rebinding; the token (only in our own page) blocks other sites' POSTs.
            if self.headers.get("Host") not in hosts:
                self._json({"error": "bad host"}, 403)
                return False
            if write and not secrets.compare_digest(self.headers.get("X-Delta-Token", ""), hub.token):
                self._json({"error": "bad token"}, 403)
                return False
            return True

        def do_GET(self) -> None:
            url = urlparse(self.path)
            if url.path != "/api/projects":  # another app reading projects doesn't keep the window's server alive
                hub.last_seen = time.time()
            if url.path == "/api/ping":
                self._json({"app": "delta", "version": __version__})
                return
            if not self._allowed(write=False):
                return
            try:
                if url.path == "/":
                    self._send(200, _page(hub.token), "text/html")
                elif url.path.startswith("/static/") and url.path[8:] in STATIC:
                    body = resources.files("delta").joinpath("static", url.path[8:]).read_bytes()
                    self._send(200, body, STATIC[url.path[8:]], "public, max-age=31536000, immutable")
                elif url.path == "/api/state":
                    since = parse_qs(url.query).get("since", ["0"])[0]
                    self._json(hub.state(int(since) if since.isdigit() else 0))
                elif url.path == "/api/projects":
                    body, tag = hub.projects_export()
                    if self.headers.get("If-None-Match") == tag:
                        self.send_response(304)
                        self.send_header("ETag", tag)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                    else:
                        self._send(200, body, etag=tag)
                elif url.path == "/api/chats":
                    self._json(hub.chats())
                elif url.path == "/api/history":
                    self._json(hub.history(parse_qs(url.query).get("path", [""])[0]))
                elif url.path == "/api/events":
                    self._events()
                else:
                    self._json({"error": "not found"}, 404)
            except LookupError as exc:
                self._json({"error": str(exc)}, 404)

        def do_POST(self) -> None:
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))  # read first: a refusal must not reset the connection
            if not self._allowed(write=True):
                return
            hub.last_seen = time.time()
            try:
                body = json.loads(raw or b"{}")
                if self.path == "/api/jobs":
                    if body.get("kind") not in JOB_KINDS:
                        raise ValueError(f"kind must be one of {', '.join(JOB_KINDS)}")
                    self._json(hub.submit(body["kind"], body.get("projects"), body.get("label", "")))
                elif self.path == "/api/project":
                    self._json(hub.edit(body))
                elif self.path == "/api/account":
                    self._json(hub.account(body))
                elif self.path == "/api/open":
                    hub.open_path(body.get("path", ""), body.get("how", "folder"))
                    self._json({"ok": True})
                else:
                    self._json({"error": "not found"}, 404)
            except LookupError as exc:
                self._json({"error": str(exc)}, 404)
            except (ValueError, TypeError, OSError) as exc:
                self._json({"error": str(exc)}, 400)

        def _events(self) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            hub.clients += 1
            seen = 0
            try:
                while not hub.stop.is_set():
                    with hub.changed:
                        if hub.version == seen:
                            hub.changed.wait(15)
                        current = hub.version
                    message = f"data: {current}\n\n" if current != seen else ": ping\n\n"
                    seen = current
                    self.wfile.write(message.encode())
                    self.wfile.flush()
                    hub.last_seen = time.time()
            except OSError:
                pass  # window closed
            finally:
                hub.clients -= 1
                hub.last_seen = time.time()

    return Handler


def serve(port: int = PORT, sync_every: int = 10, idle_exit: int = 120) -> None:
    hub = Hub(sync_every=sync_every, idle_exit=idle_exit)
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(hub, port))
    server.daemon_threads = True
    threading.Thread(target=hub.worker, daemon=True).start()
    threading.Thread(target=hub.watcher, args=(server,), daemon=True).start()
    print(f"delta app on http://127.0.0.1:{port} ({datetime.now(UTC):%H:%M:%S} UTC)", flush=True)
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        hub.stop.set()
        server.server_close()


def running(port: int = PORT) -> bool:
    import urllib.request

    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=1) as response:
            return json.loads(response.read()).get("app") == "delta"
    except (OSError, ValueError):
        return False


def start_background(port: int, sync_every: int, log: Path) -> None:
    """Start the server as a detached process with no console window."""
    log.parent.mkdir(parents=True, exist_ok=True)
    # Run the server module directly: it skips the CLI's imports (Typer, Rich), about 10 MiB less.
    command = [sys.executable, "-m", "delta.server", "--port", str(port), "--every", str(sync_every)]
    kwargs: dict = {"stdin": subprocess.DEVNULL, "stdout": log.open("a"), "stderr": subprocess.STDOUT}
    if os.name == "nt":
        kwargs["creationflags"] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kwargs["start_new_session"] = True
    subprocess.Popen(command, **kwargs)
    for _ in range(50):
        if running(port):
            return
        time.sleep(0.1)
    raise RuntimeError(f"the app server did not start; see {log}")


def open_window(url: str) -> None:
    """A chromeless app window (Edge/Chrome --app) when available, else the default browser."""
    candidates = [shutil.which(n) for n in ("msedge", "chrome", "google-chrome", "chromium", "brave")]
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", ""),
                     os.environ.get("LOCALAPPDATA", "")):
            candidates += [str(Path(base) / "Microsoft/Edge/Application/msedge.exe"),
                           str(Path(base) / "Google/Chrome/Application/chrome.exe")]
    elif sys.platform == "darwin":
        candidates += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                       "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                       "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser"]
    browser = next((c for c in candidates if c and Path(c).exists()), None)
    if browser:
        subprocess.Popen([browser, f"--app={url}", "--window-size=1440,900"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        import webbrowser
        webbrowser.open(url)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(prog="delta.server", description="Serve the Delta app on 127.0.0.1.")
    parser.add_argument("--port", type=int, default=PORT)
    parser.add_argument("--every", type=int, default=10, help="minutes between automatic syncs (0 = off)")
    parser.add_argument("--idle-exit", type=int, default=120, help="seconds without a window before exiting (0 = never)")
    args = parser.parse_args()
    serve(args.port, args.every, args.idle_exit)
