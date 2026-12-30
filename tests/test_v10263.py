"""v1.0.263: E.23 - the rules per word against the owner's corrector per
line, on a fixed set of real reading faults."""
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


def _word(text, read=None, confirmed="task", second=False):
    out = {"text": text, "confirmed": confirmed}
    if read:
        out["read"] = read
    if second:
        out["second"] = True
    return out


def _disc():
    return {"artist": "A", "title": "T", "file": "A - T.cdg", "song": {
        "lines": [
            {"words": [_word(w, confirmed="lyrics") for w in
                       "we walk along the river side".split()]},
            {"words": [_word("my"), _word("man", read="maI"),
                       _word("is"), _word("here"), _word("tonight")]},
            {"words": [_word("we"), _word("have"), _word("an"),
                       _word("ol'"), _word("time"), _word("now")]},
            {"words": [_word("i", confirmed="lyrics"),
                       _word("love", confirmed="lyrics"),
                       _word("you", confirmed="lyrics"),
                       _word("so", confirmed="lyrics"),
                       _word("much", confirmed="lyrics")]}]}}


def _reference():
    from modules import lyrics_fetch

    return lyrics_fetch.Reference(
        "A", "T", ["we walk along the river side", "my man is here tonight",
                   "we have an all time now", "i love you so much"],
        ["genius"], [], 100.0)


def test_the_kinds_come_from_real_corrections() -> None:
    from modules import llm_rules_trial

    found = llm_rules_trial.candidates(_disc(), _reference())
    kinds = {(item["kind"], item["read"], item["truth"]) for item in found}
    assert ("ocr_wrong", "maI", "man") in kinds
    assert ("ocr_wrong_no_lyrics", "maI", "man") in kinds
    assert ("lyrics_differ", "ol'", "ol'") in kinds
    # a word only the lyrics settled is no truth
    assert not any(item["truth"] == "love" for item in found)
    wrong = next(item for item in found if item["kind"] == "ocr_wrong")
    assert wrong["lyric"] == "man" and "maI" in wrong["line_a"]
    assert "[[maI]]" in wrong["line_marked"]
    blind = next(item for item in found
                 if item["kind"] == "ocr_wrong_no_lyrics")
    assert blind["lyric"] == ""


def test_the_answers_are_judged_per_way_and_kind(monkeypatch) -> None:
    from modules import llm_rules_trial, open_words

    monkeypatch.setattr(open_words, "_KNOWN", [frozenset({"man", "my"})])
    item = next(i for i in llm_rules_trial.candidates(_disc(), _reference())
                if i["kind"] == "ocr_wrong")
    item["id"] = "001"
    judged = llm_rules_trial.judge([item], {"001": {
        "neutral": ["man", 0.4]}})
    assert judged["per"]["neutral"]["ocr_wrong"]["right"] == 1
    assert judged["per"]["gate"]["ocr_wrong"]["taken_right"] == 1


def test_the_neutral_question_says_no_source(monkeypatch) -> None:
    script = _script()
    asked = []
    monkeypatch.setattr(script, "ask", lambda messages, most=4, lower=True, **_k:
                        asked.append(messages) or ("man", 0.1))
    got = script.neutral_choice({"id": "001", "line_marked":
                                 "my [[maI]] is here",
                                 "offered": ["maI", "man"]})
    assert got == "man"
    text = asked[0][1]["content"]
    assert "lyrics" not in text.lower() and "man / maI" in text
    out = script.rules_trial([{"id": "002", "read": "maI", "lyric": "man",
                               "line_marked": "my [[maI]] is here"}])
    assert out["rules_answers"]["002"]["neutral"][0] == "man"


def test_e23_is_a_test_beside_the_others() -> None:
    from modules import experiments, gui

    assert "E.23" in [action.code for action in experiments.actions()]
    assert "E.23" in gui.ASIDE_HERE


def test_the_set_is_kept_and_reused(tmp_path) -> None:
    from modules import llm_rules_trial

    assert llm_rules_trial.SET_FILE.endswith(".json")
    items = [{"id": "001"}]
    (tmp_path / llm_rules_trial.SET_FILE).write_text(json.dumps(items))
    assert json.loads((tmp_path / llm_rules_trial.SET_FILE).read_text()) \
        == items
