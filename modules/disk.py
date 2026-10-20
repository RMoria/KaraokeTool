"""Free disk space, checked before anything big is fetched (v1.0.55,
B764).

On 29 September BarWin10 ran out of disk halfway a model download; the
cut-off model file then spoilt every Roformer round on it. Now a
download that would not fit with :data:`MARGIN_GB` to spare is not
started: the part it is for is skipped on that computer, said once.
"""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

#: What is left free besides the download itself.
MARGIN_GB = 2.0
_said: set[str] = set()


class NotEnoughRoom(Exception):
    """A download that does not fit."""


def free_gb(path) -> float | None:
    """Free space where ``path`` is (its nearest existing folder), in
    GB; ``None`` when it cannot be told."""
    place = Path(path)
    while not place.exists() and place.parent != place:
        place = place.parent
    try:
        return shutil.disk_usage(place).free / 1024 ** 3
    except OSError:
        return None


def home_free_gb() -> float | None:
    """Free space where the program keeps its parts (LOCALAPPDATA on
    Windows, else the home folder)."""
    return free_gb(os.environ.get("LOCALAPPDATA") or Path.home())


def check(path, need_gb: float, what: str) -> None:
    """Raise :class:`NotEnoughRoom` when ``need_gb`` (plus the margin)
    does not fit at ``path``; said once per thing."""
    free = free_gb(path)
    if free is None or free >= need_gb + MARGIN_GB:
        return
    if what not in _said:
        _said.add(what)
        logger.warning(t("log_not_enough_room"), what, free,
                       need_gb + MARGIN_GB)
    raise NotEnoughRoom(t("err_not_enough_room").format(
        what=what, free=f"{free:.1f}", need=f"{need_gb + MARGIN_GB:.1f}"))
