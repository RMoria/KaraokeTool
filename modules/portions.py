"""v1.0.172: a big test in portions of at most 500 files.

The owner, 26 November: "Probeer volgende grote taken wat te splitsen.
tot ongeveer max 500 bestanden (T1.1, T1.2 etc)". A test with more to do
than :data:`SIZE` takes the first SIZE (:func:`take`), says which portion
it is ("C.11.2: 500 of 4,100 left") and, when it ends with more to do,
puts itself in line again (:func:`again`, through ``start.json`` as the
owner does from afar). A portion that was stopped begins anew at the
next start with what is still to do: what was done is kept by the test.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

SIZE = 500
STATE = "portions.json"


def _state_path(queue_root: Path) -> Path:
    return Path(queue_root) / STATE


def _load(queue_root: Path) -> dict:
    try:
        found = json.loads(_state_path(queue_root).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def take(queue_root: Path, code: str, items: list, size: int = SIZE
         ) -> tuple[list, str, int]:
    """The portion to do now, its name (``C.11.3``) and how many are
    left after it."""
    state = _load(queue_root)
    entry = state.get(code) or {}
    # a new round of portions when the last one ended with nothing left
    number = int(entry.get("number") or 0) + 1 if entry.get("left") else 1
    part = list(items[:size])
    left = max(0, len(items) - len(part))
    state[code] = {"number": number, "left": left,
                   "at": time.strftime("%Y-%m-%d %H:%M")}
    try:
        _state_path(queue_root).write_text(json.dumps(state, indent=1),
                                           encoding="utf-8")
    except OSError:
        pass
    name = f"{code}.{number}"
    if left or number > 1:
        logger.info(t("log_portion"), name, len(part), left)
    return part, name, left


def again(queue_root: Path, code: str) -> bool:
    """Put ``code`` in line once more (``commands/start.json``, beside
    what waits there already)."""
    commands = Path(queue_root) / "commands"
    target = commands / "start.json"
    try:
        commands.mkdir(parents=True, exist_ok=True)
        order = {"tests": [], "scope": "all"}
        if target.exists():
            found = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(found, dict):
                order = found
        tests = list(order.get("tests") or [])
        if code not in tests:
            tests.append(code)
        order["tests"] = tests
        part = target.with_name("start.json.part")
        part.write_text(json.dumps(order), encoding="utf-8")
        part.replace(target)
    except (OSError, ValueError):
        return False
    logger.info(t("log_portion_again"), code)
    return True
