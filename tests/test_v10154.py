"""v1.0.154: E.3 over every video with "together" (rapid1, rapid3 and
PARSeq, two alike decide); the update of a helper in a minimized window;
the helper window keeps its place, minimized too (see
tests/test_v10153.py)."""
import inspect
import os
from pathlib import Path

import numpy as np

from modules import video_lyrics as vl

ROOT = Path(__file__).resolve().parents[1]


class _Fixed:
    def __init__(self, readings):
        self.readings = readings

    def __call__(self, image):
        return list(self.readings)


class _Refine:
    def __init__(self, texts):
        self.texts = texts

    def refine(self, image, readings):
        return [vl.Reading(text, r.box, r.confidence)
                for text, r in zip(self.texts, readings)]


def test_two_readers_alike_decide_on_rapid1s_place() -> None:
    box = (0, 0, 100, 20)
    first = _Fixed([vl.Reading("I lowe you", box, 0.97)])
    newest = _Fixed([vl.Reading("I love you", (2, 1, 98, 19), 0.9),
                     vl.Reading("so", (0, 40, 30, 60), 0.9),
                     vl.Reading("x", (0, 80, 30, 99), 0.9)])
    together = vl.TogetherOcr(first, newest, _Refine(["I love you", "so",
                                                      "y"]))
    found = together(np.zeros((100, 100, 3), dtype=np.uint8))
    assert [(r.text, r.box, r.confidence) for r in found] == [
        ("I love you", box, 0.97), ("so", (0, 40, 30, 60), 0.9)]
    alone = vl.TogetherOcr(first, _Fixed([]), _Refine([]))
    assert alone(None)[0].confidence == vl.UNSURE


def test_e3_takes_every_video_and_the_three_together() -> None:
    from modules import ocr_experiment as oe

    assert "together" in vl.OCR_ENGINES
    assert oe.PER_KIND == {"words": 40, "lines": 30, "text": 40}  # 1.0.156
    assert '("parseq", "together")' in inspect.getsource(oe.run)


def test_the_update_window_is_minimized() -> None:
    from tools import helper

    assert "startupinfo=_minimized()" in inspect.getsource(
        helper.launch_update)
    assert helper.SHOW_MINIMIZED == 7
    if os.name != "nt":
        assert helper._minimized() is None
    text = (ROOT / "helper" / "helper_start.bat").read_text(encoding="cp1252")
    assert 'installatie" /min cmd /c' in text


def test_the_helper_window_keeps_its_place(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    from modules import helper_window as hw

    app = hw.QApplication.instance() or hw.QApplication([])
    path = tmp_path / hw.PLACE_FILE
    hw.save_place(path, {"x": 10, "y": 20, "w": 400, "h": 300,
                         "minimized": True})
    assert hw.load_place(path)["minimized"] is True
    assert hw.on_a_screen(hw.load_place(path))
    assert not hw.on_a_screen({"x": 99999, "y": 99999, "w": 400, "h": 300})
    assert not hw.on_a_screen({})
    assert hw.load_place(tmp_path / "none.json") == {}
    source = inspect.getsource(hw.HelperWindow)
    assert "self.showMinimized()" in source
    assert "window.show_in_place()" in inspect.getsource(hw.run)
    assert app is not None
