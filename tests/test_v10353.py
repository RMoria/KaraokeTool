"""v1.0.353: a frame beside the words is no outline; black tiles on a black
screen; only the spoilt discs read again; C.15 goes on where it was."""
from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from modules import cdg


def test_version():
    from modules import __version__

    assert __version__


def _letter(band, x, colour=3, edge=0):
    band[4:16, x:x + 8] = edge
    band[6:14, x + 2:x + 6] = colour


def test_a_frame_is_no_outline() -> None:
    band = np.full((20, 80), 6, np.uint8)
    _letter(band, 5)
    _letter(band, 20)
    letters = band == 3
    assert cdg._outline(band, 6) == 0
    assert (cdg.fill(band, 6) == letters).all()
    band[:, 70] = 8                                 # the frame
    assert cdg._outline(band, 6) == 0
    assert (cdg.fill(band, 6) == letters).all()
    # letters of one colour, with a frame: all of them stay
    plain = np.where(band == 3, 3, 6).astype(np.uint8)
    assert cdg._outline(plain, 6) is None
    assert (cdg.fill(plain, 6) == (plain == 3)).all()
    # half sung: both colours are letters
    band[6:14, 22:26] = 5
    assert (cdg.fill(band, 6) == ((band == 3) | (band == 5))).all()


def test_what_looks_like_the_background() -> None:
    palette = np.arange(48).reshape(16, 3)
    assert cdg._as_seen(palette, 15) is None
    palette[0] = palette[15]
    table = cdg._as_seen(palette, 15)
    assert table[0] == 15 and table[1] == 1


def _tile(colour0, colour1, row, column, bits, command=6):
    return bytes([9, command, 0, 0, colour0, colour1, row, column] +
                 list(bits) + [0, 0, 0, 0])


def _colours(command, colours):
    out = [9, command, 0, 0]
    for red, green, blue in colours:
        out += [(red << 2) | (green >> 2), ((green & 3) << 4) | blue]
    return bytes(out + [0, 0, 0, 0])


def _bars(rows, background_tile=0) -> bytes:
    black, white, other = (0, 0, 0), (15, 15, 15), (0, 15, 9)
    bar = [0, 0] + [0b011110] * 8 + [0, 0]
    packets = [_colours(30, [black, white, other] + [(1, 1, 1)] * 5),
               _colours(31, [(1, 1, 1)] * 7 + [black]),
               bytes([9, 1, 0, 0, 15] + [0] * 19)]
    for row in rows:
        packets += [_tile(background_tile, 1, row, column, bar)
                    for column in range(4, 12)]
    for row in rows:
        packets += [_tile(0, 3, row, column, bar, 38)
                    for column in range(4, 12)]
    return b"".join(packets)


def test_lines_on_black_tiles_stay_apart() -> None:
    reading = cdg.read(_bars((3, 4, 5, 6, 7)))
    assert len(reading.lines) == 5
    assert all(line.bottom - line.top < 12 for line in reading.lines)


def test_an_edge_like_the_background_stays_a_line() -> None:
    """La Suegra: 99 lines, and none with the look-alike colours always
    taken for the background."""
    assert len(cdg.read(_bars((3,))).lines) == 1


def _word(letter: int, edge: int) -> np.ndarray:
    out = np.zeros((12, 12), np.uint8)
    out[2:10, 2:10] = edge
    out[4:8, 4:8] = letter
    return out


def test_the_edge_is_told_word_by_word() -> None:
    """DK: what waits is 1 within 2, what is sung 2 within 3."""
    line = np.hstack([_word(1, 2), _word(2, 3), _word(1, 2)])
    letters = np.hstack([_word(1, 0) == 1] * 3)
    assert (cdg.fill(line, 0) == letters).all()
    assert cdg._enclosed(np.pad(np.full((4, 4), 1), 1), 0) is None


def test_only_the_spoilt_discs_are_read_again(tmp_path, monkeypatch) -> None:
    from modules import cdg_text, leading_lyrics

    monkeypatch.setattr(leading_lyrics, "_config", lambda: tmp_path)
    monkeypatch.setattr(cdg_text, "_head", lambda folder, disc:
                        (5, 1.0, "4:parseq", 3))
    now = {"size": 5, "mtime": 1.0}

    def why(name, reader=cdg.READER_VERSION):
        return cdg_text.kept_reason(tmp_path, Path(name), reader, now)

    assert why("A - B.cdg") == ""
    (tmp_path / cdg_text.AGAIN).write_text(json.dumps(["A - B"]))
    assert why("A - B.cdg") == cdg_text.OLD_READER
    assert why("C - D.cdg") == ""
    monkeypatch.setattr(cdg_text, "_head", lambda folder, disc:
                        (5, 1.0, "5:parseq", 3))
    assert why("A - B.cdg") == ""


