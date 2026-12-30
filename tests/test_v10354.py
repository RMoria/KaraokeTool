"""v1.0.354: every computer kept at work, C.12 with the right discs, and
medleys whose lyrics are another song's."""
from __future__ import annotations

import inspect


def test_version() -> None:
    from modules import __version__

    assert __version__


def test_c22_hands_out_the_next_portion_in_time() -> None:
    from modules import two_readers

    said = inspect.getsource(two_readers.run)
    assert "feed=feed" in said and "REFILL" in said
    assert two_readers.REFILL < sum(two_readers.PORTION.values())


def test_the_spoilt_discs_first(tmp_path, monkeypatch) -> None:
    from modules import cdg_reread

    said = inspect.getsource(cdg_reread.run)
    assert said.index("old = spoilt(") < said.index("in old_readings(")


def _register(tmp_path, monkeypatch, read: list[str]):
    from modules import (library, lyrics_by_words, lyrics_fetch, song_db,
                         song_store)

    db = library.connect(song_db.path_of(tmp_path))
    with db:
        db.execute("INSERT INTO file (path, song_key, name, place, kind, "
                   "status) VALUES ('x', 'band - band medley', "
                   "'Band - Band Medley.cdg', 'karaokecd', 'cdg', "
                   "'present')")
    monkeypatch.setattr(lyrics_by_words, "read_lines",
                        lambda _db, _name: read)
    kept: dict = {}

    class Kept:
        def __init__(self, key) -> None:
            self.key = key

        def write(self, name, text, at=None) -> None:
            kept[self.key, name] = text

        def remove(self, name) -> None:
            kept.pop((self.key, name), None)

    monkeypatch.setattr(lyrics_fetch, "box",
                        lambda a, t_, cache=None: Kept((a, t_)))
    assert song_store
    return db, kept


def test_a_medley_with_the_lyrics_of_another_song(tmp_path,
                                                  monkeypatch) -> None:
    from modules import lyrics_by_words, lyrics_fetch, lyrics_missing

    one = [f"first song line number {word} for you" for word in
           ("apple", "bread", "candle", "dragon", "engine", "forest")]
    two = [f"another tune goes {word} over here" for word in
           ("silver", "golden", "copper", "marble", "velvet", "purple")]
    db, kept = _register(tmp_path, monkeypatch, one + two)
    wrong = lyrics_fetch.Reference("Band", "Band Medley",
                                   ["quite another song"] * 9, ["genius"])
    monkeypatch.setattr(lyrics_fetch, "load_cached", lambda a, t_, *_a, **_k:
                        wrong if t_ == "Band Medley" else None)
    monkeypatch.setattr(lyrics_by_words, "_lyrics_of",
                        lambda _db, value: {"band - one": one}
                        if value.startswith("band") else {})
    done: dict = {}
    names, asked = lyrics_missing.medleys(db, done)
    # half of it is a song that is here, the other piece is looked up
    assert names == {"Band - Band Medley.cdg"}
    assert [row[0] for row in asked] == ["Band - Band Medley.cdg#6"]
    assert asked[0][2] == "Band Medley (6)" and "another" in asked[0][3]
    assert (("Band", "Band Medley"), "reference.json") in kept
    # not again, until that piece was looked up
    assert lyrics_missing.medleys(db, done) == (names, [])
    done["Band - Band Medley.cdg#6"] = done["Band - Band Medley.cdg#"] + 5
    monkeypatch.setattr(lyrics_by_words, "_lyrics_of", lambda _db, _v:
                        {"band - one": one, "band - two": two})
    assert lyrics_missing.medleys(db, done)[1] == []
    assert "velvet" in kept[("Band", "Band Medley"), "medley.txt"]


def test_the_next_piece_is_often_of_the_same_song(monkeypatch) -> None:
    from modules import lyrics_by_words, lyrics_fetch

    song = lyrics_fetch.Reference("Band", "One", [
        "one two three four five six", "seven eight nine ten eleven twelve"])
    monkeypatch.setattr(lyrics_fetch, "search_by_text",
                        lambda *_a: (_ for _ in ()).throw(AssertionError()))
    monkeypatch.setattr(lyrics_by_words, "keep_alias", lambda *_a: None)
    words = "one two three four five six seven eight nine ten eleven " \
        "twelve".split()
    assert lyrics_by_words.on_sites("Band", "Medley (6)", words, None, None,
                                    [song]) is song
