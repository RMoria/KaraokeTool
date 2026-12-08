"""v1.0.125: letters that touch on a karaoke CD are not one letter; a word
short of the lyrics' word is no confirmed word (CDs and KaraFun videos);
C.9 checks the discs at 100 % again without moving them
(see tests/test_v10124.py)."""
import json
from pathlib import Path


def _table():
    from modules import cdg_glyphs

    table = cdg_glyphs.Table()
    for key, char, width in (("t", "t", 9), ("h", "h", 12), ("th", "t", 20),
                             ("e", "e", 10)):
        table.shapes[key] = f"16,{width},0,00"
        table.fixed[key] = char if key != "th" else ""
    table.fixed.pop("th")
    table.votes["th"] = __import__("collections").Counter({"t": 40})
    return table


def test_a_glyph_far_wider_than_its_letter_is_two_letters() -> None:
    from modules import cdg_glyphs

    table = _table()
    glyphs = []
    x = 0
    for key, width in [("t", 9), ("e", 10)] * 3 + [("th", 20), ("e", 10)] + \
            [("t", 9)] * 2:
        glyphs.append([key, x, x + width - 1, 1.0, 2.0])
        x += width + 1
    song = {"lines": [{"glyphs": glyphs}]}
    assert table.glyph_choice(["th", 0, 19, 1.0, 2.0])[0] == "t"
    assert cdg_glyphs.wide_glyphs(table, song) == {"th"}
    table._wide = {"th"}
    assert table.glyph_choice(["th", 0, 19, 1.0, 2.0]) == (None, [])
    table._wide = set()


def test_short_of() -> None:
    from modules import text_check

    assert text_check.short_of("dow", "down")
    assert text_check.short_of("litle", "little")
    assert text_check.short_of("te", "the")
    assert not text_check.short_of("goin", "going")
    assert not text_check.short_of("til", "till")
    assert not text_check.short_of("im", "i'm")
    assert not text_check.short_of("for", "fortunes")


def test_a_cd_word_short_of_the_lyrics_is_taken_or_open() -> None:
    from modules import cdg_survey

    def word(text, x0, x1, confirmed):
        return {"text": text, "x0": x0, "x1": x1, "exact": True,
                "confirmed": confirmed, "start": 1.0, "end": 2.0}

    words = [word("make", 0, 47, "lyrics"), word("love", 50, 97, "lyrics"),
             word("sing", 100, 147, "lyrics"), word("song", 150, 197,
                                                    "lyrics"),
             word("long", 200, 247, "lyrics"), word("dow", 250, 297,
                                                    "lexicon"),
             word("te", 300, 323, "discs")]
    song = {"lines": [{"words": words}]}
    found = cdg_survey.mark_short_words(
        song, ["make love sing song long down the"])
    assert words[5]["text"] == "down" and words[5]["confirmed"] == "lyrics"
    assert "confirmed" not in words[6] and words[6]["short_of"] == "the"
    assert found == {"short_taken": 1, "short_open": 1, "differs": 0,
                     "short_split": 0, "other_site": 0}


def test_a_video_word_only_a_word_list_knows_is_put_right() -> None:
    from modules import text_check

    groups = text_check.correct_words(
        "sit dow by the river".split(), ["sit down by the river"],
        {"sit", "dow", "by", "the", "river"})
    assert groups[1] == (1, 1, ["down"], "short")
    groups = text_check.correct_words(
        "sit by the river".split(), ["sit by the river"], {"sit"})
    assert all(how == "" for *_x, how in groups)


def test_c9_registers_and_moves_nothing(tmp_path, monkeypatch) -> None:
    from modules import cdg_recheck

    old = {"lines": [{"words": [{"text": "sit"}, {"text": "dow"}]}]}
    new = {"lines": [{"words": [{"text": "sit"}, {"text": "down"}]}]}
    assert cdg_recheck.changes(old, new) == [("dow", "down")]
    # v1.0.158: what is still complete stays; what is not goes back to
    # be checked (tests/test_v10158.py)
    source = Path(cdg_recheck.__file__).read_text(encoding="utf-8")
    assert "move_complete(" not in source


def test_a_pass_withdraws_only_its_own_rounds(tmp_path) -> None:
    from modules import cdg_survey, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    for name, slug in (("a", "c3"), ("b", "c9")):
        (queue.jobs / f"{name}.json").write_text(json.dumps(
            {"id": name, "kind": cdg_survey.FINISH_KIND, "payload": {
                "folder": f"files/cdg_finish/{slug}/x/{name}"}}))
    base = queue.files / "cdg_finish" / "c9"
    base.mkdir(parents=True)
    assert cdg_survey.withdraw_finish_rounds(queue, base) == 1
    assert (queue.jobs / "a.json").exists()
