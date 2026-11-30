"""v1.0.73: a karaoke CD read letter by letter by the exact shape of its
glyphs, every disc kept as soon as it is read, and a time estimate that
counts the rounds still to come."""
from __future__ import annotations

import json
from collections import Counter

import numpy as np
import pytest

from modules import cdg_glyphs, cdg_text

# -- glyphs drawn by hand --------------------------------------------------

BAR = np.ones((8, 2), bool)                       # "l" / "I"
BOX = np.array([[1, 1, 1], [1, 0, 1], [1, 0, 1], [1, 1, 1]], bool)  # "o"
HOOK = np.array([[1, 1, 1], [1, 0, 0], [1, 0, 0], [1, 0, 0]], bool)  # "r"
DOT = np.ones((2, 1), bool)                       # "." / "'"


def _band(*glyphs, height: int = 12, baseline: int = 9):
    """A band with ``(pixels, x, lifted)`` glyphs: each sits on the
    baseline, ``lifted`` rows higher."""
    width = max(x + g.shape[1] for g, x, _l in glyphs) + 2
    mask = np.zeros((height, width), bool)
    for glyph, x, lifted in glyphs:
        bottom = baseline - lifted
        mask[bottom - glyph.shape[0] + 1:bottom + 1,
             x:x + glyph.shape[1]] |= glyph
    return mask


def _columns(mask, start: float = 1.0):
    return {x: start + 0.01 * x for x in range(mask.shape[1])}


def test_a_line_is_cut_into_glyphs_with_their_height() -> None:
    mask = _band((BAR, 0, 0), (BOX, 4, 0), (DOT, 10, 0), (DOT, 14, 6))
    glyphs, shapes = cdg_glyphs.cut_line(mask, _columns(mask))
    assert [g[1:3] for g in glyphs] == [[0, 2], [4, 7], [10, 11], [14, 15]]
    # a full stop and an apostrophe: one shape, another height
    assert glyphs[2][0] != glyphs[3][0]
    pixels, offset = cdg_glyphs.shape_of(shapes[glyphs[1][0]])
    assert np.array_equal(pixels, BOX) and offset == -3
    assert glyphs[0][3] == pytest.approx(1.0) and glyphs[1][4] == \
        pytest.approx(1.06)


def test_a_dot_over_a_letter_is_one_glyph() -> None:
    i = np.zeros((8, 2), bool)
    i[0, :] = True
    i[3:, :] = True
    glyphs, _shapes = cdg_glyphs.cut_line(_band((i, 0, 0)), {0: 1.0})
    assert len(glyphs) == 1


def test_the_word_gap_ignores_far_pieces() -> None:
    line = [["a", 0, 3], ["b", 4, 7], ["c", 8, 11], ["d", 17, 20],
            ["e", 21, 24], ["f", 300, 303]]
    assert 2 <= cdg_glyphs.word_gap([line] * 5) <= 6
    words = cdg_glyphs.words_of(line, cdg_glyphs.word_gap([line] * 5))
    assert [len(w) for w in words] == [3, 2, 1]


# -- a disc as the round gives it ------------------------------------------

def _song(words, conf: float = 95.0):
    """A song of one line per entry: ``[(text, [glyph pixels]), ...]``,
    the reader having read every word as ``text``."""
    lines, shapes = [], {}
    for entry in words:
        parts, x = [], 0
        line_words = []
        for text, pixels in entry:
            first = x
            for glyph in pixels:
                parts.append((glyph, x, 0))
                x += glyph.shape[1] + 1
            line_words.append({"text": text, "start": 1.0, "end": 2.0,
                               "conf": conf, "x0": first, "x1": x - 1})
            x += 6
        mask = _band(*parts)
        glyphs, found = cdg_glyphs.cut_line(mask, _columns(mask))
        shapes.update(found)
        lines.append({"start": 1.0, "end": 2.0, "singer": "",
                      "words": line_words, "glyphs": glyphs})
    return {"lines": lines, "shapes": shapes, "singers": {}}


