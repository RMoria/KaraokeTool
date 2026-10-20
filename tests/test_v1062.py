"""v1.0.62: B795 (a long round that still computes goes on), B796 (the
aligners lay a line span once per round)."""
from __future__ import annotations

import inspect


# ---- B795 ----------------------------------------------------------------------

def test_a_round_computing_lately_is_still_working() -> None:
    from modules import run_code as rc

    samples = [(0.0, 10.0, None, None), (900.0, 400.0, None, None),
               (1000.0, 500.0, None, None)]
    assert rc._still_working(samples, 1000.0, 900.0)
    idle = [(0.0, 10.0, None, None), (1000.0, 11.0, None, None)]
    assert not rc._still_working(idle, 1000.0, 900.0)
    assert not rc._still_working([], 1000.0, 900.0)
    assert not rc._still_working(samples, 1000.0, None)
    young = [(500.0, 10.0, None, None), (1000.0, 900.0, None, None)]
    assert not rc._still_working(young, 1000.0, 900.0)


def test_the_time_limit_asks_about_progress_first() -> None:
    from modules import run_code as rc

    source = inspect.getsource(rc.run_round)
    assert "_still_working(" in source and "HARD_LIMIT_FACTOR" in source
    assert rc.HARD_LIMIT_FACTOR >= 2


# ---- B796 -------------------------------------------------------------------------

def test_a_span_is_laid_once(tmp_path, monkeypatch) -> None:
    from modules import pipeline

    monkeypatch.setattr(pipeline, "_SPAN_MEMO", {})
    audio = tmp_path / "v.wav"
    audio.write_bytes(b"x")
    asked = []

    def lay(spans):
        asked.append(len(spans))
        return [[[w, low, high, 1.0] for w in words]
                for low, high, words in spans]

    a = (1.0, 2.0, ["one"])
    b = (3.0, 4.0, ["two"])
    c = (5.0, 6.0, ["three"])
    first = pipeline._by_span("mms", audio, "", [a, b], lay)
    second = pipeline._by_span("mms", audio, "", [b, c, a], lay)
    assert asked == [2, 1]
    assert second[0] == first[1] and second[2] == first[0]
    assert second[1][0][0] == "three"
    # another aligner or language is laid apart
    pipeline._by_span("whisperx", audio, "en", [a], lay)
    assert asked == [2, 1, 1]


def test_a_failed_lay_gives_none(tmp_path, monkeypatch) -> None:
    from modules import pipeline

    monkeypatch.setattr(pipeline, "_SPAN_MEMO", {})
    assert pipeline._by_span("mms", tmp_path / "x.wav", "",
                             [(1.0, 2.0, ["a"])], lambda spans: None) is None


def test_both_aligners_go_by_span() -> None:
    from modules import pipeline

    assert "_by_span(" in inspect.getsource(pipeline._align_known_text)
    assert '_by_span("mms"' in inspect.getsource(pipeline)


def test_outside_a_round_every_call_lays_anew(tmp_path) -> None:
    from modules import pipeline

    asked = []

    def lay(spans):
        asked.append(len(spans))
        return [[] for _ in spans]

    span = (1.0, 2.0, ["a"])
    pipeline._by_span("mms", tmp_path / "x.wav", "", [span], lay)
    pipeline._by_span("mms", tmp_path / "x.wav", "", [span], lay)
    assert asked == [1, 1]
    with pipeline.lines_laid_once():
        pipeline._by_span("mms", tmp_path / "x.wav", "", [span], lay)
        pipeline._by_span("mms", tmp_path / "x.wav", "", [span], lay)
    assert asked == [1, 1, 1]
    assert pipeline._SPAN_MEMO is None


def test_a_round_lays_its_variants_with_the_memo() -> None:
    from modules import jamendo_trial

    assert "lines_laid_once()" in inspect.getsource(jamendo_trial.make_song)


# ---- B797: the tests stopped at a moment --------------------------------------------

def _remote():
    import os

    import pytest

    if os.environ.get("KT_NO_PRIVATE"):
        pytest.skip("private part left out")
    from private import remote_start
    return remote_start


class _Window:
    def __init__(self, busy):
        self.busy, self.stopped = busy, 0

    def tests_busy(self):
        return self.busy

    def _stop_current(self):
        self.stopped += 1


def test_a_stop_waits_for_its_moment(tmp_path) -> None:
    import json
    import time

    rs = _remote()
    (tmp_path / rs.STOP).write_text(json.dumps({"at": "2026-10-18 07:30"}))
    window = _Window(True)
    moment = time.mktime(time.strptime("2026-10-18 07:30", "%Y-%m-%d %H:%M"))
    assert not rs.stop_due(window, tmp_path, now=moment - 60)
    assert window.stopped == 0 and (tmp_path / rs.STOP).exists()
    assert rs.stop_due(window, tmp_path, now=moment + 1)
    assert window.stopped == 1 and not (tmp_path / rs.STOP).exists()
    assert json.loads((tmp_path / rs.STOP_ANSWER).read_text())["stopped"]


def test_an_empty_stop_is_now_and_idle_is_fine(tmp_path) -> None:
    rs = _remote()
    (tmp_path / rs.STOP).write_text("")
    window = _Window(False)
    assert not rs.stop_due(window, tmp_path)
    assert window.stopped == 0 and not (tmp_path / rs.STOP).exists()
    assert rs.stop_moment(tmp_path / rs.STOP) is None
