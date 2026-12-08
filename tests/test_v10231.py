"""v1.0.231: E.18 found no pairs - the lyrics the program chose are the
lines of ``reference.json`` (plain texts), which were not read."""
from __future__ import annotations

import json
import zlib


def test_the_lines_of_a_reference_are_its_text() -> None:
    from modules import song_language

    blob = zlib.compress(json.dumps({"artist": "a", "title": "b",
                                     "sources": ["x"],
                                     "lines": ["one two", "three"]})
                         .encode())
    assert song_language.text_of(blob) == "one two three"


def test_the_pairs_take_the_reference_first(tmp_path) -> None:
    from modules import library, llm_trial

    db = library.connect(tmp_path / "kt_songs.db")
    words = " ".join(f"w{n}" for n in range(40))
    with db:
        for key in ("s1", "s2"):
            db.execute("INSERT INTO song (key, artist_key, title) VALUES "
                       "(?, 'a', ?)", (key, key))
            db.execute("INSERT INTO file (path, song_key, name, kind) VALUES "
                       "(?, ?, ?, '100')", (f"/{key}", key, f"{key}.cdg"))
            db.execute("INSERT INTO reading (place, name, data) VALUES "
                       "('karaokecd_read', ?, ?)", (f"{key}.cdg", zlib.compress(
                           json.dumps({"lines": [{"text": words}]})
                           .encode())))
            db.execute("INSERT INTO lyrics (cache_key, source, song_key, "
                       "data, chosen) VALUES (?, 'reference.json', ?, ?, 1)",
                       (key, key, zlib.compress(json.dumps(
                           {"sources": ["x"], "lines": [words]}).encode())))
            db.execute("INSERT INTO lyrics (cache_key, source, song_key, "
                       "data) VALUES (?, 'other.txt', ?, ?)",
                       (key, key, zlib.compress(b"short")))
    found = llm_trial.pairs(db, 2)
    db.close()
    assert len(found) == 2
    assert all(item["lyric"] == words for item in found)
    assert {item["key"] for item in found} == {"s1", "s2"}
