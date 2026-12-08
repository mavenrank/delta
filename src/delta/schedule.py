"""Run `delta sync` periodically: Task Scheduler (Windows), launchd (macOS) or cron (Linux)."""
from __future__ import annotations

import os
import platform
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

TASK = "Delta sync"
LABEL = "dev.delta.sync"


def delta_command() -> str:
    found = shutil.which("delta")
    if found:
        return found
    return str(Path(sys.argv[0]).resolve())


def plan(every: int, off: bool) -> tuple[str, list[list[str]], dict | None]:
    """(system, commands, launchd plist). Pure so it can be shown with --dry-run and tested."""
    system, exe = platform.system(), delta_command()
    if system == "Windows":
        if off:
            return system, [["schtasks", "/Delete", "/F", "/TN", TASK]], None
        action = f'conhost.exe --headless "{exe}" sync --quiet'
        # schtasks defaults skip runs on battery; laptops must sync unplugged too.
        settings = ("$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
                    "-StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 10); "
                    f"Set-ScheduledTask -TaskName '{TASK}' -Settings $s | Out-Null")
        return system, [["schtasks", "/Create", "/F", "/SC", "MINUTE", "/MO", str(every), "/TN", TASK, "/TR", action],
                        ["powershell", "-NoProfile", "-NonInteractive", "-Command", settings]], None
    if system == "Darwin":
        path = Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"
        domain = f"gui/{os.getuid()}"
        unload = ["launchctl", "bootout", domain, str(path)]
        if off:
            return system, [unload], None
        plist = {"Label": LABEL, "ProgramArguments": [exe, "sync", "--quiet"], "StartInterval": every * 60,
                 "RunAtLoad": True, "EnvironmentVariables": {"PATH": "/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"}}
        return system, [unload, ["launchctl", "bootstrap", domain, str(path)]], plist
    line = f"*/{every} * * * * {exe} sync --quiet"
    return system, [["sh", "-c", f"(crontab -l 2>/dev/null | grep -v 'delta sync'{'' if off else f'; echo \"{line}\"'}) | crontab -"]], None


def apply(every: int, off: bool) -> str:
    system, commands, plist = plan(every, off)
    if plist is not None:
        path = Path(commands[-1][-1])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(plistlib.dumps(plist))
    for i, command in enumerate(commands):
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        is_unload = system == "Darwin" and i == 0 and not off
        if result.returncode and not is_unload:
            raise RuntimeError((result.stderr or result.stdout).strip() or f"{command[0]} failed")
    if off and plist is None and system == "Darwin":
        (Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist").unlink(missing_ok=True)
    return system
