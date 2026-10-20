"""v1.0.65 (B799): stop before a moment - in the program and the helpers."""
from __future__ import annotations

import datetime
import inspect
import time

from modules import stop_before, work_queue


def test_the_next_moment_is_today_or_tomorrow() -> None:
    now = datetime.datetime(2026, 10, 17, 22, 30).timestamp()
    today = stop_before.next_moment(23, 15, now)
    assert datetime.datetime.fromtimestamp(today) == \
        datetime.datetime(2026, 10, 17, 23, 15)
    tomorrow = stop_before.next_moment(7, 45, now)
    assert datetime.datetime.fromtimestamp(tomorrow) == \
        datetime.datetime(2026, 10, 18, 7, 45)
    assert stop_before.label(tomorrow) == "07:45"


def test_a_round_fits_only_when_it_ends_in_time() -> None:
    now = 1000.0
    assert stop_before.fits(None, 99999, now)
    assert stop_before.fits(now + 3600, 1800, now)
    assert not stop_before.fits(now + 3600, 4000, now)
    # never timed here: counted as an hour
    assert not stop_before.fits(now + 1800, None, now)
    assert stop_before.fits(now + 7200, None, now)


def test_the_moment_is_kept_and_cleared(tmp_path) -> None:
    assert stop_before.read(tmp_path) is None
    stop_before.write(tmp_path, 12345.0)
    assert stop_before.read(tmp_path) == 12345.0
    stop_before.write(tmp_path, None)
    assert stop_before.read(tmp_path) is None


def test_a_new_start_of_a_helper_forgets_the_moment(tmp_path) -> None:
    import tools.helper as helper

    stop_before.write(tmp_path, time.time() + 600)
    helper.clear_flags(tmp_path)
    assert stop_before.read(tmp_path) is None


def test_the_helper_takes_only_rounds_that_fit_and_closes() -> None:
    import tools.helper as helper

    lane = inspect.getsource(helper.run_lane)
    assert "stop_before.fits(" in lane and "proc.terminate_all()" in lane
    assert "accept=accept" in lane and "if due():" in lane
    assert "stop_before.read(HOME) is not None" in inspect.getsource(
        helper.serve)


def test_the_helper_window_has_the_button() -> None:
    from modules import helper_window
    import tools.helper as helper

    assert "stop_before" in inspect.signature(helper_window.run).parameters
    assert "StopBefore" in inspect.getsource(helper._window_parts)


def test_the_program_takes_only_rounds_that_fit() -> None:
    source = inspect.getsource(work_queue._run_jobs)
    assert "stop_before.fits(STOP_BEFORE" in source


class _Window:
    """Enough of the main window for the stop-before look."""

    def __init__(self, busy: bool, moment: float | None):
        import threading

        self.busy = busy
        self._stop_before_at = moment
        self._stop_before_busy = False
        self._active_cancel = threading.Event()
        self.stopped = 0
        self.closed = 0
        self.logged = []

    def tests_busy(self):
        return self.busy

    def _stop_current(self):
        self.stopped += 1
        self._active_cancel.set()

    def _log(self, text):
        self.logged.append(text)

    def _close_for_stop_before(self):
        self.closed += 1


def _look(window):
    from modules.gui import MainWindow

    MainWindow._check_stop_before(window)


def test_the_program_closes_when_its_work_is_done_before_the_moment():
    window = _Window(True, time.time() + 3600)
    _look(window)
    assert window.closed == 0 and window._stop_before_busy
    window.busy = False
    _look(window)
    assert window.closed == 1


def test_at_the_moment_the_work_is_stopped_then_the_program_closes():
    window = _Window(True, time.time() - 1)
    _look(window)
    assert window.stopped == 1 and window.closed == 0
    _look(window)
    assert window.stopped == 1          # asked once
    window.busy = False
    _look(window)
    assert window.closed == 1


def test_without_a_moment_nothing_happens() -> None:
    window = _Window(False, None)
    _look(window)
    assert window.closed == 0 and window.stopped == 0


def test_texts_in_both_languages() -> None:
    import re

    from modules.translations import TRANSLATIONS

    places = re.compile(r"\{[a-z_]+\}|%s")
    for key in ("stop_before_button", "stop_before_tip",
                "stop_before_tip_program", "stop_before_title",
                "stop_before_ask", "stop_before_undo", "stop_before_undo_at",
                "stop_before_note", "stop_before_program",
                "stop_before_taken_back", "stop_before_now",
                "log_stop_before_close", "helper_stop_before_done",
                "helper_stop_before_now", "log_round_stacks"):
        nl, en = TRANSLATIONS["nl"][key], TRANSLATIONS["en"][key]
        assert sorted(places.findall(nl)) == sorted(places.findall(en))


def test_a_second_click_takes_the_moment_back() -> None:
    from modules import gui, helper_window

    for source in (inspect.getsource(helper_window.HelperWindow._ask_stop_before),
                   inspect.getsource(gui.MainWindow._ask_stop_before)):
        assert "one click takes it back" in source
