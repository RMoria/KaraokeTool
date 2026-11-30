"""v1.0.117: "no sleep" holds through an update of the helper."""
import inspect


def test_an_update_is_kept_awake_with_the_tick(tmp_path) -> None:
    from modules import keep_awake

    started = []
    assert not keep_awake.hold_during_update(tmp_path, start=started.append)
    keep_awake.remember(tmp_path, True)
    assert keep_awake.hold_during_update(tmp_path, start=started.append)
    command = started[0]
    assert command[0] == "powershell" and "Hidden" in command
    # v1.0.167: a script of its own (tests/test_v10167.py)
    assert str(tmp_path / keep_awake.LOCK) in command
    from tools import helper

    assert "keep_awake.hold_during_update(home)" in inspect.getsource(
        helper.launch_update)


# -- clear what runs where, no round twice ---------------------------------

def _queue(tmp_path):
    from modules import work_queue

    return work_queue, work_queue.Queue(tmp_path / "kt_work").ensure()


def test_a_round_put_back_goes_to_the_end(tmp_path) -> None:
    import json
    import os
    import time

    wq, queue = _queue(tmp_path)
    old = time.time() - 4000
    for name in ("a", "b"):
        (queue.jobs / f"{name}.json").write_text(json.dumps(
            {"id": name, "kind": "k"}))
        os.utime(queue.jobs / f"{name}.json", (old, old))
    job, _newer = queue.claim("W-cpu", "1")
    assert job["id"] == "a"
    assert time.time() - (queue.claimed / "a.json").stat().st_mtime < 60
    queue.release(job)
    assert (queue.jobs / "a.json").stat().st_mtime > \
        (queue.jobs / "b.json").stat().st_mtime
    job, _newer = queue.claim("W-cpu", "1")
    assert job["id"] == "b"


def test_an_answer_after_all_leaves_the_list(tmp_path) -> None:
    import json

    wq, queue = _queue(tmp_path)
    (queue.jobs / "a.json").write_text(json.dumps({"id": "a", "kind": "k"}))
    queue.finish({"id": "a", "kind": "k"}, {"x": 1}, "W-cpu", "cpu")
    assert not (queue.jobs / "a.json").exists()
    assert (queue.done / "a.json").exists()


def test_a_round_just_taken_is_not_silent(tmp_path) -> None:
    import json
    import os
    import time

    wq, queue = _queue(tmp_path)
    claim = queue.claimed / "a.json"
    claim.write_text(json.dumps({"id": "a", "kind": "k"}))
    old = time.time() - wq.STALE_S - 60
    os.utime(claim, (old, old))
    seen: dict = {}
    assert queue.requeue_stale(seen) == []          # first look: noted
    assert queue.requeue_stale(seen) == ["a"]       # silent since


def test_silent_lanes_show_with_their_round(tmp_path) -> None:
    import json
    import os
    import time

    wq, queue = _queue(tmp_path)
    path = queue.workers / "LAPTOP-cpu.json"
    path.write_text(json.dumps({"worker": "LAPTOP-cpu", "state": "working",
                                "job": "#108 C.3 1-20"}))
    old = time.time() - 1500                # v1.0.156: half an hour shown
    os.utime(path, (old, old))
    found = queue.silent_holders()
    assert found[0]["job"] == "#108 C.3 1-20"
    from modules import gui

    assert '"holding": queue.silent_holders()' in inspect.getsource(
        gui.gather_helpers)


def test_every_round_names_its_test() -> None:
    from modules import work_queue

    assert 'label = f"{test} {label}"' in inspect.getsource(
        work_queue._run_jobs)


def test_one_helper_per_computer(tmp_path, monkeypatch) -> None:
    import os

    from tools import helper

    monkeypatch.setattr(helper, "HOME", tmp_path)
    assert not helper.replaced()
    (tmp_path / helper.PID_FILE).write_text(str(os.getpid()))
    assert not helper.replaced()
    monkeypatch.setattr(helper, "_alive", lambda pid: True)
    (tmp_path / helper.PID_FILE).write_text(str(os.getpid() + 1))
    assert helper.replaced()
    assert "replaced()" in inspect.getsource(helper._supervise)
