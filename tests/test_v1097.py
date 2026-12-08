"""v1.0.97: "stop after the current" of the program pauses it alone (the
rounds stay for the helpers, the tests go on at the next start), a test
asked while it runs begins once more after, a run does not hold every
computer while another's rounds wait, a helper of an older version does
not keep the program from its own rounds, 1.5.27 reads a disc without
lines itself, and C.8 takes what C.3 kept of a disc."""
from __future__ import annotations

import inspect
import json

import pytest

from modules import cdg_truth, counterparts, test_panel, work_queue
from modules.translations import TRANSLATIONS


def test_the_pause_is_its_own_flag(tmp_path) -> None:
    work_queue.clear_pause()
    assert not work_queue.pausing()
    work_queue.request_pause()
    try:
        assert work_queue.pausing() and not work_queue.finishing()
        with pytest.raises(work_queue.Paused):
            work_queue.run_jobs(work_queue.Queue(tmp_path), [],
                                "1", {}, lambda answer: None,
                                lambda: False)
    finally:
        work_queue.clear_pause()
    assert issubclass(work_queue.Paused, BaseException)
    assert not issubclass(work_queue.Paused, Exception)


def test_the_program_button_pauses_and_leaves_the_tests_running() -> None:
    from modules import gui

    source = inspect.getsource(gui)
    finish = source[source.index("def _finish_tests"):]
    finish = finish[:finish.index("\n    def ")]
    assert "request_pause()" in finish and "request_finish" not in finish
    assert "except _queue.Paused" in source
    assert "if work_queue.pausing():" in source
    for language in ("nl", "en"):
        table = TRANSLATIONS[language]
        for key in ("pause_asked", "log_tests_paused", "test_paused"):
            assert table[key]
        assert table["log_paused_test"].count("%s") == 2
        assert table["log_test_paused"].count("%s") == 1


def test_a_test_asked_while_it_runs_begins_once_more(tmp_path) -> None:
    test_panel.remember_running(tmp_path, ["K.1", "C.3"], "all")
    test_panel.ask_again(tmp_path, "K.1")
    assert test_panel.running_again(tmp_path) == ["K.1"]
    assert test_panel.done_running(tmp_path, "C.3") is False
    assert test_panel.done_running(tmp_path, "K.1") is True
    data = json.loads((tmp_path / test_panel.RUNNING_FILE).read_text())
    assert data["codes"] == ["K.1"] and data["again"] == []
    assert test_panel.done_running(tmp_path, "K.1") is False
    # kept over a restart
    test_panel.remember_running(tmp_path, ["K.1"], "all", again=["K.1",
                                                                 "X"])
    assert test_panel.running_again(tmp_path) == ["K.1"]




def test_a_counterpart_without_lines_is_read_at_once() -> None:
    assert callable(counterparts.read_now)
    source = inspect.getsource(counterparts.finish_now)
    assert "read_now(disc)" in source
    assert 'not state["starts"]' in inspect.getsource(counterparts.run)


def test_c8_takes_what_c3_kept(tmp_path) -> None:
    from modules import cdg_text

    read = tmp_path / "karaokecd_read"
    read.mkdir()
    disc = read / "A - B.cdg"
    disc.write_bytes(b"\0" * 24)
    assert cdg_truth.kept_reading(disc) is None
    song = {"lines": [{"start": 1.0, "words": [{"text": "hi",
                                                  "start": 1.0}]}]}
    cdg_text.keep_raw(read, disc, {"song": song})    # v1.0.219: register
    assert cdg_truth.kept_reading(disc) == song
    assert "kept_reading(disc)" in inspect.getsource(cdg_truth.read_disc)
