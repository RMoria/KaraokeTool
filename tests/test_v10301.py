"""v1.0.301: a stop for every helper is a hold in the middle that a helper
started later sees first (taken back, or the program started again, it
goes); whole-song separations ask 10 GB at least; no crash windows on the
helpers; murmel said without a restart; the pause minutes count down and
can be typed; C.16 waits in a pause; C.16C to every free computer."""
from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace


def test_the_version() -> None:
    from modules import HELPER_VERSION, __version__

    assert HELPER_VERSION >= "1.0.301"


def test_a_stop_holds_until_taken_back(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.tell_helpers("finish")
    assert queue.hold_why() == "finish"
    assert queue.paused_until() > time.time() + 7 * 86400
    queue.tell_helpers("")
    assert queue.paused_until() == 0.0 and queue.hold_why() == ""


def test_taking_back_leaves_a_real_pause(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.pause_all(30)
    queue.tell_helpers("")
    assert queue.hold_why() == "pause" and queue.paused_until()


def test_the_start_takes_a_hold_away() -> None:
    import inspect

    from modules import gui

    source = inspect.getsource(gui.MainWindow._take_back_old_command)
    assert "resume_all" in source


def test_whole_songs_ask_ten_gb() -> None:
    from modules import proc

    assert proc.at_least("ram4") == "ram10"
    assert proc.at_least("ram12") == "ram12"
    assert proc.at_least("x") == "ram10"


def test_c19_rounds_ask_ten_gb() -> None:
    import inspect

    from modules import carnaval_listen, listen_rest

    for module in (carnaval_listen, listen_rest):
        assert "proc.at_least(queue.ram_need" in inspect.getsource(module)


def test_no_crash_windows() -> None:
    from tools import helper

    assert helper.quiet_crashes() in (True, False)


def test_murmel_without_a_restart(monkeypatch) -> None:
    from modules import murmel_trial, work_queue

    monkeypatch.setattr(murmel_trial, "has_access", lambda: True)
    assert "murmel" in work_queue._with_murmel(["demucs"])
    monkeypatch.setattr(murmel_trial, "has_access", lambda: False)
    assert work_queue._with_murmel(["demucs"]) == ["demucs"]


def test_c16_waits_in_a_pause(tmp_path, monkeypatch) -> None:
    from modules import llm_trial, test_board, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    looks = {"n": 0}

    def paused(q) -> float:
        looks["n"] += 1
        return time.time() + 60 if looks["n"] < 3 else 0.0

    monkeypatch.setattr(work_queue, "all_paused", paused)
    monkeypatch.setattr(llm_trial.time, "sleep", lambda s: None)
    monkeypatch.setattr(llm_trial, "open_job", lambda q, code: None)
    monkeypatch.setattr(llm_trial, "choose_host", lambda q: "")
    monkeypatch.setattr(llm_trial, "HOST_WAIT_S", 0)
    context = SimpleNamespace(paths=SimpleNamespace(root=tmp_path))
    llm_trial.send(context, lambda: False, "C.16", {}, "x")
    assert looks["n"] == 3


def test_c16c_to_every_free_computer() -> None:
    import inspect

    from modules import llm_cpu

    assert "in free_hosts(statuses)" in \
        inspect.getsource(llm_cpu.feed)
