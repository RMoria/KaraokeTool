"""v1.0.237: E.19 (help for the problem words: word list, Microsoft Word,
a gap model); "Title - Artist" turned the right way; lyrics asked with
the title's variants and the name turned round."""
from __future__ import annotations

from types import SimpleNamespace


def test_e19_counts_each_way() -> None:
    from modules import word_help

    items = [{"key": "a", "truth": "Hello", "lyric": "say hello now",
              "readings": ["he?lo", "hcllo"], "line": ["say", "[?]"],
              "before": [], "language": "en"},
             {"key": "b", "truth": "world", "lyric": "", "readings":
              ["wor?d", "worid"], "line": ["[?]"], "before": [],
              "language": "en"}]

    class Gap:
        @staticmethod
        def choose(item, candidates):
            return item["truth"].lower() if item["truth"].lower() in \
                candidates else candidates[0]

    found = word_help.judge(
        items, words_of=lambda lang: {"hello", "world", "word"},
        suggest=lambda items: ([["hello", "hallo"], ["world"]],
                               {"1033": True}), gap=Gap())
    assert found["near_right"] == 1          # no lyrics for the second
    assert found["dict_right"] == 2 and found["word_right"] == 2
    assert found["mlm_right"] == 2 and found["combo_right"] == 2
    assert found["word_languages"] == {"1033": True}


def test_e19_begins_beside_the_others() -> None:
    from modules import experiments, gui

    assert "E.19" in gui.ASIDE_HERE
    assert "E.19" in [a.code for a in experiments.actions()]


def _register(tmp_path):
    from modules import library

    db = library.connect(tmp_path / "kt_songs.db")
    with db:
        for n in range(4):
            db.execute("INSERT INTO song (key, artist_key, title) VALUES "
                       "(?, 'nena', ?)", (f"nena - song{n}", f"song{n}"))
        db.execute("INSERT INTO song (key, artist_key, title) VALUES "
                   "('nena - 99 red balloons', 'nena', '99 Red Balloons')")
        db.execute("INSERT INTO song (key, artist_key, title) VALUES "
                   "('99 red balloons - nena', '99 red balloons', 'Nena')")
        db.execute("INSERT INTO file (path, song_key, name, kind) VALUES "
                   "('/x.cdg', '99 red balloons - nena', 'x.cdg', 'cdg')")
        db.execute("INSERT INTO song (key, artist_key, title) VALUES "
                   "('dream - nena', 'dream', 'Nena')")
    return db


def test_a_song_turned_round_becomes_the_song(tmp_path) -> None:
    from modules import library

    db = _register(tmp_path)
    found = library.unturn(db)
    assert found["turned"] == 1 and found["maybe"] == ["dream - nena"]
    assert db.execute("SELECT song_key FROM file").fetchone()[0] == \
        "nena - 99 red balloons"
    assert not db.execute("SELECT 1 FROM song WHERE key='99 red balloons "
                          "- nena'").fetchone()
    # a new file named the wrong way round goes to the song
    assert library.turned_round(db, "99 red balloons - nena",
                                "nena - 99 red balloons")
    assert not library.turned_round(db, "nena - song1", "song1 - nena")
    db.close()


def test_lyrics_are_asked_with_the_title_varied_and_turned() -> None:
    from modules.lyrics_fetch import search_variants

    asked = search_variants("Elton John", "Emperor's New Clothes")
    assert ("Elton John", "The Emperor's New Clothes") in asked
    # v1.0.259: after the name turned round, the title cut short
    assert asked[-2:] == [("Emperor's New Clothes", "Elton John"),
                          ("Elton John", "Emperor's New")]
    assert ("Elton John", "Help") in search_variants("Elton John",
                                                     "The Help")
