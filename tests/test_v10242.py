"""v1.0.242: E.20 - what else the language model on Pav can do, each part
against a truth known."""
from __future__ import annotations

import importlib.util
import random
from pathlib import Path


def test_e20_is_a_test_beside_the_others() -> None:
    from modules import experiments, gui, test_child

    assert "E.20" in [action.code for action in experiments.actions()]
    assert "E.20" in gui.ASIDE_HERE
    assert "E.20" in test_child.IN_CHILD_CODES if hasattr(
        test_child, "IN_CHILD_CODES") else True


def _found():
    lines = [f"line {n}" for n in range(1, 21)]
    chorus = ["oh oh my love", "never let me go", "hold on", "tonight"]
    song = lines[:4] + chorus + lines[4:10] + chorus + lines[10:14]
    return [("a - one", "a", "Artist A", "One", song),
            ("a - two", "a", "Artist A", "Two", lines),
            ("b - three", "b", "Artist B", "Three", lines[::-1]),
            ("c - four", "c", "Artist C", "Four (Live)", lines[2:])]


def test_the_parts_are_made_with_their_truth(tmp_path) -> None:
    from modules import library, llm_more

    rng = random.Random(1)
    found = _found()
    chorus = llm_more.chorus(found)
    assert chorus[0]["id"] == "a - one"
    item = chorus[0]
    assert item["lines"][item["at"] - 1] == "Repeat chorus"
    assert item["lines"][item["first"] - 1:item["last"]] == \
        ["oh oh my love", "never let me go", "hold on", "tonight"]
    junk = llm_more.junk(found, rng)
    for item in junk:
        assert all(item["lines"][n - 1] in llm_more.JUNK
                   for n in item["junk"])
    belongs = llm_more.belongs(found * 3, rng)
    assert {item["kind"] for item in belongs} >= {"own"}
    assert all(item["same"] == (item["kind"] == "own") for item in belongs)
    titles = llm_more.titles(found, rng)
    assert titles[0]["truth"] == "one" and titles[0]["given"] != "One"
    (tmp_path / library.TYPOS_REVIEWED).write_text(
        "ja | Elivs Presley = Elvis Presley\nnee | Mary Wells = Mark Wills\n",
        encoding="utf-8")
    pairs = llm_more.artist_pairs(tmp_path)
    assert [(p["a"], p["same"]) for p in pairs] == \
        [("Elivs Presley", True), ("Mary Wells", False)]
    (tmp_path / library.REVIEWED).write_text(
        "omdraaien: help - beatles\nblijft: abba - waterloo\n",
        encoding="utf-8")
    library._REVIEWED.clear()
    turned = llm_more.turned_names(tmp_path)
    assert {(i["name"], i["turned"]) for i in turned} == \
        {("help - beatles", True), ("abba - waterloo", False)}
    library._REVIEWED.clear()


def test_words_that_sound_alike_share_a_key() -> None:
    from modules.llm_more import sound_key

    assert sound_key("phone") == sound_key("fone")
    assert sound_key("klok") == sound_key("clock")
    assert sound_key("there") == sound_key("their")
    assert sound_key("hello") != sound_key("world")


def _script():
    path = Path(__file__).resolve().parents[1] / "tools" / "llm_host.py"
    spec = importlib.util.spec_from_file_location("llm_host", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_script_judges_the_parts(monkeypatch) -> None:
    script = _script()
    # in the order of the parts: belongs, language, artists, junk, ...
    replies = iter(["yes", "no", "nl", "Yes.", "3, 5", "2-4", "one",
                    "hello"])
    monkeypatch.setattr(script, "ask", lambda messages, most=4:
                        (next(replies), 0.1))
    out = script.more_parts({
        "belongs": [{"id": "x", "artist": "A", "title": "T",
                     "lyric": "la la", "same": True},
                    {"id": "y", "artist": "A", "title": "T",
                     "lyric": "la la", "same": True}],
        "artists": [{"id": "p", "a": "Elivs", "b": "Elvis", "same": True}],
        "language": [{"id": "l", "artist": "A", "title": "T",
                      "text": "ik hou van jou", "truth": "nl"}],
        "junk": [{"id": "j", "lines": ["a", "b", "c", "d", "e"],
                  "junk": [3, 5]}],
        "chorus": [{"id": "c", "lines": ["a"] * 6, "at": 6, "first": 2,
                    "last": 4}],
        "titles": [{"id": "t", "artist": "A", "given": "One (Karaoke)",
                    "truth": "one"}],
        "hearing": [{"id": "h", "line": ["say", "[?]"], "choices":
                     ["hallo", "hello"], "truth": "Hello"}]})
    assert out["belongs_right"] == 1 and out["belongs_asked"] == 2
    assert out["artists_right"] == 1 and out["language_right"] == 1
    assert out["junk_right"] == 1 and out["chorus_right"] == 1
    assert out["titles_right"] == 1 and out["hearing_right"] == 1
    assert script._numbers("lines 3 to 5, 9") == {3, 4, 5, 9}


def test_e20_and_e18_share_the_sending() -> None:
    import inspect

    from modules import llm_more, llm_trial

    assert "llm_trial.send(" in inspect.getsource(llm_more.run)
    assert "send(context, cancelled, CODE" in inspect.getsource(
        llm_trial.run)
