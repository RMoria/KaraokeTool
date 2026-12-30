"""v1.0.266: C.16 asks the open words neutrally, as E.23 measured it."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location(
        "llm_host", ROOT / "tools" / "llm_host.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


def test_open_words_are_asked_neutrally(tmp_path, monkeypatch) -> None:
    script = _script()
    assert not hasattr(script, "WORD_RULES")
    assert not hasattr(script, "_word_choice")
    asked = []
    monkeypatch.setattr(script, "ask", lambda messages, most=4, lower=True, **_k:
                        asked.append(messages) or ("man", 0.1))
    (tmp_path / "open").mkdir()
    (tmp_path / "open" / "cd_a.json").write_text(json.dumps({"words": [
        {"id": "1.00:10", "line": "my [[maI]] is here", "read": "maI",
         "offered": ["maI", "man", "mai"], "why": "differs"}]}),
        encoding="utf-8")
    counts = script.open_words({"folder": str(tmp_path)})
    assert counts["open_chosen"] == 1
    text = asked[0][1]["content"]
    # the second reader's word is not offered: it has to agree apart
    assert "mai" not in text.replace("maI", "") and "lyrics" not in \
        text.lower()
    answer = json.loads((tmp_path / "answers_llm" / "cd_a.json").read_text(
        encoding="utf-8"))
    assert answer["v"] == script.MARKED == 4
    assert answer["answers"]["1.00:10"] == {"choice": "man", "by": "llm", "model": "",
                                            "kind": "neutral",
                                            "v": "C.16.4"}


def test_e23_measures_no_rules() -> None:
    from modules import llm_rules_trial

    judged = llm_rules_trial.judge([], {})["per"]
    assert "rules" not in judged
