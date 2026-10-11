from __future__ import annotations

import threading
import time
from uuid import uuid4

from delta.catalogue.operations import stamp


class Queue:
    """One dispatcher, bounded pending work, persisted outcomes, no restart replay."""

    def __init__(self, state, execute, host):
        self.state, self.execute, self.host = state, execute, host
        self.condition = threading.Condition(threading.RLock())
        self.pending = []
        self.active = None
        self.closed = False
        self.paused = state.get("paused", False)
        self.delay = state.get("host_delay", 5.0)
        self.starts = {}
        for job in state.jobs():
            if job["state"] in {"queued", "running"}:
                job.update(
                    state="interrupted",
                    finished=stamp(),
                    message="service restarted; inspect state before resubmitting",
                )
                state.save_job(job)
        self.thread = threading.Thread(target=self.work, name="delta-jobs", daemon=True)
        self.thread.start()

    def submit(self, action, project_id="", path="", remote="", expected_url=""):
        payload = dict(
            action=action,
            project_id=project_id,
            path=path,
            remote=remote,
            expected_url=expected_url,
        )
        with self.condition:
            for job in [*self.pending, *([self.active] if self.active else [])]:
                if all(job[k] == v for k, v in payload.items()):
                    return job.copy()
            if len(self.pending) >= 100:
                raise ValueError(
                    "queue is full (100 waiting jobs); wait or cancel queued work"
                )
            job = dict(
                id=uuid4().hex,
                **payload,
                state="queued",
                created=stamp(),
                started="",
                finished="",
                message="",
                result={},
            )
            self.state.save_job(job)
            self.pending.append(job)
            self.condition.notify_all()
            return job.copy()

    def settings(self, paused=None, delay=None):
        with self.condition:
            if paused is not None:
                self.paused = paused
                self.state.set("paused", paused)
            if delay is not None:
                self.delay = delay
                self.state.set("host_delay", delay)
            self.condition.notify_all()
            return dict(
                paused=self.paused,
                host_delay=self.delay,
                workers=1,
                git_budget=2,
                max_pending=100,
            )

    def cancel(self, job_id):
        with self.condition:
            job = next((j for j in self.pending if j["id"] == job_id), None)
            if not job:
                raise ValueError(
                    "only waiting jobs can be cancelled; active work finishes or times out"
                )
            self.pending.remove(job)
            job.update(
                state="cancelled",
                finished=stamp(),
                message="cancelled before execution",
            )
            self.state.save_job(job)
            self.condition.notify_all()

    def work(self):
        while True:
            with self.condition:
                self.condition.wait_for(
                    lambda: self.closed or (self.pending and not self.paused)
                )
                if self.closed:
                    return
                job = self.pending[0]
                try:
                    host = self.host(job)
                except (ValueError, OSError):
                    host = ""  # execution records the policy error
                remaining = (
                    self.starts.get(host, -1e9) + self.delay - time.monotonic()
                    if host
                    else 0
                )
                if remaining > 0:
                    self.condition.wait(timeout=min(remaining, 1.0))
                    continue
                self.pending.pop(0)
                self.active = job
                if host:
                    self.starts[host] = time.monotonic()
                job.update(state="running", started=stamp())
                self.state.save_job(job)
            try:
                result = self.execute(job)
                job.update(
                    state=result.get("state", "done"),
                    result=result,
                    message=result.get("message", "completed"),
                )
            except Exception as exc:
                job.update(state="blocked", message=str(exc)[:4000])
            finally:
                job["finished"] = stamp()
                self.state.save_job(job)
                with self.condition:
                    self.active = None
                    self.condition.notify_all()

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify_all()
        self.thread.join(timeout=200)