def _learned(table, song, times=3):
    for n in range(times):
        table.learn(f"disc{n}", json.loads(json.dumps(song)), "3")
    return table


def test_three_agreeing_words_make_a_glyph_certain() -> None:
    song = _song([[("or", [BOX, HOOK])]])
    table = cdg_glyphs.Table()
    table.learn("one", song, "3")
    assert table.choice(song["lines"][0]["glyphs"][0][0]) == (None, [])
    _learned(table, song)
    assert table.choice(song["lines"][0]["glyphs"][0][0]) == ("o", [])
    assert table.choice(song["lines"][0]["glyphs"][1][0]) == ("r", [])


def test_a_disc_votes_once() -> None:
    song = _song([[("or", [BOX, HOOK])]])
    table = cdg_glyphs.Table()
    for _n in range(5):
        table.learn("same", song, "3")
    assert sum(table.votes[song["lines"][0]["glyphs"][0][0]].values()) == 1


def test_an_unsure_reading_does_not_vote() -> None:
    song = _song([[("or", [BOX, HOOK])]], conf=60.0)
    table = _learned(cdg_glyphs.Table(), song)
    assert not table.votes


def test_the_lyrics_vote_twice() -> None:
    song = _song([[("or", [BOX, HOOK])]], conf=60.0)
    song["lines"][0]["words"][0].update(read="ot", text="or")
    table = _learned(cdg_glyphs.Table(), song, times=2)
    key = song["lines"][0]["glyphs"][1][0]
    assert table.votes[key] == Counter({"r": 4})


def test_exact_words_come_from_the_glyphs() -> None:
    table = _learned(cdg_glyphs.Table(), _song([[("or", [BOX, HOOK])]]))
    disc = _song([[("ro", [HOOK, BOX]), ("xx", [BOX, BAR])]])
    disc["lines"][0]["words"][0]["text"] = "misread"
    numbers = table.apply(disc)
    words = disc["lines"][0]["words"]
    assert [w["text"] for w in words] == ["ro", "xx"]
    assert [w["exact"] for w in words] == [True, False]
    assert words[0]["conf"] == 100.0
    assert numbers == {"glyph_words": 2, "exact_words": 1,
                       "unknown_glyphs": 1, "verified_words": 0,
                       # v1.0.77
                       "filled_lyrics": 0, "filled_other": 0,
                       "open_words": 1,
                       # v1.0.78
                       "confirmed_words": 0, "checked_words": 0,
                       "wide_glyphs": 0, "split_glyphs": 0}
    # the reader's words are kept, and a second pass gives the same
    assert disc["lines"][0]["ocr"][0]["text"] == "misread"
    table.apply(disc)
    assert [w["text"] for w in disc["lines"][0]["words"]] == ["ro", "xx"]


def test_a_bar_that_is_i_and_l_is_decided_by_the_word() -> None:
    table = cdg_glyphs.Table()
    table.learn("a", _song([[("lo", [BAR, BOX])]] * 6), "3")
    table.learn("b", _song([[("Io", [BAR, BOX])]] * 3), "3")
    song = _song([[("lo", [BAR, BOX])]])
    key = song["lines"][0]["glyphs"][0][0]
    assert table.choice(key)[0] is None and \
        sorted(table.choice(key)[1]) == ["I", "l"]
    table.apply(song, vocabulary=["Io"])
    assert song["lines"][0]["words"][0]["text"] == "Io"
    assert song["lines"][0]["words"][0]["exact"] is True
    other = _song([[("lo", [BAR, BOX])]])
    table.apply(other)                      # nothing to decide it with
    assert other["lines"][0]["words"][0]["exact"] is False


def test_misreadings_do_not_make_twins() -> None:
    table = cdg_glyphs.Table()
    table.learn("a", _song([[("or", [BOX, HOOK])]] * 8), "3")
    table.learn("b", _song([[("ot", [BOX, HOOK])]] * 2), "3")
    key = _song([[("or", [BOX, HOOK])]])["lines"][0]["glyphs"][1][0]
    assert table.choice(key) == ("r", [])


