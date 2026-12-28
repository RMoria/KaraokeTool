"""v1.0.272: C.19 beside C.18."""
from __future__ import annotations

import json


def test_a_song_not_looked_for_waits(monkeypatch) -> None:
    from modules import carnaval_listen, lyrics_fetch

    class Box:
        def __init__(self, nothing):
            self.nothing = nothing

        def exists(self, name):
            return self.nothing and name == "nothing.json"

    monkeypatch.setattr(lyrics_fetch, "box",
                        lambda a, t: Box(a == "Asked"))
    assert carnaval_listen.asked_nothing("Asked", "x")
    assert not carnaval_listen.asked_nothing("New", "x")


def test_a_song_heard_for_90_percent_goes_to_the_overviews(tmp_path) -> None:
    from modules import carnaval_listen, library

    folder = tmp_path / "carnaval_mp3"
    folder.mkdir()
    mp3 = folder / "A - B.mp3"
    mp3.write_text("x")
    words = [["w", 1.0, True, True]] * 9 + [["v", 2.0, True, False]]
    assert carnaval_listen.share(words) == 0.9
    assert carnaval_listen.to_read(mp3, {"words": words, "lyrics": True})
    read = tmp_path / "carnaval_read"
    assert (read / "A - B.mp3").exists() and not mp3.exists()
    assert library.kind_of(str(read / "A - B.timing.json")) == "mp3"
    assert library.kind_of(str(read / "A - B.mp3")) is None
    assert library.kind_of(str(folder / "C - D.mp3")) == "mp3"
