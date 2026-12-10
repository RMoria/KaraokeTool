"""v1.0.247: a reading that cannot be kept waits and is kept later; a much
smaller register is not copied over its backup (v1.0.261: the model's
earlier answers are asked again instead of marked)."""
from __future__ import annotations

import inspect
import os
import sqlite3
from pathlib import Path


def test_a_reading_not_kept_waits() -> None:
    from modules import cdg_survey

    source = inspect.getsource(cdg_survey.run)
    assert "park(name, song)" in source and "keep_parked()" in source
    assert cdg_survey.UNSAVED_AGAIN_S <= 600


def _register(path: Path, songs: int) -> None:
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE song (key TEXT PRIMARY KEY)")
    db.executemany("INSERT INTO song VALUES (?)",
                   [(f"s{n}",) for n in range(songs)])
    db.commit()
    db.close()


def test_an_emptied_register_is_not_copied_over(tmp_path) -> None:
    from modules import song_db

    path, folder = tmp_path / "kt_songs.db", tmp_path / "backup"
    _register(path, 100)
    assert song_db.backup(path, folder) == folder / "kt_songs.db"
    os.remove(path)
    _register(path, 10)
    assert song_db.shrunk(path, folder / "kt_songs.db")
    song_db.backup(path, folder)
    assert song_db._songs(folder / "kt_songs.db") == 100     # kept
    os.remove(path)
    _register(path, 98)
    assert not song_db.shrunk(path, folder / "kt_songs.db")
