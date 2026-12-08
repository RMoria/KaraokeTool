"""v1.0.225: "stop after the current rounds" red while it holds (program
and helpers, also when set by the program's button for everyone), taken
back at a new start of the program; no extra lane after a stop; the stop
buttons closer together."""
from __future__ import annotations

import inspect
import json
import os
import types
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _context(tmp_path):
    from modules import pipeline
    from modules.config import default_config
    from modules.filesystem import (ProjectPaths, ProjectStore,
                                    ensure_directories)

    paths = ProjectPaths(root=tmp_path, song="")
    ensure_directories(paths)
    return pipeline.AppContext(paths=paths, config=default_config(),
                               store=ProjectStore(paths.project_file))


def test_the_programs_button_is_red_while_it_holds(qapp, tmp_path,
                                                   monkeypatch) -> None:
    from modules import gui, work_queue

    window = gui.MainWindow(_context(tmp_path))
    try:
        work_queue.clear_pause()
        window._finish_tests()
        assert work_queue.pausing()
        assert "#d9534f" in window._finish_button.styleSheet()
        window._finish_tests()                       # taken back
        assert not work_queue.pausing()
        assert window._finish_button.styleSheet() == ""
        monkeypatch.setattr(window, "_tell_helpers", lambda *a: None)
        window._all_finish()
        assert "#d9534f" in window._all_finish_button.styleSheet()
        window._all_finish()
        assert window._all_finish_button.styleSheet() == ""
    finally:
        work_queue.clear_pause()
        window.close()


def test_an_old_stop_is_taken_back_at_the_start(qapp, tmp_path,
                                               monkeypatch) -> None:
    from modules import gui, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.tell_helpers("finish")
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    window = gui.MainWindow(_context(tmp_path))
    try:
        window._take_back_old_command()
        found = json.loads((queue.root / work_queue.HELPERS_COMMAND)
                           .read_text())
        assert found["command"] == ""
    finally:
        window.close()


def test_the_helper_window_follows_the_flag(qapp) -> None:
    import queue as queues

    from modules import helper_window

    flag = {"on": False}
    window = helper_window.HelperWindow(
        "h", [], lambda lane: None, queues.Queue(), lambda on: None,
        lambda: None, lambda: False, finishing=lambda: flag["on"])
    try:
        window._tick()
        assert window._finish_button.styleSheet() == ""
        flag["on"] = True                       # the program's button
        window._tick()
        assert "#d9534f" in window._finish_button.styleSheet()
        flag["on"] = False
        window._tick()
        assert window._finish_button.styleSheet() == ""
    finally:
        window.close_quietly()


def test_no_extra_lane_after_the_owners_stop(tmp_path, monkeypatch) -> None:
    import tools.helper as helper
    from modules import extra_lanes, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    monkeypatch.setattr(extra_lanes, "decide", lambda *a, **k: 1)
    monkeypatch.setattr(extra_lanes, "heavy_busy", lambda *a, **k: False)
    monkeypatch.setattr(extra_lanes, "light_waiting", lambda *a, **k: 1)
    monkeypatch.setattr(extra_lanes, "LOOK_S", 0.0)
    clock = {"now": 1000.0}
    monkeypatch.setattr(helper.time, "monotonic", lambda: clock["now"])
    monkeypatch.setattr(work_queue, "_share_now", lambda queue: 0.0)
    grow = helper._grower(queue.root)
    assert grow(0) == 1
    queue.tell_helpers("finish")
    clock["now"] += 5
    assert grow(0) == 0                     # held: nothing added
    queue.tell_helpers("")
    clock["now"] += 5
    assert grow(0) == 0                     # taken back: a minute quiet
    clock["now"] += helper.OWNER_QUIET_S + 1
    assert grow(0) == 1


def test_the_stop_buttons_are_closer() -> None:
    from modules import gui

    source = inspect.getsource(gui.MainWindow._build_progress_group)
    assert "grid.setVerticalSpacing(1)" in source
