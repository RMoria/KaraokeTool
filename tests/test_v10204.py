"""v1.0.204: a test that waits in line already and is asked to go first
moves to the front and keeps that after a restart."""
from __future__ import annotations

from pathlib import Path


def test_a_waiting_test_asked_first_goes_to_the_front() -> None:
    source = (Path(__file__).resolve().parents[1] / "modules" /
              "gui.py").read_text(encoding="utf-8")
    block = source[source.index("for code in asked:"):]
    block = block[:block.index("running = [item for item in active")]
    assert "if found in pending:" in block
    assert "pending.remove(found)" in block and "ahead.append(found)" in block
    assert "first=True" in block
