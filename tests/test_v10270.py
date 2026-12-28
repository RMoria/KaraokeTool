"""v1.0.270: C.19 - the carnival songs listened to."""
from __future__ import annotations


def test_a_word_both_hear_is_sure() -> None:
    from modules import carnaval_listen as c

    lyric = ["Alaaf", "alaaf", "wij", "gaan", "door"]
    whisper = [["alaaf", 1.0], ["alaaf", 1.5], ["wij", 2.0], ["gaan", 2.4]]
    murmel = [["alaaf", 1.1], ["wij", 2.1], ["gaan", 2.5], ["door", 3.0]]
    words = c.confirm(lyric, whisper, murmel)
    assert [w[2] and w[3] for w in words] == [True, False, True, True,
                                               False]
    assert words[0][1] == 1.0 and words[4][1] == 3.0
    assert [w[3] for w in c.confirm(lyric, whisper, None)] == [False] * 5


def test_without_lyrics_whispers_words_are_the_text() -> None:
    from modules import carnaval_listen as c

    words = c.from_both([["hey", 1.0], ["ho", 2.0], ["la", 3.0]],
                        [["hey", 1.1], ["la", 3.0]])
    assert [w[0] for w in words] == ["hey", "ho", "la"]
    assert [w[3] for w in words] == [True, False, True]
    assert [w[3] for w in c.from_both([["hey", 1.0]], None)] == [False]


def test_the_round_is_known_to_the_helpers() -> None:
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "modules" /
              "queue_jobs.py").read_text(encoding="utf-8")
    assert "carnaval_listen.JOB_KIND: carnaval_listen.run_round" in source
