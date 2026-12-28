"""v1.0.102: a watch on the window of the program.

The owner (31 October - 2 November): the window hangs while the work goes
on, also before the memory grew. To know where, the window beats once a
second; a thread beside it writes in the log, with the stack of the
window's thread, when the beat stayed away for :data:`STALL_S` - and
again every :data:`AGAIN_S` while it stays away.
"""
from __future__ import annotations

import logging
import sys
import threading
import time
import traceback
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

STALL_S = 5.0
AGAIN_S = 30.0
_STATE = {"beat": time.monotonic(), "started": False}


def beat() -> None:
    _STATE["beat"] = time.monotonic()


def stop() -> None:
    """v1.0.326: the window is closed (the copy of the register takes
    minutes then: 88 warnings in two days)."""
    _STATE["closed"] = True


def stack_of(ident: int) -> str:
    frame = sys._current_frames().get(ident)
    if frame is None:
        return "-"
    return "".join(traceback.format_stack(frame)[-25:])


#: v1.0.121: the innermost calls of a thread that waits, not works.
_WAITING = {"wait", "sleep", "select", "_wait_for_tstate_lock", "get",
            "accept", "recv", "recv_into", "readline", "read", "poll",
            "_recv", "_poll", "communicate", "join", "watch", "acquire"}


def others_busy(gui: int) -> str:
    """v1.0.121 (8 November: 1306 times the window did not answer, most
    with the window's thread inside ``app.exec`` - waiting for Python):
    the other threads that are working now, a line each with their last
    three calls - the one holding Python is among them."""
    names = {thread.ident: thread.name for thread in threading.enumerate()}
    lines = []
    for ident, frame in sys._current_frames().items():
        if ident in (gui, threading.get_ident()) or frame is None:
            continue
        if frame.f_code.co_name in _WAITING:
            continue
        # v1.0.124: a thread sleeping in a call of C (time.sleep, a wait)
        # stands on that line of its own loop - it waits, not works
        import linecache

        line = linecache.getline(frame.f_code.co_filename, frame.f_lineno)
        if any(word in line for word in (".sleep(", ".wait(", "sleep(",
                                         ".join(", ".get(")):
            continue
        # v1.0.130: eight calls deep (three did not say which test)
        calls = traceback.extract_stack(frame)[-8:]
        lines.append(f"  [{names.get(ident, ident)}] " + " <- ".join(
            f"{Path(c.filename).name}:{c.lineno} {c.name}"
            for c in reversed(calls)))
    return "\n".join(lines) or "  -"


def start(parent) -> None:
    """Begin the watch; ``parent`` is a QObject of the window."""
    from PySide6.QtCore import QTimer

    if _STATE["started"]:
        return
    _STATE["started"] = True
    gui = threading.get_ident()
    timer = QTimer(parent)
    timer.setInterval(1000)
    timer.timeout.connect(beat)
    timer.start()
    _STATE["timer"] = timer

    def watch() -> None:
        told = 0.0
        while True:
            time.sleep(1.0)
            if _STATE.get("closed"):
                return
            quiet = time.monotonic() - _STATE["beat"]
            if quiet < STALL_S:
                told = 0.0
                continue
            if told and time.monotonic() - told < AGAIN_S:
                continue
            told = time.monotonic()
            logger.warning(t("log_window_hangs"), round(quiet), stack_of(gui))
            logger.warning(t("log_window_hangs_others"), others_busy(gui))

    threading.Thread(target=watch, daemon=True, name="gui_watchdog").start()
