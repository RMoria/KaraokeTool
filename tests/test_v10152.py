"""v1.0.152: PARSeq the standard reader of the CDs with rapid as the
second meter, Windows' reader gone, C.10 (the discs at 100 % read again
with PARSeq), twin answers counted, and the glyph table learning from the
reviewers' answers (see tests/test_v10151.py)."""
import inspect
import json
from collections import Counter
from pathlib import Path

import numpy as np

from modules import cdg
from modules import open_words as ow

ROOT = Path(__file__).resolve().parents[1]


def _band(words):
    return lambda mask: list(words)


def test_parseq_first_and_rapid_as_the_second_meter() -> None:
    both = cdg._Both(_band([("love", 0, 10, 98.0), ("you", 14, 24, 97.0)]),
                     _band([("love", 0, 10, 95.0), ("yau", 14, 24, 99.0)]))
    assert both(np.zeros((4, 30), dtype=bool)) == [
        ("love", 0, 10, 95.0), ("you", 14, 24, cdg.DISAGREE_CONF)]

    def broken(mask):
        raise RuntimeError("no")
    assert cdg._Both(_band([("a", 0, 3, 90.0)]), broken)(None) == \
        [("a", 0, 3, 90.0)]


def test_the_reader_prefers_parseq_with_rapid(monkeypatch) -> None:
    assert "default_ocr()" in inspect.getsource(cdg._Rapid.__init__)

    class Fake:
        def __call__(self, mask):
            return []
    monkeypatch.setattr(cdg, "_Rapid", Fake)
    monkeypatch.setattr(cdg, "_Parseq", Fake)
    monkeypatch.setattr(cdg, "has_parseq", lambda: True)
    assert cdg.reader().name == "parseq+rapidocr"
    monkeypatch.setattr(cdg, "has_parseq", lambda: False)
    assert cdg.reader().name == "rapidocr"


def test_windows_reader_is_gone() -> None:
    from modules import ocr_together as ot

    assert "winocr" not in ot.ENGINES
    for name in ("helper/install_helper.bat", "KaraokeToolGUI.bat"):
        text = (ROOT / name).read_text(encoding="cp1252")
        assert "pip install winocr" not in text
        assert "pip uninstall -y winocr" in text


# -- C.10 -------------------------------------------------------------------------------------

def _song():
    return {"lines": [{"start": 1.0, "words": [
        {"text": "I", "x0": 10, "x1": 12}, {"text": "love", "x0": 20,
                                            "x1": 40},
        {"text": "you", "x0": 50, "x1": 70}, {"text": "so", "x0": 80,
                                              "x1": 90}]}]}


def test_c10_judges_every_word_against_both_readers() -> None:
    from modules import cdg_parseq_check as c10

    song = _song()
    ids = [w["id"] for w in c10.words_of(song)]
    read = {ids[0]: {"parseq": "I", "rapid1": "I"},
            ids[1]: {"parseq": "love", "rapid1": "lowe"},
            ids[2]: {"parseq": "yau", "rapid1": "yau"},
            ids[3]: {"parseq": "sa", "rapid1": "su"}}
    row, doubts = c10.judge(song, read)
    assert row == {"words": 4, "both_right": 1, "parseq_right": 1,
                   "rapid_right": 0, "neither": 2, "neither_alike": 1}
    assert [d["alike"] for d in doubts] == [True, False]
    assert "c10_title" not in c10.report_text(
        {"a.cdg": dict(row, file="a.cdg")}, {"a": 2}, 0)


def test_c10_is_a_test_with_its_rounds_on_parseq() -> None:
    from modules import cdg_parseq_check as c10
    from modules import experiments, queue_jobs

    codes = [a.code for a in experiments.actions()]
    assert codes[codes.index("C.9") + 1] == "C.10"
    assert queue_jobs.handlers()[c10.JOB_KIND] is c10.run_round
    assert '"needs": ["ocr", "parseq"]' in inspect.getsource(c10.run)


def test_twin_discs_with_another_answer() -> None:
    from modules import counterpart_check as cc

    index = {cc.FULL: {}, cc.TITLE: {}}
    full, title = cc._names("A - Song")
    index[cc.FULL][full] = [("A - Song (with vocals)", "cd",
                             [["i", "lowe", "you"]]),
                            ("A - Song (2)", "cd", [["i", "love", "you"]])]
    index[cc.TITLE][title] = list(index[cc.FULL][full])
    found = cc.twin_conflicts([("A - Song", ["i", "lowe", "you"], 1, "love",
                                "lowe")], index)
    assert found == {"A - Song (with vocals)": 1}


# -- the glyph table learns from the answers ----------------------------------------------------

def test_the_answers_vote_once_per_word() -> None:
    from modules import cdg_glyphs

    glyphs = [["k1", 10, 15], ["k2", 18, 23]]
    song = {"lines": [{"start": 1.0, "glyphs": glyphs, "words": [
        {"text": "on", "x0": 10, "x1": 23, "confirmed": "task"}]}],
        "shapes": {}}
    table = cdg_glyphs.Table()
    assert table.learn_answers("d", song) == 2
    assert table.learn_answers("d", song) == 0           # once
    assert table.votes["k1"] == Counter({"o": cdg_glyphs.LYRICS_WEIGHT})
    song["lines"][0]["words"][0]["confirmed"] = "lyrics"
    assert cdg_glyphs.Table().learn_answers("d", song) == 0


def test_what_the_answers_taught_is_kept(tmp_path) -> None:
    from modules import cdg_glyphs, cdg_survey

    table = cdg_glyphs.Table()
    table.answered["d"] = ["1.00:10"]
    table.save(tmp_path / "glyphs.json")
    again = cdg_glyphs.Table.load(tmp_path / "glyphs.json")
    assert again.answered == {"d": ["1.00:10"]}
    assert "table.learn_answers(disc.name, song)" in inspect.getsource(
        cdg_survey.learn)
    assert json.loads((tmp_path / "glyphs.json").read_text())["answered"]
    assert ow.cd_word_id({"start": 1.0}, {"x0": 10}) == "1.00:10"
