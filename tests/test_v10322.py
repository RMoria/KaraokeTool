"""v1.0.322: a song of priority begins at once beside three tests; the
answers that lay ready at a start are no pace."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_priority_begins_at_once() -> None:
    from modules import gui

    assert "K.16" in gui.ASIDE_HERE


def test_answers_that_lay_ready_are_no_pace(tmp_path, monkeypatch) -> None:
    """24 December, after the update: 35 answers at once, and the board
    said a minute for 3166 songs."""
    from modules import test_board

    clock = [1000.0]
    monkeypatch.setattr(test_board.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(test_board, "PACE_FILE", tmp_path / "pace.json")
    monkeypatch.setattr(test_board, "known_duration", lambda code: 1.2)
    test_board.clear()
    test_board.running("C.19", 0, 3201, phase="x")
    for number in range(35):
        clock[0] += 0.2
        test_board.running("C.19", number + 1, 3201, phase="x")
    assert test_board.estimate(test_board.snapshot()[0])[0] > 3600
    for number in range(30):
        clock[0] += 48.0
        test_board.running("C.19", 36 + number, 3201, phase="x")
    left, _rough = test_board.estimate(test_board.snapshot()[0])
    assert 35 < left / 3600 < 48
    test_board.clear()
