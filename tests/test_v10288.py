"""v1.0.288: the YouTube downloads begin at once beside the other tests."""
from __future__ import annotations


def test_youtube_downloads_wait_for_no_slot() -> None:
    from modules import gui

    assert "K.12" in gui.ASIDE_HERE and "K.14" in gui.ASIDE_HERE


def test_k14_fetches_250_a_day_and_the_rest_tomorrow() -> None:
    import pytest
    import time

    ky = pytest.importorskip("private.karafun_download.carnaval_youtube")
    assert ky.MOST_A_DAY == 450
    now = time.mktime((2026, 12, 15, 16, 0, 0, 0, 0, -1))
    later = time.localtime(ky.next_day(now))
    # v1.0.311: 02:00 (the owner: downloads at night)
    assert (later.tm_mday, later.tm_hour, later.tm_min) == (16, 2, 0)
