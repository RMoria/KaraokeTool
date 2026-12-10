"""v1.0.265: E.23 with the second reader in the set; E.18 only same song
and language."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _item(**more):
    item = {"id": "001", "kind": "ocr_wrong", "read": "maI", "truth": "man",
            "lyric": "man", "reader": "man", "source": "task"}
    item.update(more)
    return item


def test_the_second_reader_is_measured_where_it_did_not_decide(
        monkeypatch) -> None:
    from modules import llm_rules_trial, open_words

    monkeypatch.setattr(open_words, "_KNOWN", [frozenset({"man", "my"})])
    assert llm_rules_trial.reader_gate(_item()) == "man"
    assert llm_rules_trial.reader_gate(_item(reader="mal")) == ""
    assert llm_rules_trial.reader_gate(_item(read="my")) == ""
    answers = {"001": {"neutral": ["man", 1]},
               "002": {"neutral": ["man", 1]}}
    judged = llm_rules_trial.judge(
        [_item(), _item(id="002", source="second")], answers)["per"]
    assert judged["reader_gate"]["all"] == {"asked": 1, "taken": 1,
                                            "taken_right": 1}
    assert judged["neutral_reader"]["all"]["taken_right"] == 1
    assert judged["neutral_gate"]["all"]["asked"] == 2
    text = llm_rules_trial.summary(judged, 2)
    assert "E.23" in text and "{" not in text


def test_the_set_keeps_reader_and_source() -> None:
    from modules import llm_rules_trial, lyrics_fetch

    word = {"text": "man", "read": "maI", "confirmed": "task",
            "x0": 10, "x1": 20}
    others = [{"text": w, "confirmed": "task", "x0": 30 + 10 * n,
               "x1": 35 + 10 * n} for n, w in
              enumerate("is here tonight".split())]
    my = {"text": "my", "confirmed": "task", "x0": 0, "x1": 5}
    disc = {"song": {"lines": [{"words": [my, word] + others,
                                "ocr": [{"read": "man", "x0": 10,
                                         "x1": 20}]}]}}
    reference = lyrics_fetch.Reference(
        "A", "T", ["my man is here tonight"], ["genius"], [], 100.0)
    found = llm_rules_trial.candidates(disc, reference)
    item = next(i for i in found if i["kind"] == "ocr_wrong")
    assert item["reader"] == "man" and item["source"] == "task"
    assert llm_rules_trial.SET_VERSION == 2


def test_e18_asks_no_words_or_lines() -> None:
    spec = importlib.util.spec_from_file_location(
        "llm_host", ROOT / "tools" / "llm_host.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert not hasattr(script, "problem_words")
    source = (ROOT / "modules" / "llm_trial.py").read_text(encoding="utf-8")
    run = source[source.index("def run("):]
    assert "problems(db)" not in run.split("\ndef ")[0]
    assert json.dumps({"a": 1})
