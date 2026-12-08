"""Logging configuration for KaraokeTool.

Writes everything (DEBUG and higher) to a daily log file in the folder
``logs`` and shows INFO and higher on the console.
"""

from __future__ import annotations

import logging
import sys
from datetime import date
from pathlib import Path

_FILE_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_CONSOLE_FORMAT = "%(levelname)-8s %(message)s"
#: Format for the "Activity" panel in the GUI (compact, like the cmd).
#: v1.0.236 (the owner, 7 December: the time of each activity line, short,
#: at its start): the time first.
GUI_FORMAT = "%(asctime)s %(levelname)-8s %(name)s | %(message)s"
GUI_TIME = "%H:%M:%S"
#: Loggers of libraries kept at WARNING (v1.0.94).
QUIET = ("numba", "matplotlib", "PIL", "urllib3", "h5py", "fsspec",
         "llvmlite")


_LISTENER: list = []


def _beside(handler: logging.Handler, level: int) -> logging.Handler:
    """v1.0.177 (27 November: the window stood still 5 s in the console's
    flush - a Windows console with text selected holds every write): the
    console is written by a thread of its own; the program only puts the
    line in a queue."""
    import atexit
    import queue
    from logging.handlers import QueueHandler, QueueListener

    for listener in _LISTENER:
        listener.stop()
    _LISTENER.clear()
    lines: queue.SimpleQueue = queue.SimpleQueue()
    listener = QueueListener(lines, handler, respect_handler_level=True)
    listener.start()
    _LISTENER.append(listener)
    atexit.register(listener.stop)
    front = QueueHandler(lines)
    front.setLevel(level)
    return front


def setup_logging(log_dir: Path, console_level: int = logging.INFO) -> logging.Logger:
    """Configure logging to the console and a daily log file.

    Args:
        log_dir: Folder in which log files are written,
            for example ``logs/2026-07-13.log``.
        console_level: Minimum log level for console output.

    Returns:
        The configured root logger.
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / f"{date.today():%Y-%m-%d}.log"

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.handlers.clear()

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(_FILE_FORMAT))
    root.addHandler(file_handler)

    # Without a console (started via pythonw.exe) there is no stderr; do
    # not add a console handler then (the GUI shows the activity and the
    # log file keeps being filled).
    if sys.stderr is not None:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(console_level)
        console_handler.setFormatter(logging.Formatter(_CONSOLE_FORMAT))
        root.addHandler(_beside(console_handler, console_level))

    # v1.0.94: libraries that write thousands of lines at DEBUG (numba
    # compiling librosa's functions wrote 35,000 lines in a minute on 27
    # October, when 1.5.27 first used chroma) only say warnings
    for name in QUIET:
        logging.getLogger(name).setLevel(logging.WARNING)

    from .translations import t

    logging.getLogger(__name__).debug(t("log_logging_started"), log_file)
    return root
