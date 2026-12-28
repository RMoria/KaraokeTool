"""v1.0.299: a pause of everything for some minutes (60 by default): no
lane takes a round, no lane comes or goes, the helpers stay open, and
everything goes on by itself when the time is up."""
from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace

import pytest


def test_pause_and_go_on(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    assert queue.paused_until() == 0.0
    until = queue.pause_all()
    assert 59 * 60 < until - time.time() <= 60 * 60
    assert queue.paused_until() == until
    queue.resume_all()
    assert queue.paused_until() == 0.0


def test_a_pause_ends_by_itself(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.root / work_queue.PAUSE_FILE).write_text(json.dumps(
        {"until": time.time() - 5}))
    assert queue.paused_until() == 0.0
    (queue.root / work_queue.PAUSE_FILE).write_text("not json")
    assert queue.paused_until() == 0.0          # unreadable: work goes on


def test_a_lane_waits_during_the_pause(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.pause_all(5)
    work_queue._PAUSED.update(root="", read=0.0)
    (queue.jobs / "a.json").write_text(json.dumps(
        {"id": "a", "kind": "k", "label": "a"}))
    said, done, looks = [], [], {"n": 0}
    states = []
    real = queue.status

    def status(worker, state, *args, **kwargs):
        states.append(state)
        return real(worker, state, *args, **kwargs)

    queue.status = status

    def stop() -> bool:
        looks["n"] += 1
        return looks["n"] > 3

    work_queue._work(queue, "PC-cpu", "cpu", "v", {"k": lambda *a: done
                     .append(1) or {}}, stop,
                     say=lambda key, values: said.append(key),
                     idle_s=1, sleep=lambda s: None)
    assert not done and "helper_paused" in said
    assert "paused" in states and "working" not in states
    assert (queue.jobs / "a.json").exists()      # nothing forgotten


def test_no_lane_comes_or_goes(monkeypatch, tmp_path) -> None:
    import inspect

    from tools import helper

    source = inspect.getsource(helper)
    at = source.index("def grow(extras: int) -> int:")
    assert "work_queue.all_paused(queue)" in source[at:at + 2500]


def test_the_web_site_holds_no_round_during_the_pause() -> None:
    import inspect

    relay = pytest.importorskip("parts.relay")
    assert "work_queue.all_paused(q)" in inspect.getsource(
        relay.Publisher.once)
    assert "pause.json" in relay.SMALL_FILES


def test_pause_from_afar(tmp_path, monkeypatch) -> None:
    remote = pytest.importorskip("parts.remote_start")
    from modules import work_queue

    root = tmp_path / "kt_work"
    queue = work_queue.Queue(root).ensure()
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    folder = root / "commands"
    folder.mkdir(exist_ok=True)
    (folder / remote.PAUSE).write_text(json.dumps({"minutes": 30}))
    window = SimpleNamespace(_context=None)
    assert remote.pause_command(window, folder) == "pause"
    assert 29 * 60 < queue.paused_until() - time.time() <= 30 * 60
    assert remote._pause_end(folder)
    (folder / remote.RESUME).write_text("{}")
    assert remote.pause_command(window, folder) == "resume"
    assert queue.paused_until() == 0.0


def test_a_result_waits_for_the_end_of_the_pause(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    work_queue._PAUSED.update(root="", read=0.0)
    (queue.jobs / "a.json").write_text(json.dumps(
        {"id": "a", "kind": "k", "label": "a"}))
    parked = tmp_path / "parked"
    said, looks = [], {"n": 0}

    def handler(job, q, stop):
        queue.pause_all(5)                 # the pause comes meanwhile
        work_queue._PAUSED.update(root="", read=0.0)
        return {"ok": 1}

    def stop() -> bool:
        looks["n"] += 1
        return looks["n"] > 6

    work_queue._work(queue, "PC-cpu", "cpu", "v", {"k": handler}, stop,
                     say=lambda key, values: said.append(key), idle_s=1,
                     sleep=lambda s: None, parked=parked)
    assert "helper_answer_held" in said
    assert not list(queue.done.glob("a*.json"))
    assert (parked / "a.json").exists()
    queue.resume_all()
    work_queue._PAUSED.update(root="", read=0.0)
    assert work_queue._deliver_parked(queue, parked, lambda k, v: None) == 1
    found = json.loads(next(queue.done.glob("a*.json")).read_text())
    assert "held_in_pause" not in json.dumps(found)


def test_nothing_stored_in_the_pause(tmp_path, monkeypatch) -> None:
    from modules import result_store, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.pause_all(5)
    work_queue._PAUSED.update(root="", read=0.0)
    monkeypatch.setenv(work_queue.QUEUE_ENV, str(queue.root))
    monkeypatch.setattr(result_store, "_find_here", lambda relative: None)
    wrote = []
    assert result_store._keep(Path("x"), lambda folder: wrote.append(1)
                              or True) is False
    assert not wrote
