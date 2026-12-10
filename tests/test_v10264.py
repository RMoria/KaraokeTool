"""v1.0.264: after E.23 - the language model one vote; the word list and
the second reader as the gate; what the model alone settled opened
again."""
from __future__ import annotations

import json


def _line(text, reader_word, differs=None):
    word = {"text": text, "x0": 10, "x1": 20}
    if differs:
        word["differs"] = differs
    line = {"start": 1.0, "words": [word],
            "ocr": [{"read": reader_word, "x0": 10, "x1": 20}]}
    return line, word


def test_the_gate_needs_a_reader_and_the_word_list(monkeypatch) -> None:
    from modules import open_words

    monkeypatch.setattr(open_words, "_KNOWN",
                        [frozenset({"man", "were", "get"})])
    line, word = _line("maI", "man", differs="man")
    assert open_words.reader_gate(line, word) == "man"
    # what was read is a word: the lyrics alone do not decide
    line, word = _line("were", "get", differs="get")
    assert open_words.reader_gate(line, word) == ""
    # no second reader: nothing
    line, word = _line("maI", "maI", differs="man")
    assert open_words.reader_gate(line, word) == ""
    # the model and the reader alike, not what the letters read
    line, word = _line("Wat", "What")
    assert open_words.reader_gate(line, word, {"choice": "What"}) == "What"
    assert open_words.reader_gate(line, word, {"choice": "Why"}) == ""


def test_the_gate_settles_a_disc_word(monkeypatch) -> None:
    from modules import open_words

    monkeypatch.setattr(open_words, "_KNOWN", [frozenset({"man"})])
    line, word = _line("maI", "man", differs="man")
    assert open_words.cd_settle({"lines": [line]}, {}) == 1
    assert word["text"] == "man" and word["confirmed"] == "reader_gate"


def test_the_model_alone_is_one_vote(tmp_path) -> None:
    from modules import open_words

    base = open_words.home(tmp_path) / open_words.LLM_ANSWERS
    base.mkdir(parents=True)
    (base / "cd_a.json").write_text(json.dumps({"answers": {
        "1": {"choice": "love", "with": "lyrics", "kind": "variant"}}}))
    found = open_words.answers(tmp_path, "cd", "a")["answers"]
    assert found["1"]["votes"] == 1


def test_what_the_model_alone_settled_is_opened_again() -> None:
    from modules import llm_undo, open_words

    line = {"start": 2.0, "words": [
        {"text": "man", "read": "maI", "x0": 3, "confirmed": "task",
         "filled": "task"},
        {"text": "here", "x0": 9, "confirmed": "task", "filled": "task"}]}
    song = {"lines": [line]}
    key = open_words.cd_word_id(line, line["words"][0])
    assert llm_undo.undo_song(song, {key: "man"}) == 1
    assert line["words"][0]["text"] == "maI"
    assert "confirmed" not in line["words"][0]
    assert line["words"][1]["confirmed"] == "task"


def test_m14_runs_once_at_the_start() -> None:
    import inspect

    from modules import library

    assert "llm_undo.run(context)" in inspect.getsource(library.keep_in_step)
