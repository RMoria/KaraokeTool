"""v1.0.236: the activity lines begin with their time; E.18 measures a 7B
model (part of it on the processor) and judges line breaks by where they
fall."""
from __future__ import annotations

import importlib.util
import logging
from pathlib import Path


def test_an_activity_line_begins_with_its_time() -> None:
    from modules.logger import GUI_FORMAT, GUI_TIME

    record = logging.LogRecord("modules.x", logging.INFO, "", 0, "hallo",
                               None, None)
    line = logging.Formatter(GUI_FORMAT, GUI_TIME).format(record)
    assert line[2] == ":" and line[5] == ":" and line.endswith("| hallo")


def _script():
    path = Path(__file__).resolve().parents[1] / "tools" / "llm_host.py"
    spec = importlib.util.spec_from_file_location("llm_host", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_e18_takes_the_7b_model() -> None:
    from modules import llm_trial

    script = _script()
    # v1.0.253: chosen by the card ("auto"); 7B for a card of 4 GB
    assert llm_trial.MODEL == "auto" and "7b" in script.MODELS
    assert "7B" in script.MODELS["7b"][0] and len(script.MODELS["7b"][1]) > 1


def test_line_breaks_count_where_they_fall(monkeypatch) -> None:
    script = _script()
    answers = iter([("One two\nthree four", 1.0),
                    ("One | two three four", 1.0)])
    monkeypatch.setattr(script, "ask", lambda messages, most=4:
                        next(answers))
    item = {"lyric": "x", "before": [], "given": ["one two three four"],
            "truth": ["one two", "three four"]}
    assert script.line_splits([item, item])["lines_llm"] == 1
