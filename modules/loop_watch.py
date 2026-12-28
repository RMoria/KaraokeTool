"""v1.0.329: a watch on the loop that begins the tests.

25 December, 06:16: the program took no test any more that was asked for,
while the tests that ran went on; nothing in the log said why, only a
restart helped. The loop beats at every turn (:func:`beat`); a thread
beside it writes in the log where the loop stands when the beat stays away
for :data:`STILL_S`, and again every :data:`AGAIN_S`. An error in a turn is
logged and the loop goes on (:func:`turns`).
"""
from __future__ import annotations

import logging
import threading
import time

from .translations import t

logger = logging.getLogger(__name__)

STILL_S = 300.0
AGAIN_S = 900.0
ERROR_PAUSE_S = 5.0


class Watch:
    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self.at = clock()
        self.ident = threading.get_ident()
        self.over = threading.Event()
        self.said = None

    def beat(self) -> None:
        if self.said is not None:
            logger.info(t("log_loop_again"), self.clock() - self.at)
            self.said = None
        self.at = self.clock()

    def look(self) -> bool:
        """Says where the loop stands, when it stands still."""
        from . import gui_watchdog

        now = self.clock()
        if now - self.at < STILL_S or (
                self.said is not None and now - self.said < AGAIN_S):
            return False
        self.said = now
        logger.warning(t("log_loop_still"), (now - self.at) / 60,
                       gui_watchdog.stack_of(self.ident))
        return True

    def start(self) -> "Watch":
        def work() -> None:
            while not self.over.wait(30.0):
                self.look()

        threading.Thread(target=work, daemon=True,
                         name="test_loop_watch").start()
        return self

    def stop(self) -> None:
        self.over.set()


def turns(work, stopped, pause=time.sleep) -> None:
    """``work()`` until it ends by itself; an error in it is logged and it
    is begun again (not when everything stops)."""
    while True:
        try:
            work()
            return
        except Exception:  # noqa: BLE001 - said, and on
            logger.exception(t("log_loop_error"))
            if stopped():
                raise
            pause(ERROR_PAUSE_S)
