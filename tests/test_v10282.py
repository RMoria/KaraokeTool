"""v1.0.282: E.24, the OCR proof."""
from __future__ import annotations


def _song():
    return {"lines": [{"glyphs": [["g", 10, 20, 1.0, 1.2, "g"]],
                       "ocr": [{"text": "maI", "x0": 10, "x1": 20}],
                       "words": [{"text": "man", "x0": 10, "x1": 20,
                                  "confirmed": "lyrics"}]}]}


def test_truth_reader_and_fresh() -> None:
    from modules import ocr_proof

    song = _song()
    assert ocr_proof.truth_of(song) == {(0, 10): "man"}
    assert ocr_proof.reader_of(song) == {(0, 10): "mai"}
    again = ocr_proof.fresh(song)
    assert again["lines"][0]["words"][0]["text"] == "maI"
    assert "ocr" not in again["lines"][0]
    assert song["lines"][0]["words"][0]["text"] == "man"


def test_problem_words_are_counted_apart() -> None:
    from modules import ocr_proof

    truth = {(0, 1): "man", (0, 2): "is"}
    reader = {(0, 1): "mai", (0, 2): "is"}
    assert ocr_proof.judge(truth, reader, {(0, 1): "man", (0, 2): "is"}) \
        == {"words": 2, "right": 2, "problems": 1, "problems_right": 1}
    assert ocr_proof.judge(truth, reader, {(0, 2): "is"})["problems_right"] \
        == 0
