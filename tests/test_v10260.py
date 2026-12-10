"""v1.0.260: C.16 does not count among the tests at once and holds no
update; after each of its rounds the answers are taken (beside C.3, the
discs in a round left alone), at the next start when closed meanwhile; a
task carries how long it should take."""
from __future__ import annotations

import inspect
import json
from pathlib import Path
from types import SimpleNamespace


def test_a_script_on_one_helper_does_not_count() -> None:
    from modules import gui

    source = inspect.getsource(gui)
    assert "def _counted(active) -> int:" in source
    assert "len(active) < work_queue.MAX_TESTS_AT_ONCE" not in source


def test_the_language_model_holds_no_update() -> None:
    from modules import llm_trial

    source = inspect.getsource(llm_trial.send)
    assert "update_hold" not in source
    assert 'job["expect_s"]' in source


def test_a_task_says_how_long_it_takes() -> None:
    from modules import work_queue

    class Smart:
        @staticmethod
        def mine(cls):
            return 30.0 if cls == "lyrics" else None

    assert work_queue.expected_of({"class": "storage:script",
                                   "expect_s": 7200}, Smart) == 7200.0
    assert work_queue.expected_of({"class": "storage:script"}, Smart) is None
    assert work_queue.expected_of({"class": "lyrics"}, Smart) == 30.0


def test_after_a_round_of_c16_the_answers_are_taken(tmp_path) -> None:
    from modules import cdg_watch, llm_rounds

    cdg_watch.ask_settle(tmp_path, "C.16")
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path))
    assert cdg_watch.settle_due_path(context).exists()
    assert "cdg_watch.ask_settle(config_dir, CODE)" in inspect.getsource(
        llm_rounds.run)
    assert "C.3" not in cdg_watch.SETTLE_NOT_BESIDE


def test_the_discs_in_a_round_are_left_alone(tmp_path) -> None:
    from modules import cdg_survey, cdg_watch, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.jobs / "a.json").write_text(json.dumps(
        {"id": "a", "class": "cdg:read",
         "label": "#246 C.11 Neil Sedaka - Calendar Girl [SF Karaoke]"}))
    (queue.claimed / "b.json").write_text(json.dumps(
        {"id": "b", "class": "lyrics", "label": "#336 C.15 x"}))
    busy = cdg_watch.in_rounds(queue)
    assert "neil sedaka - calendar girl [sf karaoke]" in busy
    assert not any(held.startswith("x") for held in busy)
    assert "skip=frozenset()" in inspect.getsource(
        cdg_survey.settle_answers)


def test_a_test_counted_through_says_what_it_waits_for(tmp_path) -> None:
    from modules import test_board, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.jobs / "a.json").write_text(json.dumps(
        {"id": "a", "label": "#353 C.3 Neil Sedaka - X"}))
    (queue.jobs / "b.json").write_text(json.dumps(
        {"id": "b", "label": "#353 C.3 Abba - Y"}))
    (queue.claimed / "c.json").write_text(json.dumps(
        {"id": "c", "label": "#336 C.15 songteksten Z"}))
    counts = work_queue.rounds_by_test(queue)
    assert counts == {"C.3": [2, 0], "C.15": [0, 1]}
    test_board.note_rounds(counts)
    try:
        entry = {"code": "C.3", "state": test_board.RUNNING, "done": 47,
                 "total": 47, "left_s": 60.0, "rough": True, "run": 353}
        text = test_board.chip_text(entry)
        assert "47/47" in text and "2" in text and "± " not in text
    finally:
        test_board.note_rounds({})
    text = test_board.chip_text(entry)
    assert "± " not in text
