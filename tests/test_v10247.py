"""v1.0.247: a reading that cannot be kept waits and is kept later; the
model's earlier answers get the lyrics' mark; a much smaller register is
not copied over its backup."""
from __future__ import annotations

import importlib.util
import inspect
import json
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


def test_earlier_answers_get_the_lyrics_mark(tmp_path) -> None:
    path = Path(__file__).resolve().parents[1] / "tools" / "llm_host.py"
    spec = importlib.util.spec_from_file_location("llm_host", path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    base = tmp_path / "t"
    (base / "open").mkdir(parents=True)
    (base / "answers_llm").mkdir()
    (base / "open" / "cd_a.json").write_text(json.dumps({"words": [
        {"id": "1", "offered": ["lave", "love"], "why": "differs"},
        {"id": "2", "offered": ["hcllo", "hello"], "why": "reader"}]}),
        encoding="utf-8")
    answer = base / "answers_llm" / "cd_a.json"
    answer.write_text(json.dumps({"answers": {
        "1": {"choice": "love"}, "2": {"choice": "hello"}}}),
        encoding="utf-8")
    stamp = (base / "open" / "cd_a.json").stat().st_mtime + 10
    os.utime(answer, (stamp, stamp))
    out = script.open_words({"folder": str(base)})
    found = json.loads(answer.read_text(encoding="utf-8"))
    assert found["answers"]["1"]["with"] == "lyrics"
    assert "with" not in found["answers"]["2"]
    assert out["open_marked"] == 1 and out["open_words"] == 0
    again = script.open_words({"folder": str(base)})
    assert "open_marked" not in again
