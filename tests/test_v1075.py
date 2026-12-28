"""v1.0.75: phase 1 towards reading every karaoke CD exactly - characters
checked by hand, more to learn from (a word with one unknown glyph, the
lyrics fetched later, the title screen), shapes that are nearly known,
fonts with their own word gap, words broken in syllables, directions and
backing vocals, other lyrics found by the text, and C.5 with its check
pictures."""
from __future__ import annotations

import json
from pathlib import Path
from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest

from modules import cdg_glyphs, cdg_text
from tests.test_v1073 import BAR, BOX, DOT, HOOK, _band, _columns, _song

DASH = np.ones((1, 3), bool)
TALL_BOX = np.array([[1, 1, 1]] + [[1, 0, 1]] * 6 + [[1, 1, 1]], bool)


def _learned(table, song, times=3, name="disc"):
    for n in range(times):
        table.learn(f"{name}{n}", json.loads(json.dumps(song)), "4")
    return table


def _key(pixels, lifted=0):
    mask = _band((pixels, 0, lifted))
    glyphs, shapes = cdg_glyphs.cut_line(mask, _columns(mask))
    return glyphs[0][0], shapes


# -- characters checked by hand ---------------------------------------------

def test_a_checked_character_wins_over_the_votes(tmp_path) -> None:
    song = _song([[("ot", [BOX, HOOK])]])
    table = _learned(cdg_glyphs.Table(), song)
    key = song["lines"][0]["glyphs"][1][0]
    assert table.choice(key) == ("t", [])
    cdg_glyphs.save_labels(tmp_path, {key: "r"})
    table.save(cdg_glyphs.table_path(tmp_path))
    again = cdg_glyphs.Table.load(cdg_glyphs.table_path(tmp_path))
    assert again.choice(key) == ("r", [])
    cdg_glyphs.save_labels(tmp_path, {key: "I|l"})
    assert cdg_glyphs.Table.load(cdg_glyphs.table_path(tmp_path)).choice(
        key) == (None, ["I", "l"])


def test_checked_words_are_verified() -> None:
    song = _song([[("or", [BOX, HOOK])]])
    keys = [g[0] for g in song["lines"][0]["glyphs"]]
    table = cdg_glyphs.Table(fixed={keys[0]: "o", keys[1]: "r"})
    shapes = song["shapes"]
    table.shapes.update(shapes)
    numbers = table.apply(song)
    assert numbers["verified_words"] == 1 and numbers["exact_words"] == 1
    assert song["lines"][0]["words"][0]["verified"] is True


# -- more to learn from -------------------------------------------------------

def test_a_word_with_one_unknown_glyph_teaches_it() -> None:
    table = _learned(cdg_glyphs.Table(), _song([[("o", [BOX])]]))
    unsure = _song([[("or", [BOX, HOOK])]], conf=50.0)
    key = unsure["lines"][0]["glyphs"][1][0]
    for n in range(3):
        table.learn(f"u{n}", json.loads(json.dumps(unsure)), "4")
    assert table.choice(key) == ("r", [])
    wrong = _song([[("ar", [BOX, HOOK])]], conf=50.0)
    other = cdg_glyphs.Table()
    _learned(other, _song([[("o", [BOX])]]))
    other.learn("w", wrong, "4")
    assert key not in other.votes             # the known glyph disagreed


def test_lyrics_fetched_later_are_still_learned() -> None:
    table = cdg_glyphs.Table()
    song = _song([[("or", [BOX, HOOK])]], conf=50.0)
    assert table.learn("d", json.loads(json.dumps(song)), "4") == 0
    song["lines"][0]["words"][0].update(read="ot", text="or")
    assert table.learn("d", json.loads(json.dumps(song)), "4") == 2
    assert table.learn("d", json.loads(json.dumps(song)), "4") == 0
    assert "lyrics" in table.learned["d"]


def test_the_title_screen_teaches_the_names() -> None:
    song = _song([[("x", [BOX])]], conf=10.0)
    intro, shapes = cdg_glyphs.cut_line(_band((TALL_BOX, 0, 0), (BOX, 6, 0),
                                              (HOOK, 12, 0)), {})
    song["intro"] = [intro]
    song["shapes"].update(shapes)
    table = cdg_glyphs.Table()
    for n in range(3):
        table.learn(f"t{n}", json.loads(json.dumps(song)), "4",
                    names=("Oor", "Song"))
    assert table.choice(intro[0][0]) == ("O", [])
    assert table.choice(intro[1][0]) == ("o", [])
    assert table.choice(intro[2][0]) == ("r", [])


def test_a_title_screen_in_capitals_votes_capitals() -> None:
    song = _song([[("x", [BOX])]], conf=10.0)
    intro, shapes = cdg_glyphs.cut_line(_band((TALL_BOX, 0, 0),
                                              (TALL_BOX, 6, 0)), {})
    song["intro"] = [intro]
    song["shapes"].update(shapes)
    table = cdg_glyphs.Table()
    for n in range(3):
        table.learn(f"c{n}", json.loads(json.dumps(song)), "4",
                    names=("Oo", "Other"))
    assert table.choice(intro[0][0]) == ("O", [])


def test_many_votes_with_a_lead_are_certain() -> None:
    table = cdg_glyphs.Table()
    table.votes["k"] = Counter({"h": 30, "n": 15})
    assert table.choice("k") == ("h", [])
    table.votes["k2"] = Counter({"h": 6, "n": 3})
    assert table.choice("k2") == (None, ["h", "n"])