def test_touching_letters_are_read_as_the_known_glyphs() -> None:
    table = _learned(cdg_glyphs.Table(), _song([[("or", [BOX, HOOK])]]))
    joined = np.zeros((4, 6), bool)
    joined[:, :3] |= BOX
    joined[:, 3:] |= HOOK                   # "o" and "r" touch
    mask = _band((joined, 0, 0))
    glyphs, shapes = cdg_glyphs.cut_line(mask, _columns(mask))
    assert len(glyphs) == 1
    table.shapes.update(shapes)
    assert table.explain(glyphs[0][0]) == "or"
    assert table.choice(glyphs[0][0]) == ("or", [])
    odd = np.ones((4, 5), bool)
    mask = _band((odd, 0, 0))
    glyphs, shapes = cdg_glyphs.cut_line(mask, _columns(mask))
    table.shapes.update(shapes)
    assert table.explain(glyphs[0][0]) is None


def test_the_table_is_kept(tmp_path) -> None:
    table = _learned(cdg_glyphs.Table(), _song([[("or", [BOX, HOOK])]]))
    table.words["or"] += 2
    path = cdg_glyphs.table_path(tmp_path)
    table.save(path)
    again = cdg_glyphs.Table.load(path)
    assert again.votes == table.votes and again.learned == table.learned
    assert again.words["or"] == 2
    assert cdg_glyphs.Table.load(tmp_path / "missing.json").votes == {}


# -- the lyrics leave exact words alone ------------------------------------

def test_the_lyrics_do_not_respell_an_exact_word() -> None:
    song = {"lines": [{"words": [
        {"text": "colour", "start": 1, "end": 2, "exact": True},
        {"text": "brite", "start": 2, "end": 3, "conf": 95}]}]}
    cdg_text.compare(song, ["color bright"])
    assert [w["text"] for w in song["lines"][0]["words"]] == \
        ["colour", "bright"]
    clean = {"lines": [{"words": [
        {"text": "darn", "start": 1, "end": 2, "exact": True},
        {"text": "thing", "start": 2, "end": 3, "exact": True}]}]}
    cdg_text.compare(clean, ["damn thing"], clean=True)
    assert clean["lines"][0]["words"][0]["text"] == "damn"


# -- the round and the test ------------------------------------------------

def test_a_round_gives_the_glyphs(monkeypatch) -> None:
    from modules import cdg
    from tests.test_v1066 import _song as cdg_stream

    path_song = cdg.read(cdg_stream([1.0 + 0.2 * n for n in range(8)]))
    assert path_song.lines

    def fake():
        def read_band(mask):
            return [("word", 0, 300, 95.0)]
        read_band.name = "fake"
        return read_band

    monkeypatch.setattr(cdg, "reader", fake)
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as folder:
        disc = Path(folder) / "d.cdg"
        disc.write_bytes(cdg_stream([1.0 + 0.2 * n for n in range(8)]))
        song = cdg.read_song(disc)
    line = song["lines"][0]
    assert line["glyphs"] and set(song["shapes"]) >= {g[0]
                                                       for g in line["glyphs"]}
    assert line["words"][0]["x0"] == 0 and line["words"][0]["x1"] == 300
    assert cdg.READER_VERSION >= "3"


def test_a_disc_is_kept_at_once_with_its_exact_share(tmp_path) -> None:
    from modules import cdg_survey

    disc = tmp_path / "SF001-01 - A - B.cdg"
    disc.write_bytes(b"x" * 48)
    table = _learned(cdg_glyphs.Table(), _song([[("or", [BOX, HOOK])]]))
    song = _song([[("or", [BOX, HOOK]), ("xx", [BOX, BAR])]])
    song["reader"] = "3:fake"
    row = cdg_survey.finish(tmp_path, disc, song, table, None, "3:fake")
    assert row["exact_words"] == 1 and row["glyph_words"] == 2
    assert row["exact_share"] == 50.0
    kept = cdg_text.load(tmp_path, disc, "3")
    assert kept is not None and kept["compare"]["exact_share"] == 50.0


