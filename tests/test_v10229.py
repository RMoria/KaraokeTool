"""v1.0.229: M.8 - the language of a song from what was read of it."""
from __future__ import annotations

import json
import zlib
from pathlib import Path
from types import SimpleNamespace


def _blob(data) -> bytes:
    return zlib.compress(json.dumps(data).encode("utf-8"))


def _register(tmp_path: Path):
    from modules import library

    path = tmp_path / "data" / "kt_songs.db"
    db = library.connect(path)
    rows = [("s1", "nl"), ("s2", "en"), ("s3", ""), ("s4", ""),
            ("s5", "")]
    with db:
        for key, _ in rows:
            db.execute("INSERT INTO song (key, artist_key, title, language) "
                       "VALUES (?, 'a', ?, '')", (key, key))
            db.execute("INSERT INTO file (path, song_key, name, kind) "
                       "VALUES (?, ?, ?, 'cdg')", (f"/{key}.cdg", key,
                                                  f"{key}.cdg"))
        words = [{"text": f"woord{n}"} for n in range(40)]
        db.execute("INSERT INTO reading (place, name, data) VALUES "
                   "('karaokecd', 's1.cdg', ?)",
                   (_blob({"lines": [{"words": words}]}),))
        db.execute("INSERT INTO reading (place, name, data) VALUES "
                   "('karaokecd', 's2.cdg', ?)",
                   (_blob({"lines": [{"text": "kort"}]}),))
        db.execute("INSERT INTO lyrics (cache_key, source, song_key, data) "
                   "VALUES ('c', 'x', 's2', ?)", (zlib.compress(
                       (" ".join(["word"] * 50)).encode()),))
        db.execute("INSERT INTO reading (place, name, data) VALUES "
                   "('karaokecd', 's3.cdg', ?)",
                   (_blob({"lines": [{"words": words}]}),))
    db.close()
    return path


def test_a_clear_text_sets_the_language(tmp_path):
    from modules import library, song_language

    path = _register(tmp_path)

    def detect(sample: str) -> list:
        if "woord" in sample:
            return [("nl", 0.99)]
        return [("en", 0.95)]

    seen = []

    def fake(sample):
        seen.append(sample)
        return detect(sample)

    context = SimpleNamespace(paths=SimpleNamespace(
        config_dir=tmp_path / "config", root=tmp_path))
    counts = song_language.run(context, detect=fake, db_path=path)
    assert counts["songs"] == 5 and counts["set"] == 3
    assert counts["no_text"] == 2
    db = library.connect(path)
    got = dict(db.execute("SELECT key, language || '/' || language_from "
                          "FROM song").fetchall())
    assert got["s1"] == "nl/text"
    assert got["s2"] == "en/text"          # from the lyrics: reading short
    # a language from the text stays when the song is settled again
    library.settle(db, ["s1"])
    assert tuple(db.execute("SELECT language, language_from FROM song WHERE "
                      "key='s1'").fetchone()) == ("nl", "text")
    db.close()
    # the second time: nothing new to do
    again = song_language.run(context, detect=fake, db_path=path)
    assert again["set"] == 0


def test_unsure_is_marked_and_listed(tmp_path) -> None:
    from modules import library, song_language

    path = _register(tmp_path)
    context = SimpleNamespace(paths=SimpleNamespace(
        config_dir=tmp_path / "config", root=tmp_path))
    counts = song_language.run(context, detect=lambda s: [("af", 0.5)],
                               db_path=path)
    assert counts["unsure"] == 3 and counts["set"] == 0
    listed = (tmp_path / "nakijken" / "taal" / "twijfel.csv").read_text(
        encoding="utf-8-sig")
    assert "s1" in listed and "af" in listed
    db = library.connect(path)
    library.settle(db, ["s1"])                  # its files changed: again
    assert db.execute("SELECT language_from FROM song WHERE key='s1'"
                      ).fetchone()[0] == ""
    db.close()


def test_too_few_words_tell_nothing() -> None:
    from modules import song_language

    assert song_language.judge("one two three", lambda s: [("en", 1.0)]) \
        == ("", 0.0, 3)