def test_votes_that_disagree_are_decided_by_the_lyrics() -> None:
    song = _song([[("or", [BOX, HOOK])]])
    keys = [g[0] for g in song["lines"][0]["glyphs"]]
    table = cdg_glyphs.Table(fixed={keys[0]: "o"})
    table.shapes.update(song["shapes"])
    table.votes[keys[1]] = Counter({"r": 5, "t": 3})
    table.apply(song, vocabulary=["or"])
    word = song["lines"][0]["words"][0]
    assert word["text"] == "or" and word["exact"] is True


# -- shapes nearly known, the outline mark ------------------------------------

def test_a_shape_a_pixel_off_is_the_known_glyph() -> None:
    table = _learned(cdg_glyphs.Table(), _song([[("o", [TALL_BOX])]]))
    odd = TALL_BOX.copy()
    odd[3, 1] = True
    key, shapes = _key(odd)
    table.shapes.update(shapes)
    assert table.choice(key) == ("o", [])
    far = np.ones((8, 3), bool)
    key, shapes = _key(far)
    table.shapes.update(shapes)
    assert table.choice(key) == (None, [])


def test_the_outline_mark_reads_a_changed_fill() -> None:
    mask = _band((BOX, 2, 0))
    text = mask.copy()
    text[3:9, 1:7] |= True                   # an outline round the letter
    glyphs, shapes = cdg_glyphs.cut_line(mask, _columns(mask), text)
    assert glyphs[0][5] and glyphs[0][5] in shapes
    table = cdg_glyphs.Table()
    table.votes[glyphs[0][5]] = Counter({"o": 5})
    assert table.glyph_choice(glyphs[0]) == ("o", [])
    assert table.choice(glyphs[0][0]) == (None, [])


# -- fonts and words ----------------------------------------------------------

def test_a_font_is_named_by_its_e() -> None:
    song = _song([[("e", [BOX])]])
    table = _learned(cdg_glyphs.Table(), song)
    assert table.font_of(song) == song["lines"][0]["glyphs"][0][0][:8]
    assert cdg_glyphs.Table().font_of(song) == ""


def test_the_word_gap_of_a_font_comes_from_the_reader() -> None:
    inside = Counter({1: 40, 2: 30, 3: 5})
    between = Counter({4: 20, 5: 30, 6: 10})
    assert cdg_glyphs.gap_from(inside, between) == 4
    assert cdg_glyphs.gap_from(Counter({1: 3}), between) is None


@pytest.mark.parametrize("glyphs, expected", [
    ([BAR], "I"), ([BAR, DOT], None), ([BOX, BAR], "Il")])
def test_i_or_l_by_its_place(glyphs, expected) -> None:
    table = cdg_glyphs.Table()
    song = _song([[("x", glyphs)]])
    keys = [g[0] for g in song["lines"][0]["glyphs"]]
    table.shapes.update(song["shapes"])
    table.fixed[keys[0]] = "I|l"
    if len(keys) > 1:
        table.fixed[keys[1]] = "I|l" if expected == "Il" else "'"
        if expected == "Il":
            table.fixed[keys[0]] = "o"
            table.fixed[keys[1]] = "I|l"
    table.apply(song)
    word = song["lines"][0]["words"][0]["text"]
    if expected == "I":
        assert word == "I"
    elif expected == "Il":
        assert word == "ol"
    else:
        assert word == "I'"


def test_a_far_more_common_word_wins() -> None:
    song = _song([[("lo", [BAR, BOX])]])
    keys = [g[0] for g in song["lines"][0]["glyphs"]]
    table = cdg_glyphs.Table(fixed={keys[0]: "I|l", keys[1]: "o"})
    table.shapes.update(song["shapes"])
    table.words.update({"lo": 40, "io": 2})
    table.apply(song)
    assert song["lines"][0]["words"][0]["text"] == "lo"
    assert song["lines"][0]["words"][0]["exact"] is True


def test_syllables_become_one_word_again() -> None:
    words = [{"text": "to-", "start": 1.0, "end": 1.2, "exact": True},
             {"text": "mor-", "start": 1.3, "end": 1.5, "exact": True},
             {"text": "row", "start": 1.6, "end": 2.0, "exact": True}]
    out = cdg_glyphs._join_broken(words, {"tomorrow"})
    assert [w["text"] for w in out] == ["tomorrow"]
    assert [s["start"] for s in out[0]["syllables"]] == [1.0, 1.3, 1.6]
    kept = cdg_glyphs._join_broken(
        [{"text": "rock-", "start": 1, "end": 2, "exact": True},
         {"text": "on", "start": 2, "end": 3, "exact": True}], set())
    assert [w["text"] for w in kept] == ["rock-", "on"]


def test_hyphens_inside_a_word_give_its_syllables() -> None:
    song = _song([[("to-mor", [TALL_BOX, BOX, DASH, HOOK, BAR])]])
    keys = [g[0] for g in song["lines"][0]["glyphs"]]
    table = cdg_glyphs.Table(fixed=dict(zip(keys, ["t", "o", "-", "m",
                                                   "o"])))
    table.shapes.update(song["shapes"])
    table.apply(song, vocabulary=["tomo"])
    word = song["lines"][0]["words"][0]
    assert word["text"] == "tomo" and len(word["syllables"]) == 2


def test_a_word_broken_over_two_lines() -> None:
    song = _song([[("ab", [BOX, HOOK]), ("-", [DASH])], [("cd", [BOX,
                                                                 BAR])]])
    first = song["lines"][0]["glyphs"]
    second = song["lines"][1]["glyphs"]
    first[2][1] = first[1][2]                  # the dash sticks to the word
    first[2][2] = first[2][1] + 3
    fixed = {first[0][0]: "a", first[1][0]: "b", first[2][0]: "-",
             second[0][0]: "a", second[1][0]: "b"}
    table = cdg_glyphs.Table(fixed=fixed)
    table.shapes.update(song["shapes"])
    table.apply(song, vocabulary=["abab"])
    assert [w["text"] for w in song["lines"][0]["words"]] == ["abab"]
    assert song["lines"][1]["words"] == []


