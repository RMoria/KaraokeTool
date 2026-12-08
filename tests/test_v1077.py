"""v1.0.77: words filled beyond the glyphs, discs read completely moved
out, five discs per font, the list of what to check."""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import numpy as np

from modules import cdg_done, cdg_fonts, cdg_glyphs

ROOT = Path(__file__).resolve().parents[1]


def _glyph(key, x0, x1, start=1.0, end=1.2):
    return [key, x0, x1, start, end, None]


def _table(**fixed):
    table = cdg_glyphs.Table(fixed=fixed)
    table._char_w = 8.0
    return table


def test_an_unknown_glyph_is_filled_from_the_lyrics() -> None:
    table = _table(a="h", b="e", d="o")
    group = [_glyph("a", 0, 7), _glyph("b", 8, 15), _glyph("x", 16, 31),
             _glyph("d", 32, 39)]
    table._vocab = ["Hello,", "world"]
    assert table._fill(group) == ("hello", "lyrics")
    # the glyph learns what it stood for
    assert table.votes["x"] == Counter({"ll": 1})
    # two words fit: nothing is filled, it is to be checked
    table._vocab = ["hello", "hullo", "heyyo"]
    assert table._fill(group) is None


def test_other_discs_and_the_word_list_come_after_the_lyrics() -> None:
    table = _table(a="h", b="e", d="o")
    group = [_glyph("a", 0, 7), _glyph("b", 8, 15), _glyph("x", 16, 31),
             _glyph("d", 32, 39)]
    table._vocab = []
    table._lexicon = frozenset({"hello", "world"})
    assert table._fill(group) == ("hello", "lexicon")
    table.words["hello"] += 3
    assert table._fill(group) == ("hello", "discs")
    assert "x" not in table.votes           # only the lyrics teach


def test_capitals_stay_capitals_and_too_little_is_not_filled() -> None:
    table = _table(a="H", b="E", d="O")
    group = [_glyph("a", 0, 7), _glyph("b", 8, 15), _glyph("x", 16, 31),
             _glyph("d", 32, 39), _glyph("p", 40, 43)]
    table.fixed["p"] = "!"
    table._vocab = ["hello"]
    assert table._fill(group) == ("HELLO!", "lyrics")
    alone = _table(a="h")
    alone._vocab = ["hello"]
    assert alone._fill([_glyph("a", 0, 7), _glyph("x", 8, 40)]) is None


def test_a_complete_disc_gets_its_timing_and_moves(tmp_path) -> None:
    from modules import cdg_text

    discs = tmp_path / "karaokevideo" / "karaokecd"
    discs.mkdir(parents=True)
    disc = discs / "Artist - Song.cdg"
    disc.write_bytes(b"\0" * 96)
    (discs / "Artist - Song.mp3").write_bytes(b"mp3")
    song = {"lines": [{"singer": "", "words": [
        {"text": "hello", "start": 1.0, "end": 1.5, "exact": True,
         "syllables": [{"text": "hel", "start": 1.0, "end": 1.2},
                       {"text": "lo", "start": 1.2, "end": 1.5}]},
        {"text": "you", "start": 1.6, "end": 2.0, "filled": "lyrics"}]}]}
    cdg_text.save(discs, disc, song, {}, "4", "Artist", "Song")
    videos = discs / "cdg_videos"
    videos.mkdir()
    (videos / "Artist - Song.mp4").write_bytes(b"v")
    moved = cdg_done.move_complete(discs, [
        {"file": disc.name, "complete": "yes"},
        {"file": "Other.cdg", "complete": ""}])
    target = tmp_path / "karaokecd_read"
    assert moved == [disc.name]
    # v1.0.219: the reading goes along in the register, the move is an
    # event there (no verplaatst.csv)
    assert sorted(p.name for p in target.iterdir()) == [
        "Artist - Song.cdg", "Artist - Song.mp3",
        "Artist - Song.timing.json", "Artist - Song.txt"]
    assert cdg_text.raw(target, target / "Artist - Song.cdg")["song"]
    timing = json.loads((target / "Artist - Song.timing.json").read_text(
        encoding="utf-8"))
    assert timing["lines"][0]["start"] == 1.0 and \
        timing["lines"][0]["words"][0]["syllables"][1]["text"] == "lo"
    assert not disc.exists()
    assert (videos / "Artist - Song.mp4").exists()     # videos stay


def test_words_to_check_are_listed_with_why() -> None:
    song = {"lines": [{"words": [
        {"text": "a", "start": 1, "exact": True, "confirmed": "lexicon"},
        {"text": "b?", "start": 2, "why": "unknown"},
        {"text": "Il", "start": 3, "why": "twin"},
        {"text": "word", "start": 4, "filled": "lexicon",
         "confirmed": "lexicon"},
        {"text": "fine", "start": 5, "filled": "lyrics",
         "confirmed": "lyrics"},
        {"text": "Zork", "start": 6, "exact": True}]}]}
    rows = cdg_done.review_rows("d.cdg", song)
    # v1.0.78: read and confirmed is done; read but confirmed by nothing
    # is to be checked
    assert [row[4] for row in rows] == ["unknown", "twin", "unconfirmed"]
    assert rows[0][:3] == ["d.cdg", 1, "2.00"]


def test_five_per_font_and_twins_apart(tmp_path) -> None:
    fonts = {"aa": [(10, "a.cdg", False), (30, "b.cdg", False),
                    (50, "c.cdg", True), (20, "d.cdg", False)],
             "-": [(5, "z.cdg", False)]}
    assert cdg_fonts.representatives(fonts, 2) == {"aa": ["b.cdg",
                                                          "d.cdg"]}
    table = cdg_glyphs.Table()
    table.votes["k"] = Counter({"I": 5, "l": 5})
    assert cdg_fonts.twin_sheet(table, Counter({"k": 9}), tmp_path) == 1
    assert "I|l" in (tmp_path / "tweelingen.csv").read_text(
        encoding="utf-8-sig") or "l|I" in (tmp_path / "tweelingen.csv") \
        .read_text(encoding="utf-8-sig")
    assert np is not None


def test_c6_is_in_the_panel_and_the_overview_counts() -> None:
    from modules import cdg_text, experiments

    assert "C.6" in [a.code for a in experiments.actions()]
    for column in ("filled_lyrics", "open_words", "complete"):
        assert column in cdg_text.COLUMNS
