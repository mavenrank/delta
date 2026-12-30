"""Stay out of the owner's way: low priority for every scheduled run, and no sync while a game runs.

The same rules as CCS (the owner games on these machines):

- `lower_priority()` runs the whole check, and the Git and SSH processes it starts, in the background:
  Windows: background mode (very low I/O and memory priority), below-normal CPU priority, EcoQoS and a
  hard CPU cap through a job object (children inherit all but EcoQoS); macOS/Linux: nice 10, and
  throttled disk I/O on macOS (launchd also runs the job as ProcessType Background with LowPriorityIO).
- `busy()` says why a scheduled sync should wait: a game (exclusive full-screen 3D, a full-screen window
  from a game store's folder, or a full-screen window keeping the GPU's 3D engine busy), CPU or GPU above
  50 %, or a battery below 20 % that is not charging. A full-screen browser, video or document is never a
  reason, and neither is running on battery. It is asked only when a sync is due, so a quiet check costs
  nothing extra; the gate never defers a sync more than 15 minutes (MAX_DEFER).

Thresholds: DELTA_BUSY_CPU (50), DELTA_BUSY_GPU (50), DELTA_BUSY_GAME_GPU (30), DELTA_BUSY_BATTERY (20).
DELTA_NEVER_PAUSE=1 turns the busy check off; DELTA_KEEP_PRIORITY=1 leaves the priority alone (tests).
"""
from __future__ import annotations

import ctypes
import os
import re
import subprocess
import sys
import time

MAX_DEFER = 15 * 60
CPU_CAP = 10  # percent of the whole machine, Windows only

GAME_FOLDERS = ("\\steamapps\\common\\", "\\epic games\\", "\\xboxgames\\", "\\windowsapps\\microsoft.gaming",
                "\\gog galaxy\\games\\", "\\gog games\\", "\\riot games\\", "\\battle.net\\", "\\blizzard\\",
                "\\ubisoft game launcher\\games\\", "\\ea games\\", "\\origin games\\")


def _limit(name: str, default: float) -> float:
    try:
        return float(os.environ.get(f"DELTA_BUSY_{name}", default))
    except ValueError:
        return default


# --- priority -------------------------------------------------------------------------------------
_job = None  # the Windows job must stay open for its cap to hold


def lower_priority(cpu_cap: int = CPU_CAP) -> list[str]:
    """Lower this process (and what it starts); returns what was applied."""
    if os.environ.get("DELTA_KEEP_PRIORITY") == "1":
        return []
    applied: list[str] = []
    try:
        if sys.platform == "win32":
            applied += _lower_windows(cpu_cap)
        else:
            current = os.nice(0)
            if current < 10:
                os.nice(10 - current)
            applied.append(f"nice {os.nice(0)}")
            if sys.platform == "darwin":
                libc = ctypes.CDLL("/usr/lib/libSystem.B.dylib")
                if libc.setiopolicy_np(0, 0, 3) == 0:  # IOPOL_TYPE_DISK, IOPOL_SCOPE_PROCESS, IOPOL_THROTTLE
                    applied.append("throttled disk I/O")
    except (OSError, AttributeError):
        pass
    return applied


def _lower_windows(cpu_cap: int) -> list[str]:
    global _job
    k32 = ctypes.windll.kernel32
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.CreateJobObjectW.restype = ctypes.c_void_p
    me = ctypes.c_void_p(k32.GetCurrentProcess())
    applied = []
    # Background mode first: it resets the priority class, so below-normal goes on after it.
    # Children inherit both (checked: very low I/O, low memory priority, below-normal CPU).
    if k32.SetPriorityClass(me, 0x00100000):  # PROCESS_MODE_BACKGROUND_BEGIN
        applied.append("background I/O")
    if k32.SetPriorityClass(me, 0x00004000):  # BELOW_NORMAL_PRIORITY_CLASS
        applied.append("below-normal CPU")

    class Throttle(ctypes.Structure):
        _fields_ = [("version", ctypes.c_uint32), ("mask", ctypes.c_uint32), ("state", ctypes.c_uint32)]

    eco = Throttle(1, 1, 1)  # ProcessPowerThrottling: EXECUTION_SPEED on = EcoQoS
    if k32.SetProcessInformation(me, 4, ctypes.byref(eco), ctypes.sizeof(eco)):
        applied.append("EcoQoS")

    class Rate(ctypes.Structure):
        _fields_ = [("flags", ctypes.c_uint32), ("rate", ctypes.c_uint32)]

    job = k32.CreateJobObjectW(None, None)
    if job:
        rate = Rate(0x1 | 0x4, max(1, min(100, cpu_cap)) * 100)  # ENABLE | HARD_CAP, in 1/100 %
        if (k32.SetInformationJobObject(ctypes.c_void_p(job), 15, ctypes.byref(rate), ctypes.sizeof(rate))
                and k32.AssignProcessToJobObject(ctypes.c_void_p(job), me)):
            _job = job
            applied.append(f"CPU cap {cpu_cap}%")
        else:
            k32.CloseHandle(ctypes.c_void_p(job))
    return applied


