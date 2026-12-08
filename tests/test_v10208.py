"""v1.0.208: C.14 - names of more words, songs in German, every word of
"I", more words for God."""
from __future__ import annotations

from modules import case_rules as cr


def song(*lines):
    return {"lines": [{"text": text, "words": [
        {"text": word} for word in text.split()]} for text in lines]}


def texts(found):
    return [line["text"] for line in found["lines"]]


def test_a_name_of_more_words_keeps_its_capitals() -> None:
    keep = {"new york": "New York", "york": "York", "santa claus":
            "Santa Claus"}
    found = song("start spreading the News I'm leaving today",
                 "in old New York, a brand New day",
                 "here comes Santa Claus")
    cr.fix_song(found, keep)
    assert texts(found) == ["Start spreading the news I'm leaving today",
                            "In old New York, a brand new day",
                            "Here comes Santa Claus"]


def test_a_song_in_german_stays_as_it_is() -> None:
    found = song("ich hab das Leben und die Liebe", "und mein Herz ist Dein")
    assert cr.german(found)
    assert cr.fix_song(found, {}) == 0
    assert cr.capitals_inside(found)               # not counted in scan


def test_every_word_of_i() -> None:
    found = song("and I'ma go now", "and I’m here", "and i`ve been")
    cr.fix_song(found, {})
    assert texts(found) == ["And I'ma go now", "And I’m here",
                            "And I`ve been"]


def test_more_words_for_god() -> None:
    assert {"hallelujah", "dios", "jah", "amen"} <= cr.GOD_WORDS
    found = song("sing Hallelujah to Jah", "gloria in excelsis Deo")
    cr.fix_song(found, {})
    assert texts(found) == ["Sing Hallelujah to Jah",
                            "Gloria in excelsis Deo"]


def test_a_name_at_the_start_of_a_line_still_begins_with_a_capital() -> None:
    found = song("rock and Roll all night", "we rock and Roll")
    cr.fix_song(found, {"rock and roll": "rock and Roll"})
    assert texts(found) == ["Rock and Roll all night", "We rock and Roll"]


def test_the_helper_never_copies_the_owners_folders() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "helper"
    bat = (root / "install_helper.bat").read_text(encoding="utf-8")
    line = next(l for l in bat.splitlines() if l.startswith("robocopy") and
                "/MIR" in l)
    sh = (root / "install_helper.sh").read_text(encoding="utf-8")
    for name in ("nakijken", "updates", "beheer", "archief", "web", "data"):
        assert f" {name} " in line and name in sh

    # what an update of 1.0.207 copied of them goes again
    assert 'for %%D in (nakijken updates beheer archief web data) do' in bat
    assert 'rm -rf "${APP:?}/$name"' in sh
