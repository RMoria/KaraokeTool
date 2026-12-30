"""v1.0.197 - the order of the waiting rounds, decided by the program.

The owner, 2 December: the helper is a framework everything runs under;
it does not need a new version every time. Until now a helper decided
itself which round to take (:func:`modules.work_queue.weight_order`), so
every new rule of handing out (the run first that began first, turns,
the lanes shared) was a new helper. Now the program puts the order down
(``order.json`` in the work folder, every :data:`EVERY_S`): ``light`` for
the computers that take from the light end, ``heavy`` for those at the
top. A helper takes the first round of it that it can do
(:func:`modules.work_queue.program_order`); without a fresh order it
decides itself, as before.

A new rule of handing out is made here, in :func:`order`; the helpers
stay as they are.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

EVERY_S = 15.0
#: v1.0.283: the order written anew at least this often.
REFRESH_S = 120.0


#: v1.0.202 (the owner, 2 December: the CDs are much work, KaraFun
#: matters more): the rounds of these tests go before every other.
FIRST_TESTS = ("K.",)


#: v1.0.267 (the owner: "C.3 en C.11 moeten tegelijk gaan"; 10 December
#: C.3 stood at 0 of 47 for an hour: the run that began first goes first,
#: and C.11 gets a new portion before it runs dry): the rounds of these
#: tests share one place in the line and take turns.
#: v1.0.273 (the owner, 14 December: the listening of the carnival songs
#: beside the fetching of their lyrics): C.18 and C.19 too.
#: v1.0.280 (14 December: V.1 stood at 37 of 1330 for hours behind
#: C.19's 2200 songs): V.1 takes turns with them.
TOGETHER = (("C.3", "C.11"), ("C.18", "C.19", "V.1", "C.20", "E.33",
                             "C.22"))


#: v1.0.330 (the owner, 25 December: it is high time the new listeners
#: were tested; E.25 stood still for days behind C.19's run, that began
#: first): a measurement (E.) with at most
#: this many rounds waiting goes before the long tests.
SMALL_MOST = 100
#: v1.0.345 (28 December: E.34 stood at 0 of 250 behind the 1,900 rounds
#: of C.19 and C.15): these always, their rounds take a minute or are one
#: at a time.
SMALL_ALWAYS = ("E.34", "E.35")


def small_ones(found: list) -> set:
    """The codes of the measurements with few rounds waiting."""
    from collections import Counter

    counts = Counter(code_of(item[4]) for item in found)
    return {code for code, count in counts.items()
            if code in SMALL_ALWAYS or
            code.startswith("E.") and count <= SMALL_MOST}


def code_of(job: dict) -> str:
    """The test of a round (its label is ``#<run> <code> ...``)."""
    words = str(job.get("label") or "").split()
    return words[1] if len(words) > 1 and words[0].startswith("#") \
        else (words[0] if words else "")


def first(job: dict) -> bool:
    """A round of a test of :data:`FIRST_TESTS`."""
    return code_of(job).startswith(FIRST_TESTS)


def together(found: list) -> list:
    """The rounds with the tests of a :data:`TOGETHER` group given the
    same place in the line (the first of the group's), so
    :func:`modules.work_queue.weight_order` lets their runs take turns."""
    out = list(found)
    for group in TOGETHER:
        places = []
        for item in out:
            if code_of(item[4]) in group:
                try:
                    places.append(int(item[4].get("seq")))
                except (TypeError, ValueError):
                    pass
        if not places:
            continue
        place = min(places)
        out = [(item[0], item[1], item[2], item[3],
                dict(item[4], seq=place)) if code_of(item[4]) in group
               else item for item in out]
    return out


def order(found: list, weights: dict, top: bool, busy: dict | None) -> list:
    """The waiting rounds in the order they are to be taken: those for
    one computer, those of :data:`FIRST_TESTS`, the small measurements
    (:func:`small_ones`), then as the helpers would."""
    from . import work_queue

    ordered = work_queue.weight_order(together(found), weights, top, busy)
    # v1.0.204: a round for one computer (a task of the storage's)
    # before all, then the K tests
    small = small_ones(found)
    return sorted(ordered, key=lambda item: (
        not item[4].get("for"), not first(item[4]),
        code_of(item[4]) not in small))


#: v1.0.352 (the owner, 29 December: much network traffic goes to Pav first
#: - it holds the storage -, then to the computers with a cable, those on
#: wifi, the web helpers): the kinds of round that read videos.
HEAVY = ("c22:video", "vid:read", "k6:read", "k10:read", "vlearn:", "jvx:",
         "e34:video", "e3:", "e13:")
#: ``{"order": [[computer, ...], ...]}``: the computers per step; one at
#: home not named comes after them, the web helpers last.
NETWORK = "network_order.json"


def heavy(job: dict) -> bool:
    from . import work_queue

    return work_queue.job_class(job).startswith(HEAVY)


def network(queue, found: list) -> dict:
    """``{"ids": {round: first step that is there and can do it}, "ranks":
    {computer: step}, "other": step}``; nothing without such rounds or an
    order."""
    from . import work_queue

    rounds = [item[4] for item in found if heavy(item[4])]
    try:
        steps = json.loads((Path(queue.root).parents[1] / "config" / NETWORK)
                           .read_text(encoding="utf-8"))["order"]
        ranks = {str(name).lower(): number
                 for number, names in enumerate(steps) for name in names}
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return {}
    if not rounds or not ranks:
        return {}
    there = []
    for status in queue.active_workers():
        host = work_queue.host_of(str(status.get("worker") or "")).lower()
        if status.get("via_relay") or not status.get("can") or \
                status.get("state") not in ("waiting", "working") or \
                queue.kept_host(host):
            continue
        there.append((ranks.get(host, len(steps)), set(status["can"])))
    ids, firsts = {}, {}
    for job in rounds:
        needs = tuple(sorted(job.get("needs") or ()))
        if needs not in firsts:
            firsts[needs] = min((rank for rank, can in there
                                 if set(needs) <= can), default=len(steps))
        ids[str(job.get("id"))] = firsts[needs]
    return {"ids": ids, "ranks": ranks, "other": len(steps)}


def write(queue) -> int:
    """The order of what waits now, put down; how many rounds."""
    from . import work_queue

    found = []
    for path, moment in queue.waiting_files():
        job = queue._waiting_job(path, moment)
        if isinstance(job, dict):
            found.append((0.0, moment, path.name, path, job))
    try:
        weights = work_queue.class_weights(queue.read_speeds())
    except OSError:
        weights = {}
    busy = queue.busy_by_run() \
        if work_queue._shared_place(together(found)) else None
    data = {"at": time.time(),
            "light": [item[4].get("id") for item in
                      order(found, weights, False, busy)],
            "heavy": [item[4].get("id") for item in
                      order(found, weights, True, busy)],
            "net": network(queue, found)}
    # v1.0.352: the line itself without what the rounds bring along, so a
    # lane reads one file and not a thousand (BarWin10's, over wifi, were
    # 8 to 20 minutes at that between two rounds)
    work_queue._write_json(Path(queue.root) / work_queue.LINE, {
        item[2]: [item[1], work_queue.brief(item[4])] for item in found})
    work_queue._write_json(Path(queue.root) / work_queue.ORDER, data)
    return len(found)


def keep_writing(queue, stop: threading.Event | None = None,
                 every_s: float = EVERY_S) -> threading.Thread:
    """:func:`write` every ``every_s`` in a thread of its own."""
    stop = stop or threading.Event()

    last = {"sign": None, "at": 0.0}

    def loop() -> None:
        while not stop.is_set():
            try:
                # v1.0.283 (15 December: reading every waiting round each
                # 15 s held the program's window): only when the line
                # changed, else at most every REFRESH_S (the turns follow
                # the lanes at work)
                sign = tuple(sorted((path.name, moment) for path, moment
                                    in queue.waiting_files()))
                if sign != last["sign"] or \
                        time.monotonic() - last["at"] >= REFRESH_S:
                    write(queue)
                    last.update(sign=sign, at=time.monotonic())
            except Exception:  # noqa: BLE001 - the helpers decide then
                logger.debug(t("log_round_order_failed"), exc_info=True)
            stop.wait(every_s)

    thread = threading.Thread(target=loop, daemon=True, name="round-order")
    thread.start()
    return thread