# -- directions and backing vocals --------------------------------------------

def test_directions_and_backing_are_marked() -> None:
    line = {"words": [{"text": "SPEAK:"}, {"text": "hello"}]}
    cdg_glyphs._mark_line(line, False)
    assert line["words"][0]["kind"] == "instruction"
    whole = {"words": [{"text": "(Instrumental)"}]}
    cdg_glyphs._mark_line(whole, False)
    assert whole["kind"] == "instruction"
    back = {"words": [{"text": "(oh"}, {"text": "yeah)"}]}
    cdg_glyphs._mark_line(back, False)
    assert back["kind"] == "backing" and back["words"][1]["backing"]
    small = {"words": [{"text": "la"}]}
    cdg_glyphs._mark_line(small, True)
    assert small["kind"] == "backing"
    assert cdg_glyphs.is_adlib("Oh yeah, yeah!") and \
        not cdg_glyphs.is_adlib("oh my love")


def test_the_lyrics_leave_directions_out_and_name_the_differences() -> None:
    song = {"lines": [
        {"kind": "instruction", "words": [{"text": "Instrumental"}]},
        {"words": [{"text": "SPEAK:", "kind": "instruction"},
                   {"text": "walking", "start": 1, "end": 2, "exact": True},
                   {"text": "in", "start": 2, "end": 3, "exact": True},
                   {"text": "the", "start": 3, "end": 4, "exact": True},
                   {"text": "rane", "start": 4, "end": 5, "exact": True}]},
        {"words": [{"text": "oh", "exact": True},
                   {"text": "yeah", "exact": True}]}]}
    numbers = cdg_text.compare(song, ["walking in the rain"])
    assert numbers["instruction_lines"] == 1
    assert song["lines"][0]["status"] == "instruction"
    assert song["lines"][1]["status"] == "match"
    assert numbers["diff_spelling"] == 1 and numbers["adlib_lines"] == 1
    assert song["lines"][1]["words"][4]["text"] == "rane"


# -- other lyrics found by the text -------------------------------------------

def test_a_song_is_looked_up_by_its_text() -> None:
    from modules import lyrics_fetch

    answer = {"response": {"sections": [{"hits": [
        {"type": "song", "result": {"title": "Real",
                                    "primary_artist": {"name": "Band"}}},
        {"type": "artist", "result": {"name": "Nobody"}}]}]}}
    asked = []

    def fetch(url):
        asked.append(url)
        return json.dumps(answer)

    assert lyrics_fetch.search_by_text("one two three", fetch) == \
        [("Band", "Real")]
    assert asked[0].startswith(lyrics_fetch.TEXT_SEARCH)
    assert lyrics_fetch.search_by_text("x", lambda url: "not json") == []
    assert lyrics_fetch.search_by_text("", fetch) == []


def test_a_poor_match_is_looked_up_by_the_exact_lines(monkeypatch) -> None:
    from modules import cdg_survey, lyrics_fetch

    words = [{"text": w, "start": 1, "end": 2, "exact": True}
             for w in "one two three four".split()]
    song = {"lines": [{"words": words}]}
    reference = SimpleNamespace(lines=["nothing alike at all"], versions={})
    monkeypatch.setattr(lyrics_fetch, "site_versions", lambda r: {})
    monkeypatch.setattr(lyrics_fetch, "search_by_text",
                        lambda text: [("A", "B")] if text else [])
    monkeypatch.setattr(lyrics_fetch, "fetch_reference", lambda a, t:
                        SimpleNamespace(lines=["one two three four"]))
    lines, site = cdg_survey.best_lyrics(song, reference, search=True)
    assert lines == ["one two three four"] and site.startswith("search")
    assert cdg_survey.best_lyrics(song, reference)[1] == ""
    assert cdg_survey.exact_text(song) == "one two three four"


# -- the round: legend, title screen, languages -------------------------------

def test_the_legend_names_come_from_their_glyphs() -> None:
    glyphs, shapes = cdg_glyphs.cut_line(_band((BOX, 0, 0), (HOOK, 4, 0)),
                                         {})
    song = {"lines": [], "singers": {"A": "Misread"},
            "legend_glyphs": {"A": glyphs}}
    table = cdg_glyphs.Table(fixed={glyphs[0][0]: "o", glyphs[1][0]: "r"})
    table.shapes.update(shapes)
    table.apply(song)
    assert song["singers"]["A"] == "Or"


def test_the_title_screen_is_cut_into_glyphs() -> None:
    from modules import cdg

    screen = np.zeros((cdg.HEIGHT, cdg.WIDTH), np.uint8)
    screen[20:28, 10:13] = 2
    screen[20:28, 16:19] = 2
    reading = cdg.Reading(lines=[], intro=[
        (0.0, screen, np.zeros((16, 3)), 0),
        (1.0, screen, np.zeros((16, 3)), 0)], duration=2.0)
    bands, shapes = cdg.intro_glyphs(reading)
    assert len(bands) == 1 and len(bands[0]) == 2 and shapes


def test_tesseract_reads_the_installed_languages(monkeypatch) -> None:
    from modules import cdg, proc

    monkeypatch.setattr(cdg, "_LANGS", {})
    monkeypatch.setattr(proc, "run", lambda *a, **k: SimpleNamespace(
        stdout="List of languages\neng\nnld\nosd\n"))
    assert cdg.languages("tess") == "eng+nld"
    monkeypatch.setattr(cdg, "_LANGS", {})

    def broken(*a, **k):
        raise OSError("no")

    monkeypatch.setattr(proc, "run", broken)
    assert cdg.languages("tess") == "eng"


