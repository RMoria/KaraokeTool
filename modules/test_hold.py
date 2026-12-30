"""v1.0.174: one test stopped, and tests held back.

The owner, 26 November: "stop K.1 maar totdat we meer weten van K.10" -
until then a stop stopped every test, and K.1 was put first in line again
by itself as soon as a new KaraFun video came.

* :func:`stop`: these tests stop (their rounds go back, as with the stop
  button), the others go on; waiting ones leave the line. A next start
  does not begin them again.
* :func:`held`: ``config/held_tests.json`` (``{"K.1": "why"}``): such a
  test is never started or put in line by the program itself (new files,
  a start file, a resume, a portion); the owner can still start it by
  hand in the panel. Taking the line out frees it.
* v1.0.180 (the owner: "Als K.10 klaar is K.1 er achteraan"): a held
  test with ``{"why": ..., "after": "K.10"}`` is freed and put in line
  when that test is done (:func:`free_after`).
"""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

HELD = "held_tests.json"

_STOPPING: set[str] = set()
_LOCK = threading.Lock()


def stop(codes) -> list[str]:
    """Ask these tests to stop; returns the codes."""
    codes = [str(code) for code in codes if str(code).strip()]
    with _LOCK:
        _STOPPING.update(codes)
    if codes:
        logger.info(t("log_test_stop_one"), ", ".join(codes))
    return codes


def stopping(code: str) -> bool:
    with _LOCK:
        return code in _STOPPING


def stopped(code: str) -> None:
    """The test ended: a next start of it begins normally."""
    with _LOCK:
        _STOPPING.discard(code)


def held(config_dir: Path) -> dict[str, str]:
    try:
        found = json.loads((Path(config_dir) / HELD).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(found, dict):
        return {}
    return {str(code): str(why.get("why") or "") if isinstance(why, dict)
            else str(why) for code, why in found.items()}


def free_after(config_dir: Path, done: str) -> list[str]:
    """The held tests that wait for ``done``, freed (out of the file);
    the caller puts them in line."""
    path = Path(config_dir) / HELD
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(found, dict):
        return []
    freed = [code for code, why in found.items() if isinstance(why, dict)
             and str(why.get("after") or "") == done]
    if not freed:
        return []
    for code in freed:
        found.pop(code)
    try:
        path.write_text(json.dumps(found, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    except OSError:
        return []
    logger.info(t("log_test_freed"), ", ".join(freed), done)
    return freed


def free_one(config_dir: Path, name: str) -> bool:
    """v1.0.364: ``name`` held no more; was it?"""
    path = Path(config_dir) / HELD
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        if name not in found:
            return False
        found.pop(name)
        path.write_text(json.dumps(found, ensure_ascii=False, indent=1),
                        encoding="utf-8")
    except (OSError, ValueError, TypeError):
        return False
    return True


def without_held(config_dir: Path, codes) -> list[str]:
    """``codes`` without the held ones (said in the log)."""
    hold = held(config_dir)
    out = []
    for code in codes:
        if code in hold:
            logger.info(t("log_test_held"), code, hold[code] or "-")
            continue
        out.append(code)
    return out
