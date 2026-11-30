"""v1.0.82: no rounds here while a test finishes its own work; tests
added to the run that goes on (first or after), through the start file
too."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from modules import cdg_watch
from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]


def test_a_test_finishing_its_work_keeps_this_program_from_rounds(
        ) -> None:
    hold = threading.Event()
    inside = threading.Event()

    def test_thread() -> None:
        with wq.finishing_here():               # its final pass here
            inside.set()
            hold.wait(5)

    thread = threading.Thread(target=test_thread)
    thread.start()
    assert inside.wait(5) and wq.resting()
    hold.set()
    thread.join(5)
    assert not wq.resting()                      # the test is over
    source = (ROOT / "modules" / "work_queue.py").read_text(encoding="utf-8")
    assert source.count("resting(") >= 3
    for name in ("cdg_survey", "karafun_check"):
        text = (ROOT / "modules" / f"{name}.py").read_text(encoding="utf-8")
        assert "with work_queue.finishing_here(" in text   # v1.0.90: named


def test_tests_are_added_first_or_after() -> None:
    cdg_watch.take_asked()
    cdg_watch.ask("1.5.25", first=False)
    cdg_watch.ask("1.5.22", first=False)
    cdg_watch.ask("C.6", first=True)
    assert cdg_watch.take_asked() == ["1.5.25", "1.5.22", "C.6"]
    assert cdg_watch.is_first("C.6") and not cdg_watch.is_first("1.5.25")
    assert cdg_watch.is_first("C.3")            # new discs: always first
    cdg_watch.done_first("C.6")
    assert not cdg_watch.is_first("C.6")
    gui = (ROOT / "modules" / "gui.py").read_text(encoding="utf-8")
    assert "def add_tests_by_code" in gui and "pending[0:0] = ahead" in gui


def test_a_start_file_while_tests_run_puts_them_in_line(
        tmp_path, monkeypatch) -> None:
    remote = pytest.importorskip("private.remote_start")
    # without the private parts loaded their texts are not in the table
    monkeypatch.setattr(remote, "t", lambda key: key + " %s")
    folder = tmp_path / "commands"
    folder.mkdir()
    (folder / remote.COMMAND).write_text(json.dumps(
        {"tests": ["1.5.25", "1.5.22", "X.9"], "first": True}))
    added = []

    class Window:
        def tests_busy(self):
            return True

        def add_tests_by_code(self, codes, first=False):
            added.append((list(codes), first))
            return [c for c in codes if c != "X.9"]

    window = Window()
    window._context = type("C", (), {"paths": type("P", (), {
        "logs_dir": tmp_path})()})()
    remote.look(window, folder)
    assert added == [(["1.5.25", "1.5.22", "X.9"], True)]
    answer = json.loads((folder / remote.ANSWER).read_text())
    assert answer["added"] == ["1.5.25", "1.5.22"] and answer["unknown"] == [
        "X.9"]
    assert not (folder / remote.COMMAND).exists()
