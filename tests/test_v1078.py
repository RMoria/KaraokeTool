"""v1.0.78: words held against the lyrics and the word lists (with the
forms of their words and the sung forms), new karaoke CDs read by
themselves, slow computers wait for the CD rounds, the lessons go to the
karaoke videos."""
from __future__ import annotations

from pathlib import Path

from modules import cdg_glyphs, cdg_watch, language_packs, text_check

ROOT = Path(__file__).resolve().parents[1]

AFF = """SET UTF-8
SFX D Y 4
SFX D   0     d          e
SFX D   y     ied        [^aeiou]y
SFX D   0     ed         [^ey]
SFX D   0     ed         [aeiou]y
SFX G Y 2
SFX G   e     ing        e
SFX G   0     ing        [^e]
PFX U Y 1
PFX U   0     un         .
"""
DIC = """4
walk/DG
cry/D
love/DG
happy/U
"""


def test_the_word_list_knows_the_forms_of_its_words() -> None:
    found = language_packs.expand(DIC, AFF)
    for word in ("walk", "walked", "walking", "cried", "loved", "loving",
                 "unhappy"):
        assert word in found, word
    assert "cryed" not in found and "loveing" not in found
    assert len(language_packs.expand(DIC, AFF, cap=2)) <= 4


def test_long_and_number_flags() -> None:
    assert language_packs._flags("AaBb", "long") == ["Aa", "Bb"]
    assert language_packs._flags("12,7", "num") == ["12", "7"]
    assert language_packs._flags("DG", "") == ["D", "G"]


def test_sung_forms_are_words_too() -> None:
    lexicon = {"thinking", "because", "so", "do", "going", "you", "rock",
               "roll", "and"}
    for word in ("thinkin'", "'Cause", "sooo", "Don't", "gonna", "ya",
                 "rock-n-roll"):
        assert text_check.confirmed(word, [], lexicon) == "lexicon", word
    for sound in ("Ooooh", "na-na-na", "la", "yeah"):
        assert text_check.confirmed(sound) == "sound", sound
    assert text_check.confirmed("Zork", [], lexicon) is None
    assert text_check.confirmed("Zork,", ["zork"], lexicon) == "lyrics"
    assert text_check.confirmed("zork", [], lexicon,
                                text_check.Seen({"zork": 3}, 3)) == "discs"
    assert text_check.confirmed("zork", [], lexicon,
                                text_check.Seen({"zork": 2}, 3)) is None


def test_a_word_read_almost_right_is_put_right_by_the_lyrics() -> None:
    lyrics = ["I", "love", "you", "rock", "loves"]
    assert text_check.fix_words(["I", "lave", "yuo", "ROCK", "zzz"],
                                lyrics) == ["I", "love", "you", "ROCK",
                                            "zzz"]
    # two lyrics words one letter away: left as read
    assert text_check.fix_words(["lovs"], lyrics) == ["lovs"]
    assert text_check.fix_line("I lave you,", lyrics) == "I love you,"


def test_the_karaoke_videos_get_the_same_help() -> None:
    from modules import video_on_original as vo

    texts = vo.song_texts(["I love you so much"], ["I lave you so much"])
    assert texts["video"] == [
        "I love you so much"]


def test_a_word_is_read_when_read_and_confirmed() -> None:
    assert cdg_glyphs.is_read({"text": "you", "exact": True,
                               "confirmed": "lexicon"})
    assert cdg_glyphs.is_read({"text": "you", "filled": "lexicon",
                               "confirmed": "lexicon"})
    assert not cdg_glyphs.is_read({"text": "you", "exact": True})
    assert not cdg_glyphs.is_read({"text": "y?u", "exact": True,
                                   "confirmed": "lyrics"})


def test_new_discs_are_found_and_asked_for(tmp_path) -> None:
    discs = tmp_path / "karaokecd"
    (discs / "cdg_text").mkdir(parents=True)
    (discs / "Old - One.cdg").write_bytes(b"x")
    (discs / "cdg_text" / "Old - One.json").write_text("{}")
    (discs / "New - Two.cdg").write_bytes(b"x")
    assert [d.name for d in cdg_watch.new_discs(discs)] == ["New - Two.cdg"]
    cdg_watch.take_asked()              # (what an earlier test asked)
    cdg_watch.ask()
    cdg_watch.ask()
    assert cdg_watch.take_asked() == ["C.3"] and cdg_watch.take_asked() == []
    gui = (ROOT / "modules" / "gui.py").read_text(encoding="utf-8")
    assert "cdg_watch.take_asked()" in gui and "cdg_watch.start(self)" in gui