def test_c15_goes_on_where_it_was(tmp_path, monkeypatch) -> None:
    from modules import (library, lyrics_fetch, lyrics_missing as c15,
                         song_db, test_board, work_queue)

    found = {name: SimpleNamespace(sources=["x"], checked=False, failed={})
             for name in "ABCD"}
    monkeypatch.setattr(library, "connect", lambda path: SimpleNamespace(
        close=lambda: None))
    monkeypatch.setattr(song_db, "path_of", lambda config: config / "x")
    monkeypatch.setattr(c15, "linked", lambda db: 0)
    monkeypatch.setattr(c15, "wanted", lambda db: [])
    monkeypatch.setattr(c15, "single", lambda db: [
        (name, name) for name in "ABCD"])
    monkeypatch.setattr(c15, "names", lambda name: (name, name))
    monkeypatch.setattr(lyrics_fetch, "load_cached",
                        lambda artist, title: found[artist])
    monkeypatch.setattr(c15, "A_ROUND", 1)
    from modules import cdg_survey

    monkeypatch.setattr(cdg_survey, "keep_lyrics", lambda result: 0)
    board = []
    monkeypatch.setattr(test_board, "running", lambda code, done=0, total=0,
                        **k: board.append((done, total)))
    monkeypatch.setattr(work_queue, "run_version", lambda *a, **k: "1")
    asked = []

    def two_rounds(queue, jobs, version, handlers, on_answer, *a, **k):
        for job in jobs[:2]:
            asked.append(job["payload"]["songs"][0][0])
            on_answer({"job": job, "result": {"folders": {}}})

    monkeypatch.setattr(work_queue, "run_jobs", two_rounds)
    context = SimpleNamespace(paths=SimpleNamespace(
        config_dir=tmp_path, root=tmp_path))
    c15.run(context, None, lambda: False)
    c15.run(context, None, lambda: False)
    assert asked == ["A", "B", "C", "D"]
    assert board[0] == (0, 4) and board[-1] == (4, 4)
    # a site was away for one of them: after a day, and last
    found["A"].failed = {"x": time.time() - 30 * 86400}
    monkeypatch.setattr(c15, "due", lambda failed: bool(failed))
    asked.clear()
    c15.run(context, None, lambda: False)
    assert asked == []
    c15._keep_asked(tmp_path, {"A": time.time() - 2 * 86400})
    c15.run(context, None, lambda: False)
    assert asked == ["B", "C"]


def test_no_language_model_while_c16_is_held(tmp_path) -> None:
    from modules import llm_rules_trial

    (tmp_path / "held_tests.json").write_text(json.dumps(
        {"C.16": {"why": "x"}}))
    assert not llm_rules_trial.due_after_update(tmp_path, "new")
    (tmp_path / "held_tests.json").write_text("{}")
    assert llm_rules_trial.due_after_update(tmp_path, "new")


def _said(text: str) -> list[dict]:
    return [{"text": word} for word in text.split()]


def test_a_blanked_word_is_the_sites_word() -> None:
    from modules import leading_lyrics

    words = _said("So give me the **** now and tell him a d**n thing, "
                  "go ***** away")
    sites = [["So give me the ball now", "and tell him a darn thing"],
             ["So give me the b*** now", "nothing else"]]
    assert leading_lyrics.uncensor(words, sites) == 2
    assert [word["text"] for word in words][4] == "ball"
    assert "darn" in [word["text"] for word in words]
    assert "*****" in [word["text"] for word in words]
    assert leading_lyrics.uncensor(_said("no stars here"), sites) == 0


def test_a_mark_before_the_line_is_no_text() -> None:
    from modules import cdg_glyphs, cdg_text

    line = {"words": _said("> > - only got four")}
    cdg_glyphs._mark_line(line, False)
    assert cdg_text.karaoke_text({"lines": [line]}).strip() == \
        "only got four"
    line = {"words": _said("listening to - the real")}
    cdg_glyphs._mark_line(line, False)
    assert not any(word.get("kind") for word in line["words"])


def test_two_noughts_are_a_sound() -> None:
    from modules import cdg_text

    song = {"lines": [{"words": _said("miss you 00 00.. 100")}]}
    assert cdg_text.fix_look_alike(song, set()) == 2
    assert [word["text"] for word in song["lines"][0]["words"]] == \
        ["miss", "you", "oo", "oo..", "100"]