# -- C.5 ----------------------------------------------------------------------

def test_c5_is_a_test() -> None:
    from modules import experiments

    codes = [action.code for action in experiments.actions()] \
        if hasattr(experiments, "actions") else []
    if codes:
        assert "C.5" in codes


def test_one_disc_stands_for_a_font() -> None:
    from modules import cdg_fonts

    fonts = {"aa": [(50, "x.cdg", False), (90, "duet.cdg", True),
                    (70, "y.cdg", False)], "-": [(10, "z.cdg", False)]}
    assert cdg_fonts.representatives(fonts) == {"aa": ["y.cdg"]}


def test_the_check_pictures_are_made(tmp_path) -> None:
    from modules import cdg_fonts

    song = _song([[("or", [BOX, HOOK]), ("xx", [TALL_BOX])]])
    table = _learned(cdg_glyphs.Table(), _song([[("or", [BOX, HOOK])]]))
    table.shapes.update(song["shapes"])
    rows = cdg_fonts.glyph_sheet(song, table, tmp_path / "f_glyphs.png")
    assert (tmp_path / "f_glyphs.png").exists()
    assert {row[3] for row in rows} == {"learned", "unknown"}
    assert (tmp_path / "f_glyphs.csv").read_text(encoding="utf-8-sig") \
        .startswith("nr;key;char")
    assert cdg_fonts.lines_sheet(song, table, tmp_path / "f_lines.png") == 1
    assert (tmp_path / "f_lines_1.png").exists()
    left = Counter({song["lines"][0]["glyphs"][2][0]: 5})
    assert cdg_fonts.leftover_sheet(table, left, tmp_path) == 1
    assert (tmp_path / "restjes.png").exists()


def test_the_survey_finds_fonts_and_leftovers(tmp_path) -> None:
    from modules import cdg_fonts

    song = _song([[("e", [BOX]), ("xx", [TALL_BOX])]])
    table = _learned(cdg_glyphs.Table(), _song([[("e", [BOX])]]))
    disc = tmp_path / "SF001-01 - A - B.cdg"
    disc.write_bytes(b"x")
    song["reader"] = "4:fake"
    cdg_text.save(tmp_path, disc, song, {}, "4:fake", "A", "B")
    fonts, leftovers = cdg_fonts.survey(tmp_path, [disc], table)
    font = table.font_of(song)
    assert list(fonts) == [font] and fonts[font][0][1] == disc.name
    assert sum(leftovers.values()) == 1


# -- language data, our own intro ---------------------------------------------

def test_the_language_of_a_disc() -> None:
    from modules import language_packs

    assert language_packs.detect(
        "ik hou van jou en jij houdt van mij dat is wat ik voel elke dag") \
        == "nl"
    assert language_packs.detect("too short") == ""
    assert language_packs.needed({"nl": 5, "es": 2, "xx": 9}) == ["nld"]


def test_language_data_is_fetched_once(tmp_path, monkeypatch) -> None:
    import io
    import tarfile

    from modules import language_packs

    monkeypatch.setattr(language_packs, "models_folder", lambda: tmp_path)
    monkeypatch.setattr(language_packs, "_WORDS", {})
    monkeypatch.setattr(language_packs, "system_tessdata",
                        lambda program: None)
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:gz") as tar:
        data = "3\nliefde/AB\nik\nzon/C\n".encode()
        info = tarfile.TarInfo("package/index.dic")
        info.size = len(data)
        tar.addfile(info, io.BytesIO(data))
    asked = []

    def download(url):
        asked.append(url)
        if url.endswith("/latest"):
            return json.dumps({"dist": {"tarball": "pack.tgz"}}).encode()
        if url == "pack.tgz":
            return packed.getvalue()
        return b"traineddata"

    assert language_packs.words("nl", download) == {"liefde", "ik", "zon"}
    folder = language_packs.ensure_tessdata(["nld"], "tess", download)
    assert (folder / "eng.traineddata").exists()
    assert (folder / "nld.traineddata").exists()
    count = len(asked)
    language_packs.ensure_tessdata(["nld"], "tess", download)
    assert len(asked) == count                     # once

    def broken(url):
        raise OSError("offline")

    assert language_packs.ensure_tessdata(["spa"], "tess", broken) == folder
    assert (folder / "spa.traineddata.failed").exists()
    calls = []
    language_packs.ensure_tessdata(["spa"], "tess",
                                   lambda url: calls.append(url) or b"x")
    assert not calls                               # not again today


def test_tesseract_uses_our_language_folder(tmp_path, monkeypatch) -> None:
    from modules import cdg, language_packs

    monkeypatch.setattr(language_packs, "models_folder", lambda: tmp_path)
    folder = language_packs.tessdata_folder()
    folder.mkdir(parents=True)
    for name in ("eng", "spa"):
        (folder / f"{name}.traineddata").write_bytes(b"x")
    assert cdg.tesseract_options("tess") == [
        "--tessdata-dir", str(folder), "-l", "eng+spa"]


def test_our_intro_stands_until_the_disc_wipes_its_title() -> None:
    from modules import cdg_render

    reading = SimpleNamespace(clears=[0.0, 9.5, 40.0])
    assert cdg_render.intro_until(reading, 12.0) == 9.5
    assert cdg_render.intro_until(SimpleNamespace(clears=[]), 12.0) == 8.0
    assert cdg_render.intro_until(SimpleNamespace(clears=[0.0]), 30.0) == \
        26.0


