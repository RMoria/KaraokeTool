"""v1.0.245: the language model choosing the lyrics' word counts as two."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path


def test_the_model_with_the_lyrics_is_two_votes(tmp_path) -> None:
    from modules import open_words

    base = open_words.home(tmp_path) / open_words.LLM_ANSWERS
    base.mkdir(parents=True)
    (base / "cd_a.json").write_text(json.dumps({"answers": {
        "1": {"choice": "love", "with": "lyrics"},
        "2": {"choice": "lave"}}}), encoding="utf-8")
    found = open_words.answers(tmp_path, "cd", "a")["answers"]
    # v1.0.264 (E.23): one vote, also for the lyrics' word
    assert not open_words.agreed(found["1"], {}, ["lave", "love"])
    assert not open_words.agreed(found["2"], {}, ["lave", "love"])
    # another reviewer choosing otherwise: open, as before
    other = open_words.home(tmp_path) / open_words.ANSWERS
    other.mkdir()
    (other / "cd_a.json").write_text(json.dumps({"answers": {
        "1": {"choice": "lave"}, "2": {"choice": "lave"}}}),
        encoding="utf-8")
    found = open_words.answers(tmp_path, "cd", "a")["answers"]
    assert "1" not in found and open_words.agreed(found["2"], {}, [])


def test_pav_marks_the_lyrics_word(tmp_path, monkeypatch) -> None:
    path = Path(__file__).resolve().parents[1] / "tools" / "llm_host.py"
    spec = importlib.util.spec_from_file_location("llm_host", path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    base = tmp_path / "t"
    (base / "open").mkdir(parents=True)
    (base / "open" / "cd_a.json").write_text(json.dumps({"words": [
        {"id": "1", "line": "i [[lave]] you", "offered": ["lave", "love"],
         "why": "differs"},
        {"id": "2", "line": "[[hcllo]]", "offered": ["hcllo", "hello"],
         "why": "reader"}]}), encoding="utf-8")
    # v1.0.266: asked neutrally, one word back
    monkeypatch.setattr(script, "ask", lambda messages, most=4, lower=True, **_k:
                        ("love" if "lave" in messages[1]["content"]
                         else "hello", 0.1))
    out = script.open_words({"folder": str(base)})
    answers = json.loads((base / "answers_llm" / "cd_a.json").read_text(
        encoding="utf-8"))["answers"]
    assert answers["1"] == {"choice": "love", "by": "llm", "model": "",
                            "kind": "neutral", "v": "C.16.4"}
    assert answers["2"]["choice"] == "hello"
    assert out["open_neutral"] == 2
