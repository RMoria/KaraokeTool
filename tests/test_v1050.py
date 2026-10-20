"""v1.0.50: a hanging round is measured against a usual worker, and E.4
holds the online sources of timed lyrics against the hand timing."""
from __future__ import annotations

import pytest

from modules import plugins
from modules import timing as tim


def _e4():
    if not plugins.installed():
        pytest.skip("private parts not installed")
    return pytest.importorskip("private.synced_sources")


def _line(text, start, index):
    return tim.TimedLine(index, text, False,
                         (tim.Syllable(text, start, start + 1.0),),
                         quality="high")


def test_e4_measures_a_source_against_the_hand_timing() -> None:
    e4 = _e4()
    starts = [10.0 + 6.0 * n for n in range(12)]
    items = [{"text": f"original line number {n}", "start": s}
             for n, s in enumerate(starts)]
    mapping = {n: n for n in range(12)}
    hand = [_line(f"k{n}", s, n) for n, s in enumerate(starts)]
    auto = [_line(f"k{n}", s, n) for n, s in enumerate(starts)]
    auto[5] = _line("k5", starts[5] - 4.5, 5)            # 4.5 s off
    lrc = "\n".join(f"[{int((s - 7) // 60):02d}:{(s - 7) % 60:05.2f}]"
                    f"original line number {n}"
                    for n, s in enumerate(starts))     # 7 s earlier
    found = e4.measure(lrc, items, mapping, hand, auto)
    assert found["ok"] and found["paired"] == 1.0 and found["within"] == 1.0
    assert found["source_on_time"] == 1.0
    assert found["auto_on_time"] == pytest.approx(11 / 12, abs=0.01)
    assert found["moved"] == 1 and found["better"] == 1 and \
        found["worse"] == 0


def test_e4_is_an_experiment_of_the_private_parts() -> None:
    _e4()
    from modules import experiments

    assert "E.4" in [a.code for a in experiments.actions()]


def test_the_report_has_a_row_per_source() -> None:
    e4 = _e4()
    text = e4.report_text({"Lrclib": {"a": {"found": True, "ok": True,
                                            "within": 0.5,
                                            "source_on_time": 0.6,
                                            "auto_on_time": 0.7,
                                            "moved": 2, "better": 2,
                                            "worse": 0}}}, 1)
    assert all(f"| {s} |" in text for s in e4.SOURCES)
    assert "2 (+2 / -0)" in text
