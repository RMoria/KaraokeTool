"""v1.0.150: E.13 with PARSeq and Windows' own reader, E.14 (the same song
at 100 % as the truth), E.15 (the CD letters learned from the answers),
and the second reviewers' order by the words answered once (see
tests/test_v10149.py)."""
import inspect
import json
from pathlib import Path

from modules import open_words as ow

ROOT = Path(__file__).resolve().parents[1]


def test_the_second_order_takes_words_answered_once_from_any_folder(
        tmp_path) -> None:
    base = ow.home(tmp_path)
    (base / ow.OPEN).mkdir(parents=True)
    for name, count in (("cd_a.json", 3), ("cd_b.json", 1)):
        (base / ow.OPEN / name).write_text(json.dumps({"words": [
            {"id": str(k)} for k in range(count)]}), encoding="utf-8")
    (base / "answers_copilot").mkdir()
    (base / "answers_copilot" / "cd_a.json").write_text(json.dumps(
        {"answers": {"1": {"choice": "x"}}}), encoding="utf-8")
    assert ow.second_order(tmp_path) == ["cd_a.json"]
    assert "second_order_later(tools)" in inspect.getsource(
        __import__("modules.cdg_survey", fromlist=["x"]).settle_answers)


# -- E.13: two more readers ------------------------------------------------------------------

def test_e13_has_parseq_and_needs_it() -> None:
    from modules import ocr_together as ot

    assert "parseq" in ot.ENGINES
    assert "parseq" in inspect.getsource(ot.run)
    text = (ROOT / "helper" / "install_helper.bat").read_text(
        encoding="cp1252")
    assert 'pip install "onnxtr[cpu]"' in text
    assert '"onnxtr[cpu]"' in (ROOT / "helper" / "install_helper.sh"
                               ).read_text(encoding="utf-8")


# -- E.14: the same song at 100 % -------------------------------------------------------------

def test_the_other_song_says_a_word_only_when_the_words_around_fit() -> None:
    from modules import counterpart_check as cc

    others = [("x", "video", [["i", "love", "you", "so"]])]
    assert cc.predict(["i", "lowe", "you", "so"], 1, others) == "love"
    assert cc.predict(["we", "lowe", "you"], 1, others) == ""
    assert cc.predict(["lowe", "you", "so"], 0, [("x", "video", [[
        "love", "you", "so"]])]) == "love"
    split = others + [("y", "video", [["i", "live", "you"]])]
    assert cc.predict(["i", "lowe", "you"], 1, split) == ""


def test_other_songs_of_the_other_kind_and_of_the_same() -> None:
    from modules import counterpart_check as cc

    index = {cc.FULL: {}, cc.TITLE: {}}
    for stem, medium in (("A - Song (with vocals)", "cd"),
                         ("A - Song", "video"), ("B - Song", "video")):
        full, title = cc._names(stem)
        index[cc.FULL].setdefault(full, []).append((stem, medium, []))
        index[cc.TITLE].setdefault(title, []).append((stem, medium, []))
    kind, found = cc._others(index, "A - Song", "cd")
    assert kind == cc.FULL and [f[0] for f in found] == ["A - Song"]
    kind, found = cc._others(index, "A - Song", "cd", cross=False)
    assert [f[0] for f in found] == ["A - Song (with vocals)"]
    kind, found = cc._others(index, "C - Song", "cd")
    assert kind == cc.TITLE and len(found) == 2


def test_e14_counts_right_and_wrong_per_kind() -> None:
    from modules import counterpart_check as cc

    index = {cc.FULL: {}, cc.TITLE: {}}
    full, title = cc._names("A - Song")
    index[cc.FULL][full] = [("A - Song", "video", [["i", "love", "you"]])]
    index[cc.TITLE][title] = list(index[cc.FULL][full])
    rows = cc.judge_truth([("A - Song", ["i", "lowe", "you"], 1, "love",
                            "lowe"),
                           ("A - Song", ["i", "love", "you"], 1, "live",
                            "love")], index)
    assert rows["cross_full"] == {"words": 2, "sure": 2, "right": 1,
                                  "wrong": 1}
    assert rows["cross_full_other"]["right"] == 1
    assert rows["cross_full_same"]["wrong"] == 1
    assert "e14_title" not in cc.report_text(rows, {})


def test_open_words_the_other_song_would_settle(tmp_path) -> None:
    from modules import counterpart_check as cc

    base = ow.home(tmp_path) / ow.OPEN
    base.mkdir(parents=True)
    (base / "video_A - Song.json").write_text(json.dumps({
        "kind": "video", "name": "A - Song", "words": [
            {"line": "i [[lowe]] you", "offered": ["lowe", "love"]},
            {"line": "[[we]]", "offered": ["we"]}]}), encoding="utf-8")
    index = {cc.FULL: {}, cc.TITLE: {}}
    full, _title = cc._names("A - Song")
    index[cc.FULL][full] = [("A - Song", "cd", [["i", "love", "you"]])]
    found = cc.open_potential(tmp_path, index)
    assert found["video"] == {"open": 2, "with_other": 2, "said": 1,
                              "offered": 1}


# -- E.15: the letters learned from the answers -----------------------------------------------

def test_e15_one_half_learns_the_other_is_read() -> None:
    from modules import cdg_glyphs
    from modules import glyph_answers as ga

    def song(keys):
        glyphs = [[key, 10 + 8 * n, 15 + 8 * n] for n, key in
                  enumerate(keys)]
        return {"lines": [{"start": 1.0, "glyphs": glyphs, "words": [
            {"text": "?", "x0": 10, "x1": 15 + 8 * (len(keys) - 1)}]}]}

    names = [f"d{n}" for n in range(20)]
    learn = [s for s in names if ga.half(s) == 0][:2]
    test = next(s for s in names if ga.half(s) == 1)
    one = song(["k1", "k2"])
    key = ow.cd_word_id(one["lines"][0], one["lines"][0]["words"][0])
    table = cdg_glyphs.Table()
    table.votes["k1"] = __import__("collections").Counter({"o": 3})
    songs = [(name, one, {key: "on"}) for name in learn] + \
        [(test, song(["k1", "k2"]), {key: "on"})]
    found = ga.measure(table, songs)
    assert found["before"] == {"words": 1, "unknown": 1}   # k2 not known
    assert found["after"] == {"words": 1, "right": 1}
    assert found["votes"] == 4


def test_e14_and_e15_are_tests_after_e13() -> None:
    from modules import experiments

    codes = [a.code for a in experiments.actions()]
    assert codes[codes.index("E.13") + 1:codes.index("E.13") + 3] == \
        ["E.14", "E.15"]
