"""v1.0.138: the second task's answers (Haiku) count too; the window no
longer waits on the status file or the history of the tests; QQ Music is
asked more slowly (see tests/test_v10137.py)."""
import inspect
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_haiku_answers_are_read() -> None:
    from modules import open_words as ow

    assert "answers_haiku" in ow.ANSWER_FOLDERS
    assert ow.ANSWER_FOLDERS[0] == ow.ANSWERS


def test_the_board_keeps_what_it_read(monkeypatch) -> None:
    from modules import test_board, test_history

    calls = []

    def durations(code):
        calls.append(code)
        return [(0, 120.0)]

    monkeypatch.setattr(test_history, "durations", durations)
    test_board._KNOWN.clear()
    assert test_board.known_duration("X.1") == 120.0
    assert test_board.known_duration("X.1") == 120.0
    assert calls == ["X.1"]


def test_the_status_is_written_beside_the_window() -> None:
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    rs = pytest.importorskip("private.remote_start")
    source = inspect.getsource(rs.look)
    assert "threading.Thread" in source and "join(STATUS_WAIT_S)" in source


def test_qq_music_is_asked_slowly_and_once_more(monkeypatch) -> None:
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    e4 = pytest.importorskip("private.synced_sources")
    import urllib.error

    monkeypatch.setattr(e4, "QQ_PAUSE_S", 0.0)
    monkeypatch.setattr(e4, "QQ_AGAIN_S", 0.0)
    tries = []

    def answer(url, headers=None):
        tries.append(url)
        if len(tries) == 1:
            raise urllib.error.HTTPError(url, 500, "busy", None, None)
        return {"ok": True}

    monkeypatch.setattr(e4, "_get_json", answer)
    assert e4._qq_json("https://x") == {"ok": True} and len(tries) == 2