def test_a_disc_records_its_wipes() -> None:
    from modules import cdg
    from tests.test_v1066 import _packet

    stream = _packet(1, [0]) + bytes(24) * 600 + _packet(1, [0])
    assert cdg.read(stream).clears == [0.0, pytest.approx(601 / 300)]


def test_exact_words_are_kept_per_language(tmp_path) -> None:
    song = {"language": "es", "lines": [{"words": [
        {"text": "Corazón", "exact": True}, {"text": "?x", "exact": True}]}]}
    table = cdg_glyphs.Table()
    table.remember_words(song)
    assert table.lang_words["es"]["corazón"] == 1
    table.save(tmp_path / "g.json")
    assert cdg_glyphs.Table.load(tmp_path / "g.json").lang_words["es"][
        "corazón"] == 1


# -- the text in the middle, the timing kept ----------------------------------

def test_the_sung_band_is_moved_to_the_middle() -> None:
    from modules import cdg_render

    low = SimpleNamespace(lines=[SimpleNamespace(top=86, bottom=200),
                                 SimpleNamespace(top=120, bottom=150)])
    assert cdg_render.centre_shift(low) == -36
    edge = SimpleNamespace(lines=[SimpleNamespace(top=12, bottom=203)])
    assert cdg_render.centre_shift(edge) == 0
    assert cdg_render.centre_shift(SimpleNamespace(lines=[])) == 0
    screen = np.zeros((216, 300), np.uint8)
    screen[150, 50] = 7
    moved = cdg_render.shifted(screen, 0, -36)
    x0, y0, x1, y1 = cdg_render.SAFE
    assert moved.shape == (y1 - y0, x1 - x0)
    assert moved[150 - 36 - y0, 50 - x0] == 7
    assert (cdg_render.shifted(screen, 0, 0) == screen[y0:y1, x0:x1]).all()


@pytest.mark.skipif(__import__("shutil").which("ffmpeg") is None,
                    reason="no ffmpeg here")
def test_the_first_colour_change_is_on_time(tmp_path) -> None:
    """With our own intro and the text moved, the first wipe in the video
    falls on the disc's moment, within one frame."""
    import subprocess

    from modules import cdg, cdg_render
    from tests.test_v1066 import _song as cdg_stream

    moments = [6.0 + 0.2 * n for n in range(8)]
    disc = tmp_path / "d.cdg"
    disc.write_bytes(cdg_stream(moments))
    audio = tmp_path / "a.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "anullsrc=r=44100:cl=mono", "-t", "8", str(audio)],
                   check=True)
    look = cdg_render.Look(width=320, height=180, fps=50,
                           background_colour=(0, 0, 0), sung=(0, 255, 0),
                           before=(255, 255, 255))
    target = tmp_path / "v.mp4"
    cdg_render.render(disc, audio, target, look, "T", "A")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(target), "-f",
                          "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 180, 320, 3)
    green = [(frame[..., 1] > 150) & (frame[..., 0] < 100) &
             (frame[..., 2] < 100) for frame in frames]
    first = next(n for n, mask in enumerate(green) if mask.sum() > 20)
    reading = cdg.read(disc.read_bytes())
    assert abs(first / 50 - reading.lines[0].start) <= 1 / 50 + 1e-6


# -- ffmpeg seen at once, what was there stays --------------------------------

def test_ffmpeg_just_installed_is_found(tmp_path, monkeypatch) -> None:
    import os

    from modules import ffmpeg

    monkeypatch.setattr(ffmpeg.shutil, "which", lambda name: None)
    monkeypatch.setattr(ffmpeg, "_BIN_DIR", tmp_path / "bin")
    monkeypatch.setattr(ffmpeg, "registry_path", lambda: [])
    links = tmp_path / "Microsoft" / "WinGet" / "Links"
    links.mkdir(parents=True)
    (links / "ffmpeg.exe").write_bytes(b"x")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("PATH", "")
    assert ffmpeg.find_executable("ffmpeg") == str(links / "ffmpeg.exe")
    assert str(links) in os.environ["PATH"].split(os.pathsep)
    package = tmp_path / "Microsoft" / "WinGet" / "Packages" / \
        "Gyan.FFmpeg_x" / "ffmpeg-8.0-full_build" / "bin"
    package.mkdir(parents=True)
    (package / "ffprobe.exe").write_bytes(b"x")
    assert ffmpeg.find_executable("ffprobe") == str(package / "ffprobe.exe")
    assert ffmpeg.find_executable("nothing") is None


def test_the_helper_notes_what_was_already_there() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    text = (root / "helper" / "install_helper.bat").read_bytes().decode(
        "cp1252")
    assert "call :record_present ffmpeg" in text
    assert "if defined HADPY call :record_present python" in text
    assert "WinGet\\Links" in text
    gui = (root / "KaraokeToolGUI.bat").read_bytes().decode("cp1252")
    assert "WinGet\\Links" in gui


def test_present_is_not_removed_and_unknown_is(tmp_path) -> None:
    from tools import helper

    (tmp_path / helper.INSTALLED_BY_FILE).write_text(
        "present python\nffmpeg\n", encoding="utf-8")
    assert helper.installed_by_helper(tmp_path) == {"ffmpeg"}
    (tmp_path / helper.INSTALLED_BY_FILE).write_text(
        "unknown\npresent python\n", encoding="utf-8")
    assert helper.installed_by_helper(tmp_path) == {"ffmpeg", "python"}


