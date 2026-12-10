"""v1.0.259: lyrics looked up without the maker's mark ("[SC Karaoke]");
what was kept under the old name moved once (M.13)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path


def test_the_makers_mark_is_left_out() -> None:
    from modules import cdg_truth

    for name, wanted in (
            ("Neil Diamond - Shilo [SC Karaoke].cdg", ("Neil Diamond",
                                                       "Shilo")),
            ("A - B [#Z Karaoke].cdg", ("A", "B")),
            ("A - B [Spanish Karaoke].cdg", ("A", "B")),
            ("A - B (Karaoke Version).cdg", ("A", "B")),
            ("SF278-16 - Abba - Waterloo.cdg", ("Abba", "Waterloo")),
            ("A - Karaoke.cdg", ("A", "Karaoke"))):
        assert cdg_truth.search_names(Path(name)) == wanted, name


def _db():
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE lyrics (cache_key TEXT, source TEXT, "
               "song_key TEXT DEFAULT '', data BLOB, fetched_at REAL, "
               "chosen INTEGER DEFAULT 0, PRIMARY KEY (cache_key, source))")
    return db


def test_kept_texts_move_to_the_new_name() -> None:
    from modules import lyrics_keys

    changed = lyrics_keys.moves(["Neil Diamond - Shilo [SC Karaoke].cdg",
                                 "Neil Diamond - Shilo [SF Karaoke].cdg",
                                 "Abba - Waterloo.cdg",
                                 "X - Gone [MM Karaoke].cdg"])
    assert changed == {"neil-diamond-shilo-sc-karaoke": "neil-diamond-shilo",
                       "neil-diamond-shilo-sf-karaoke": "neil-diamond-shilo",
                       "x-gone-mm-karaoke": "x-gone"}
    db = _db()
    rows = [("neil-diamond-shilo-sf-karaoke", "nothing.json"),
            ("neil-diamond-shilo-sc-karaoke", "reference.json"),
            ("neil-diamond-shilo-sc-karaoke", "genius.txt"),
            ("neil-diamond-shilo", "nothing.json"),
            ("x-gone-mm-karaoke", "nothing.json")]
    db.executemany("INSERT INTO lyrics (cache_key, source) VALUES (?, ?)",
                   rows)
    counts = lyrics_keys.apply(db, changed)
    have = sorted(db.execute("SELECT cache_key, source FROM lyrics"))
    assert have == [("neil-diamond-shilo", "genius.txt"),
                    ("neil-diamond-shilo", "reference.json")]
    assert counts == {"moved": 1, "again": 2, "kept": 0}


def test_m13_runs_once_at_the_start() -> None:
    import inspect

    from modules import library

    assert "lyrics_keys.run(context)" in inspect.getsource(
        library.keep_in_step)


def test_a_song_found_another_way_is_kept_under_the_name_asked(tmp_path
                                                               ) -> None:
    from modules import lyrics_fetch

    asked = []

    def fake_one(artist, title, **kwargs):
        asked.append((artist, title))
        if title == "Shilo":
            reference = lyrics_fetch.Reference(artist, title, ["a", "b"],
                                               ["genius"], [], 100.0)
            kept = lyrics_fetch.box(artist, title, tmp_path)
            kept.write("reference.json", json.dumps(reference.as_dict()))
            return reference
        return None

    import pytest
    monkey = pytest.MonkeyPatch()
    monkey.setattr(lyrics_fetch, "fetch_one", fake_one)
    try:
        found = lyrics_fetch.fetch_reference("Neil Diamond", "Shilo Live",
                                             cache=tmp_path)
    finally:
        monkey.undo()
    assert found is not None and found.title == "Shilo"
    assert lyrics_fetch.is_cached("Neil Diamond", "Shilo Live", tmp_path)
    again = lyrics_fetch.load_cached("Neil Diamond", "Shilo Live", tmp_path)
    assert again is not None and again.title == "Shilo"


def test_more_ways_to_ask() -> None:
    from modules import lyrics_fetch

    ways = lyrics_fetch.search_variants("Neil Diamond", "Tennessee Moon")
    assert ("Neil Diamond", "Tennessee") in ways
    ways = lyrics_fetch.search_variants("A", "Song Title feat. B")
    assert ("A", "Song Title") in ways
    ways = lyrics_fetch.search_variants("Abba", "Dancing Queen - Live")
    assert ("Abba", "Dancing Queen") in ways
    assert len(lyrics_fetch.search_variants(
        "A Ft B", "One Two Three, The")) <= lyrics_fetch.MAX_VARIANTS


def test_a_song_kept_under_another_way_gets_that_name() -> None:
    from modules import lyrics_fetch, lyrics_keys

    db = _db()
    db.executemany("INSERT INTO lyrics (cache_key, source) VALUES (?, ?)",
                   [("neil-diamond-tennessee", "reference.json"),
                    ("neil-diamond-tennessee-moon-live", "nothing.json")])
    written = lyrics_keys.found_other_way(
        db, ["Neil Diamond - Tennessee Moon Live.cdg",
             "Abba - Waterloo.cdg"])
    assert written == 0                    # three words: two kept, not one
    db.execute("INSERT INTO lyrics (cache_key, source) VALUES (?, ?)",
               ("neil-diamond-tennessee-moon", "reference.json"))
    assert lyrics_keys.found_other_way(
        db, ["Neil Diamond - Tennessee Moon Live.cdg"]) == 1
    rows = dict(db.execute("SELECT source, data FROM lyrics WHERE "
                           "cache_key='neil-diamond-tennessee-moon-live'"))
    assert set(rows) == {lyrics_fetch.ALIAS}
