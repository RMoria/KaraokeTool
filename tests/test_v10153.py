"""v1.0.153: PARSeq for the videos too - on the lines rapid finds, word by
word, rapid as the second meter - measured in E.3, and K.6 (the videos at
100 % read again with PARSeq) (see tests/test_v10152.py)."""
import inspect
from pathlib import Path

import numpy as np

from modules import video_lyrics as vl

ROOT = Path(__file__).resolve().parents[1]


def _picture(blocks, width=100, height=20):
    image = np.zeros((height, width, 3), dtype=np.uint8)
    for a, b in blocks:
        image[5:15, a:b] = 255
    return image


def test_a_line_is_cut_in_its_words_only_when_it_is_clear() -> None:
    image = _picture([(5, 25), (40, 60), (75, 95)])
    spans = vl.cut_words(image, (0, 0, 100, 20), 3)
    assert spans is not None and len(spans) == 3
    assert spans[0][0] <= 5 and 25 <= spans[0][1] < 40
    assert vl.cut_words(image, (0, 0, 100, 20), 4) is None   # no 3 gaps
    even = _picture([(5, 15), (25, 35), (45, 55)])
    assert vl.cut_words(even, (0, 0, 100, 20), 2) is None    # which gap?


class _Lines:
    def __init__(self, text):
        self.text = text

    def __call__(self, image):
        return [vl.Reading(self.text, (0, 0, 100, 20), 0.95)]


def _parseq(texts):
    reader = vl.ParseqVideoOcr.__new__(vl.ParseqVideoOcr)
    reader._read = lambda crops: [(text, 0.9) for text in texts[:len(crops)]]
    return reader


def test_parseq_reads_the_words_rapid_measures() -> None:
    image = _picture([(5, 25), (40, 60), (75, 95)])
    reader = _parseq(["I", "love", "you"])
    reader._lines = _Lines("I lowe you")
    found = reader(image)
    assert found[0].text == "I love you"
    assert found[0].confidence == vl.UNSURE           # the meters differ
    reader._lines = _Lines("I love you")
    assert reader(image)[0].confidence == 0.95
    reader._lines = _Lines("I love")                   # not cut in two
    assert reader(image)[0].text == "I love"


def test_e3_measures_parseq_on_helpers_that_have_it() -> None:
    from modules import ocr_experiment

    assert "parseq" in vl.OCR_ENGINES
    assert '["parseq"] if engine in ("parseq", "together")' in inspect.getsource(
        ocr_experiment.run)


def test_k6_holds_both_readers_against_the_line() -> None:
    from modules import video_parseq_check as k6

    lines = [{"appear": 1.0, "start": 3.0, "words": [
        {"text": "I"}, {"text": "love"}, {"text": "you"}, {"text": "so"}]},
        {"appear": 5.0, "start": 5.1, "words": [{"text": "so"}]}]
    assert [m["n"] for m in k6.moments(lines)] == [0, 1]   # v1.0.155
    read = {"0": {"parseq": ["i lave you so"], "rapid3": ["i lave yau so"]},
            "1": {"parseq": [], "rapid3": []}}
    row, doubts = k6.judge(lines, read)
    # v1.0.167: and the columns of the new ways (none here)
    assert {key: value for key, value in row.items() if value} == {
        "lines": 2, "words": 5, "both_right": 2, "parseq_right": 1,
        "neither": 1, "neither_alike": 1, "not_found": 1}
    assert doubts[0]["alike"] is True
    assert "k6_title" not in k6.report_text({"a": dict(row, file="a")}, 0)


def test_k6_is_a_test_with_its_rounds() -> None:
    import os as _os

    import pytest as _pytest

    if _os.environ.get("KT_NO_PRIVATE"):
        _pytest.skip("v1.0.271: the KaraFun tests are private")
    from modules import experiments, queue_jobs
    from modules import video_parseq_check as k6

    codes = [a.code for a in experiments.actions()]
    assert codes[codes.index("C.10") + 1] == "K.6"     # v1.0.271: K.5 private
    assert queue_jobs.handlers()[k6.JOB_KIND] is k6.run_round
    assert '"needs": ["ffmpeg", "ocr", "ocr3", "parseq"]' in \
        inspect.getsource(k6.run)
