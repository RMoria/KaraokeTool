"""v1.0.359: songs under a general name - Christmas, Standards - hold the
lyrics of the song read, not of another by that title."""
from __future__ import annotations

import sqlite3

import pytest


def test_version() -> None:
    from modules import __version__

    assert __version__


@pytest.mark.parametrize("name,general", [
    ("Christmas", True), ("1940s Standards", True), ("Irish Karaoke", True),
    ("Praise & Worship", True), ("TV Theme", True), ("Kinderliedjes", True),
    ("Christmas (with vocals)", True), ("Kids Christmas w-vocal", True),
    ("Cast", False), ("The Band", False), ("1975", False), ("ABBA", False),
    ("Musical Youth", False), ("Big Country", False), ("Love", False),
    ("Blues Brothers", False), ("Bing Christmas-Crosby", False)])
def test_what_is_nobody(name, general) -> None:
    from modules import lyrics_by_words

    assert lyrics_by_words.no_artist(name) is general


def test_a_general_word_is_a_title_too() -> None:
    from modules import lyrics_by_words as by

    assert by.real_names("Queen", "Jazz") == ("Queen", "Jazz")
    assert by.real_names("BANAAN", "Kinderliedjes") == ("Kinderliedjes",
                                                        "BANAAN")


def test_the_lyrics_of_another_song_go(monkeypatch) -> None:
    from modules import lyrics_by_words as by, lyrics_fetch
    from modules import lyrics_missing as lm

    db = sqlite3.connect(":memory:")
    db.executescript(
        "CREATE TABLE file (song_key, name, status);"
        "CREATE TABLE lyrics (song_key); CREATE TABLE reading (name);")
    texts = {"Right": "one two three four five six seven eight nine ten "
                      "eleven twelve", "Wrong": "nothing at all like it",
             "Known": "nothing at all like it", "Real": "never looked at"}
    for title in texts:
        name = f"{'Christmas' if title != 'Real' else 'Slade'} - {title}.cdg"
        db.execute("INSERT INTO file VALUES (?, ?, 'present')", (title, name))
        db.execute("INSERT INTO lyrics VALUES (?)", (title,))
        db.execute("INSERT INTO reading VALUES (?)", (name,))
    monkeypatch.setattr(by, "read_lines", lambda _db, _n: [texts["Right"]])
    monkeypatch.setattr(lyrics_fetch, "load_cached", lambda artist, title:
                        lyrics_fetch.Reference(artist, title, [texts[title]],
                                               [], []))
    monkeypatch.setattr(by, "own_song", lambda _db, title, _w:
                        ("Slade", "Known") if title == "Known" else None)
    gone, alias = [], []
    monkeypatch.setattr(by, "drop", lambda _a, title: gone.append(title))
    monkeypatch.setattr(by, "keep_alias", lambda _k, *who: alias.append(who))
    monkeypatch.setattr(lm.logger, "info", lambda *_a: None)
    done: dict = {"Christmas - Wrong.cdg": 1.0}
    assert lm.collections(db, done) == [("Wrong", "Christmas - Wrong.cdg")]
    assert sorted(gone) == ["Known", "Wrong"] and alias == [("Slade",
                                                             "Known")]
    assert "Christmas - Wrong.cdg" not in done      # looked for again
    assert lm.collections(db, done) == []           # and held once


def test_k7_asks_the_register_what_is_here(tmp_path, monkeypatch) -> None:
    kd = pytest.importorskip("private.karafun_download")
    from modules import library, song_db

    monkeypatch.setattr(kd, "here", lambda _f: {"from the folders": 1})
    assert kd.songs_here(tmp_path, tmp_path) == {"from the folders"}
    path = song_db.path_of(tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = library.connect(path)
    with db:
        for name, kind, status in (("A - One.cdg", "cdg", "present"),
                                   ("B - Two.mp3", "mp3", "present"),
                                   ("C - Three.mp4", "video", "gone")):
            db.execute("INSERT INTO file (path, song_key, name, kind, status)"
                       " VALUES (?, ?, ?, ?, ?)", (name, name, name, kind,
                                                   status))
    db.close()
    assert kd.songs_here(tmp_path, tmp_path) == {kd.song_key("A - One.cdg")}


def test_one_known_address_is_enough_to_begin(tmp_path, monkeypatch) -> None:
    from types import SimpleNamespace

    from modules import download_route as dr

    seen = []

    def run(_c, jobs, stop, on_answer, _wait):
        seen.append(stop())                             # nobody answered
        on_answer({"job": jobs[0], "result": {"result": {"ip": "5.5.5.5"}}})
        seen.append(stop())
    monkeypatch.setattr(dr, "_run", run)
    monkeypatch.setattr(dr, "ASK_MORE_S", -1.0)
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path))
    assert dr.ask_ips(context, ["Freek", "Nel"], lambda: False) == {
        "Freek": "5.5.5.5"}
    assert seen == [False, True]
