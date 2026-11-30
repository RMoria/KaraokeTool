"""A round's input fetched once, not read over the network all the time
(v1.0.23, B647).

The owner: when work is handed out, put a copy of the data on the helper
first, so there is no network traffic all the time - rather twice a lot
(fetching and handing in) than the network the whole time. And clean it
up afterwards, in a folder of its own under %TEMP% for safety.

So a round that runs on a helper copies what it reads - the song, a
render's audio, logo, background and font - from the work folder on the
share into ``%TEMP%\\KaraokeToolHelper\\<round>``, works there, hands its
result in once, and the folder goes when the round is done, whatever
happened. What a crash left behind goes at the next start of a lane.

On the laptop itself the work folder is on its own disk: there nothing
is copied.
"""
from __future__ import annotations

import logging
import os
import shutil
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Sequence

from .translations import t

#: The helper's own folder in %TEMP%.
FOLDER_NAME = "KaraokeToolHelper"
#: A folder left behind longer ago than this is a crash's: it goes.
STALE_S = 24 * 3600.0


def base() -> Path:
    return Path(tempfile.gettempdir()) / FOLDER_NAME


def is_remote(path: Path) -> bool:
    """Is this on a share (``\\\\server\\...``) rather than a local disk?"""
    text = str(path).replace("/", "\\")
    return text.startswith("\\\\")


def _safe(text: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in str(text))[:40]


#: v1.0.157: the storage did not answer: not asked again for this long.
MIRROR_DOWN_S = 600.0
#: How long a look at the storage may take.
MIRROR_LOOK_S = 10.0
_MIRROR = {"down_until": 0.0, "used": 0, "missed": 0}
logger = logging.getLogger(__name__)


def _look(path: str):
    """``os.stat`` of ``path``, or ``None``; never longer than
    :data:`MIRROR_LOOK_S` (a storage that is not there can hang a look)."""
    import threading

    box: dict = {}

    def look() -> None:
        try:
            box["stat"] = os.stat(path)
        except FileNotFoundError:
            box["missing"] = True
        except OSError:
            box["down"] = True

    thread = threading.Thread(target=look, daemon=True)
    thread.start()
    thread.join(MIRROR_LOOK_S)
    if thread.is_alive() or box.get("down"):
        _MIRROR["down_until"] = time.monotonic() + MIRROR_DOWN_S
        logger.info(t("log_storage_unreached"), path)
        return None
    return box.get("stat")


def from_mirror(entry) -> Path | None:
    """v1.0.157: the copy on the storage (:mod:`modules.media_mirror`) of
    a file of a round, when it is there with the same size and time."""
    if not isinstance(entry, dict) or not entry.get("path"):
        return None
    if time.monotonic() < _MIRROR["down_until"]:
        return None
    stat = _look(str(entry["path"]))
    if stat is None or stat.st_size != entry.get("size") or \
            abs(stat.st_mtime - float(entry.get("mtime") or 0)) > 2.0:
        _MIRROR["missed"] += 1
        return None
    _MIRROR["used"] += 1
    if _MIRROR["used"] in (1, 10, 100) or _MIRROR["used"] % 1000 == 0:
        logger.info(t("log_storage_used"), _MIRROR["used"],
                    _MIRROR["missed"])
    return Path(str(entry["path"]))


@contextmanager
def fetched(root: Path, job_id: str, relative: Sequence[str],
            copy: bool | None = None,
            mirror: dict | None = None) -> Iterator[list[Path]]:
    """The files or folders ``relative`` (to ``root``, the work folder) as
    local paths for as long as the ``with`` lasts. Copied into
    ``%TEMP%\\KaraokeToolHelper\\<round>`` when the work folder is on a
    share (or ``copy`` says so), else the paths themselves. v1.0.157:
    ``mirror`` (a round's ``payload["mirror"]``): a file is copied from
    its copy on the storage when that is there."""
    root = Path(root)
    wanted = [root / item for item in relative]
    if copy is None:
        copy = is_remote(root)
    if not copy:
        yield wanted
        return
    if mirror:
        wanted = [from_mirror(mirror.get(str(item))) or path
                  for item, path in zip(relative, wanted)]
    folder = base() / f"{_safe(job_id)}_{os.getpid()}_{time.time_ns()}"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        local = []
        for number, source in enumerate(wanted):
            target = folder / f"{number}_{source.name}"
            if source.is_dir():
                shutil.copytree(source, target)
            else:
                shutil.copy2(source, target)
            local.append(target)
        yield local
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def tidy(now: float | None = None) -> int:
    """What rounds that crashed left in the helper's folder: away.
    Returns how many folders went."""
    now = time.time() if now is None else now
    gone = 0
    try:
        folders = [path for path in base().iterdir() if path.is_dir()]
    except OSError:
        return 0
    for path in folders:
        try:
            if now - path.stat().st_mtime > STALE_S:
                shutil.rmtree(path, ignore_errors=True)
                gone += 1
        except OSError:
            continue
    return gone
