"""v1.0.230: E.18 - a small language model on Pav, Pav kept for it; the
queue's files written again when a reader holds them a moment."""
from __future__ import annotations

import json
import time
import zlib
from pathlib import Path


def _put(queue, job_id: str, **extra) -> None:
    job = {"id": job_id, "kind": "x", "label": job_id, "needs": [], **extra}
    (queue.jobs / f"{job_id}.json").write_text(json.dumps(job))


def test_a_kept_computer_takes_only_the_exclusive_round(tmp_path) -> None:
    from modules import work_queue as wq

    queue = wq.Queue(tmp_path / "kt_work").ensure()
    _put(queue, "a")
    _put(queue, "b", exclusive=True, **{"for": "Pav"})
    queue.reserve("Pav", "E.18", 1.0)
    assert queue.claim("Pav-extra1", "1.0.230")[0] is None   # v1.0.332
    job, _ = queue.claim("Pav-cpu", "1.0.230")
    assert job["id"] == "b"
    assert queue.claim("Pav-cpu", "1.0.230")[0] is None
    # another computer goes on as before
    assert queue.claim("Dell-cpu", "1.0.230")[0]["id"] == "a"
    queue.reserve("", "E.18", 0)
    assert queue.reserved() is None


def test_a_reservation_lapses(tmp_path) -> None:
    from modules import work_queue as wq

    queue = wq.Queue(tmp_path / "kt_work").ensure()
    (queue.root / wq.RESERVED).write_text(json.dumps(
        {"host": "Pav", "until": time.time() - 1}))
    _put(queue, "a")
    assert queue.reserved() is None
    assert queue.claim("Pav-cpu", "1.0.230")[0]["id"] == "a"


def test_a_refused_replace_is_tried_again(tmp_path, monkeypatch) -> None:
    from modules import work_queue as wq

    real = wq.os.replace
    tries = []

    def replace(source, target):
        tries.append(1)
        if len(tries) < 3:
            raise PermissionError(5, "Toegang geweigerd")
        real(source, target)

    monkeypatch.setattr(wq.os, "replace", replace)
    monkeypatch.setattr(wq.time, "sleep", lambda s: None)
    wq._write_json(tmp_path / "order.json", {"a": 1})
    assert json.loads((tmp_path / "order.json").read_text()) == {"a": 1}
    assert len(tries) == 3


def test_the_pairs_are_half_the_same_song(tmp_path) -> None:
    from modules import library, llm_trial

    db = library.connect(tmp_path / "kt_songs.db")
    with db:
        for number in range(6):
            key = f"s{number}"
            db.execute("INSERT INTO song (key, artist_key, title, language, "
                       "language_from) VALUES (?, 'a', ?, 'en', 'disc')",
                       (key, key))
            db.execute("INSERT INTO file (path, song_key, name, kind) VALUES "
                       "(?, ?, ?, '100')", (f"/{key}.cdg", key, f"{key}.cdg"))
            words = [{"text": f"{key}w{n}"} for n in range(40)]
            db.execute("INSERT INTO reading (place, name, data) VALUES "
                       "('karaokecd_read', ?, ?)", (f"{key}.cdg", zlib.compress(
                           json.dumps({"lines": [{"words": words}]})
                           .encode())))
            db.execute("INSERT INTO lyrics (cache_key, source, song_key, "
                       "data) VALUES (?, 'x', ?, ?)", (key, key, zlib.compress(
                           " ".join(f"{key}w{n}" for n in range(40))
                           .encode())))
    found = llm_trial.pairs(db, 6)
    db.close()
    assert len(found) == 6
    assert sum(item["same"] for item in found) == 3
    for item in found:
        own = item["read"].split()[0][:2] == item["lyric"].split()[0][:2]
        assert own == item["same"]
        assert bool(item["language"]) == item["same"]


def test_the_script_clears_up_and_keeps_the_processor_low() -> None:
    source = (Path(__file__).resolve().parents[1] / "tools" /
              "llm_host.py").read_text(encoding="utf-8")
    assert "shutil.rmtree(BASE" in source and '"-ngl"' in source
    assert 'str(cpu_threads() if CPU["on"] else 2)' in source
    assert "RESULT" in source


def test_a_script_on_one_helper_begins_at_once() -> None:
    import inspect

    from modules import gui, work_queue

    assert {"E.17", "E.18"} <= set(gui.ASIDE_HERE)
    assert "pending[0].code in ASIDE_HERE" in inspect.getsource(gui)


def test_m8_writes_its_portion_at_once(tmp_path) -> None:
    import inspect

    from modules import song_language

    source = inspect.getsource(song_language.run)
    assert "executemany" in source
    # the judging happens before the write, not inside it
    assert source.index("judge(text, detect)") < source.index("with db:")
