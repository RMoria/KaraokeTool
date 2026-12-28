"""v1.0.300: the card's computer is kept for C.16 only while C.16 runs;
a test asked while its run ends begins again; what became of an asked
test is in the log."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace


def test_the_card_is_let_go_when_c16_does_not_run(tmp_path, monkeypatch):
    from modules import llm_cpu, llm_rounds, test_board, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.reserve("Pav", "C.16", 1)
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    monkeypatch.setattr(llm_cpu, "words_left", lambda config_dir: 100)
    monkeypatch.setattr(test_board, "is_running", lambda code: False)
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path))
    assert llm_rounds.keep_card_host(context) is False
    assert not (queue.reserved() or {}).get("host")


def test_another_tests_card_stays(tmp_path, monkeypatch):
    from modules import llm_cpu, llm_rounds, test_board, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.reserve("Pav", "E.23", 1)
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    monkeypatch.setattr(llm_cpu, "words_left", lambda config_dir: 100)
    monkeypatch.setattr(test_board, "is_running", lambda code: False)
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path))
    llm_rounds.keep_card_host(context)
    assert queue.reserved()["code"] == "E.23"


def test_asked_again_reaches_the_box() -> None:
    import inspect

    from modules import gui

    source = inspect.getsource(gui)
    assert 'running[0][1]["again"] = True' in source
    assert 'or bool(box.get("again"))' in source
    assert "log_test_asked_where" in source
