"""How much memory the program itself holds (v1.0.69).

On 20 October the program grew to 23.8 GB while it ran a test - its own
round runs in a process of its own, so it was the program itself - and
Windows pushed everything else out until the window hung. Nothing in
the log said what held it. Now:

* (v1.0.75: all of this is said only when the memory goes above
  :data:`HIGH_SHARE` of the computer's, the owner's wish)
* every :data:`LOOK_S` the program's own memory (v1.0.70: and what
  Python's own objects hold of it) (what it has committed,
  not what Windows happens to keep in RAM) goes into the log;
* from :data:`TRACE_FROM_MB` Python's own allocation tracer runs, and
  from :data:`TELL_FROM_MB` the places in the code that hold the most
  are logged (at most every :data:`TELL_EVERY_S`) - so the next time it
  is known where it sits;
* above :data:`HIGH_SHARE` of the computer's memory the program takes no
  new rounds of its own (``work_queue.MEMORY_HIGH``) and says so, until
  it is below :data:`LOW_SHARE` again. The helpers go on.
"""
from __future__ import annotations

import logging
import os
import sys
import threading
import time

from .translations import t

logger = logging.getLogger(__name__)

LOOK_S = 120.0
TRACE_FROM_MB = 1024.0    # v1.0.71: the tracer costs time; from 1 GB
#: v1.0.71: how deep the tracer looks - deep enough to see which part of
#: the program called the code that made what is held.
FRAMES = 8
TELL_FROM_MB = 2048.0
TELL_EVERY_S = 900.0
HIGH_SHARE = 0.5
LOW_SHARE = 0.4
TOP = 12


def own_mb() -> float | None:
    """The memory this process holds (MB): on Windows what it committed
    (private bytes), elsewhere its resident size."""
    try:
        if sys.platform.startswith("win"):
            return _windows_private_mb()
        with open("/proc/self/status", encoding="utf-8") as handle:
            for line in handle:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024.0
    except Exception:  # noqa: BLE001 - a measure, never a failure
        return None
    return None


def _windows_private_mb() -> float | None:
    """v1.0.70: with the types set - without them the handle of the own
    process (-1) and the size went wrong on 64 bits, and v1.0.69 measured
    nothing."""
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    psapi = ctypes.WinDLL("psapi", use_last_error=True)  # type: ignore[attr-defined]
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.GetCurrentProcess.argtypes = []
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE,
                                           ctypes.POINTER(Counters),
                                           wintypes.DWORD]
    counters = Counters()
    counters.cb = ctypes.sizeof(Counters)
    if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(),
                                      ctypes.byref(counters), counters.cb):
        return None
    return counters.PagefileUsage / 1024 ** 2


def traced_mb() -> float | None:
    """What Python's own objects hold (the tracer), or ``None``. Far less
    than :func:`own_mb` means the memory sits below Python: numpy, a
    library in C, the network."""
    import tracemalloc

    if not tracemalloc.is_tracing():
        return None
    return tracemalloc.get_traced_memory()[0] / 1024 ** 2


_OWN = (os.sep + "modules" + os.sep, os.sep + "private" + os.sep,
        os.sep + "parts" + os.sep,
        os.sep + "tools" + os.sep)


def top_lines(limit: int = TOP) -> list[tuple[float, str]]:
    """Where the most memory is held since the tracer began:
    ``[(MB, "where")]`` - the line that made it and, v1.0.71, the line of
    the program that called it (on 20 October it was "glob.py" and
    "pathlib", which says nothing about which part kept the lists)."""
    import tracemalloc

    if not tracemalloc.is_tracing():
        return []
    snapshot = tracemalloc.take_snapshot()
    out = []
    for stat in snapshot.statistics("traceback")[:limit]:
        # the newest frame last (the line that made it)
        frames = list(stat.traceback)
        made = frames[-1]
        where = f"{os.path.basename(made.filename)}:{made.lineno}"
        own = [frame for frame in reversed(frames)
               if any(part in frame.filename for part in _OWN)
               and "memory_watch" not in frame.filename]
        if own and own[0] is not made:
            caller = own[0]
            where += (f" <- {os.path.basename(caller.filename)}:"
                      f"{caller.lineno}")
        out.append((stat.size / 1024 ** 2, where))
    return out


class Watch:
    """The look itself; :meth:`look` once per :data:`LOOK_S`."""

    def __init__(self, total_mb: float | None, say=None,
                 measure=own_mb) -> None:
        self.total_mb = total_mb
        self.say = say or (lambda text: None)
        self.measure = measure
        self.told_at = -1e9
        self.high = False

    def look(self, now: float | None = None) -> float | None:
        import tracemalloc

        from . import work_queue

        now = time.monotonic() if now is None else now
        mine = self.measure()
        if mine is None:
            if not getattr(self, "_said_unknown", False):
                self._said_unknown = True
                logger.debug(t("log_memory_unknown"))
            return None
        traced = traced_mb()
        # v1.0.75 (the owner): measured as before, but only said when it
        # goes wrong - above HIGH_SHARE of the computer's memory
        logger.debug(t("log_memory_own"), f"{mine:.0f}",
                     f"{self.total_mb:.0f}" if self.total_mb else "?",
                     f"{traced:.0f}" if traced is not None else "?")
        if mine >= TRACE_FROM_MB and not tracemalloc.is_tracing():
            tracemalloc.start(FRAMES)
            logger.debug(t("log_memory_tracing"), f"{mine:.0f}")
        wrong = bool(self.total_mb) and mine >= HIGH_SHARE * self.total_mb
        if wrong and now - self.told_at >= TELL_EVERY_S:
            self.told_at = now
            for size, where in top_lines():
                logger.warning(t("log_memory_held"), f"{size:.0f}", where)
        if self.total_mb:
            if not self.high and mine >= HIGH_SHARE * self.total_mb:
                self.high = True
                work_queue.MEMORY_HIGH = True
                logger.warning(t("log_memory_high"), f"{mine:.0f}")
                self.say(t("memory_high_status").format(
                    gb=f"{mine / 1024:.1f}"))
            elif self.high and mine < LOW_SHARE * self.total_mb:
                self.high = False
                work_queue.MEMORY_HIGH = False
                logger.info(t("log_memory_low_again"), f"{mine:.0f}")
                self.say(t("memory_ok_status"))
        return mine


def start(say=None) -> Watch:
    """Look now and then, in a thread of its own."""
    from . import proc

    total = proc.total_ram_gb()
    watch = Watch(total * 1024 if total else None, say)

    def keep() -> None:
        while True:
            try:
                watch.look()
            except Exception:  # noqa: BLE001 - a measure, never the run
                logger.exception(t("log_memory_own"), "?", "?")
            time.sleep(LOOK_S)

    threading.Thread(target=keep, daemon=True, name="memory_watch").start()
    return watch