def test_no_pictures_in_a_name() -> None:
    from modules import library, lyrics_fetch, song_tags
    from modules.filesystem import without_pictures

    assert without_pictures("Banaan \U0001f34c") == "Banaan"
    assert without_pictures("98\u00b0") == "98\u00b0"
    assert without_pictures("Let`s Get Excited") == "Let's Get Excited"
    assert without_pictures("Carnaval \U0001f3a4 #shorts") == "Carnaval"
    assert without_pictures("The Chainsmokers - #Selfie") == \
        "The Chainsmokers - #Selfie"
    assert without_pictures("Mambo #5") == "Mambo #5"
    assert without_pictures("\U0001f34c") == "\U0001f34c"
    name = "\U0001f3b5Spot aan! - Kinderen voor Kinderen.mp4"
    want = ("Spot aan!", "Kinderen voor Kinderen")
    assert library.names_of(name) == want
    assert lyrics_fetch.clean_title(name[:-4]) == want
    assert song_tags.parse_name(name)["artist"] == want[0]


def test_the_figure_before_a_duet_line_is_no_letter() -> None:
    gap = np.zeros((26, 8), np.uint8)
    word = np.zeros((26, 30), np.uint8)
    word[6:20, :] = 8
    word[8:18, 2:28] = 7
    figure = np.zeros((26, 13), np.uint8)
    figure[1:25, :] = 13
    figure[2:24, 2:11] = 1
    stripe = np.ones((26, 1), np.uint8)
    line = np.hstack([figure, gap, word, gap, word, gap, word, gap, gap,
                      stripe])
    assert (cdg.fill(line, 0) == (line == 7)).all()
    # a word in colours of its own, no higher than the rest, stays
    other = np.where(word == 7, 3, np.where(word == 8, 4, 0))
    line = np.hstack([other[:, :20], gap, word, gap, word])
    assert cdg.fill(line, 0)[:, :20].any()


def test_one_that_looks_for_lyrics_per_location(tmp_path, monkeypatch) -> None:
    from modules import site_pace, work_queue

    monkeypatch.setitem(site_pace._STATE, "root", tmp_path)
    monkeypatch.setattr(site_pace.Seat, "held", 0)
    with site_pace.Seat() as mine:
        assert mine
        monkeypatch.setattr(site_pace, "_me", lambda: ("Other", "Other:1"))
        site_pace._SEEN.clear()
        assert not site_pace.seat_free(tmp_path)
        monkeypatch.setattr(site_pace.Seat, "held", 0)
        with site_pace.Seat() as other:
            assert not other
        queue = work_queue.Queue(tmp_path).ensure()
        queue.publish({"id": "a", "kind": "lyrics_fetch", "class": "lyrics",
                   "needs": [], "payload": {}})
        job, _newer = queue.claim("Other-cpu", "1")
        assert job is None
        monkeypatch.undo()
        monkeypatch.setitem(site_pace._STATE, "root", tmp_path)
        monkeypatch.setattr(site_pace.Seat, "held", 1)
    site_pace._SEEN.clear()
    assert site_pace.seat_free(tmp_path)          # kept for this computer
    assert queue.claim("Me-cpu", "1")[0]["id"] == "a"
    assert "places" not in site_pace.states()


def test_a_medley_is_the_songs_it_is_of() -> None:
    from modules import lyrics_by_words as by

    one = [f"first song line number {word}" for word in
           ("apple", "bread", "candle", "dragon", "engine")]
    two = [f"another tune goes {word} here" for word in
           ("silver", "golden", "copper", "marble", "velvet")]
    read = ["INTRO", *one[:4], "la la la", *two[1:5]]
    lines, names = by.compose(read, {"a - one": one, "a - two": two,
                                     "a - three": ["nothing of it"] * 5})
    assert names == ["a - one", "a - two"]
    assert lines == one[:4] + two[1:5]
    assert by.compose(["quite different words"] * 9, {"a - one": one}) == \
        ([], [])
    assert by.is_medley("ABBA Medley (Stars On 45)")
    assert not by.is_medley("The Time Of My Life")
    assert by.parts("(Medley) Waterloo+Dancing Queen+SOS!") == [
        "Waterloo", "Dancing Queen", "SOS!"]


def test_a_collection_is_no_singer() -> None:
    from modules import lyrics_by_words as by

    assert by.real_names("BANAAN", "Kinderliedjes") == \
        ("Kinderliedjes", "BANAAN")
    assert by.no_artist("Minidisco")
    assert not by.no_artist("Kinderen voor Kinderen")
    words = "one two three four five six seven eight nine ten eleven " \
        "twelve".split()
    assert by.fits(["one two three four five six", "seven eight nine ten"],
                   words)
    assert not by.fits(["twelve eleven ten", "nine"], words)
