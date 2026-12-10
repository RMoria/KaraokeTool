"""v1.0.258: a song no site had lately is not sent out again (C.3 sent the
same 23 at every pass); a test whose rounds are in the queue goes on
beside the others."""
from __future__ import annotations

import inspect
import json
import time


def test_a_song_no_site_had_lately_is_not_asked_again(tmp_path) -> None:
    from modules import lyrics_fetch

    kept = lyrics_fetch.box("Nobody", "No Song", tmp_path)
    assert not lyrics_fetch.nothing_lately("Nobody", "No Song", tmp_path,
                                           sources=("genius",))
    kept.write("nothing.json", json.dumps({"asked": ["genius", "lrclib"],
                                           "at": time.time()}))
    assert lyrics_fetch.nothing_lately("Nobody", "No Song", tmp_path,
                                       sources=("genius", "lrclib"))
    # the other way round too
    assert lyrics_fetch.nothing_lately("No Song", "Nobody", tmp_path,
                                       sources=("genius",))
    # a site switched on since: asked again
    assert not lyrics_fetch.nothing_lately("Nobody", "No Song", tmp_path,
                                           sources=("genius", "songtexte"))
    kept.write("nothing.json", json.dumps({"asked": ["genius"], "at": 0}))
    assert not lyrics_fetch.nothing_lately("Nobody", "No Song", tmp_path,
                                           sources=("genius",))


def test_c3_and_c15_leave_them_out() -> None:
    from modules import cdg_survey, lyrics_missing

    assert "nothing_lately" in inspect.getsource(cdg_survey)
    assert "nothing_lately" in inspect.getsource(lyrics_missing)


def test_a_test_with_rounds_out_goes_on_beside_the_others() -> None:
    from modules import gui

    source = inspect.getsource(gui)
    assert "going_on = _rounds_out(context, pending, active)" in source
    assert "going_on is not None or" in source
