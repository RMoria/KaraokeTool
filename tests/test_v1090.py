"""v1.0.90: the time buttons go round, "stop before" survives an update,
the program says what it does besides a round, K.1's rounds go out while
the copies are made, helpers report a neat stop, and rounds of a web
helper that left come back home."""
from __future__ import annotations

import inspect
import json
import threading
import time
from pathlib import Path

import pytest

from modules import stop_before, work_queue

ROOT = Path(__file__).resolve().parents[1]


# -- the time buttons go round ------------------------------------------------

def test_the_time_goes_round() -> None:
    assert "edit.setWrapping(True)" in inspect.getsource(stop_before.ask)


# -- "stop before" survives an update -----------------------------------------

def test_the_program_keeps_its_moment(tmp_path) -> None:
    moment = time.time() + 3600
    stop_before.remember(tmp_path, moment, everyone=True, busy=True)
    assert stop_before.remembered(tmp_path) == {
        "at": moment, "everyone": True, "busy": True}
    stop_before.remember(tmp_path, None)
    assert stop_before.remembered(tmp_path) is None
    stop_before.remember(tmp_path, time.time() - 5)
    assert stop_before.remembered(tmp_path) is None
    assert not (tmp_path / stop_before.PROGRAM_FLAG).exists()


def test_the_window_puts_it_back() -> None:
    source = (ROOT / "modules" / "gui.py").read_text(encoding="utf-8")
    assert "QTimer.singleShot(0, self._restore_stop_before)" in source
    assert source.count("self._keep_stop_before()") >= 4


def test_a_helper_start_keeps_a_moment_to_come(tmp_path) -> None:
    import tools.helper as helper

    stop_before.write(tmp_path, time.time() + 600)
    helper.clear_flags(tmp_path, keep_before=True)
    assert stop_before.read(tmp_path) is not None
    stop_before.write(tmp_path, time.time() - 600)
    helper.clear_flags(tmp_path, keep_before=True)
    assert stop_before.read(tmp_path) is None
    stop_before.write(tmp_path, time.time() + 600)
    helper.clear_flags(tmp_path)              # the stop itself: forgotten
    assert stop_before.read(tmp_path) is None


def test_a_helper_updates_before_the_moment() -> None:
    import tools.helper as helper

    source = inspect.getsource(helper.serve)
    assert "updating = work_queue.UPDATE_EXIT in codes.values()" in source
    assert source.count("clear_flags(keep_before=True)") == 0
    main = (ROOT / "tools" / "helper.py").read_text(encoding="utf-8")
    # v1.0.134: and the helper without a window (Linux)
    assert main.count("clear_flags(keep_before=True)") == 3


# -- what the program does besides a round ------------------------------------

def test_the_program_says_what_it_does() -> None:
    work_queue.set_doing("C.3: rounds out", key="t1")
    assert "C.3: rounds out" in work_queue.doing_now()
    work_queue.set_doing("", key="t1")
    assert "C.3: rounds out" not in work_queue.doing_now()
    seen = {}

    def finish() -> None:
        with work_queue.finishing_here("K.1"):
            seen["in"] = work_queue.doing_now()
        seen["out"] = work_queue.doing_now()

    thread = threading.Thread(target=finish)
    thread.start()
    thread.join()
    assert "K.1" in seen["in"] and "K.1" not in seen["out"]


def test_the_line_and_the_chip_show_it() -> None:
    from modules import gui

    text = gui.own_round_text([], "MainPC-program", doing="K.1: copy 3")
    assert "K.1: copy 3" in text
    assert gui.own_round_text([], "MainPC-program", doing="") == ""
    source = inspect.getsource(work_queue.handing_out_text)
    assert '"doing_handing_out"' in source


def test_the_status_carries_it(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    work_queue.set_doing("finishing C.3", key="t2")
    try:
        queue.status(work_queue.own_worker(), "waiting", "cpu")
    finally:
        work_queue.set_doing("", key="t2")
    found = json.loads((queue.workers / f"{work_queue._safe(
        work_queue.own_worker())}.json").read_text())
    assert "finishing C.3" in found["doing"]


def test_k1_hands_out_while_it_copies() -> None:
    from modules import karafun_check

    source = inspect.getsource(karafun_check.run)
    assert "feed=feed" in source and "copier.start()" in source
    assert 'finishing_here(code)' in source


# -- a neat stop is reported --------------------------------------------------

def test_a_neat_stop_is_told(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.status("Probook-cpu", "stopped", "cpu", why="before")
    queue.status("MiniPC3-cpu", "waiting", "cpu")
    gone = queue.stopped_workers()
    assert [s["worker"] for s in gone] == ["Probook-cpu"]
    assert gone[0]["why"] == "before"
    assert work_queue.helpers_alive(queue)          # MiniPC3 is there
    (queue.workers / "MiniPC3-cpu.json").unlink()
    assert not work_queue.helpers_alive(queue)      # a stopped one is not


def test_the_chip_of_a_stopped_helper() -> None:
    from modules import gui

    text = gui.stopped_chip_text({"worker": "EDE-cpu", "why": "before",
                                  "stopped_at": time.time()})
    assert text.startswith("EDE-cpu") and "(" in text


def test_the_helper_says_it_on_every_way_out() -> None:
    import tools.helper as helper

    source = inspect.getsource(helper.serve)
    assert source.count("say_stopped(") == 4


# -- rounds of a web helper that left come back -------------------------------

def test_a_round_of_a_web_helper_that_left_comes_home(tmp_path) -> None:
    relay = pytest.importorskip("private.relay")
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.claimed / "j1.json").write_text(json.dumps({"id": "j1"}))
    (queue.claimed / "j1.alive").write_text(json.dumps(
        {"worker": "EDE-cpu", "beat": 3, "token": relay.RELAY_TOKEN}))

    class Client:
        marked: list = []

        def workers(self):
            return [{"worker": "EDE-cpu", "state": "stopped"}]

        def mark(self, jid):
            self.marked.append(jid)

    client = Client()
    publisher = relay.Publisher(queue, client, tmp_path, "1.0.90")
    claims = {"j1": {"worker": "EDE-cpu", "beat": 3, "answered": False}}
    now = time.time()
    assert publisher.return_orphans(claims, now=now) == 0     # a moment
    assert publisher.return_orphans(
        claims, now=now + relay.Publisher.ORPHAN_S + 1) == 1
    assert (queue.jobs / "j1.json").exists()
    assert not (queue.claimed / "j1.json").exists()
    assert client.marked == ["j1"]


# -- tidied ---------------------------------------------------------------------

def test_the_finished_notes_left_the_docs() -> None:
    assert not (ROOT / "docs" / "hernoeming_B299_B300.md").exists()
