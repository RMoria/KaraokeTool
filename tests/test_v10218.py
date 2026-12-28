"""v1.0.218: the register as the one database of the songs - artist,
song, file, reading, lyrics, link, event (M.6: tests/test_v10219.py)."""
from __future__ import annotations

from modules import library as lib
from modules import song_db

M = r"\\10.0.0.242\g\kt_media"


def _rows(*paths):
    return [[path, 10, 1.0, "", ""] for path in paths]


def test_the_tables_of_before_come_over_without_a_scan(tmp_path) -> None:
    path = tmp_path / "kt_songs.db"
    db = song_db.connect(path)
    db.executescript("""
CREATE TABLE songs (key TEXT PRIMARY KEY, artist TEXT, title TEXT,
    language TEXT DEFAULT '', best TEXT DEFAULT '', updated REAL);
CREATE TABLE versions (path TEXT PRIMARY KEY, song TEXT NOT NULL,
    kind TEXT NOT NULL, size INTEGER, mtime REAL, background INTEGER
    DEFAULT 0, sound TEXT DEFAULT '', timing TEXT DEFAULT '',
    language TEXT DEFAULT '', updated REAL);""")
    db.execute("INSERT INTO songs VALUES ('abba - sos', 'ABBA', 'SOS', '', "
               "'cdg', 1.0)")
    db.execute("INSERT INTO versions (path, song, kind, size, mtime, "
               "background) VALUES (?, 'abba - sos', 'cdg', 5, 1.0, 1)",
               (M + r"\cd_collectie\ABBA - SOS.cdg",))
    db.commit()
    db.close()
    db = lib.connect(path)
    tables = {row[0] for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"artist", "song", "file", "reading", "lyrics", "link",
            "event", "discs"} <= tables
    assert "songs" not in tables and "versions" not in tables
    row = db.execute("SELECT song_key, name, place, kind, status FROM file"
                     ).fetchone()
    assert tuple(row) == ("abba - sos", "ABBA - SOS.cdg", "cd_collectie",
                          "cdg", "present")
    assert db.execute("SELECT artist_key, best FROM song").fetchone()[:] \
        == ("abba", "cdg")
    assert db.execute("SELECT name FROM artist").fetchone()[0] == "ABBA"
    # a move from before is no event: nothing happened to the file
    assert db.execute("SELECT COUNT(*) FROM event").fetchone()[0] == 0


def test_what_happens_to_a_file_is_an_event_and_gone_is_kept(tmp_path):
    db = lib.connect(tmp_path / "kt_songs.db")
    cdg = M + r"\karaokevideo\karaokecd\ABBA - SOS.cdg"
    twin = M + r"\cd_collectie\ABBA - SOS.cdg"
    with db:
        lib.settle(db, lib.put(db, _rows(cdg, twin)))
    assert db.execute("SELECT double_of FROM file WHERE path=?", (twin,)
                      ).fetchone()[0] == ""
    assert db.execute("SELECT double_of FROM file WHERE path=?", (cdg,)
                      ).fetchone()[0] == twin          # same kind and size
    with db:
        lib.settle(db, lib.drop(db, [cdg]))
    assert db.execute("SELECT status FROM file WHERE path=?", (cdg,)
                      ).fetchone()[0] == "gone"
    whats = [row[0] for row in db.execute(
        "SELECT what FROM event WHERE path=? ORDER BY id", (cdg,))]
    assert whats == ["in", "gone"]
    assert lib.paths_under(M + r"\karaokevideo\karaokecd", ("cdg",),
                           db_path=tmp_path / "kt_songs.db") is None


def test_the_language_comes_from_the_register_not_twice(tmp_path) -> None:
    db = lib.connect(tmp_path / "kt_songs.db")
    with db:
        db.execute("INSERT INTO discs (place, name, language) VALUES "
                   "('collection', 'Doe Maar - Sinds 1 Dag Of 2.cdg', 'nl'), "
                   "('collection', 'Doe Maar - Pa.cdg', 'nl')")
        lib.settle(db, lib.put(db, _rows(
            M + r"\cd_collectie\Doe Maar - Pa.cdg",
            M + r"\cd_collectie\Doe Maar - Sinds 1 Dag Of 2.cdg",
            M + r"\karaokevideo\karafun\Doe Maar - Watching The Detectives"
                ".mp4")))
    found = {row[0]: (row[1], row[2]) for row in db.execute(
        "SELECT key, language, language_from FROM song")}
    assert found["doe maar - sinds 1 dag of 2"] == ("nl", "disc")
    assert found["doe maar - watching the detectives"] == ("nl", "artist")
    assert db.execute("SELECT dutch FROM artist WHERE key='doe maar'"
                      ).fetchone()[0] == 1
    columns = {row[1] for row in db.execute("PRAGMA table_info(file)")}
    assert "language" not in columns                 # in discs, once
