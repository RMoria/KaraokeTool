"""v1.0.143: a disc's word one reviewer chose, where the disc's letters
and the text reader read the same, is settled; W.1 went (see
tests/test_v10142.py)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _song(reader):
    word = {"text": "Rock", "differs": "rocks", "x0": 5, "x1": 20,
            "exact": True, "start": 1.0, "end": 1.5}
    line = {"start": 1.0, "words": [word],
            "ocr": [{"text": reader, "x0": 4, "x1": 21}]}
    return {"lines": [line]}, word


def test_both_readings_and_one_reviewer_settle() -> None:
    from modules import open_words as ow

    song, word = _song("rock")
    answer = {"answers": {"1.00:5": {"choice": "rock", "votes": 1}}}
    assert ow.cd_settle(song, answer, {}) == 1
    assert word["confirmed"] == "task_read" and "differs" not in word


def test_one_reviewer_against_the_reader_waits() -> None:
    from modules import open_words as ow

    song, word = _song("rack")
    answer = {"answers": {"1.00:5": {"choice": "rock", "votes": 1}}}
    assert ow.cd_settle(song, answer, {}) == 0
    song, word = _song("rock")
    answer = {"answers": {"1.00:5": {"choice": "rocks", "votes": 1}}}
    assert ow.cd_settle(song, answer, {}) == 0      # not what was read


def test_w1_is_gone() -> None:
    from modules import experiments, work_queue

    assert "W.1" not in [a.code for a in experiments.actions()]
    assert not hasattr(work_queue.Queue, "via_relay")
