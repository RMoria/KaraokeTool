"""v1.0.233: E.18 also measures the problem words (a word the readers got
wrong, chosen with the lyrics) and whole lines (breaks set right)."""
from __future__ import annotations

import importlib.util
import json
import zlib
from pathlib import Path


def _register(tmp_path: Path):
    from modules import library

    db = library.connect(tmp_path / "kt_songs.db")
    with db:
        for number in range(12):
            key = f"s{number}"
            letters = "abcdefghijklmnop"
            lines = [{"words": [{"text": "word" + letters[number] +
                                 letters[line] + letters[n]}
                                for n in range(5)]} for line in range(8)]
            db.execute("INSERT INTO song (key, artist_key, title, language) "
                       "VALUES (?, 'a', ?, 'en')", (key, key))
            db.execute("INSERT INTO file (path, song_key, name, kind) VALUES "
                       "(?, ?, ?, '100')", (f"/{key}", key, f"{key}.cdg"))
            db.execute("INSERT INTO reading (place, name, data) VALUES "
                       "('karaokecd_read', ?, ?)", (f"{key}.cdg",
                                                     zlib.compress(json.dumps(
                           {"song": {"lines": lines}}).encode())))
            db.execute("INSERT INTO lyrics (cache_key, source, song_key, "
                       "data) VALUES (?, 'reference.json', ?, ?)",
                       (key, key, zlib.compress(json.dumps({"lines": [
                           " ".join(w["text"] for w in line["words"])
                           for line in lines]}).encode())))
    return db


def test_problem_words_and_lines_come_from_the_discs_at_100(tmp_path):
    from modules import llm_trial

    db = _register(tmp_path)
    found = llm_trial.problems(db, words=6, splits=6)
    db.close()
    assert len(found["words"]) == 6 and len(found["lines"]) == 6
    for item in found["words"]:
        assert item["line"].count("[?]") == 1
        assert all(reading != item["truth"] for reading in item["readings"])
        assert item["truth"] in item["lyric"]
    for item in found["lines"]:
        assert " ".join(item["given"]).split() == \
            " ".join(item["truth"]).split()
        assert item["given"] != item["truth"]


def _script():
    path = Path(__file__).resolve().parents[1] / "tools" / "llm_host.py"
    spec = importlib.util.spec_from_file_location("llm_host", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_script_judges_words_and_lines(monkeypatch) -> None:
    script = _script()
    assert script._near(["he?lo", "hcllo"], "say hello to me") == "hello"
    # v1.0.240: each word is asked twice (with and without the lyrics)
    answers = iter([("hello", 0.5), ("hallo", 0.5),
                    ("one two | three four", 1.0)])
    monkeypatch.setattr(script, "ask", lambda messages, most=4:
                        next(answers))
    words = script.problem_words([{"lyric": "say hello", "line": ["[?]"],
                                   "readings": ["he?lo", "hcllo"],
                                   "truth": "Hello", "before": []}])
    assert words["words_llm"] == 1 and words["words_near"] == 1
    lines = script.line_splits([{"lyric": "x", "before": [],
                                 "given": ["one two three four"],
                                 "truth": ["one two", "three four"]}])
    assert lines["lines_llm"] == 1 and lines["s_per_line"] == 1.0
