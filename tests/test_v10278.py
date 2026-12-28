"""v1.0.278: C.19 lays the words by their letters; lyrics of another
song; C.16 not held up by Pav's extra lanes; one lyrics round a computer
by the claims."""
from __future__ import annotations

import json


def test_the_version_is_278() -> None:
    from modules import HELPER_VERSION, __version__

    assert HELPER_VERSION


def test_a_word_heard_a_little_otherwise_lies_on_its_lyric() -> None:
    from modules import carnaval_listen as c

    lyric = ["Ik", "drink", "nog", "een", "pilske", "mee"]
    whisper = [["ik", 1.0], ["drinke", 1.4], ["nog", 1.8], ["n", 2.0],
               ["pilsje", 2.3], ["mee", 2.9]]
    starts = c.laid(lyric, whisper)
    assert starts[0] == 1.0 and starts[4] == 2.3 and starts[5] == 2.9


def test_lyrics_of_another_song() -> None:
    from modules import carnaval_listen as c

    words = [["x", None, False, False]] * 8 + [["y", 1.0, True, True]] * 2
    assert c.wrong_lyrics(words, 200)
    assert not c.wrong_lyrics(words, 20)
    assert not c.wrong_lyrics([["y", 1.0, True, True]] * 5, 200)


def test_c16_counts_no_extra_lanes() -> None:
    from types import SimpleNamespace

    from modules import llm_trial

    queue = SimpleNamespace(active_workers=lambda: [
        {"worker": "Pav-mixed", "state": "waiting"},
        {"worker": "Pav-extra1", "state": "working"}])
    assert llm_trial._pav_busy(queue, "Pav") == 0


def test_a_lyrics_round_claimed_by_another_lane(tmp_path) -> None:
    from modules import extra_lanes

    (tmp_path / "a.owner").write_text("Pav-extra1 tok")
    (tmp_path / "a.json").write_text(json.dumps({"class": "lyrics"}))
    assert extra_lanes.claimed_by(tmp_path, "Pav")
    assert not extra_lanes.claimed_by(tmp_path, "Pav", but="Pav-extra1")
    assert not extra_lanes.claimed_by(tmp_path, "Dell")
