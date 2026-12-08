"""v1.0.210: C.14 - the keep list keeps a capital that is there, it gives
none (3 December: "la" became "LA", "y" "Y" in every Spanish song); the
songs set right wrongly are put back first."""
from __future__ import annotations

import json

from modules import case_rules as cr


def song(*lines):
    return {"lines": [{"text": text, "words": [
        {"text": word} for word in text.split()]} for text in lines]}


def texts(found):
    return [line["text"] for line in found["lines"]]


def test_a_small_word_stays_small() -> None:
    keep = {"la": "LA", "y": "Y", "e": "E", "may": "May",
            "new york": "New York", "york": "York"}
    found = song("que linda está la mañana y la luna",
                 "in new york we go", "in New york we go",
                 "in may and in May")
    cr.fix_song(found, keep)
    assert texts(found) == ["Que linda está la mañana y la luna",
                            "In new york we go", "In New York we go",
                            "In may and in May"]


def test_the_words_for_god_are_still_the_same_over_the_song() -> None:
    found = song("praise His name", "and his glory")
    cr.fix_song(found, {})
    assert texts(found) == ["Praise His name", "And His glory"]


def test_what_was_set_right_wrongly_goes_back(tmp_path) -> None:
    folder = tmp_path / "karafun_read"
    folder.mkdir()
    (folder / "a.timing.json").write_text(json.dumps(song("y LA luna")))
    (folder / "a.txt").write_text("Y LA luna\n")
    aside = tmp_path / "aside"
    (aside / "karafun_read").mkdir(parents=True)
    (aside / "karafun_read" / "a.timing.json").write_text(
        json.dumps(song("y la luna")))
    (aside / "karafun_read" / "a.txt").write_text("y la luna\n")
    found = cr.restore([str(aside)], [str(folder)])
    assert found == {"files": 2}
    assert (folder / "a.txt").read_text() == "y la luna\n"
    assert cr.restore([str(aside)], [str(folder)]) == {"files": 0}