# --- is the machine busy? ---------------------------------------------------------------------------
def busy() -> str | None:
    """Why a scheduled sync should wait now, or None. Takes about a second (CPU and GPU are sampled)."""
    if os.environ.get("DELTA_NEVER_PAUSE") == "1":
        return None
    try:
        return _busy_windows() if sys.platform == "win32" else _busy_posix()
    except Exception:  # noqa: BLE001 - a probe that fails must never stop a sync
        return None


def _battery_reason(percent: int | None) -> str | None:
    return f"battery at {percent}% and not charging" if percent is not None and percent < _limit("BATTERY", 20) else None


def _busy_windows() -> str | None:
    state = ctypes.c_int(0)
    if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) == 0 and state.value == 3:
        return "a full-screen game is running"  # QUNS_RUNNING_D3D_FULL_SCREEN
    front = _fullscreen_window()
    if front and any(f in front[1].lower() for f in GAME_FOLDERS):
        return f"a game is running ({front[1].rsplit(chr(92), 1)[-1]})"
    gpu = _GpuSampler()
    cpu_first = _cpu_times()
    time.sleep(1.0)
    cpu = _cpu_percent(cpu_first, _cpu_times())
    per_gpu, per_pid = gpu.read()
    gpu.close()
    if front and per_pid.get(front[0], 0.0) >= _limit("GAME_GPU", 30):
        return f"a full-screen 3D app is running ({front[1].rsplit(chr(92), 1)[-1]}, GPU {per_pid[front[0]]:.0f}%)"
    if cpu is not None and cpu > _limit("CPU", 50):
        return f"CPU at {cpu:.0f}%"
    if per_gpu and max(per_gpu) > _limit("GPU", 50):
        return f"GPU at {max(per_gpu):.0f}%"
    return _battery_reason(_battery_windows())


def _cpu_times() -> tuple[int, int]:
    class FT(ctypes.Structure):
        _fields_ = [("lo", ctypes.c_uint32), ("hi", ctypes.c_uint32)]

    idle, kernel, user = FT(), FT(), FT()
    ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))

    def v(t: FT) -> int:
        return t.hi << 32 | t.lo

    return v(idle), v(kernel) + v(user)  # kernel time includes idle time


def _cpu_percent(first: tuple[int, int], second: tuple[int, int]) -> float | None:
    total = second[1] - first[1]
    return 100.0 * (1 - (second[0] - first[0]) / total) if total > 0 else None


def _fullscreen_window() -> tuple[int, str] | None:
    """(process id, image path) of the foreground window, if it covers its whole monitor."""
    from ctypes import wintypes

    user32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    window = user32.GetForegroundWindow()
    if not window or window in (user32.GetDesktopWindow(), user32.GetShellWindow()):
        return None
    rect = wintypes.RECT()
    if not user32.GetWindowRect(window, ctypes.byref(rect)):
        return None

    class MonitorInfo(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("monitor", wintypes.RECT), ("work", wintypes.RECT),
                    ("flags", wintypes.DWORD)]

    info = MonitorInfo()
    info.size = ctypes.sizeof(MonitorInfo)
    user32.MonitorFromWindow.restype = ctypes.c_void_p
    monitor = ctypes.c_void_p(user32.MonitorFromWindow(window, 2))  # MONITOR_DEFAULTTONEAREST
    if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
        return None
    m = info.monitor
    if (rect.left, rect.top, rect.right, rect.bottom) != (m.left, m.top, m.right, m.bottom):
        return None
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    k32.OpenProcess.restype = ctypes.c_void_p
    handle = k32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return pid.value, ""
    try:
        buffer = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buffer))
        k32.QueryFullProcessImageNameW(ctypes.c_void_p(handle), 0, buffer, ctypes.byref(size))
        return pid.value, buffer.value
    finally:
        k32.CloseHandle(ctypes.c_void_p(handle))


