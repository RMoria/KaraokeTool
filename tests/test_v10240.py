"""v1.0.240: E.19 asks Word through a document in the song's language and
also measures without lyrics; E.18 asks the words again without lyrics;
Pav's reservation for E.18 is short and renewed, and taken away surely."""
from __future__ import annotations

import json
from pathlib import Path


def test_word_is_asked_through_a_range_in_the_language() -> None:
    from modules import word_help

    script = word_help._POWERSHELL
    assert "LanguageID" in script and "$range.GetSpellingSuggestions()" \
        in script
    assert "$errors" in script


def test_word_failures_are_counted(tmp_path) -> None:
    from modules import word_help

    def run(command):
        out = Path(command[command.index("-Out") + 1])
        out.write_text(json.dumps({"suggestions": [["hello"]], "languages":
                                   {"1033": True}, "errors": 2,
                                   "error": "no"}), encoding="utf-8")

    lists, languages = word_help.word_suggestions(
        [{"readings": ["he?lo"], "language": "en"}], run=run)
    assert lists == [["hello"]]
    assert languages["errors"] == 2


def test_e19_measures_without_lyrics_and_agreement() -> None:
    from modules import word_help

    items = [{"key": "a", "truth": "Hello", "lyric": "say hello now",
              "readings": ["he?lo", "hcllo"], "line": ["say", "[?]"],
              "before": [], "language": "en"},
             {"key": "b", "truth": "world", "lyric": "the word",
              "readings": ["wor?d", "worid"], "line": ["[?]"], "before": [],
              "language": "en"}]

    class Gap:
        @staticmethod
        def choose(item, candidates):
            return item["truth"].lower() if item["truth"].lower() in \
                candidates else candidates[0]

    found = word_help.judge(
        items, words_of=lambda lang: {"hello", "world", "word"},
        suggest=lambda items: ([["hello"], ["world"]],
                               {"1033": True, "errors": 1, "error": "x"}),
        gap=Gap())
    assert found["word_errors"] == 1 and found["word_languages"] == \
        {"1033": True}
    assert found["blind_mlm_right"] == 2 and found["blind_word_right"] == 2
    assert found["agree"] == 1 and found["agree_right"] == 1
    assert found["differ"] == 1 and found["differ_mlm"] == 1 and \
        found["differ_near"] == 0


def test_e18_reservation_is_short_and_renewed() -> None:
    from modules import llm_trial

    assert llm_trial.KEEP_H <= 1.0
    assert llm_trial.RENEW_S * 2 < llm_trial.KEEP_H * 3600
    source = Path(llm_trial.__file__).read_text(encoding="utf-8")
    assert "e18_reservation" in source and "range(10)" in source


def test_e18_script_asks_without_lyrics_too() -> None:
    source = (Path(__file__).parents[1] / "tools" /
              "llm_host.py").read_text(encoding="utf-8")
    assert "words_nolyric_llm" in source and "words_agree_right" in source
