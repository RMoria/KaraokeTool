"""v1.0.130: the estimate of a test keeps sums; leftovers tidied once an
hour per folder; a line seen in several pictures votes per word; the
reader's learned corrections are gone; a disc's word outside the lyrics
needs the text reader to agree; K.5 checks the finished KaraFun videos;
K.1 reads no whole video on the program; C.2 and E.12 went; a glyph of
letters that melted together is split into them; the words still open go
to the scheduled task and its answers are taken where the program can
stand for them (see tests/test_v10129.py)."""
from pathlib import Path


def test_the_estimate_keeps_sums() -> None:
    from modules import test_panel

    steps = test_panel.Steps(lambda *a: None, "X", 10)
    steps._seen["a"] = [30.0, 3]
    steps._seen["b"] = [10.0, 1]
    assert steps._guess("a") == 10.0
    assert steps._guess("zzz") in (10.0, steps._prior.get("zzz"))


def test_leftovers_are_tidied_once_an_hour_per_folder(tmp_path,
                                                      monkeypatch) -> None:
    from modules import work_queue

    looks = []
    first = work_queue.Queue(tmp_path / "kt_work").ensure()
    work_queue._TIDIED.pop(str(first.root), None)
    monkeypatch.setattr(type(first.workers), "glob",
                        lambda self, pattern: looks.append(pattern) or [])
    first._tidy_leftovers()
    seen = len(looks)
    assert seen
    work_queue.Queue(tmp_path / "kt_work")._tidy_leftovers()
    assert len(looks) == seen                  # another object, same folder


def test_a_line_votes_per_word() -> None:
    from modules.video_lyrics import voted_text

    assert voted_text(["a b c", "a b c", "a x c"]) == "a b c"
    assert voted_text(["hold me now", "hald me now", "hold ne now",
                       "hold me naw", "holdme now"]) == "hold me now"
    assert voted_text(["one"]) == "one"


def test_the_reader_has_no_corrections_any_more() -> None:
    from modules import video_check, language_packs, video_learning
    from modules import video_lyrics

    assert not hasattr(video_lyrics, "corrected")
    assert not hasattr(video_check, "learn_pairs")
    assert not hasattr(language_packs, "safe_corrections")
    settings = video_learning.settings_from(
        {"corrections": [["the", "che"]], "ignore": ["karafun"]})
    assert not hasattr(settings, "corrections")
    assert settings.ignore == ("karafun",)
    state = {"corrections": [["a", "b"]]}
    assert video_learning.learn_words([], state) == {"ignore": 0}
    assert "corrections" not in state
    assert video_check.READ_VERSION == "3"


def test_a_word_outside_the_lyrics_needs_the_reader_to_agree() -> None:
    from modules import cdg_survey

    def word(text, x0, confirmed):
        return {"text": text, "x0": x0, "x1": x0 + 40, "exact": True,
                "confirmed": confirmed}

    words = [word("Sit", 0, "lyrics"), word("dow", 50, "lexicon"),
             word("yeah", 100, "discs"), word("la", 150, "lexicon")]
    ocr = [{"text": "Sit", "x0": 0, "x1": 40},
           {"text": "down", "x0": 50, "x1": 90},
           {"text": "yeah,", "x0": 100, "x1": 140}]
    song = {"lines": [{"words": words, "ocr": ocr}]}
    assert cdg_survey.mark_second_reading(song) == 1
    assert words[1].get("ocr_differs") and "confirmed" not in words[1]
    assert words[2]["confirmed"] == "discs"       # the reader agrees
    assert words[3]["confirmed"] == "lexicon"     # nothing read there


def test_k5_judges_a_video_against_its_lyrics() -> None:
    from modules import karafun_recheck

    assert karafun_recheck.judge(["sit", "down"], ["sit down"])[
        "result"] == "ok"
    found = karafun_recheck.judge(["sit", "che", "river"],
                                  ["sit the river"])
    assert found["result"] == "differs" and found["differs"] == 1
    assert karafun_recheck.judge(["a"], [])["result"] == "no_lyrics"
    source = Path(karafun_recheck.__file__).read_text(encoding="utf-8")
    assert "shutil" not in source and "unlink" not in source


def test_c2_and_e12_went() -> None:
    import os as _os

    import pytest as _pytest

    if _os.environ.get("KT_NO_PRIVATE"):
        _pytest.skip("v1.0.271: the KaraFun tests are private")
    from modules import cdg_survey, experiments

    root = Path(__file__).resolve().parents[1]
    assert not (root / "modules" / "pitch_trial.py").exists()
    assert not hasattr(cdg_survey, "run_sample")
    codes = [action.code for action in experiments.actions()]
    assert "C.2" not in codes and "E.12" not in codes and "K.5" in codes


# -- letters that melted together, and the words left for the task ----------

def _shape(rows) -> str:
    import numpy as np

    from modules import cdg_glyphs

    return cdg_glyphs.shape_text(np.array(rows, bool), -len(rows))


_T = [[1, 1, 1], [0, 1, 0], [0, 1, 0], [0, 1, 0]]
_H = [[1, 0, 0, 0], [1, 1, 1, 0], [1, 0, 0, 1], [1, 0, 0, 1]]
_E = [[1, 1, 1], [1, 1, 0], [1, 0, 0], [1, 1, 1]]


