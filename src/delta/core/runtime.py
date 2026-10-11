from __future__ import annotations

import os
import signal
import subprocess
import threading
from contextlib import contextmanager
from pathlib import Path

# Per-process admission. The operation lock below also guards separate CLI/API processes.
GIT_BUDGET = threading.BoundedSemaphore(2)
OUTPUT_LIMIT = 2 * 1024 * 1024


def terminate(process: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(process.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=10,
        )
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if process.poll() is None:
        process.kill()


def git(
    path: str | Path | None, *args: str, timeout: int = 30, input: bytes | None = None
) -> str:
    command = [
        "git",
        "--no-optional-locks",
        "-c",
        "core.fsmonitor=false",
        "-c",
        f"core.hooksPath={os.devnull}",
        "-c",
        "gc.auto=0",
    ]
    if path is not None:
        command += ["-C", str(path)]
    command += list(args)
    env = os.environ.copy()
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="Never", GIT_NO_LAZY_FETCH="1")
    chunks: list[bytearray] = [bytearray(), bytearray()]
    overflow = threading.Event()

    def read(stream, bucket):
        while data := stream.read(65536):
            remaining = OUTPUT_LIMIT - len(bucket)
            bucket.extend(data[: max(0, remaining)])
            if len(data) > remaining:
                overflow.set()
                # Keep draining until the supervising thread kills the process tree.
        stream.close()

    with GIT_BUDGET:
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
                stdin=subprocess.PIPE if input is not None else subprocess.DEVNULL,
                start_new_session=os.name != "nt",
            )
        except OSError as exc:
            raise ValueError(f"could not start Git: {exc}") from exc
        readers = [
            threading.Thread(target=read, args=(stream, bucket), daemon=True)
            for stream, bucket in zip((process.stdout, process.stderr), chunks)
        ]
        for reader in readers:
            reader.start()
        if input is not None:
            try:
                process.stdin.write(input)
                process.stdin.close()
            except BrokenPipeError:
                pass
        import time

        deadline = time.monotonic() + timeout
        failure = ""
        while process.poll() is None:
            if overflow.is_set():
                failure = "Git output exceeded the 2 MiB limit; narrow this operation"
                break
            if time.monotonic() >= deadline:
                failure = f"Git operation timed out after {timeout}s"
                break
            try:
                process.wait(timeout=0.05)
            except subprocess.TimeoutExpired:
                pass
        if failure:
            terminate(process)
        process.wait(timeout=10)
        for reader in readers:
            reader.join(timeout=10)
        if failure or overflow.is_set():
            raise ValueError(failure or "Git output exceeded the 2 MiB limit")
        out, err = (bytes(c).decode("utf-8", errors="replace") for c in chunks)
        if process.returncode:
            raise ValueError(err.strip() or "Git operation failed")
        return out.strip()


@contextmanager
def operation_lock(path: str):
    common = git(path, "rev-parse", "--path-format=absolute", "--git-common-dir")
    lock = Path(common) / "delta-operation.lock"
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        raise ValueError(
            "another Delta operation holds this Git store; inspect its lock before retrying"
        ) from exc
    try:
        with os.fdopen(descriptor, "w") as handle:
            handle.write(str(os.getpid()))
        yield
    finally:
        lock.unlink(missing_ok=True)
