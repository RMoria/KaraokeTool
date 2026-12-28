"""v1.0.98: how hard a computer works - processor, memory and graphics
card of the whole computer - for the program and every helper.

The owner (29 October): "I have the feeling they can work harder"; watch
processor load and memory of the program and the helpers, and later take
up to 100 percent when it can be done nicely. This build only measures:
one line a minute in the log of the computer, the latest figures in its
status in the work folder (the window shows them), and per kind of round
the mean and the peak while such rounds ran (``load_by_class.json``
beside the log), so the next build can see which rounds leave room.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

import logging

from .translations import t

logger = logging.getLogger(__name__)

#: One line in the log every this many seconds.
LOG_EVERY_S = 600.0
#: A sample every this many seconds.
SAMPLE_S = 10.0
CLASS_FILE = "load_by_class.json"

_STATE: dict = {"latest": {}, "classes": {}, "busy": "", "started": False}
_LOCK = threading.Lock()


# ------------------------------------------------------------ measuring

def _windows_times() -> tuple[int, int] | None:
    import ctypes
    from ctypes import wintypes

    idle, kernel, user = (wintypes.FILETIME(), wintypes.FILETIME(),
                          wintypes.FILETIME())
    if not ctypes.windll.kernel32.GetSystemTimes(  # type: ignore[attr-defined]
            ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
        return None

    def value(ft) -> int:
        return (ft.dwHighDateTime << 32) | ft.dwLowDateTime

    # the kernel time holds the idle time
    return value(idle), value(kernel) + value(user)


def _linux_times() -> tuple[int, int] | None:
    with open("/proc/stat", encoding="ascii") as handle:
        fields = [int(x) for x in handle.readline().split()[1:]]
    idle = fields[3] + (fields[4] if len(fields) > 4 else 0)
    return idle, sum(fields)


def cpu_times() -> tuple[int, int] | None:
    """``(idle, total)`` of the whole computer since it started."""
    try:
        return _windows_times() if os.name == "nt" else _linux_times()
    except Exception:  # noqa: BLE001 - a measure, never a failure
        return None


def cpu_percent(before, after) -> float | None:
    if not before or not after:
        return None
    idle = after[0] - before[0]
    total = after[1] - before[1]
    if total <= 0:
        return None
    return round(100.0 * (1.0 - idle / total), 1)


def memory() -> tuple[float, float] | None:
    """``(used MB, total MB)`` of the whole computer."""
    try:
        if os.name == "nt":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong),
                            ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

            status = Status()
            status.dwLength = ctypes.sizeof(Status)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(  # type: ignore[attr-defined]
                    ctypes.byref(status)):
                return None
            total = status.ullTotalPhys / 2 ** 20
            return total - status.ullAvailPhys / 2 ** 20, total
        found = {}
        with open("/proc/meminfo", encoding="ascii") as handle:
            for line in handle:
                name, _sep, rest = line.partition(":")
                found[name] = float(rest.split()[0]) / 1024.0
        total = found["MemTotal"]
        return total - found.get("MemAvailable", found.get("MemFree", 0)), \
            total
    except Exception:  # noqa: BLE001
        return None


#: v1.0.331 (25 December: Pav's memory was full, nvidia-smi came too late
#: once, and its card was "gone" for the rest of the day): so many misses
#: in a row and there is no card.
GPU_MISSES = 5
_GPU = {"absent": False, "missed": 0}


def _missed() -> None:
    _GPU["missed"] = _GPU.get("missed", 0) + 1
    if _GPU["missed"] >= GPU_MISSES:
        _GPU["absent"] = True


def gpu() -> tuple[float, float, float] | None:
    """``(load %, memory used MB, memory MB)`` of the first NVIDIA card,
    ``None`` without one."""
    if _GPU["absent"]:
        return None
    from . import proc

    try:
        done = proc.run(["nvidia-smi", "--query-gpu=utilization.gpu,"
                         "memory.used,memory.total",
                         "--format=csv,noheader,nounits"],
                        timeout=15, check=False)
    except FileNotFoundError:           # no driver
        _GPU["absent"] = True
        return None
    except Exception:  # noqa: BLE001 - too late, or no driver
        _missed()
        return None
    if done.returncode != 0 or not (done.stdout or "").strip():
        _missed()
        return None
    _GPU["missed"] = 0
    try:
        load, used, total = (float(x) for x in
                             done.stdout.strip().splitlines()[0].split(","))
    except ValueError:
        return None
    return load, used, total


def sample(before=None) -> tuple[dict, tuple | None]:
    """The figures now; ``before`` the processor times of the sample
    before (the load is measured between the two)."""
    now = cpu_times()
    found: dict = {"at": time.time()}
    cpu = cpu_percent(before, now)
    if cpu is not None:
        found["cpu"] = cpu
    mem = memory()
    if mem:
        found["ram_mb"], found["ram_total_mb"] = round(mem[0]), round(mem[1])
    card = gpu()
    if card:
        found["gpu"], found["gpu_mb"], found["gpu_total_mb"] = \
            card[0], round(card[1]), round(card[2])
    return found, now


# ------------------------------------------------------------ keeping

def busy(cls: str) -> None:
    """The kind of round this computer works on now (``""``: none)."""
    with _LOCK:
        _STATE["busy"] = str(cls or "")


def latest() -> dict:
    with _LOCK:
        return dict(_STATE["latest"])


def add_to_class(classes: dict, cls: str, found: dict) -> None:
    """One sample counted for the kind of round ``cls``."""
    entry = classes.setdefault(cls or "-", {"samples": 0})
    entry["samples"] += 1
    for key in ("cpu", "ram_mb", "gpu", "gpu_mb"):
        if key in found:
            entry[key + "_sum"] = entry.get(key + "_sum", 0.0) + found[key]
            entry[key + "_max"] = max(entry.get(key + "_max", 0.0),
                                      found[key])
            entry[key + "_n"] = entry.get(key + "_n", 0) + 1


def class_table(classes: dict) -> dict:
    """Per kind of round: mean and peak."""
    out = {}
    for cls, entry in classes.items():
        row = {"samples": entry["samples"]}
        for key in ("cpu", "ram_mb", "gpu", "gpu_mb"):
            n = entry.get(key + "_n")
            if n:
                row[key] = round(entry[key + "_sum"] / n, 1)
                row[key + "_max"] = round(entry[key + "_max"], 1)
        out[cls] = row
    return out


def line_args(found: dict, who: str) -> tuple:
    """The arguments of the log line ``log_load``."""
    return (who, found.get("cpu", "-"), found.get("ram_mb", "-"),
            found.get("ram_total_mb", "-"), found.get("gpu", "-"),
            found.get("gpu_mb", "-"), found.get("busy") or "-")


def start(who: str, folder: Path | None = None) -> None:
    """Measure from now on, in a thread of its own (once per process)."""
    with _LOCK:
        if _STATE["started"]:
            return
        _STATE["started"] = True
    target = Path(folder) / CLASS_FILE if folder else None
    if target is not None:
        try:
            _STATE["classes"] = json.loads(target.read_text(
                encoding="utf-8")).get("raw", {})
        except (OSError, ValueError, AttributeError):
            pass

    def run() -> None:
        before = cpu_times()
        last_log = 0.0
        while True:
            time.sleep(SAMPLE_S)
            # v1.0.100 (the owner): without work nothing is measured
            with _LOCK:
                idle = not _STATE["busy"]
            if idle:
                before = cpu_times()
                continue
            try:
                found, before = sample(before)
                with _LOCK:
                    found["busy"] = _STATE["busy"]
                    _STATE["latest"] = found
                    add_to_class(_STATE["classes"], _STATE["busy"], found)
                    classes = json.loads(json.dumps(_STATE["classes"]))
                if time.monotonic() - last_log >= LOG_EVERY_S:
                    last_log = time.monotonic()
                    logger.info(t("log_load"), *line_args(found, who))
                    if target is not None:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_text(json.dumps(
                            {"who": who, "at": time.time(),
                             "by_class": class_table(classes),
                             "raw": classes}, indent=1), encoding="utf-8")
            except Exception:  # noqa: BLE001 - a measure, never a failure
                pass

    threading.Thread(target=run, daemon=True, name="load_watch").start()
