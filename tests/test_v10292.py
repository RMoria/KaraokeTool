"""v1.0.292: K.12 no longer falls; the storage's reading tasks are light;
answers read once; abandoned answers aside; Demucs for listening and the
karaoke version kept; a better one by Roformer when nothing else waits."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_k12_keeps_its_refusal_list() -> None:
    text = (ROOT / "private" / "karafun_download" / "nl_karaoke.py") \
        .read_text(encoding="utf-8")
    assert "made, _refused, said" not in text


def test_the_storage_reading_tasks_are_light() -> None:
    from modules import extra_lanes

    assert "storage:lib_listing" in extra_lanes.light_classes()


def test_answers_are_read_once(tmp_path, monkeypatch) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.done / "a.json").write_text(json.dumps({"job": {"id": "a"}}))
    read = []
    real = work_queue._read_json
    monkeypatch.setattr(work_queue, "_read_json",
                        lambda path: read.append(path) or real(path))
    assert len(queue.answers()) == 1 and len(queue.answers()) == 1
    assert len(read) == 1
    (queue.done / "a.json").write_text(json.dumps({"job": {"id": "a"},
                                                   "more": 1}))
    assert queue.answers()[0]["more"] == 1


def test_an_abandoned_answer_goes_aside(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    old = queue.done / "old.json"
    old.write_text("{}")
    past = time.time() - work_queue.ANSWER_LEFT_S - 10
    os.utime(old, (past, past))
    (queue.done / "new.json").write_text("{}")
    work_queue._TIDIED.pop(str(queue.root), None)
    queue._tidy_leftovers()
    assert not old.exists() and (queue.done / "new.json").exists()
    assert list((queue.root / "_to_delete").rglob("old.json"))


def test_listening_separates_with_demucs() -> None:
    text = (ROOT / "modules" / "carnaval_listen.py").read_text(
        encoding="utf-8")
    body = text[text.index("def run_round"):text.index("def karaoke_place")]
    assert "roformer" not in body.lower().replace("roformer only when",
                                                  "")
    assert "KARAOKE_FILE" in body


def test_the_karaoke_version_is_kept_and_follows(tmp_path) -> None:
    from types import SimpleNamespace

    from modules import carnaval_listen

    out = tmp_path / "out"
    out.mkdir()
    (out / "karaoke.mp3").write_bytes(b"k")
    queue = SimpleNamespace(out_dir=lambda job_id: out)
    song = tmp_path / "carnaval_mp3" / "A - B.mp3"
    song.parent.mkdir()
    song.write_bytes(b"s")
    assert carnaval_listen.keep_karaoke(queue, {"id": "x"},
                                        {"karaoke": "karaoke.mp3"}, song)
    place = song.parent / "karaoke" / "A - B.mp3"
    assert place.read_bytes() == b"k"
    assert carnaval_listen.to_read(song, {"words": []})
    assert (tmp_path / "carnaval_read" / "karaoke" / "A - B.mp3").exists()


def test_better_karaoke_waits_for_c16_and_others() -> None:
    from modules import karaoke_better

    statuses = [
        {"worker": "Dell-cpu", "state": "waiting",
         "can": ["roformer", "llm_cpu"]},
        {"worker": "BarWin10-cpu", "state": "waiting", "can": ["roformer"]},
        {"worker": "MiniPC3-cpu", "state": "working", "can": ["roformer"]},
        {"worker": "X-cpu", "state": "waiting", "can": ["demucs"]}]
    assert karaoke_better.free_hosts(statuses, True) == ["BarWin10"]
    assert karaoke_better.free_hosts(statuses, False) == ["BarWin10",
                                                          "Dell"]


def test_better_karaoke_replaces_the_old_one(tmp_path) -> None:
    from types import SimpleNamespace

    from modules import karaoke_better

    out = tmp_path / "out"
    out.mkdir()
    (out / "karaoke.mp3").write_bytes(b"new")
    queue = SimpleNamespace(out_dir=lambda job_id: out)
    song = tmp_path / "carnaval_read" / "A - B.mp3"
    (song.parent / "karaoke").mkdir(parents=True)
    song.write_bytes(b"s")
    (song.parent / "karaoke" / "A - B.mp3").write_bytes(b"old")
    kept = karaoke_better.keep(queue, {"id": "x"},
                               {"karaoke": "karaoke.mp3"}, song)
    assert Path(kept).read_bytes() == b"new"
    assert list((tmp_path / "_to_delete").rglob("A - B.mp3"))


def test_the_kind_is_known_to_the_helpers() -> None:
    from modules import karaoke_better, queue_jobs

    assert karaoke_better.JOB_KIND in queue_jobs.handlers()
