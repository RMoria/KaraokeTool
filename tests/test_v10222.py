"""v1.0.222: without a project the helpers in the place of the sound
clusters (tests: tests/test_v10221.py)."""
from __future__ import annotations


def test_the_helper_stays() -> None:
    from modules import HELPER_VERSION

    assert HELPER_VERSION == "1.0.221"
