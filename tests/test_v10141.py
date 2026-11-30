"""v1.0.141: a word is settled only when two reviewers chose it alike, or
one did and a learned rule agrees; the second reviewers write to
answers_haiku2; E.7 does not measure a video that is more than ten
seconds off, another version (see tests/test_v10140.py)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _write(tools, folder, name, choice):
    from modules import open_words as ow

    path = ow.home(tools) / folder
    path.mkdir(parents=True, exist_ok=True)
    (path / name).write_text(json.dumps({"answers": {
        "1.00:5": {"choice": choice, "how": "similar_letter"}}}),
        encoding="utf-8")


def test_the_second_reviewers_folder_is_read() -> None:
    from modules import open_words as ow

    assert "answers_haiku2" in ow.ANSWER_FOLDERS
    assert ow.AGREE_LEAST == 2


def test_two_alike_answers_are_two_votes(tmp_path) -> None:
    from modules import open_words as ow

    one = ow._file_name("cd", "x")
    _write(tmp_path, ow.ANSWERS, one, "the")
    found = ow.answers(tmp_path, "cd", "x")["answers"]["1.00:5"]
    assert found["votes"] == 1
    _write(tmp_path, "answers_haiku2", one, "the")
    found = ow.answers(tmp_path, "cd", "x")["answers"]["1.00:5"]
    assert found["votes"] == 2


def test_one_answer_settles_only_with_a_rule() -> None:
    from modules import open_words as ow

    offered = ["tbe", "the"]
    single = {"choice": "the", "votes": 1}
    assert not ow.agreed(single, {}, offered)
    assert ow.agreed(single, {ow.rule_key(offered): "the"}, offered)
    assert not ow.agreed(single, {ow.rule_key(offered): "tbe"}, offered)
    assert ow.agreed({"choice": "the", "votes": 2}, {}, offered)
    assert not ow.agreed({"choice": "the"}, {}, offered)


def test_a_single_answer_leaves_a_cd_word_open() -> None:
    from modules import open_words as ow

    word = {"text": "tbe", "differs": "the", "x0": 5, "x1": 20,
            "exact": True, "start": 1.0, "end": 1.5}
    song = {"lines": [{"start": 1.0, "words": [word]}]}
    answer = {"answers": {"1.00:5": {"choice": "the", "votes": 1}}}
    assert ow.cd_settle(song, answer, {}) == 0
    assert word["text"] == "tbe"


def test_e7_leaves_a_far_video_out() -> None:
    import inspect

    from modules import video_on_original as vo

    assert vo.FAR_SHIFT_S == 10.0
    assert "FAR_SHIFT_S" in inspect.getsource(vo.measure_alone)
