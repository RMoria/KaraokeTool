"""v1.0.155: a helper silent for 3 hours is no longer shown; a helper away
that long lets its round go; the helper's own version, raised only when
the helper changes; K.6 looks at a line at several moments (see
tests/test_v10154.py)."""
import json
import os
import time

from modules import work_queue as wq


def test_the_helper_has_a_version_of_its_own() -> None:
    from modules import HELPER_VERSION

    assert HELPER_VERSION >= "1.0.155"


def test_silent_helpers_show_for_three_hours(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    queue.status("Old-cpu", "waiting", "cpu")
    queue.status("New-cpu", "waiting", "cpu")
    then = time.time() - 4 * 3600
    os.utime(queue.workers / "Old-cpu.json", (then, then))
    then = time.time() - 600
    os.utime(queue.workers / "New-cpu.json", (then, then))
    names = [name for name, _minutes in queue.silent_workers()]
    assert any(n.startswith("New") for n in names)
    assert not any(n.startswith("Old") for n in names)
    assert wq.SILENT_SHOW_S == 1800 and wq.AWAY_S == 3 * 3600  # 1.0.156


def test_a_round_asks_for_the_helper_it_needs() -> None:
    from modules import HELPER_VERSION

    import inspect

    assert 'job.setdefault("helper", HELPER_VERSION)' in inspect.getsource(
        wq._run_jobs)
    job = {"version": "9.9.9", "helper": HELPER_VERSION}
    assert not wq.too_new(job, HELPER_VERSION)        # newer program: fine
    assert wq.too_new(dict(job, helper="9.9.9"), HELPER_VERSION)
    assert not wq.too_new(dict(job, helper="9.9.9"), "1.0.154")  # old rules
    assert not wq.too_new({"version": "9.9.9"}, "1.0.1")


def test_answers_kept_longer_than_three_hours_are_dropped(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    parked = tmp_path / "parked"
    parked.mkdir()
    old = parked / "x.json"
    old.write_text(json.dumps({"job": {"id": "x"}, "answer": {}}))
    then = time.time() - 4 * 3600
    os.utime(old, (then, then))
    assert wq._deliver_parked(queue, parked, lambda k, v: None) == 0
    assert not old.exists()
    assert not (queue.done / "x.json").exists()


def test_a_round_goes_back_when_the_computer_was_away(tmp_path,
                                                     monkeypatch) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    (queue.jobs / "a.json").write_text(json.dumps(
        {"id": "a", "kind": "k", "class": "c", "needs": [], "payload": {}}))
    monkeypatch.setattr(wq, "STATUS_S", 0.05)
    clock = [time.time()]
    monkeypatch.setattr(wq.time, "time", lambda: clock[0])
    said = []

    runs = []

    def handler(job, q, stop):
        runs.append(1)
        if len(runs) > 1:
            return {"done": 1}
        clock[0] += 4 * 3600                         # the laptop slept
        for _ in range(100):
            if stop():
                break
            time.sleep(0.02)
        return {"done": 1}

    wq.work(queue, "W-cpu", "cpu", "1.0.155", {"k": handler},
            lambda: False, say=lambda key, values: said.append(key),
            sleep=lambda s: None, once=True)
    assert "helper_job_away" in said
    assert runs[0] == 1        # given back first, then taken afresh


def test_k6_looks_at_a_line_at_several_moments() -> None:
    from modules import video_parseq_check as k6

    lines = [{"appear": 10.0, "vanish": 16.0, "start": 12.0,
              "words": [{"text": "Hello"}, {"text": "world"}]}]
    found = k6.moments(lines)
    assert found == [{"n": 0, "words": ["hello", "world"],
                      "at": [10.4, 11.2, 13.0, 15.6]}]
    assert k6._fit(["hello", "world"], ["x", "Hello world"]) == 1.0


def test_a_helper_of_its_own_version_leaves_rounds_for_a_newer_one(
        tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    queue.publish({"id": "new", "kind": "k", "version": "1.0.1",
                   "helper": "1.0.999", "payload": {}, "needs": []})
    queue.publish({"id": "old", "kind": "k", "version": "9.9.9",
                   "helper": "1.0.155", "payload": {}, "needs": []})
    job, newer = queue.claim("pc1-cpu", "1.0.155")
    assert job["id"] == "old" and newer
    job, newer = queue.claim("pc1-cpu", "1.0.155")
    assert job is None and newer