def _split_table():
    from modules import cdg_glyphs

    table = cdg_glyphs.Table()
    both = [a + b for a, b in zip(_T, _H)]
    for key, char, rows in (("t", "t", _T), ("h", "h", _H), ("e", "e", _E)):
        table.shapes[key] = _shape(rows)
        table.fixed[key] = char
    table.shapes["th"] = _shape(both)
    return table


def test_a_melted_glyph_is_split_into_its_letters() -> None:
    from modules import cdg_glyphs

    table = _split_table()
    glyphs = [["t", 0, 2, 1, 2], ["h", 4, 7, 1, 2], ["e", 9, 11, 1, 2],
              ["th", 20, 26, 1, 2], ["e", 28, 30, 1, 2]]
    song = {"lines": [{"glyphs": glyphs}]}
    library = cdg_glyphs.letter_library(table, song, {"th"})
    assert cdg_glyphs.peel(cdg_glyphs._canvas(table.shapes["th"]),
                           library) == {"th"}
    assert cdg_glyphs.split_wide(table, song, {"th"}) == {"th": "th"}
    assert cdg_glyphs.word_by_split(table, glyphs[3:], library, "the")
    assert not cdg_glyphs.word_by_split(table, glyphs[3:], library, "tea")
    table._split_text = {"th": "th"}
    assert table.glyph_choice(glyphs[3]) == ("th", [])
    table._split_text = {}


def test_open_words_go_to_the_task_and_come_back(tmp_path,
                                                 monkeypatch) -> None:
    from modules import open_words

    # v1.0.141: one answer alone is no longer enough; the rule of v1.0.130
    monkeypatch.setattr(open_words, "AGREE_LEAST", 1)

    line = {"start": 12.5, "glyphs": [["th", 20, 26, 1, 2],
                                      ["e", 28, 30, 1, 2]],
            "words": [{"text": "sit", "x0": 0, "x1": 10, "exact": True,
                       "confirmed": "lyrics"},
                      {"text": "te", "x0": 20, "x1": 30, "exact": True,
                       "short_of": "the"}]}
    song = {"lines": [line]}
    words = open_words.cd_open(song, True)
    assert len(words) == 1
    assert words[0]["id"] == "12.50:20" and words[0]["offered"] == [
        "te", "the"]
    assert "[[te]]" in words[0]["line"] and words[0]["why"] == "short"
    assert open_words.write_open(tmp_path, "cd", "A - B", words)
    place = open_words.home(tmp_path)
    assert (place / "open" / "cd_A - B.json").exists()
    # an answer that is not offered: no
    (place / "answers" / "cd_A - B.json").write_text(
        '{"answers": {"12.50:20": {"choice": "tea"}}}', encoding="utf-8")
    assert open_words.cd_settle(
        song, open_words.answers(tmp_path, "cd", "A - B")) == 0
    (place / "answers" / "cd_A - B.json").write_text(
        '{"answers": {"12.50:20": {"choice": "the"}}}', encoding="utf-8")
    assert open_words.cd_settle(
        song, open_words.answers(tmp_path, "cd", "A - B")) == 1
    assert line["words"][1]["text"] == "the"
    assert line["words"][1]["confirmed"] == "task"
    assert not open_words.write_open(tmp_path, "cd", "A - B", [])
    assert not (place / "open" / "cd_A - B.json").exists()


def test_the_task_settles_a_video_word_among_what_was_offered(
        tmp_path, monkeypatch) -> None:
    from modules import video_check, open_words

    monkeypatch.setattr(open_words, "AGREE_LEAST", 1)        # v1.0.141

    lines = [{"appear": 3.0, "text": "sit che river", "words": [
        {"text": "sit", "confirmed": "lyrics"},
        {"text": "che", "differs": "the"},
        {"text": "river", "confirmed": "lyrics"}]}]
    words = open_words.video_open(lines)
    assert [w["id"] for w in words] == ["3.00:1"]
    assert words[0]["offered"] == ["che", "the"]
    found = {"lines": lines, "numbers": {
        "words": 3, "timed": 3, "confirmed": 2, "reference_lines": 5,
        "covered_enough": True, "complete": ""}}
    videos = tmp_path / "karaokevideo"
    place = open_words.home(tmp_path)
    assert video_check.with_task(videos, "karafun/A - B.mp4", found) == 0
    assert (place / "open" / "video_A - B.json").exists()
    (place / "answers" / "video_A - B.json").write_text(
        '{"answers": {"3.00:1": {"choice": "nothing offered"}}}',
        encoding="utf-8")
    assert video_check.with_task(videos, "karafun/A - B.mp4", found) == 0
    (place / "answers" / "video_A - B.json").write_text(
        '{"answers": {"3.00:1": {"choice": "the"}}}', encoding="utf-8")
    assert video_check.with_task(videos, "karafun/A - B.mp4", found) == 1
    assert lines[0]["words"][1]["text"] == "the"
    assert found["numbers"]["complete"] == "yes"
    assert not (place / "open" / "video_A - B.json").exists()