def test_another_sites_text_is_tried_for_a_poor_match(monkeypatch) -> None:
    from types import SimpleNamespace

    from modules import cdg_survey, lyrics_fetch

    song = {"lines": [{"words": [{"text": w, "start": 1, "end": 2,
                                  "conf": 95}
                                 for w in "one two three four".split()]}]}
    reference = SimpleNamespace(lines=["something else entirely here"],
                                versions={})
    monkeypatch.setattr(lyrics_fetch, "site_versions", lambda r: {
        "other": ["one two three four"]})
    lines, site = cdg_survey.best_lyrics(song, reference)
    assert site == "other" and lines == ["one two three four"]
    good = SimpleNamespace(lines=["one two three four"], versions={})
    assert cdg_survey.best_lyrics(song, good)[1] == ""


def test_the_report_gives_the_exact_spread(tmp_path) -> None:
    from modules import cdg_survey

    rows = [{"file": "SF001-01 - A - B.cdg", "glyph_words": 10,
             "exact_words": 10, "exact_share": 100.0, "number": 1},
            {"file": "SF200-01 - C - D.cdg", "glyph_words": 10,
             "exact_words": 9, "exact_share": 90.0, "number": 200,
             "status": "other_song", "reference": True,
             "match_share": 40.0}]
    text = cdg_survey.report_text("C.3", rows, tmp_path / "o.csv", kept=1)
    assert "19" in text and "20" in text
    assert cdg_survey.exact_spread(rows) == {100: 1, 99: 0, 95: 0, 90: 1,
                                             0: 0}


# -- the estimate ------------------------------------------------------------

def test_the_estimate_counts_the_rounds_still_to_come() -> None:
    from modules import test_panel

    steps = test_panel.Steps(lambda *a: None, "x", 600,
                             forecast=lambda: {"seconds": 600.0, "lanes": 6,
                                               "rounds": 60})
    assert steps.remaining_s() == pytest.approx(6000.0)
    whole = test_panel.Steps(lambda *a: None, "x", 30,
                             forecast=lambda: {"seconds": 600.0, "lanes": 6,
                                               "rounds": 60})
    assert whole.remaining_s() == pytest.approx(600.0)


# -- v1.0.74: a logo is no word -----------------------------------------------

def test_a_logo_is_not_taken_apart_and_is_remembered(monkeypatch) -> None:
    import time

    table = _learned(cdg_glyphs.Table(), _song([[("or", [BOX, HOOK])]]))
    logo = np.zeros((120, 200), bool)
    logo[::2, ::3] = True
    logo[:, 0] = True
    logo[0, :] = True
    mask = np.zeros((130, 210), bool)
    mask[5:125, 2:202] = logo
    glyphs, shapes = cdg_glyphs.cut_line(mask, {0: 1.0})
    table.shapes.update(shapes)
    began = time.monotonic()
    assert table.explain(glyphs[0][0]) is None
    assert time.monotonic() - began < 1.0
    calls = []
    monkeypatch.setattr(table, "_split", lambda *a: calls.append(a))
    table.learn("another", _song([[("ro", [HOOK, BOX])]]), "3")
    assert table.explain(glyphs[0][0]) is None and not calls


def test_a_search_stops_at_its_budget(monkeypatch) -> None:
    monkeypatch.setattr(cdg_glyphs, "MAX_TRIES", 1)
    table = _learned(cdg_glyphs.Table(), _song([[("or", [BOX, HOOK])]]))
    joined = np.zeros((4, 6), bool)
    joined[:, :3] |= BOX
    joined[:, 3:] |= HOOK
    mask = _band((joined, 0, 0))
    glyphs, shapes = cdg_glyphs.cut_line(mask, _columns(mask))
    table.shapes.update(shapes)
    assert table.explain(glyphs[0][0]) is None
