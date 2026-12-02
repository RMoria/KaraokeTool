"""v1.0.200: the KaraFun letters as a reader - drawn within the height of
their line (size and case kept), a table per font size, words by their
gaps, sure or not, measured by K.6 before they read for K.1."""
import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from modules import karafun_glyphs as kg

FONT = Path(__file__).resolve().parents[1] / "assets" / "fonts" / \
    "DejaVuSans-Bold.ttf"
LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"


def strip(text: str, size: int = 28) -> np.ndarray:
    """``text`` drawn white on black as KaraFun shows a line: every letter
    apart, a wider gap between the words."""
    font = ImageFont.truetype(str(FONT), size)
    width = 12 + sum(int(font.getlength(ch)) + (size if ch == " " else 4)
                     for ch in text)
    picture = Image.new("RGB", (width, size * 2), (0, 0, 0))
    draw = ImageDraw.Draw(picture)
    x = 6
    for ch in text:
        if ch == " ":
            x += size
            continue
        draw.text((x, size // 3), ch, font=font, fill=(255, 255, 255))
        x += int(font.getlength(ch)) + 4
    return np.array(picture)


def taught(tmp_path, size: int = 28, times: int = None) -> dict:
    times = times or kg.ENOUGH
    for _ in range(times):
        for start in range(0, len(LETTERS), 13):
            word = LETTERS[start:start + 13]
            cut = kg.samples(strip(word, size), word)
            assert cut is not None, word
            kg.learn(tmp_path, cut)
    return kg.load(tmp_path)


def test_letters_keep_their_size_and_case(tmp_path) -> None:
    band = strip("oO pP")
    cut = kg.samples(band, "oO pP")
    assert [item[1] for item in cut] == ["o", "O", "p", "P"]
    # o is lower than O; p goes below the foot of the line, P does not
    assert cut[0][3] < cut[1][3]
    assert cut[2][4] > 0.1 > abs(cut[3][4])
    usual, _foot, _where = kg.places(band, kg.segments(band))
    assert cut[0][0] == kg.font_of(usual)


def test_a_taught_font_reads_words_and_says_when_it_is_sure(tmp_path) -> None:
    table = taught(tmp_path)
    assert kg.fonts(table) == 1
    words = kg.read(table, strip("Hello World"))
    assert [word for word, _sure in words] == ["Hello", "World"]
    assert all(sure for _word, sure in words)
    assert kg.check_line(table, strip("Hello World"), "Hello World") == [2, 2]
    # another size is another font: not read with this one
    assert kg.read(table, strip("Hello", 56)) is None


def test_a_strange_shape_is_not_sure(tmp_path) -> None:
    table = taught(tmp_path)
    band = strip("abc")
    # the letters smeared: every piece a block
    for a, b in kg.segments(band):
        band[10:40, a:b] = 255
    found = kg.read(table, band)
    assert found is None or not all(sure for _w, sure in found)


def test_the_table_reads_for_k1_only_once_it_proved_itself(tmp_path) -> None:
    table = taught(tmp_path)
    assert not kg.trusted(table)
    kg.measure(tmp_path, [[kg.TRUSTED_WORDS - 1, kg.TRUSTED_WORDS]])
    assert kg.trusted(kg.load(tmp_path))
    kg.measure(tmp_path, [[0, 100]])                 # wrong too often now
    assert not kg.trusted(kg.load(tmp_path))
    # the measure is no font, and old samples (without font) are left out
    assert kg.learn(tmp_path, [["a", "00" * 20]]) == 0
    assert kg.fonts(kg.load(tmp_path)) == 1


def test_k6_sends_the_letters_measures_them_and_a_trusted_table_reads(
        tmp_path) -> None:
    import inspect

    from modules import video_parseq_check as k6

    source = inspect.getsource(k6.run_round)
    assert "karafun_glyphs.check_line(" in source
    assert "if trust:" in source and "glyph_read" in source
    run = inspect.getsource(k6.run)
    assert "karafun_glyphs.measure(glyph_place, checks)" in run
    assert '"glyphs": glyph_copy.relative_to(' in run


@pytest.mark.parametrize("glyphs, expected", [
    ([], ["far", "there"]), (["away"], ["away", "far", "there"])])
def test_the_letters_count_as_a_reader_for_k1(tmp_path, glyphs,
                                              expected) -> None:
    from modules import karafun_check, work_queue
    from modules import video_parseq_check as k6

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    lines = [{"appear": 30.0, "words": [{"text": "far"}, {"text": "away"},
                                        {"text": "there"}]}]
    k6.keep_readers(queue, "karafun/x.mp4", lines, {"0": {
        k6.FIRST: ["far awy there"], k6.SECOND: ["far awey there"],
        "glyph_read": glyphs}})
    found = karafun_check.kept_readers(queue, "karafun/x.mp4")
    assert found["30.0"] == expected
    assert json.dumps(found)


def test_letters_drawn_alike_go_by_the_letter_before(tmp_path) -> None:
    table = taught(tmp_path)
    # l and I are the same picture in this font
    assert kg.read(table, strip("all")) == [("all", True)]
    word, sure = kg.read(table, strip("lo"))[0]
    assert not sure                     # l or I at the start: not sure
