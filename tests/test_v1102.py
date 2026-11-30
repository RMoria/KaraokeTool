"""v1.0.102: where the window hangs, fewer heavy rounds in the program,
buttons whole, the storage and the web site tried again with the cause
said, a watch on the web server's storage, idle extra lanes end, a block
per lane in the helper's window."""
from __future__ import annotations

import inspect
from pathlib import Path

from modules import gui_watchdog, helper_window, result_store, work_queue
from modules.translations import TRANSLATIONS

ROOT = Path(__file__).resolve().parents[1]


def test_the_window_is_watched() -> None:
    import threading

    assert gui_watchdog.STALL_S <= 5.0
    assert "format_stack" in inspect.getsource(gui_watchdog.stack_of)
    assert gui_watchdog.stack_of(threading.get_ident()) != "-"
    assert "%s" in TRANSLATIONS["nl"]["log_window_hangs"]


def test_heavy_rounds_go_to_the_helpers() -> None:
    assert "own:" in work_queue.HEAVY_HERE_PREFIXES
    assert "_helpers_there(queue)" in inspect.getsource(
        work_queue._run_jobs)


def test_the_store_is_tried_again(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(result_store, "REACH_WAIT_S", 0.0)
    result_store._REACH.clear()
    assert result_store.reachable(tmp_path / "store")
    assert result_store.REACH_TRIES >= 3


def test_the_web_site_says_why() -> None:
    import tools.helper as helper

    assert "sleutel" in helper.relay_cause(OSError("HTTP 403 forbidden"))
    assert helper.relay_cause(OSError("timed out")) == \
        TRANSLATIONS["nl"]["relay_cause_network"]
    assert "{why}" in TRANSLATIONS["en"]["relay_helper_retry"]


def test_idle_extra_lanes_end(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    moment = [0.0]

    def clock() -> float:
        moment[0] += 100.0
        return moment[0]

    outcome = work_queue._work(queue, "Pav-extra1", "cpu", "1.0", {},
                               lambda: False, idle_s=0,
                               sleep=lambda s: None, clock=clock,
                               update_check=lambda: False,
                               idle_exit_s=300.0)
    assert outcome == "idle"


def test_a_block_per_lane_in_the_helper() -> None:
    text = helper_window.lane_chip_text(
        "cpu", {"state": "working", "since": 100.0, "left_s": 300.0},
        now=400.0)
    assert text.startswith("50%") and "cpu" not in text      # v1.0.105
    assert helper_window.lane_chip_text("cpu", {"state": "waiting"}) == ""


def test_the_web_server_watches_its_storage() -> None:
    script = (ROOT / "private" / "relay" / "server_setup.sh.in").read_text(
        encoding="utf-8")
    assert "/etc/cron.d/kt_nas_watch" in script
    assert "config set kt-relay-check service status enabled" in script
    php = (ROOT / "private" / "relay" / "web_relay" / "index.php") \
        .read_text(encoding="utf-8")
    assert "storage not mounted" in php


def test_own_rounds_in_a_process_and_the_program_above_them() -> None:
    from modules import gui

    assert "ISOLATE_OWN_ROUNDS = True" in inspect.getsource(gui.run_gui)
    assert gui.ABOVE_NORMAL == 0x8000
    assert "raise_priority()" in inspect.getsource(gui.run_gui)