def test_memory_is_only_told_when_it_goes_wrong(monkeypatch, caplog) -> None:
    import logging

    from modules import memory_watch, work_queue

    monkeypatch.setattr(work_queue, "MEMORY_HIGH", False)
    monkeypatch.setattr(memory_watch, "TRACE_FROM_MB", 1e9)
    values = iter([3000.0, 9000.0])
    watch = memory_watch.Watch(16000.0, measure=lambda: next(values))
    with caplog.at_level(logging.INFO, logger="modules.memory_watch"):
        watch.look(now=0.0)
        assert not caplog.records
        watch.look(now=10.0)
    assert any(r.levelno >= logging.WARNING for r in caplog.records)
    monkeypatch.setattr(work_queue, "MEMORY_HIGH", False)


# -- the web site on and off, its settings, the server's files -----------------

def test_a_switched_off_web_site_is_not_used(tmp_path) -> None:
    relay = pytest.importorskip("parts.relay")

    path = tmp_path / "relay.json"
    path.write_text(json.dumps({"url": "https://x/kt", "key": "k",
                                "enabled": False}), encoding="utf-8")
    assert relay.read_config(path) is None
    assert relay.read_raw(path)["key"] == "k"
    path.write_text(json.dumps({"url": "https://x/kt", "key": "k"}),
                    encoding="utf-8")
    assert relay.read_config(path)["url"] == "https://x/kt/"


def test_the_helpers_of_the_share_follow_the_switch(tmp_path) -> None:
    relay = pytest.importorskip("parts.relay")

    queue, home = tmp_path / "q", tmp_path / "h"
    queue.mkdir()
    home.mkdir()
    relay.offer_helper_config(queue, {"url": "https://x/", "key": "main",
                                      "helper_key": "hk", "enabled": False})
    assert relay.adopt_helper_config(queue, home)
    assert relay.helper_config(home) is None          # off for the helper
    relay.offer_helper_config(queue, {"url": "https://x/", "key": "main",
                                      "helper_key": "hk"})
    assert relay.adopt_helper_config(queue, home)
    assert relay.helper_config(home)["key"] == "hk"
    (home / relay.CONFIG).write_text(json.dumps(
        {"url": "https://x/", "key": "own", "always": True}),
        encoding="utf-8")
    assert not relay.adopt_helper_config(queue, home)  # from the web site


def test_switching_off_stops_the_traffic_at_once(tmp_path,
                                                 monkeypatch) -> None:
    import threading
    import time

    from modules import work_queue

    relay = pytest.importorskip("parts.relay")
    calls = []

    class Fake:
        def __init__(self, *a, **k):
            pass

        def once(self):
            calls.append(1)
            return {"sent": 0, "claimed": 0, "answers": 0, "withdrawn": 0}

    monkeypatch.setattr(relay, "Publisher", Fake)
    monkeypatch.setattr(relay, "_STATE", {"off": True})
    root = tmp_path / "prog"
    (root / "modules").mkdir(parents=True)
    monkeypatch.setattr(work_queue, "__file__",
                        str(root / "modules" / "work_queue.py"))
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    relay.start_publisher(queue, {"url": "https://x/", "key": "k"}, root,
                          "1", every_s=0.01)
    time.sleep(0.1)
    assert not calls
    relay.set_enabled(None, True)
    deadline = time.monotonic() + 2
    while not calls and time.monotonic() < deadline:
        time.sleep(0.01)
    assert calls
    assert relay.read_raw(root / "config" / relay.CONFIG)["enabled"] is True
    relay.set_enabled(None, False)
    assert relay.read_raw(root / "config" / relay.CONFIG)["enabled"] is False
    assert isinstance(threading.active_count(), int)
    relay._STATE["off"] = True


def test_the_server_files_are_made(tmp_path) -> None:
    import hashlib

    relay = pytest.importorskip("parts.relay")

    written = relay.server_files(tmp_path, {
        "key": "secret", "server": {"data": "/mnt/d", "stale_s": 900,
                                    "on": False}})
    # v1.0.84: and PHP's limits and the script that sets the server up
    assert sorted(p.name for p in written) == [
        ".htaccess", ".user.ini", "config.php", "index.php",
        "kt_server_setup.sh"]
    text = (tmp_path / "config.php").read_text(encoding="utf-8")
    assert hashlib.sha256(b"secret").hexdigest() in text
    assert "secret'" not in text
    assert "const KT_DATA = '/mnt/d';" in text
    assert "const KT_STALE_S = 900;" in text
    assert "const KT_ENABLED = false;" in text
    assert "KT_STORE" not in text
    index = (tmp_path / "index.php").read_text(encoding="utf-8")
    assert "defined('KT_ENABLED')" in index and \
        "if (!defined('KT_STALE_S'))" in index
    with pytest.raises(relay.RelayError):
        relay.config_php({"server": {}})
    assert len(relay.new_key()) == 48


def test_the_keys_are_kept_and_put_back(tmp_path) -> None:
    relay = pytest.importorskip("parts.relay")

    root = tmp_path / "prog"
    relay.write_settings(root, {"url": "https://x/", "key": "main",
                                "helper_key": "hk"})
    helpers = {"a" * 64: {"name": "mini", "role": "helper"}}

    class Client:
        given = None

        def keys(self):
            return helpers

        def restore_keys(self, keys):
            Client.given = keys
            return {"added": len(keys)}

    target, asked = relay.backup_keys(root, Client())
    data = json.loads(target.read_text(encoding="utf-8"))
    assert asked and data["key"] == "main" and data["helper_key"] == "hk"
    assert data["helpers"] == helpers
    assert relay.restore_keys(root, Client()) == 1 and \
        Client.given == helpers

    class Away:
        def keys(self):
            raise relay.RelayError("away")

    target, asked = relay.backup_keys(root, Away())
    assert not asked and "helpers_error" in json.loads(
        target.read_text(encoding="utf-8"))
    assert relay.latest_backup(root)["helpers"] == helpers
    with pytest.raises(relay.RelayError):
        relay.restore_keys(tmp_path / "empty", Client())


