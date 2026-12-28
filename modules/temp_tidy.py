"""v1.0.304: the work folders of rounds in %TEMP% cleared.

The owner, 21 December: many old empty ``kt_...`` folders in Temp
(``kt_alone_``, ``kt_jamendo_``, ``kt_c19_``, ``kt_best_``, ``kt_lyrics_``).
A round's folder stayed behind when a file in it was still held at the end
(a child process not yet gone, Windows) or when the helper was closed or
crashed during the round.

* :func:`work_dir` - a round's folder; when it cannot go at once it is
  tried again after :data:`AGAIN_S` (in the background).
* :func:`tidy` - at every start of the helper and the program: the
  ``kt_`` folders empty for :data:`EMPTY_S`, or untouched for
  :data:`STALE_S`, go; a folder still in use (a held file) stays. The
  numba caches keep their own rule (:mod:`modules.work_queue`).
"""
from __future__ import annotations

import contextlib
import logging
import os
import shutil
import tempfile
import threading
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

PREFIXES = ("kt_", "karaoke_gain_")
#: Never touched here (kept elsewhere, or by their own rule).
KEEP = ("kt_numba_",)
FILES = ("kt_helper_remove_",)
EMPTY_S = 600.0
STALE_S = 24 * 3600.0
AGAIN_S = 5.0
#: Files looked at per folder before it counts as in use.
MOST_FILES = 5000


def _remove(path: str) -> None:
    shutil.rmtree(path, ignore_errors=True)


def _later(path: str, again_s: float) -> None:
    time.sleep(again_s)
    _remove(path)


def remove(path: str, again_s: float = AGAIN_S) -> None:
    _remove(path)
    if os.path.exists(path):
        threading.Thread(target=_later, args=(path, again_s), daemon=True,
                         name="temp_tidy").start()


@contextlib.contextmanager
def work_dir(prefix: str, again_s: float = AGAIN_S):
    """As ``tempfile.TemporaryDirectory(prefix=...)``: the folder's path,
    removed afterwards - a second try when the first could not."""
    path = tempfile.mkdtemp(prefix=prefix)
    try:
        yield path
    finally:
        remove(path, again_s)


def _newest(folder: Path) -> tuple[float, int, int] | None:
    """``(newest change, files, bytes)``; ``None`` when too big to look."""
    newest = folder.stat().st_mtime
    files = size = 0
    for root, dirs, names in os.walk(folder):
        for name, is_file in [(d, False) for d in dirs] + \
                [(n, True) for n in names]:
            try:
                info = os.stat(os.path.join(root, name))
            except OSError:
                continue
            newest = max(newest, info.st_mtime)
            if is_file:
                files += 1
                size += info.st_size
            if files > MOST_FILES:
                return None
    return newest, files, size


def tidy(base: Path | None = None, now: float | None = None) -> dict:
    """``{"folders", "files", "bytes"}`` cleared in ``base`` (%TEMP%)."""
    base = Path(base or tempfile.gettempdir())
    now = time.time() if now is None else now
    out = {"folders": 0, "files": 0, "bytes": 0}
    try:
        entries = list(base.iterdir())
    except OSError:
        return out
    for path in entries:
        name = path.name
        try:
            if path.is_dir() and name.startswith(PREFIXES) and \
                    not name.startswith(KEEP):
                found = _newest(path)
                if found is None:
                    continue
                newest, files, size = found
                age = now - newest
                if (files == 0 and age >= EMPTY_S) or age >= STALE_S:
                    _remove(str(path))
                    if not path.exists():
                        out["folders"] += 1
                        out["bytes"] += size
            elif path.is_file() and name.startswith(FILES) and \
                    now - path.stat().st_mtime >= STALE_S:
                path.unlink()
                out["files"] += 1
        except OSError:
            continue
    return out


def at_start() -> dict:
    """Called at the start of the helper and the program; said in the log
    when something went."""
    found = tidy()
    if found["folders"] or found["files"]:
        logger.info(t("log_temp_tidied"), found["folders"], found["files"],
                    found["bytes"] / 1e6)
    return found


def in_background() -> None:
    threading.Thread(target=at_start, daemon=True,
                     name="temp_tidy_start").start()