class _GpuSampler:
    """The GPU 3D engine load Task Manager shows (PDH), per GPU and per process, over the sampling second."""

    def __init__(self) -> None:
        self.pdh = ctypes.windll.pdh
        self.query, self.counter = ctypes.c_void_p(), ctypes.c_void_p()
        self.ok = (self.pdh.PdhOpenQueryW(None, None, ctypes.byref(self.query)) == 0
                   and self.pdh.PdhAddEnglishCounterW(self.query, r"\GPU Engine(*engtype_3D)\Utilization Percentage",
                                                      None, ctypes.byref(self.counter)) == 0
                   and self.pdh.PdhCollectQueryData(self.query) == 0)

    def read(self) -> tuple[list[float], dict[int, float]]:
        if not self.ok or self.pdh.PdhCollectQueryData(self.query) != 0:
            return [], {}

        class Value(ctypes.Structure):
            _fields_ = [("status", ctypes.c_uint32), ("pad", ctypes.c_uint32), ("value", ctypes.c_double)]

        class Item(ctypes.Structure):
            _fields_ = [("name", ctypes.c_wchar_p), ("value", Value)]

        size, count = ctypes.c_uint32(0), ctypes.c_uint32(0)
        self.pdh.PdhGetFormattedCounterArrayW(self.counter, 0x200, ctypes.byref(size), ctypes.byref(count), None)
        if not size.value:
            return [], {}
        buffer = ctypes.create_string_buffer(size.value)
        if self.pdh.PdhGetFormattedCounterArrayW(self.counter, 0x200, ctypes.byref(size), ctypes.byref(count),
                                                 buffer) != 0:
            return [], {}
        items = ctypes.cast(buffer, ctypes.POINTER(Item))
        per_gpu: dict[str, float] = {}
        per_pid: dict[int, float] = {}
        for i in range(count.value):
            name, load = items[i].name or "", max(0.0, items[i].value.value)
            gpu = re.search(r"luid_(0x[0-9a-fA-F]+_0x[0-9a-fA-F]+)", name)
            per_gpu[gpu.group(1) if gpu else name] = per_gpu.get(gpu.group(1) if gpu else name, 0.0) + load
            if pid := re.search(r"pid_(\d+)_", name):
                per_pid[int(pid.group(1))] = per_pid.get(int(pid.group(1)), 0.0) + load
        return list(per_gpu.values()), per_pid

    def close(self) -> None:
        if self.ok:
            self.pdh.PdhCloseQuery(self.query)


def _battery_windows() -> int | None:
    class Power(ctypes.Structure):
        _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("percent", ctypes.c_ubyte),
                    ("saver", ctypes.c_ubyte), ("life", ctypes.c_uint32), ("full", ctypes.c_uint32)]

    power = Power()
    if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)):
        return None
    if power.percent == 255 or power.ac == 1 or power.flag & 8:  # no battery, plugged in, or charging
        return None
    return power.percent


def _busy_posix() -> str | None:
    """macOS/Linux: no cheap full-screen check; CPU (load average) and GPU cover games."""
    if hasattr(os, "getloadavg"):
        cpu = 100.0 * os.getloadavg()[0] / (os.cpu_count() or 1)
        if cpu > _limit("CPU", 50):
            return f"CPU at {cpu:.0f}%"
    if sys.platform != "darwin":
        return None
    out = subprocess.run(["ioreg", "-r", "-d", "1", "-c", "IOAccelerator"], capture_output=True, text=True,
                         timeout=3, check=False).stdout
    loads = [int(v) for v in re.findall(r'"Device Utilization %"=(\d+)', out)]
    if loads and max(loads) > _limit("GPU", 50):
        return f"GPU at {max(loads)}%"
    out = subprocess.run(["pmset", "-g", "batt"], capture_output=True, text=True, timeout=3, check=False).stdout
    match = re.search(r"(\d+)%;\s*([a-z ]+)", out)
    return _battery_reason(int(match.group(1)) if match and "discharging" in match.group(2) else None)