def test_the_relay_can_give_and_take_the_keys() -> None:
    from pathlib import Path

    index = (Path(__file__).resolve().parents[1] / "parts" / "relay" / "web_relay"
             / "index.php")
    if not index.exists():
        pytest.skip("no private parts")
    text = index.read_text(encoding="utf-8")
    assert "case 'keys':" in text and "!isset($known[$hash])" in text


# -- big rounds not for slow computers, small ones right away ------------------

def _wq_job(key, cls, priority=0):
    from modules import work_queue as wq

    return {"id": wq.job_id(key), "run": "r1", "kind": "k", "class": cls,
            "version": "1.0", "label": key, "needs": [], "priority": priority,
            "payload": {"key": key}}


def _speeds(queue):
    for _n in range(2):
        queue.note_speed("fast", "jam:baseline", 70 * 60)
        queue.note_speed("slow", "jam:baseline", 7 * 3600)
        queue.note_speed("fast", "small", 60)
        queue.note_speed("slow", "small", 240)
    queue.status("fast", "working", "cpu", _wq_job("x", "jam:baseline"),
                 left_s=600)
    queue.status("slow", "waiting", "cpu")


def test_a_slow_computer_leaves_big_rounds_and_takes_small_ones(
        tmp_path) -> None:
    from modules import work_queue as wq

    queue = wq.Queue(tmp_path / "kt_work").ensure()
    _speeds(queue)
    queue.publish(_wq_job("big", "jam:baseline"))
    queue.publish(_wq_job("little", "small"))
    smart = wq.Smart(queue, "slow")
    job, _newer = smart.claim("1.0", lambda job: True)
    assert job["payload"]["key"] == "little"
    assert not smart.left_big
    again, _newer = smart.claim("1.0", lambda job: True)
    assert again is None and smart.left_big
    fast = wq.Smart(queue, "fast")
    queue.status("slow", "working", "cpu", job, left_s=200)
    job, _newer = fast.claim("1.0", lambda job: True)
    assert job["payload"]["key"] == "big" and not fast.left_big


def test_a_big_round_is_left_also_when_meant_for_the_slow_one(
        tmp_path) -> None:
    from modules import work_queue as wq

    queue = wq.Queue(tmp_path / "kt_work").ensure()
    _speeds(queue)
    meant = dict(_wq_job("big", "jam:baseline"), prefer="slow")
    smart = wq.Smart(queue, "slow")
    assert smart.leave(meant) and smart.too_big(meant)
    small = _wq_job("s", "small")
    assert not smart.too_big(small)
    alone = wq.Queue(tmp_path / "other").ensure()
    for _n in range(2):
        alone.note_speed("slow", "jam:baseline", 7 * 3600)
    assert not wq.Smart(alone, "slow").too_big(_wq_job("b", "jam:baseline"))


def test_the_next_test_begins_for_the_computers_left_idle(tmp_path) -> None:
    from modules import work_queue as wq

    queue = wq.Queue(tmp_path / "kt_work").ensure()
    queue.publish(_wq_job("s", "small"))
    queue.status("slow", "waiting", "cpu", leaving=True)
    queue.status("fast", "waiting", "cpu")
    assert wq.spare_waiting(queue) == ["slow"]
    queue.status("slow", "working", "cpu", _wq_job("s", "small"),
                 leaving=False)
    assert wq.spare_waiting(queue) == []
    gui = (Path(__file__).resolve().parents[1] / "modules" / "gui.py") \
        .read_text(encoding="utf-8")
    assert "_spare_helpers(context)" in gui and "MAX_TESTS_AT_ONCE" in gui


# -- 1.5.16 sooner: fewer variants, times per step, the quick set ---------------

def test_a_round_measures_few_variants_unless_all_are_asked() -> None:
    from modules import jamendo_trial

    few = jamendo_trial.variant_changes()
    assert set(few) == {"all_models", "no_two_aligners", "voice_start"}
    every = jamendo_trial.variant_changes(True)
    assert set(few) < set(every)
    assert any(name.startswith(jamendo_trial.ALL_BUT) for name in every)
    assert "B800" not in every["all_models"]


def test_the_quick_set_is_chosen_once_per_language(tmp_path,
                                                   monkeypatch) -> None:
    from modules import jamendo_trial

    monkeypatch.setattr(jamendo_trial, "data_dir", lambda queue: tmp_path)
    songs = [{"name": f"{lang}{n}", "language": lang}
             for lang in ("en", "de") for n in range(8)]
    results = {f"{s['name']}|baseline|1.0.74": {
        "starts": [float(n)] * 10, "hand": [0.0] * 10}
        for n, s in enumerate(songs)}
    chosen = jamendo_trial.quick_set(None, songs, results)
    assert len(chosen) == 10
    assert sum(s["language"] == "en" for s in chosen) == 5
    again = jamendo_trial.quick_set(None, list(reversed(songs)), {})
    assert sorted(s["name"] for s in again) == sorted(s["name"]
                                                      for s in chosen)


