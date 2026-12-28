"""v1.0.98: the board of the tests and processes - what runs, what waits,
what is done - for the row of blocks in the window.

The owner (29 October): the grey chips of the old work slots were too
many and unreadable; in their place a block per running and waiting test
or process (making videos too): yellow while it runs, with its count
(32/100), its share and the time left; green when it is done; grey while
it waits. "Ready at" only when one thing runs - the time of one test is
the time as if it ran alone - otherwise "takes another ..."; and a block
"Everything ready at ..." for all that runs and waits together, with a
generous estimate (marked "±") where the time is not known yet.
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from .translations import t

WAITING, RUNNING, DONE = "waiting", "running", "done"
#: A test or process of which no earlier duration is known counts as this
#: long - generous on purpose (the owner: a wide estimate, never "?").
DEFAULT_S = 3 * 3600.0
#: A block of a test that is done stays this long.
DONE_SHOWN_S = 6 * 3600.0
#: v1.0.197 (the owner, 2 December: M.2 stood there long after it was
#: done): an action (M.*) goes this soon after it is done.
ACTION_SHOWN_S = 600.0

_LOCK = threading.Lock()
_BOARD: dict[str, dict] = {}
_ORDER = [0]


def _entry(code: str) -> dict:
    entry = _BOARD.get(code)
    if entry is None:
        _ORDER[0] += 1
        entry = {"code": code, "state": WAITING, "order": _ORDER[0],
                 "done": 0, "total": 0, "left_s": None, "rough": False,
                 "phase": "", "at": time.time()}
        _BOARD[code] = entry
    return entry


def waiting(codes) -> None:
    """These tests wait in line (a block that was done begins anew)."""
    with _LOCK:
        for code in codes:
            entry = _entry(str(code))
            if entry["state"] != RUNNING:
                entry.update(state=WAITING, done=0, total=0, left_s=None,
                             phase="", at=time.time(), run=None, taken=0)


def running(code: str, done: int | None = None, total: int | None = None,
            left_s: float | None = None, rough: bool = False,
            phase: str | None = None) -> None:
    with _LOCK:
        entry = _entry(str(code))
        entry["state"] = RUNNING
        if done is not None:
            entry["done"] = int(done)
        if total is not None:
            entry["total"] = int(total)
        entry["left_s"] = left_s
        entry["rough"] = bool(rough)
        if phase is not None:
            entry["phase"] = phase
        entry["at"] = time.time()
        if left_s is None and done is not None and entry["total"]:
            _mark(entry)


#: v1.0.321 (the owner, 24 December: the time of C.19 was not realistic -
#: it says no time itself, so the board took three hours for the whole of
#: it): the pace of the last hours, per test and phase; what it was last is
#: kept for after a restart.
PACE_WINDOW_S = 2 * 3600.0
PACE_LEAST_S = 600.0
PACE_BEGIN_S = 60.0
PACE_ROUGH_S = 1800.0
PACE_KEEP_EVERY_S = 300.0
PACE_FILE = Path(__file__).resolve().parents[1] / "config" / \
    "board_pace.json"
_MARKS: dict = {}
_KEPT: dict = {}


#: v1.0.326 (24 December: C.19 stood at three weeks while everything
#: waited for a song of priority): time in which the rest pauses is no
#: time of its pace.
_HELD = {"since": None, "sum": 0.0}


def hold(on: bool) -> None:
    now = time.monotonic()
    if on and _HELD["since"] is None:
        _HELD["since"] = now
    elif not on and _HELD["since"] is not None:
        _HELD["sum"] += now - _HELD["since"]
        _HELD["since"] = None


def _clock() -> float:
    now, since = time.monotonic(), _HELD["since"]
    return now - _HELD["sum"] - (now - since if since is not None else 0.0)


def _pace_key(entry: dict) -> str:
    return f"{entry['code']}|{entry.get('phase') or ''}"


def _mark(entry: dict) -> None:
    """How far a test is now (under the lock)."""
    now = _clock()
    key = _pace_key(entry)
    count = entry["done"] - entry.get("taken", 0)
    marks = _MARKS.setdefault(key, [])
    if marks and count < marks[-1][1]:
        marks.clear()
    if marks and count == marks[-1][1]:
        return
    # v1.0.322 (24 December: "1 min" for C.19 after a restart): what
    # comes in together at the begin (the answers that lay ready) is no
    # pace
    if len(marks) == 1 and now - marks[0][0] < PACE_BEGIN_S:
        marks[0] = (marks[0][0], count)
        return
    marks.append((now, count))
    while len(marks) > 2 and now - marks[1][0] >= PACE_WINDOW_S:
        marks.pop(0)
    pace = _measured(marks, now)
    kept = _kept_paces()
    if pace and pace[1] >= PACE_LEAST_S and now - kept["at"].get(
            key, float("-inf")) >= PACE_KEEP_EVERY_S:
        kept["at"][key] = now
        kept["paces"][key] = round(pace[0], 3)
        try:
            PACE_FILE.write_text(json.dumps(kept["paces"], indent=1,
                                            ensure_ascii=False),
                                 encoding="utf-8")
        except OSError:
            pass


def _measured(marks: list, now: float) -> tuple[float, float] | None:
    """``(seconds an item, seconds measured)``."""
    if len(marks) < 2:
        return None
    span = now - marks[0][0]
    count = marks[-1][1] - marks[0][1]
    return (span / count, span) if count > 0 and span >= PACE_BEGIN_S \
        else None


def _kept_paces() -> dict:
    if not _KEPT:
        try:
            found = json.loads(PACE_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            found = {}
        _KEPT.update(at={}, paces=found if isinstance(found, dict) else {})
    return _KEPT


def taken_over(code: str) -> None:
    """An answer of before a restart was counted: no pace of now."""
    with _LOCK:
        entry = _BOARD.get(str(code))
        if entry is not None and entry["state"] == RUNNING:
            entry["taken"] = entry.get("taken", 0) + 1
            # v1.0.323: only this answer out of the measure - C.19 takes
            # some over with every portion, and each threw the pace away
            marks = _MARKS.get(_pace_key(entry)) or []
            count = entry["done"] - entry["taken"]
            if marks and marks[-1][1] > count:
                marks[-1] = (marks[-1][0], count)
                if len(marks) > 1 and marks[-2][1] >= count:
                    marks.pop()


#: Fewer rounds in say nothing of the pace.
PACE_ANSWERS = 3


def pace_left(entry: dict) -> tuple[float, bool] | None:
    """``(seconds left, rough)`` at the pace measured, else at the pace of
    the last time."""
    left = int(entry.get("total") or 0) - int(entry.get("done") or 0)
    if left <= 0:
        return None
    with _LOCK:
        key = _pace_key(entry)
        pace = _measured(_MARKS.get(key) or [], _clock())
        kept = _kept_paces()["paces"].get(key)
    # v1.0.329 (C.15 behind C.18: one round in two hours, "589 hours
    # left"): a test that waits for others has no pace yet
    if int(entry.get("done") or 0) < PACE_ANSWERS:
        pace = None
    if pace and (pace[1] >= PACE_LEAST_S or not kept):
        return pace[0] * left, pace[1] < PACE_ROUGH_S
    return (float(kept) * left, True) if kept else None


def after(code: str, count: int) -> None:
    """v1.0.235 (the owner, 7 December: "Geef bij C.11 het volledige nog
    te doen werk. De 1000 komt van de rondes van 500"): how many items wait
    beyond what the block counts now (the portions not taken yet); the
    block then says what is left in all."""
    with _LOCK:
        _entry(str(code))["after"] = max(0, int(count))


#: v1.0.114: told when a test gets its run number (the window says it).
_LISTENERS: list = []


def run_number(code: str, seq) -> None:
    """v1.0.114 (the owner: the blocks of the helpers say "#105 ...", the
    test's block did not): the number of the run a test is on."""
    with _LOCK:
        entry = _BOARD.get(str(code))
        if entry is not None:
            entry["run"] = seq
        listeners = list(_LISTENERS)
    for listener in listeners:
        try:
            listener(str(code), seq)
        except Exception:  # noqa: BLE001 - a message, never the test
            pass


def listen(listener) -> None:
    with _LOCK:
        _LISTENERS[:] = [listener] if listener else []


def run_of(code: str):
    with _LOCK:
        entry = _BOARD.get(str(code))
        return entry.get("run") if entry is not None else None


def name_of(entry: dict) -> str:
    """The code of a test with its run number, when it has one."""
    run = entry.get("run")
    return f"{entry['code']} #{run}" if run else entry["code"]


def done(code: str) -> None:
    with _LOCK:
        entry = _entry(str(code))
        entry.update(state=DONE, left_s=0.0, phase="", at=time.time(),
                     after=0, taken=0)
        for key in [key for key in _MARKS
                    if key.startswith(f"{code}|")]:
            _MARKS.pop(key)


def forget(code: str) -> None:
    with _LOCK:
        _BOARD.pop(str(code), None)


def clear() -> None:
    with _LOCK:
        _BOARD.clear()
        _MARKS.clear()
        _KEPT.clear()


def snapshot(now: float | None = None) -> list[dict]:
    now = time.time() if now is None else now
    with _LOCK:
        for code in [code for code, entry in _BOARD.items()
                     if entry["state"] == DONE and now - entry["at"] > (
                         ACTION_SHOWN_S if str(code).startswith(
                             ACTION_PREFIX) else DONE_SHOWN_S)]:
            _BOARD.pop(code, None)
        return [dict(entry) for entry in
                sorted(_BOARD.values(), key=lambda e: e["order"])]


def is_running(code: str) -> bool:
    """v1.0.149: does this test run now?"""
    with _LOCK:
        entry = _BOARD.get(str(code))
        return bool(entry) and entry["state"] == RUNNING


#: v1.0.182: actions of the program itself (M.1 the copy to the storage,
#: M.2 the tools) are on the board but are no tests.
ACTION_PREFIX = "M."


def running_count() -> int:
    with _LOCK:
        return sum(1 for entry in _BOARD.values()
                   if entry["state"] == RUNNING
                   and not str(entry["code"]).startswith(ACTION_PREFIX))


#: v1.0.138 (13 November: the window stood still for 5 to 13 s, 28
#: times, while the board read the history of every test for its
#: estimate): what was read is kept this long (s).
KNOWN_KEEP_S = 600.0
_KNOWN: dict = {}


def known_duration(code: str) -> float | None:
    """How long ``code`` took the last time it ran to the end."""
    kept = _KNOWN.get(code)
    if kept is not None and time.monotonic() - kept[0] < KNOWN_KEEP_S:
        return kept[1]
    try:
        from . import test_history

        found = test_history.durations(code)
    except Exception:  # noqa: BLE001 - an estimate
        return None
    value = float(found[-1][1]) if found else None
    _KNOWN[code] = (time.monotonic(), value)
    return value


def estimate(entry: dict) -> tuple[float, bool]:
    """``(seconds left, rough)`` of one block."""
    if entry["state"] == DONE:
        return 0.0, False
    if entry["state"] == RUNNING and entry.get("left_s") is not None:
        return float(entry["left_s"]), bool(entry.get("rough"))
    if entry["state"] == RUNNING:
        found = pace_left(entry)
        if found is not None:
            return max(60.0, found[0]), found[1]
    whole = known_duration(entry["code"])
    rough = True
    # v1.0.323: a run of a second (nothing to do then) says nothing of
    # one with thousands of rounds
    if whole is None or whole < (entry.get("total") or 0):
        whole = DEFAULT_S
    share = 0.0
    if entry.get("total"):
        share = min(1.0, entry.get("done", 0) / entry["total"])
    return max(60.0, whole * (1.0 - share)), rough


def overall(entries=None) -> tuple[float, bool]:
    """Everything that runs and waits together: the times added up (every
    estimate counts all computers, so the tests follow one another)."""
    entries = snapshot() if entries is None else entries
    total, rough = 0.0, False
    for entry in entries:
        seconds, guess = estimate(entry)
        total += seconds
        rough = rough or guess
    return total, rough


def eta_text(left: float, rough: bool = False) -> str:
    """"another 2 h, ready at 18:40" when only one thing runs, otherwise
    "takes another 2 h" (the owner: the clock time of one test is its time
    as if it ran alone)."""
    from .test_panel import duration_text, finish_text

    if running_count() <= 1:
        return t("steps_eta_rough" if rough else "steps_eta").format(
            left=duration_text(left), at=finish_text(left))
    return t("board_eta_many").format(
        left=("± " if rough else "") + duration_text(left))


#: v1.0.260 (the owner: C.3 stood at "47/47 (100%) ± 1 min" for a long
#: time while it went on; every test is to show what it is doing): per
#: test code ``[waiting, worked on]`` of its rounds in the queue, counted
#: now and then beside the window.
_ROUNDS: dict = {}


def note_rounds(counts: dict) -> None:
    with _LOCK:
        _ROUNDS.clear()
        _ROUNDS.update(counts or {})


def rounds_of(code: str) -> list[int] | None:
    with _LOCK:
        found = _ROUNDS.get(str(code))
        return list(found) if found else None


def chip_text(entry: dict) -> str:
    from .test_panel import duration_text

    code = name_of(entry)
    if entry["state"] == DONE:
        return t("board_done").format(code=code)
    if entry["state"] == WAITING:
        return t("board_waiting").format(code=code)
    parts = [code]
    if entry.get("phase"):
        parts.append(entry["phase"])
    total = entry.get("total") or 0
    counted_out = bool(total) and entry.get("done", 0) >= total
    if total:
        share = int(100 * min(entry.get("done", 0), total) / total)
        parts.append(f"{entry.get('done', 0)}/{total} ({share}%)")
    if entry.get("after"):
        parts.append(t("board_left_in_all").format(
            left=max(0, total - entry.get("done", 0)) + entry["after"]))
    rounds = rounds_of(entry.get("code", ""))
    if (counted_out or not total) and rounds:
        # v1.0.260: counted through, still going: what it waits for
        parts.append(t("board_rounds_out").format(waiting=rounds[0],
                                                  working=rounds[1]))
    elif counted_out and not entry.get("phase"):
        parts.append(t("board_finishing"))
    seconds, rough = estimate(entry)
    if seconds and not counted_out:
        parts.append(("± " if rough else "") + duration_text(seconds))
    return "  ".join(parts)


def overall_text(entries=None) -> str:
    from .test_panel import duration_text, finish_text

    entries = snapshot() if entries is None else entries
    if not [e for e in entries if e["state"] != DONE]:
        return ""
    seconds, rough = overall(entries)
    return t("board_everything").format(
        at=("± " if rough else "") + finish_text(seconds),
        left=duration_text(seconds))


class Phase:
    """v1.0.99 (the owner: progress and a forecast for every finishing
    step): a step of a test done in the program itself, counted item by
    item - its block on the board ("K.1 afronden 1200/4440 (27%) 2 h"),
    the top bar and, every ``log_every`` items, a line in the log."""

    def __init__(self, code: str, label: str, total: int, report=None,
                 log_every: int = 200) -> None:
        self.code, self.label = str(code), label
        self.total = max(1, int(total))
        self.report = report
        self.log_every = max(1, int(log_every))
        self.began = time.monotonic()
        self.done = 0
        self.tick(0)

    def left_s(self) -> float | None:
        if not self.done:
            return None
        spent = time.monotonic() - self.began
        return spent / self.done * (self.total - self.done)

    def tick(self, step: int = 1) -> None:
        import logging

        from .test_panel import ACTION_SLOT, duration_text

        self.done = min(self.total, self.done + step)
        left = self.left_s()
        running(self.code, self.done, self.total, left, phase=self.label)
        if self.report is not None:
            text = f"{self.code} {self.label}"
            if left is not None:
                text += "  " + eta_text(left)
            try:
                self.report(ACTION_SLOT, text, self.done, self.total)
            except Exception:  # noqa: BLE001 - a bar, never a stop
                pass
        if step and self.done % self.log_every == 0:
            logging.getLogger(__name__).info(
                t("log_phase_at"), self.code, self.label, self.done,
                self.total, duration_text(left) if left is not None else "-")
