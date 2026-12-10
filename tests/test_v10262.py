"""v1.0.262: a test stopped alone leaves the line, also when it was asked
again while it ran."""
from __future__ import annotations

import inspect
import json


def test_a_stopped_test_asked_again_does_not_come_back(tmp_path) -> None:
    from modules import test_panel

    (tmp_path / test_panel.RUNNING_FILE).write_text(json.dumps(
        {"codes": ["C.11", "C.16"], "again": ["C.16"]}), encoding="utf-8")
    test_panel.drop_running(tmp_path, "C.16")
    found = json.loads((tmp_path / test_panel.RUNNING_FILE).read_text(
        encoding="utf-8"))
    assert found["codes"] == ["C.11"] and found["again"] == []


def test_the_window_drops_a_test_stopped_alone() -> None:
    from modules import gui

    source = inspect.getsource(gui)
    assert source.count("test_panel.drop_running(logs_dir,") == 2


def test_an_ending_task_leaves_anothers_reservation(tmp_path) -> None:
    from modules import llm_trial, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    llm_trial._hold(queue, 0.5, "E.18", "Pav")
    llm_trial._hold(queue, 0, "C.16", "Pav")
    assert (queue.reserved() or {}).get("code") == "E.18"
    llm_trial._hold(queue, 0, "E.18", "Pav")
    assert queue.reserved() is None