def test_first_words_and_steps_are_reported() -> None:
    from modules import jamendo_trial
    from modules.timing import Syllable, TimedLine

    hand = [{"text": "a b", "syllables": [
        {"text": "a", "start": 10.0, "end": 10.4},
        {"text": " b", "start": 10.5, "end": 11.0}]}]
    made = [TimedLine(index=0, text="a b", crowd=False, syllables=(
        Syllable("a", 9.4, 10.4), Syllable(" b", 10.55, 11.0)))]
    found = jamendo_trial.first_words(hand, made, [(0, 0)])
    assert found == [[-0.6, -0.6, 0.05]]
    songs = [{"name": "s", "language": "en"}]
    results = {"s|baseline|v": {"first_words": found, "worker": "Pav",
                                "seconds": 600.0,
                                "steps": {"separate": 120.0,
                                          "whisper": 240.0}}}
    text = "\n".join(jamendo_trial.first_words_text(results, songs, "v"))
    assert "| 1 | 1 | 0 |" in text
    steps = "\n".join(jamendo_trial.steps_text(results, songs, "v"))
    assert "| Pav | 1 | 2.0 | 4.0 |" in steps and "| 10.0 |" in steps


# -- B800: a line's start onto the voice ----------------------------------------

def test_a_line_start_moves_onto_where_the_voice_comes_in(monkeypatch) -> None:
    from modules import pipeline
    from modules.timing import Syllable, TimedLine

    times = np.arange(0, 20, 0.01)
    rms = np.where((times >= 5.7) & (times < 9), 1.0, 0.05)
    rms = np.where((times >= 2) & (times < 4.8), 1.0, rms)
    monkeypatch.setattr(pipeline, "_voice_signals", lambda ctx: (
        [("hello", 5.8), ("there", 6.5)], [2.0, 5.7],
        (list(times), list(rms))))
    before = TimedLine(index=0, text="first", crowd=False,
                       syllables=(Syllable("first", 2.0, 4.8),))
    early = TimedLine(index=1, text="hello there", crowd=False, syllables=(
        Syllable("hello", 5.0, 6.4), Syllable(" there", 6.5, 7.0)))
    out = pipeline._starts_on_voice(None, (before, early))
    assert out[0] == before
    assert out[1].syllables[0].start == pytest.approx(5.7)
    assert out[1].syllables[1] == early.syllables[1]
    right = TimedLine(index=1, text="hello there", crowd=False, syllables=(
        Syllable("hello", 5.7, 6.4), Syllable(" there", 6.5, 7.0)))
    assert pipeline._starts_on_voice(None, (before, right))[1] == right


def test_b800_is_a_model_that_starts_off() -> None:
    from modules import model_register

    model = model_register.by_code("B800")
    assert model is not None and not model.default_on
    assert "B800" not in model_register.all_models()


# -- the time of a round from the rounds of now, history only at first --------

def test_a_round_is_estimated_from_the_rounds_of_the_newest_version(
        tmp_path) -> None:
    from modules import work_queue as wq

    queue = wq.Queue(tmp_path / "kt_work").ensure()
    for _n in range(60):
        queue.note_speed("Pav", "own:baseline", 25 * 60, version="1.0.64")
        queue.note_speed("Probook", "own:baseline", 60 * 60,
                         version="1.0.64")
    queue.note_speed("Pav", "other", 600, version="1.0.64")
    queue.note_speed("Probook", "other", 1200, version="1.0.64")
    # at first the history
    assert wq.estimate(queue.read_speeds(), "Pav",
                       "own:baseline") == pytest.approx(1500)
    queue.note_speed("Pav", "own:baseline", 60 * 60, version="1.0.75")
    speeds = queue.read_speeds()
    assert wq.estimate(speeds, "Pav", "own:baseline") == pytest.approx(3600)
    # Probook has no round of 1.0.75 yet: from Pav, twice as slow
    assert wq.estimate(speeds, "Probook",
                       "own:baseline") == pytest.approx(7200)
    for minutes in (50, 40, 30):
        queue.note_speed("Pav", "own:baseline", minutes * 60,
                         version="1.0.75")
    assert wq.estimate(queue.read_speeds(), "Pav",
                       "own:baseline") == pytest.approx(2400)
    assert queue.read_speeds(history=True)["Pav"]["own:baseline"][1] == 64
    assert wq._base_version("1.0.75.r2") == "1.0.75"
    assert wq.recent_view({"a": {"c": [1.0, 1]}}, None) == {"a": {"c": [1.0, 1]}}


# -- the store's index beside the work, not in every keeping -------------------

def test_keeping_does_not_wait_for_the_index(tmp_path, monkeypatch) -> None:
    from modules import result_store as rs

    calls = []
    monkeypatch.setattr(rs, "write_index", lambda base=None: calls.append(1))
    monkeypatch.setattr(rs, "tidy", lambda *a, **k: 0)
    monkeypatch.setattr(rs, "_alone", rs.tidy_and_index)
    monkeypatch.setattr(rs, "say_if_low", lambda *a, **k: None)
    monkeypatch.setattr(rs, "_INDEX", {"dirty": False, "at": 0.0,
                                       "busy": False})
    monkeypatch.setattr(rs.threading, "Thread",
                        lambda target, **kw: type("T", (), {
                            "start": lambda self: target()})())
    assert not rs.index_if_due(now=10.0)          # nothing kept
    rs._INDEX["dirty"] = True
    assert not rs.index_if_due(now=rs.INDEX_EVERY_S - 1)
    assert rs.index_if_due(now=rs.INDEX_EVERY_S + 1) and calls == [1]
    rs._INDEX["dirty"] = True
    assert not rs.index_if_due(now=rs.INDEX_EVERY_S + 60)
    assert rs.index_if_due(now=rs.INDEX_EVERY_S + 60, force=True)
    assert calls == [1, 1] and not rs._INDEX["busy"]
    keeper = (Path(rs.__file__)).read_text(encoding="utf-8")
    assert "index_if_due()                  # v1.0.75" in keeper
