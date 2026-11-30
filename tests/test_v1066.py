"""v1.0.66: duets (who sings what), the CD+G reader, C.1 and one mixed
lane for helpers with a card."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from modules import cdg, cdg_truth, karaoke_text, video
from modules.timing import Syllable, TimedLine

ROOT = Path(__file__).resolve().parents[1]


# -- helpers: one mixed lane -------------------------------------------------

def _helper():
    spec = importlib.util.spec_from_file_location(
        "kt_helper_v1066", ROOT / "tools" / "helper.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_working_card_always_gets_one_mixed_lane() -> None:
    helper = _helper()
    for big in (True, False):
        assert helper.choose_lanes("auto", True, big_enough=big) == \
            [helper.MIXED]
    assert helper.choose_lanes("gpu,cpu", True) == [helper.MIXED]
    assert helper.choose_lanes("cpu,gpu", True) == [helper.MIXED]
    assert helper.choose_lanes("gpu,cpu", False) == ["cpu"]
    assert helper.choose_lanes("auto", False) == ["cpu"]


# -- the karaoke text: who sings --------------------------------------------

def _text(tmp_path, body: str) -> Path:
    path = tmp_path / karaoke_text.FILENAME
    path.write_text(body, encoding="utf-8")
    return path


def test_singer_tags_hold_for_the_lines_that_follow(tmp_path) -> None:
    path = _text(tmp_path, "[A=Bryn]\n[B=Nessa]\n[A]\none\ntwo\n\n"
                 "[B] three\nfour\n[all]\nfive\n[-]\nsix\n[A+B] seven\n")
    lines = karaoke_text.parse_lines(path)
    assert [line.text for line in lines] == [
        "one", "two", "three", "four", "five", "six", "seven"]
    assert [line.singer for line in lines] == [
        "A", "A", "B", "A", "AB", "", "AB"]
    found = karaoke_text.singers(path)
    assert found["names"] == {"A": "Bryn", "B": "Nessa"}
    assert found["lines"][0] == [0, "A"] and [5, ""] not in found["lines"]


def test_a_text_without_singers_is_no_duet(tmp_path) -> None:
    path = _text(tmp_path, "one\n[crowd]two[/crowd]\n[bg]three[/bg]\n")
    assert karaoke_text.singers(path) is None
    assert all(line.singer == "" for line in karaoke_text.parse_lines(path))


def test_lower_case_brackets_stay_text(tmp_path) -> None:
    path = _text(tmp_path, "[x] one\n[a] two\n")
    assert [line.text for line in karaoke_text.parse_lines(path)] == \
        ["[x] one", "[a] two"]


def test_singer_label() -> None:
    assert karaoke_text.singer_label("AB") == "A+B"
    assert karaoke_text.singer_label("A") == "A"


# -- the render --------------------------------------------------------------

def _line(index: int, text: str, start: float, singer: str = "") -> TimedLine:
    pieces = []
    moment = start
    for number, word in enumerate(text.split()):
        pieces.append(Syllable(text=(" " if number else "") + word,
                               start=moment, end=moment + 0.5))
        moment += 0.5
    return TimedLine(index=index, text=text, crowd=False,
                     syllables=tuple(pieces), singer=singer)


def _scene(singers: bool):
    lines = [_line(0, "one two three", 10.0, "A" if singers else ""),
             _line(1, "four five six", 13.0, "B" if singers else ""),
             _line(2, "seven eight", 16.0, "AB" if singers else "")]
    palette = video._DEFAULT_COLORS
    if singers:
        palette = video._singer_palette(
            palette, {"names": {"A": "Bryn", "B": "Nessa"}}, lines)
    font = video._load_font("", 40)
    small = video._load_font("", 24)
    return lines, palette, font, small


def _calls(moment, lines, palette, font, small):
    from PIL import Image

    logo = Image.new("RGBA", (10, 10), (0, 0, 0, 0))
    return video._frame_key(moment, lines, 5.0, 40.0, 1280, 720, font,
                            small, logo, "Title", palette, "Credit", small,
                            None)


def test_a_waiting_duet_line_has_its_singers_colour_and_badge() -> None:
    lines, palette, font, small = _scene(True)
    calls = _calls(10.2, lines, palette, font, small)
    texts = [call for call in calls if call[0] == "text"]
    blue = video.singer_colour("A")
    pink = video.singer_colour("B")
    gold = video.singer_colour("AB")
    assert ("A" in {call[3] for call in texts if call[5] == blue})
    assert any(call[3] == "B" and call[5] == pink for call in texts)
    assert any(call[3] == "A+B" and call[5] == gold for call in texts)
    assert any(call[3] == "four" and call[5] == pink for call in texts)
    # Once sung, no badge and the ordinary grey.
    later = [call for call in _calls(15.0, lines, palette, font, small)
             if call[0] == "text"]
    assert not any(call[3] == "A" for call in later)


def test_without_singers_nothing_changes() -> None:
    lines, palette, font, small = _scene(False)
    texts = [call for call in _calls(10.2, lines, palette, font, small)
             if call[0] == "text"]
    assert not any(call[3] in ("A", "B", "A+B") for call in texts)
    assert "singer" not in palette and "legend" not in palette


def test_the_intro_shows_the_legend() -> None:
    lines, palette, font, small = _scene(True)
    texts = [call[3] for call in _calls(1.0, lines, palette, font, small)
             if call[0] == "text"]
    assert "A Bryn" in texts and "B Nessa" in texts
    assert any(text.startswith("A+B ") for text in texts)
    outro = [call[3] for call in _calls(41.0, lines, palette, font, small)
             if call[0] == "text"]
    assert "A Bryn" not in outro


def test_singer_colours_are_not_the_render_colours() -> None:
    taken = {video._GREEN, video._GREY, video._RED, video._WHITE}
    for code in ("A", "B", "C", "AB"):
        assert video.singer_colour(code) not in taken


# -- the CD+G reader ---------------------------------------------------------

def _packet(instruction: int, data: list[int]) -> bytes:
    body = bytes([0x09, instruction, 0, 0]) + bytes(
        (list(data) + [0] * 16)[:16]) + bytes(4)
    return body


def _palette_packet(colours: dict[int, tuple[int, int, int]]) -> bytes:
    data = []
    for k in range(8):
        r, g, b = colours.get(k, (0, 0, 0))
        data += [((r & 15) << 2) | ((g >> 2) & 3), ((g & 3) << 4) | (b & 15)]
    return _packet(30, data)


def _tile(instruction: int, colour0: int, colour1: int, row: int, col: int,
          rows: list[int]) -> bytes:
    return _packet(instruction, [colour0, colour1, row, col] + rows)


def _empty() -> bytes:
    return bytes(24)


def _song(seconds_lit: list[float], waiting: int = 2) -> bytes:
    """A screen with one line of ``len(seconds_lit)`` tiles drawn in
    colour ``waiting``, lit one tile per moment by an XOR to colour 3."""
    packets = [_palette_packet({0: (0, 0, 0), 1: (15, 15, 15),
                                2: (0, 15, 15), 3: (15, 0, 15),
                                4: (15, 15, 0), 6: (15, 15, 0)}),
               _packet(1, [0])]
    letter = [0b011110] * 12
    for col, _moment in enumerate(seconds_lit):
        packets.append(_tile(6, 0, waiting, 8, 5 + col, letter))
    stream = b"".join(packets)
    for col, moment in enumerate(seconds_lit):
        target = int(moment * cdg.RATE)
        while len(stream) // 24 < target:
            stream += _empty()
        stream += _tile(38, 0, waiting ^ 3, 8, 5 + col, letter)
    return stream


def test_a_wipe_gives_every_column_its_moment() -> None:
    moments = [1.0 + 0.2 * n for n in range(8)]
    reading = cdg.read(_song(moments))
    assert len(reading.lines) == 1
    line = reading.lines[0]
    assert line.start == pytest.approx(1.0, abs=0.01)
    assert line.end == pytest.approx(moments[-1], abs=0.01)
    assert line.columns[(5 + 3) * 6 + 2] == pytest.approx(moments[3],
                                                          abs=0.01)
    assert cdg.waiting_colour(line) == (0, 255, 255)


def test_drawing_with_xor_on_an_empty_screen_is_not_singing() -> None:
    stream = _palette_packet({1: (15, 15, 15)}) + _packet(1, [0])
    for col in range(10):
        stream += _tile(38, 0, 1, 4, col, [0b111111] * 12)
    assert cdg.read(stream).lines == []


def test_word_boxes_split_on_wide_gaps() -> None:
    import numpy as np

    mask = np.zeros((12, 60), bool)
    mask[:, 2:8] = True
    mask[:, 9:14] = True           # a letter gap of one column
    mask[:, 20:30] = True          # a word gap of six
    assert cdg.word_boxes(mask) == [(2, 14), (20, 30)]
    assert cdg.spread_words("one two", [(2, 14), (20, 30)], 90.0) == [
        ("one", 2, 14, 90.0), ("two", 20, 30, 90.0)]
    spread = cdg.spread_words("one two three", [(0, 30)], 90.0)
    assert [word for word, *_rest in spread] == ["one", "two", "three"]
    assert spread[0][1] == 0 and spread[-1][2] <= 30


def test_singer_codes_follow_the_legend() -> None:
    cyan, yellow, red, white = ((0, 255, 255), (255, 255, 0), (255, 0, 0),
                                (255, 255, 255))
    lines = [yellow, cyan, white, red, white, cyan]
    named = [(cyan, "BRYN"), (yellow, "NESSA"), (red, "TOM"),
             (white, "TOGETHER")]
    codes, names = cdg.singer_codes(lines, named)
    assert codes == {cyan: "A", yellow: "B", red: "C", white: "ABC"}
    assert names == {"A": "Bryn", "B": "Nessa", "C": "Tom",
                     "ABC": "Together"}
    # Without a legend: letters in the order of the song.
    codes, names = cdg.singer_codes(lines, [])
    assert codes[yellow] == "A" and codes[cyan] == "B" and names == {}
    # One colour: no duet.
    assert cdg.singer_codes([cyan, cyan, None], []) == ({}, {})


def test_together_words() -> None:
    assert cdg.is_together("TOGETHER")
    assert cdg.is_together("Both")
    assert cdg.is_together("samen")
    assert not cdg.is_together("Bryn")


def test_the_lyrics_correct_the_spelling_not_the_times() -> None:
    song = {"lines": [{"words": [
        {"text": "Helo", "start": 1.0, "end": 1.2, "conf": 50.0},
        {"text": "wor1d", "start": 1.5, "end": 1.7, "conf": 40.0},
        {"text": "again", "start": 2.0, "end": 2.2, "conf": 90.0}]}]}
    assert cdg.correct(song, "Hello world again") == 2
    words = song["lines"][0]["words"]
    assert [w["text"] for w in words] == ["Hello", "world", "again"]
    assert [w["start"] for w in words] == [1.0, 1.5, 2.0]


def test_timed_lines_and_the_singers_option() -> None:
    song = {"singers": {"A": "Bryn"}, "lines": [
        {"start": 1.0, "end": 2.0, "singer": "A", "words": [
            {"text": "one", "start": 1.0, "end": 1.4, "conf": 90},
            {"text": "two", "start": 1.5, "end": 2.0, "conf": 90}]},
        {"start": 3.0, "end": 3.5, "singer": "", "words": []},
        {"start": 4.0, "end": 4.5, "singer": "B", "words": [
            {"text": "three", "start": 4.0, "end": 4.5, "conf": 90}]}]}
    lines = cdg.timed_lines(song)
    assert [line.text for line in lines] == ["one two", "three"]
    assert [p.text for p in lines[0].syllables] == ["one", " two"]
    assert lines[0].syllables[0].end <= lines[0].syllables[1].start
    assert cdg.singers_option(song, lines) == {
        "names": {"A": "Bryn"}, "lines": [[0, "A"], [1, "B"]]}


def test_no_text_reader_is_a_clear_error(monkeypatch) -> None:
    import numpy as np

    monkeypatch.setattr(cdg, "reader", lambda: None)
    with pytest.raises(cdg.CdgError):
        cdg.ocr(np.zeros((12, 12), bool))


# -- C.1 --------------------------------------------------------------------

def test_disc_names() -> None:
    assert cdg_truth.disc_names(Path("SF022-08 - Fleetwood Mac - Go Your "
                                     "Own Way.cdg")) == \
        ("Fleetwood Mac", "Go Your Own Way")


def test_the_disc_map_follows_a_drifting_band() -> None:
    from modules.video_on_original import Fit

    fit = Fit(1.0, 2.0, 10, 10)
    pairs = [(x, x + 2.0 + (0.4 if x > 100 else 0.0))
             for x in range(0, 200, 5)]
    laid = cdg_truth.DiscMap(fit, pairs)
    assert laid(50.0) == pytest.approx(52.0, abs=0.01)
    assert laid(150.0) == pytest.approx(152.4, abs=0.01)


def test_words_pair_with_the_nearest_repeat_only() -> None:
    truth = [{"text": "la la", "start": 10.0,
              "words": [["la", 10.0], ["la", 10.5]]},
             {"text": "go home", "start": 20.0,
              "words": [["go", 20.0], ["home", 20.4]]},
             {"text": "la la", "start": 60.0,
              "words": [["la", 60.0], ["la", 60.5]]}]
    made = [{"text": "la la", "start": 10.1,
             "words": [["la", 10.1], ["la", 10.7]]},
            {"text": "go home", "start": 20.5,
             "words": [["go", 20.5], ["home", 20.6]]},
            {"text": "la la", "start": 60.2, "words": []}]
    found = cdg_truth.measure(truth, made)
    assert found["lines"]["count"] == 3
    assert found["lines"]["median"] == pytest.approx(0.2, abs=0.01)
    assert found["words"]["count"] == 5


def test_c1_is_an_experiment() -> None:
    from modules import experiments

    assert "C.1" in [action.code for action in experiments.actions()]


def test_e7_rounds_give_word_starts() -> None:
    from modules.video_on_original import word_starts

    line = TimedLine(index=0, text="hello world", crowd=False, syllables=(
        Syllable(text="hel", start=1.0, end=1.2),
        Syllable(text="lo", start=1.2, end=1.4),
        Syllable(text=" world", start=1.5, end=2.0),
        Syllable(text=" ooh", start=1.6, end=1.8, bg=True)))
    assert word_starts(line) == [["hello", 1.0], ["world", 1.5]]


def test_cdg_video_names() -> None:
    sys.path.insert(0, str(ROOT))
    from tools import cdg_video

    assert cdg_video.names_from(Path(
        "SF278-16 - Comic Relief - Islands In The Stream.cdg")) == \
        ("Comic Relief", "Islands In The Stream")


def test_a_lone_bar_is_the_capital_i() -> None:
    import numpy as np

    found = cdg.ocr(np.zeros((12, 12), bool), read_band=lambda mask: [
        ("|", 0, 2, 50.0), ("was", 4, 9, 90.0), ("|'m", 10, 12, 60.0)])
    assert [word for word, *_rest in found] == ["I", "was", "I'm"]


# -- backgrounds without a song ----------------------------------------------

def _context(tmp_path, song=""):
    from modules import pipeline
    from modules.config import default_config
    from modules.filesystem import (ProjectPaths, ProjectStore,
                                    ensure_directories)

    paths = ProjectPaths(root=tmp_path, song=song)
    ensure_directories(paths)
    return pipeline.AppContext(paths=paths, config=default_config(),
                               store=ProjectStore(paths.project_file))


def _picture(path: Path, colour=(10, 20, 30)) -> Path:
    from PIL import Image

    Image.new("RGB", (32, 18), colour).save(path)
    return path


def test_backgrounds_go_into_the_store_without_a_song(tmp_path) -> None:
    from modules import pipeline

    context = _context(tmp_path)
    one = _picture(tmp_path / "one.png")
    two = _picture(tmp_path / "two.png", (200, 30, 40))
    assert pipeline.add_backgrounds(context, [one, two]) == (2, 0)
    assert pipeline.add_backgrounds(context, [one]) == (0, 1)
    assert len(pipeline.stored_backgrounds(context)) == 2
    # nothing landed in the shared input folder (B445)
    assert not list(context.paths.input_dir.glob("background*"))
    with pytest.raises(pipeline.PipelineError):
        pipeline.apply_background(context,
                                  pipeline.stored_backgrounds(context)[0])


# -- C.2/C.3: the discs read and compared --------------------------------------

def _w(text, start, conf=95.0):
    return {"text": text, "start": start, "end": start + 0.3, "conf": conf}


def _cd_song():
    lines = [["hello", "darkness", "my", "old", "friend"],
             ["i've", "come", "to", "talk", "with", "you", "again"],
             ["la", "la", "chorus", "line", "here"],
             ["hello", "darkness", "my", "old", "friend"],      # repeat
             ["yeah", "yeah", "oh", "baby", "whoa"],            # outro
             ["i've", "corne", "to", "ta1k", "with", "you", "again"]]
    song = {"singers": {"A": "Bryn", "B": "Nessa"}, "lines": []}
    for number, words in enumerate(lines):
        song["lines"].append({
            "start": number * 3.0, "end": number * 3.0 + 2,
            "singer": "A" if number < 3 else "B",
            "words": [_w(word, number * 3.0 + k * 0.4,
                         60.0 if word in ("corne", "ta1k") else 95.0)
                      for k, word in enumerate(words)]})
    return song


REFERENCE = ["Hello darkness, my old friend",
             "I've come to talk with you again (x2)",
             "La la chorus line here",
             "A line the disc never shows at all"]


def test_repeats_and_outros_are_no_faults() -> None:
    from modules import cdg_text

    song = _cd_song()
    numbers = cdg_text.compare(song, REFERENCE)
    statuses = [line["status"] for line in song["lines"]]
    assert statuses[:4] == ["match", "match", "match", "repeat"]
    assert statuses[4] == "extra"
    assert statuses[5] in ("repeat", "close")
    assert numbers["missing"] == 1 and numbers["reference_lines"] == 4
    assert numbers["extra"] == 1
    # the spelling of the lyrics, the times of the disc
    first = song["lines"][0]["words"]
    assert [w["text"] for w in first][:2] == ["Hello", "darkness,"]
    assert first[0]["read"] == "hello" and first[0]["start"] == 0.0


def test_without_lyrics_nothing_is_judged() -> None:
    from modules import cdg_text

    song = _cd_song()
    numbers = cdg_text.compare(song, None)
    assert numbers["status"] == "no_reference"
    assert all(line["status"] == "unchecked" for line in song["lines"])


def test_the_text_is_kept_and_the_owners_own_wins(tmp_path) -> None:
    from modules import cdg_text

    disc = tmp_path / "SF001-01 - A - B.cdg"
    disc.write_bytes(b"x" * 48)
    song = _cd_song()
    numbers = cdg_text.compare(song, REFERENCE)
    assert cdg_text.save(tmp_path, disc, song, numbers, "1:test",
                         "A", "B") == "written"
    kept = cdg_text.load(tmp_path, disc, "1:test")
    assert kept["compare"]["lines"] == 6
    assert cdg_text.load(tmp_path, disc, "2:test") is None
    _json, text = cdg_text.paths(tmp_path, disc)
    parsed = karaoke_text.parse_lines(text)
    assert [line.singer for line in parsed][:3] == ["A", "A", "A"]
    assert parsed[3].singer == "B"
    assert karaoke_text.singers(text)["names"] == {"A": "Bryn",
                                                   "B": "Nessa"}
    text.write_text("my own\n", encoding="utf-8")
    assert cdg_text.save(tmp_path, disc, song, numbers, "1:test",
                         "A", "B") == "own"
    assert text.read_text(encoding="utf-8") == "my own\n"
    disc.write_bytes(b"y" * 50)                     # another disc now
    assert cdg_text.load(tmp_path, disc) is None


def test_the_overview_is_for_excel(tmp_path) -> None:
    from modules import cdg_text

    target = cdg_text.write_overview(tmp_path, [{"file": "a.cdg",
                                                 "match_share": 91.0}])
    data = target.read_bytes()
    assert data.startswith(b"\xef\xbb\xbf")
    assert b"file;artist;title" in data


def test_duets_and_disc_numbers_are_told() -> None:
    from modules import cdg_survey

    assert cdg_survey.is_duet(Path("SF1 - Elton John & Kiki Dee - T.cdg"))
    assert not cdg_survey.is_duet(Path("SF1 - ABBA - Dancing Queen.cdg"))
    assert cdg_survey.disc_number(Path("SF104-12 - ABBA - X.cdg")) == 104


def test_the_report_has_numbers_and_names_only(tmp_path) -> None:
    from modules import cdg_survey

    rows = [{"file": "SF001-01 - A - B.cdg", "reference": True,
             "match_share": 96.0, "lines": 10, "match": 8, "repeat": 2,
             "words": 50, "number": 1},
            {"file": "SF200-01 - C - D.cdg", "reference": True,
             "match_share": 70.0, "lines": 10, "number": 200, "duet": "yes"},
            {"file": "SF300-01 - E - F.cdg", "status": "no_reference",
             "number": 300},
            {"file": "SF301-01 - G - H.cdg", "status": "not_read",
             "why": "no reader"}]
    text = cdg_survey.report_text("C.3", rows, tmp_path / "overview.csv")
    assert "SF200-01" in text and "C.3" in text
    assert cdg_survey.spread(rows) == {95: 1, 90: 0, 80: 0, 60: 1, 0: 0}


def test_a_round_reads_one_disc(tmp_path, monkeypatch) -> None:
    from types import SimpleNamespace

    from modules import cdg_survey, queue_jobs

    disc = tmp_path / "files" / "cdg" / "x" / "disc.cdg"
    disc.parent.mkdir(parents=True)
    disc.write_bytes(_song([1.0 + 0.2 * n for n in range(8)]))

    def fake():
        def read_band(mask):
            return [("word", 0, 300, 90.0)]
        read_band.name = "fake"
        return read_band

    monkeypatch.setattr(cdg, "reader", fake)
    queue = SimpleNamespace(root=tmp_path)
    answer = cdg_survey.run_round(
        {"id": "x", "payload": {"cdg": "files/cdg/x/disc.cdg"}}, queue,
        lambda: False)
    assert answer["song"]["lines"][0]["words"][0]["text"] == "word"
    assert answer["song"]["reader"] == f"{cdg.READER_VERSION}:fake"
    assert queue_jobs.handlers()[cdg_survey.JOB_KIND] is \
        cdg_survey.run_round


# -- the own round at the end of the running bar --------------------------------

def test_round_progress() -> None:
    from modules import work_queue

    status = {"state": "working", "job": "Song (jam)", "since": 1000.0,
              "until": 1600.0}
    found = work_queue.round_progress(status, now=1300.0)
    assert found["share"] == 50 and found["left_s"] == 300.0
    late = work_queue.round_progress(status, now=1900.0)
    assert late["share"] is None and late["over_s"] == 300.0
    unknown = work_queue.round_progress(dict(status, until=None), 1300.0)
    assert unknown["share"] is None and unknown["elapsed_s"] == 300.0
    assert work_queue.round_progress({"state": "waiting"}, 1.0) is None
    assert work_queue.round_progress(None) is None


def test_own_round_text() -> None:
    from modules import gui

    own = "LAPTOP-own"
    statuses = [{"worker": own, "state": "working", "job": "Song",
                 "since": 1000.0, "until": 1600.0},
                {"worker": "PAV-mixed", "state": "working", "job": "X",
                 "since": 900.0, "until": 2000.0}]
    text = gui.own_round_text(statuses, own, now=1300.0)
    assert "50%" in text and "5" in text and "Song" in text
    assert "+5" in gui.own_round_text(statuses, own, now=1900.0)
    helper_only = gui.own_round_text(statuses[1:], own, now=1300.0)
    assert helper_only and "Song" not in helper_only
    assert gui.own_round_text([], own, now=1.0) == ""


# -- v1.0.67: stop the program and every helper -------------------------------

def test_the_owners_command_reaches_the_helpers(tmp_path) -> None:
    import os

    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    assert queue.helpers_command(0.0) is None
    queue.tell_helpers("finish")
    found = queue.helpers_command(0.0)
    assert found["command"] == "finish"
    path = queue.root / work_queue.HELPERS_COMMAND
    os.utime(path, (1000.0, 1000.0))
    assert queue.helpers_command(2000.0) is None   # before this helper
    queue.tell_helpers("")
    assert queue.helpers_command(0.0)["command"] == ""


def test_a_helper_does_what_the_owner_asks(tmp_path) -> None:
    from modules import stop_before

    helper = _helper()
    said = []

    def say(key, values):
        said.append(key)

    applied: dict = {}
    helper.apply_command({"command": "finish", "at": 1}, tmp_path, applied,
                         say)
    assert (tmp_path / helper.FINISH_FLAG).exists()
    helper.apply_command({"command": "finish", "at": 1}, tmp_path, applied,
                         say)
    assert said == ["helper_owner_finish"]          # once per command
    helper.apply_command({"command": "", "at": 2}, tmp_path, applied, say)
    assert not (tmp_path / helper.FINISH_FLAG).exists()
    helper.apply_command({"command": "before", "moment": 5000.0, "at": 3},
                         tmp_path, applied, say)
    assert stop_before.read(tmp_path) == 5000.0
    helper.apply_command({"command": "", "at": 4}, tmp_path, applied, say)
    assert stop_before.read(tmp_path) is None
    helper.apply_command({"command": "stop", "at": 5}, tmp_path, applied,
                         say)
    assert (tmp_path / helper.STOP_FLAG).exists()
    helper.apply_command(None, tmp_path, applied, say)


def test_the_window_has_both_rows_of_buttons() -> None:
    import inspect

    from modules import gui
    from modules.translations import t

    source = inspect.getsource(gui.MainWindow)
    for key in ("buttons_program", "buttons_everyone", "all_stop",
                "all_finish", "all_before"):
        assert f't("{key}")' in source, key
        assert t(key) != key
