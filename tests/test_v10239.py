"""v1.0.239: what was looked over (config\\omgedraaid.txt) is carried out;
orchestra versions go under the real artist."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace


def _song(db, key, artist_key, artist_name, title, files=()):
    db.execute("INSERT OR IGNORE INTO artist (key, name) VALUES (?,?)",
               (artist_key, artist_name))
    db.execute("INSERT INTO song (key, artist_key, title) VALUES (?,?,?)",
               (key, artist_key, title))
    for file in files:
        db.execute("INSERT INTO file (path, song_key, name, kind) VALUES "
                   "(?,?,?,'cdg')", (file, key, file))


def test_the_review_is_carried_out(tmp_path) -> None:
    from modules import library

    config = tmp_path / "config"
    config.mkdir()
    (config / library.REVIEWED).write_text(
        "# looked over\nomdraaien: caminemos - los panchos\n"
        "blijft: overlanders - michelle\n"
        "twijfel: orkestband back home - golden earring\n",
        encoding="utf-8")
    library._REVIEWED.clear()
    db = library.connect(tmp_path / "kt_songs.db")
    with db:
        _song(db, "caminemos - los panchos", "caminemos", "Caminemos",
              "Los Panchos", ["/a.cdg"])
        _song(db, "orkestband back home - golden earring",
              "orkestband back home", "Orkestband Back Home",
              "Golden Earring", ["/b.cdg"])
        _song(db, "overlanders - michelle", "overlanders", "Overlanders",
              "Michelle", ["/c.cdg"])
    counts = library.carry_out(db, config)
    assert counts == {"turned": 1, "bands": 1, "merged": 0}
    songs = dict(db.execute("SELECT key, title FROM song"))
    assert songs["los panchos - caminemos"] == "Caminemos"
    assert songs["golden earring - back home orkestband"] == \
        "Back Home (orkestband)"
    assert "overlanders - michelle" in songs
    assert db.execute("SELECT name FROM artist WHERE key='los panchos'"
                      ).fetchone()[0] == "Los Panchos"
    assert library.reviewed(config)["keep"] == {"overlanders - michelle"}
    db.close()


def test_a_new_orchestra_file_goes_under_the_artist(tmp_path) -> None:
    from modules import library

    assert library.band_key("orkestband uit m n bol - andre hazes") == (
        "andre hazes - uit m n bol orkestband", "uit m n bol")
    assert library.band_key("golden earring - back home") is None
