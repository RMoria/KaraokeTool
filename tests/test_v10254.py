"""v1.0.254: every site's text of a song kept and used; the sites
weighted by how far they were right."""
from __future__ import annotations

import json
import sqlite3
import zlib


def test_another_sites_word_confirms_a_word_in_doubt() -> None:
    from modules import cdg_survey

    def word(text, x):
        return {"text": text, "x0": x, "x1": x + 40, "confirmed": "sound"}

    song = {"lines": [{"words": [word("hold", 0), word("me", 50),
                                 word("tight", 100)]}]}
    found = cdg_survey.mark_short_words(song, ["hold me close"], None,
                                        [["hold me tight"]])
    tight = song["lines"][0]["words"][2]
    assert found["other_site"] == 1 and tight["confirmed"] == "lyrics"
    song = {"lines": [{"words": [word("hold", 0), word("me", 50),
                                 word("tight", 100)]}]}
    cdg_survey.mark_short_words(song, ["hold me close"])
    assert "differs" in song["lines"][0]["words"][2]


def test_the_most_trusted_site_wins_a_tie(tmp_path, monkeypatch) -> None:
    from modules import case_rules, lyrics_fetch

    monkeypatch.setattr(case_rules, "PROGRAM_CONFIG", tmp_path)
    lyrics_fetch._WEIGHTS.clear()
    (tmp_path / "site_weights.json").write_text(json.dumps(
        {"sites": {"a": 0.6, "b": 0.9}}), encoding="utf-8")
    lines = [f"line {n} of the song" for n in range(8)]
    found = lyrics_fetch.consensus({"a": lines, "b": list(lines)})
    assert found.lines == lines and found.sources[0] in ("a", "b")
    weights = lyrics_fetch.site_weights()
    assert weights["b"] > weights["a"]
    lyrics_fetch._WEIGHTS.clear()


def _db(tmp_path):
    db = sqlite3.connect(tmp_path / "x.db")
    db.execute("CREATE TABLE lyrics (cache_key TEXT, source TEXT, "
               "song_key TEXT, data BLOB, chosen INTEGER)")
    db.execute("CREATE TABLE reading (place TEXT, name TEXT, data BLOB)")
    db.execute("CREATE TABLE file (name TEXT, song_key TEXT)")
    return db


def test_songs_not_asked_of_every_site(tmp_path) -> None:
    from modules import lyrics_versions

    db = _db(tmp_path)
    for key, asked in (("a", ["genius"]), ("b", ["genius", "lrclib"])):
        db.execute("INSERT INTO lyrics VALUES (?,?,?,?,1)", (
            key, "reference.json", key, zlib.compress(json.dumps(
                {"artist": "A", "title": key, "lines": ["x"],
                 "asked": asked}).encode())))
    found = lyrics_versions.wanted(db, ["genius", "lrclib"])
    assert found == [("a", "A", "a", ("lrclib",))]


def test_a_new_version_is_put_beside(tmp_path, monkeypatch) -> None:
    from modules import lyrics_fetch, lyrics_versions, song_store

    monkeypatch.setattr(song_store, "here", lambda: False)
    box = lyrics_fetch.Box(tmp_path / "a_b", False)
    lines = [f"line {n} of the song" for n in range(8)]
    box.write("genius.txt", "\n".join(lines))
    box.write("reference.json", json.dumps(
        {"artist": "A", "title": "B", "lines": lines, "sources": ["genius"],
         "asked": ["genius"]}))
    grown = lyrics_versions.merge({"folders": {"a_b": {
        "lrclib.txt": "\n".join(lines),
        "reference.json": json.dumps({"asked": ["lrclib"]})}}},
        cache=tmp_path, active=["genius", "lrclib"])
    data = json.loads(box.read("reference.json"))
    assert grown == 1 and set(data["asked"]) == {"genius", "lrclib"}
    assert set(data["sources"]) == {"genius", "lrclib"}


def test_c17_is_a_test() -> None:
    from modules import experiments

    assert "C.17" in [action.code for action in experiments.actions()]
