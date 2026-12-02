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

import logging
import threading
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

EVERY_S = 15.0


def order(found: list, weights: dict, top: bool, busy: dict | None) -> list:
    """The waiting rounds in the order they are to be taken."""
    from . import work_queue

    return work_queue.weight_order(found, weights, top, busy)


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
    busy = queue.busy_by_run() if work_queue._shared_place(found) else None
    data = {"at": time.time(),
            "light": [item[4].get("id") for item in
                      order(found, weights, False, busy)],
            "heavy": [item[4].get("id") for item in
                      order(found, weights, True, busy)]}
    work_queue._write_json(Path(queue.root) / work_queue.ORDER, data)
    return len(found)


def keep_writing(queue, stop: threading.Event | None = None,
                 every_s: float = EVERY_S) -> threading.Thread:
    """:func:`write` every ``every_s`` in a thread of its own."""
    stop = stop or threading.Event()

    def loop() -> None:
        while not stop.is_set():
            try:
                write(queue)
            except Exception:  # noqa: BLE001 - the helpers decide then
                logger.debug(t("log_round_order_failed"), exc_info=True)
            stop.wait(every_s)

    thread = threading.Thread(target=loop, daemon=True, name="round-order")
    thread.start()
    return thread
