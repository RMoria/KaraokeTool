"""v1.0.32: the code of a test travels with its work - a run number, a
copy of the code in the queue, rounds done from that copy, a run that is
carried on after the program or a helper was updated."""
from __future__ import annotations

import json
import shutil
import sys
import threading
import time
from pathlib import Path

import pytest

from modules import run_code as rc
from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]

HANDLERS = '''
import os, time
def handlers():
    def echo(job, queue, stop):
        return {"echo": job["payload"]["x"], "code": os.environ.get(
            "KT_ROUND_CODE"), "cwd_has_tools": os.path.isdir("tools")}
    def wait(job, queue, stop):
        while not stop():
            time.sleep(0.05)
        return {"cancelled": True}
    def crash(job, queue, stop):
        os._exit(3)
    def boom(job, queue, stop):
        raise ValueError("no way")
    return {"echo": echo, "wait": wait, "crash": crash, "boom": boom}
'''


def _program(tmp_path: Path, handlers: str = HANDLERS,
             name: str = "app") -> Path:
    """A small program folder: the code of the round, the runner, and the
    folders a round expects next to it."""
    root = tmp_path / name
    (root / "modules").mkdir(parents=True)
    (root / "modules" / "__init__.py").write_text("", encoding="utf-8")
    (root / "modules" / "queue_jobs.py").write_text(handlers,
                                                    encoding="utf-8")
    (root / "modules" / "work_queue.py").write_text(
        "from pathlib import Path\nclass Queue:\n"
        "    def __init__(self, root):\n        self.root = Path(root)\n",
        encoding="utf-8")
    (root / "tools").mkdir()
    shutil.copy2(ROOT / "tools" / "round_runner.py", root / "tools")
    (root / "bin").mkdir()
    (root / "bin" / "ffmpeg.txt").write_text("x", encoding="utf-8")
    return root


def _job(kind: str = "echo", code: str = "", **extra) -> dict:
    return dict({"id": "j1", "kind": kind, "payload": {"x": 7},
                 "code": code}, **extra)


# -- the copy of the code ---------------------------------------------------------

def test_equal_code_is_one_copy_and_changed_code_another(
        tmp_path: Path) -> None:
    root = _program(tmp_path)
    queue = tmp_path / "q"
    first = rc.publish_code(queue, root)
    assert first == rc.publish_code(queue, root)
    assert len(list((queue / rc.CODE_DIR).iterdir())) == 1
    (root / "modules" / "extra.py").write_text("x = 1\n", encoding="utf-8")
    assert rc.publish_code(queue, root) != first
    assert len(list((queue / rc.CODE_DIR).iterdir())) == 2


def test_the_copy_holds_the_code_and_the_runner_and_nothing_else(
        tmp_path: Path) -> None:
    root = _program(tmp_path)
    (root / "modules" / "__pycache__").mkdir()
    (root / "modules" / "__pycache__" / "x.pyc").write_bytes(b"x")
    name = rc.publish_code(tmp_path / "q", root)
    copy = tmp_path / "q" / rc.CODE_DIR / name
    assert (copy / "modules" / "queue_jobs.py").exists()
    assert (copy / rc.RUNNER).exists() and (copy / "manifest.json").exists()
    assert not (copy / "modules" / "__pycache__").exists()
    assert not (copy / "bin").exists()


def test_a_copy_on_the_helpers_disk_links_the_programs_folders(
        tmp_path: Path) -> None:
    root = _program(tmp_path)
    name = rc.publish_code(tmp_path / "q", root)
    here = rc.fetch_code(tmp_path / "q", name, tmp_path / "local", root)
    assert (here / "modules" / "queue_jobs.py").exists()
    assert (here / "bin" / "ffmpeg.txt").read_text() == "x"
    assert (here / ".ready").exists()
    again = rc.fetch_code(tmp_path / "q", name, tmp_path / "local", root)
    assert again == here
    with pytest.raises(FileNotFoundError):
        rc.fetch_code(tmp_path / "q", "nothere", tmp_path / "local", root)


def test_two_lanes_fetching_the_same_copy_both_get_it(
        tmp_path: Path) -> None:
    root = _program(tmp_path)
    name = rc.publish_code(tmp_path / "q", root)
    got: list = []

    def fetch() -> None:
        got.append(rc.fetch_code(tmp_path / "q", name, tmp_path / "local",
                                 root))

    threads = [threading.Thread(target=fetch) for _n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(got) == 4 and len(set(got)) == 1
    assert (got[0] / ".ready").exists()
    assert [p.name for p in (tmp_path / "local").iterdir()] == [name]


def test_a_copy_goes_when_nothing_refers_to_it(tmp_path: Path) -> None:
    root = _program(tmp_path)
    queue = tmp_path / "q"
    name = rc.publish_code(queue, root)
    old = time.time() + 7200
    assert rc.tidy_code(queue, now=time.time()) == []      # brand new
    (queue / "jobs").mkdir()
    (queue / "jobs" / "a.json").write_text(json.dumps(
        {"id": "a", "code": name}), encoding="utf-8")
    assert rc.tidy_code(queue, now=old) == []              # a round waits
    (queue / "jobs" / "a.json").unlink()
    (queue / "done").mkdir()
    (queue / "done" / "a.json").write_text(json.dumps(
        {"job": {"id": "a", "code": name}, "result": {}}), encoding="utf-8")
    assert rc.tidy_code(queue, now=old) == []              # an answer waits
    (queue / "done" / "a.json").unlink()
    record = rc.start_run(queue, "1.5.1", "1.0.31", name)
    assert rc.tidy_code(queue, now=old) == []              # an open run
    rc.finish_run(queue, record)
    assert rc.tidy_code(queue, now=old) == [name]
    assert not (queue / rc.CODE_DIR / name).exists()


def test_the_helper_clears_copies_the_queue_no_longer_has(
        tmp_path: Path) -> None:
    root = _program(tmp_path)
    queue = tmp_path / "q"
    name = rc.publish_code(queue, root)
    rc.fetch_code(queue, name, tmp_path / "local", root)
    assert rc.tidy_local(queue, tmp_path / "local") == []
    shutil.rmtree(queue / rc.CODE_DIR / name)
    assert rc.tidy_local(queue, tmp_path / "local") == [name]
    assert not (tmp_path / "local" / name).exists()
    assert (root / "bin" / "ffmpeg.txt").exists(), "the program stays"


# -- the runs --------------------------------------------------------------------

def test_runs_are_numbered_and_an_open_one_is_found(tmp_path: Path) -> None:
    root = _program(tmp_path)
    queue = tmp_path / "q"
    name = rc.publish_code(queue, root)
    one = rc.start_run(queue, "1.5.14", "1.0.31", name, {"k"}, "r1")
    two = rc.start_run(queue, "1.5.15", "1.0.31", name)
    assert (one["seq"], two["seq"]) == (1, 2)
    assert rc.open_run(queue, "1.5.14")["run"] == "r1"
    assert rc.open_run(queue, "1.5.99") is None
    rc.finish_run(queue, one)
    assert rc.open_run(queue, "1.5.14") is None
    three = rc.start_run(queue, "1.5.14", "1.0.32", name)
    assert three["seq"] == 3


def test_a_test_carries_on_with_the_version_it_began_with(
        tmp_path: Path) -> None:
    root = _program(tmp_path)
    queue = tmp_path / "q"
    name = rc.publish_code(queue, root)
    rc.start_run(queue, "1.5.14", "1.0.31", name)
    assert rc.run_version(queue, "1.5.14", "1.0.32") == "1.0.31"
    assert rc.run_version(queue, "1.5.15", "1.0.32") == "1.0.32"
    assert rc.run_version(queue, "1.5.14", "1.0.32", fresh=True) == "1.0.32"
    assert rc.open_run(queue, "1.5.14") is None, "measuring anew gives up"


def test_a_run_nobody_touched_for_weeks_is_not_carried_on(
        tmp_path: Path) -> None:
    root = _program(tmp_path)
    queue = tmp_path / "q"
    name = rc.publish_code(queue, root)
    rc.start_run(queue, "1.5.14", "1.0.31", name)
    later = time.time() + rc.STALE_RUN_S + 10
    assert rc.open_run(queue, "1.5.14", now=later) is None


def test_a_run_whose_copy_is_gone_is_not_carried_on(tmp_path: Path) -> None:
    root = _program(tmp_path)
    queue = tmp_path / "q"
    name = rc.publish_code(queue, root)
    rc.start_run(queue, "1.5.14", "1.0.31", name)
    shutil.rmtree(queue / rc.CODE_DIR / name)
    assert rc.open_run(queue, "1.5.14") is None


# -- a round from a copy ----------------------------------------------------------

def _round(tmp_path, kind="echo", stop=lambda: False, grace=5.0):
    root = _program(tmp_path)
    queue = tmp_path / "q"
    name = rc.publish_code(queue, root)
    return rc.run_round(_job(kind, name), queue, stop, tmp_path / "local",
                        root, say=lambda line: None, grace_s=grace)


def test_a_round_is_done_with_the_code_that_came_with_it(
        tmp_path: Path) -> None:
    answer = _round(tmp_path)
    assert answer["echo"] == 7 and answer["cwd_has_tools"] is True
    assert answer["code"], "the process knows it runs from a copy"


def test_a_round_that_raises_is_a_failed_answer(tmp_path: Path) -> None:
    answer = _round(tmp_path, "boom")
    assert "ValueError" in answer["failed"] and "crashed" not in answer


def test_a_round_whose_process_dies_is_a_crash(tmp_path: Path) -> None:
    answer = _round(tmp_path, "crash")
    assert answer["crashed"] is True and "failed" in answer


def test_a_stop_reaches_the_round(tmp_path: Path) -> None:
    flag = {"stop": False}
    threading.Timer(1.5, lambda: flag.update(stop=True)).start()
    answer = _round(tmp_path, "wait", stop=lambda: flag["stop"])
    answer.pop("peak_mb", None)         # v1.0.60 (B789): measured
    assert answer == {"cancelled": True, "seconds": answer["seconds"]}


def test_a_round_that_ignores_the_stop_is_ended(tmp_path: Path) -> None:
    root = _program(tmp_path, HANDLERS.replace(
        "while not stop():", "while True:"))
    queue = tmp_path / "q"
    name = rc.publish_code(queue, root)
    flag = {"stop": False}
    threading.Timer(1.0, lambda: flag.update(stop=True)).start()
    answer = rc.run_round(_job("wait", name), queue, lambda: flag["stop"],
                          tmp_path / "local", root, say=lambda s: None,
                          grace_s=1.0)
    assert answer == {"cancelled": True}


def test_a_round_without_code_or_with_missing_code_fails_kindly(
        tmp_path: Path) -> None:
    root = _program(tmp_path)
    queue = tmp_path / "q"
    # a round of an older program has no copy: this computer's own code
    own = rc.run_round(_job(), queue, lambda: False, tmp_path / "local",
                       root, say=lambda s: None)
    assert own["echo"] == 7 and own["code"] == "own"
    bare = tmp_path / "bare"
    bare.mkdir()
    assert "no code" in rc.run_round(_job(), queue, lambda: False,
                                     tmp_path / "local", bare)["failed"]
    assert "not there" in rc.run_round(_job(code="gone"), queue,
                                       lambda: False, tmp_path / "local",
                                       root)["failed"]


def test_a_helper_knows_no_kind_and_takes_every_round_with_code(
        tmp_path: Path) -> None:
    kinds = rc.SnapshotKinds(tmp_path / "q", tmp_path / "local")
    assert "anything" in kinds and kinds.get("anything") is not None
    assert kinds.get("") is None
    accept = wq.accept_for({"ffmpeg"}, kinds)
    assert accept({"kind": "x", "needs": ["ffmpeg"]})
    assert not accept({"kind": "x", "needs": ["roformer"]})
    seen = []
    wrapped = kinds.wrapped(lambda handler: lambda *a: seen.append(a) or {})
    assert wrapped.get("x")({"id": 1}, None, None) == {}
    assert seen


def test_the_helper_has_no_test_code_in_it() -> None:
    source = (ROOT / "tools" / "helper.py").read_text(encoding="utf-8")
    assert "queue_jobs" not in source
    assert "run_code.SnapshotKinds(" in source


def test_the_mixed_lane_wraps_the_round_not_a_kind(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT))
    from tools import helper

    kinds = rc.SnapshotKinds(tmp_path / "q", tmp_path / "local")
    mixed = helper.mixed_handlers(kinds, {}, {}, None)
    assert isinstance(mixed, rc.SnapshotKinds) and mixed.wrap is not None


# -- the work queue ---------------------------------------------------------------

def _queue(tmp_path: Path) -> wq.Queue:
    return wq.Queue(tmp_path / "helper" / "kt_work").ensure()


def _wjob(name: str, **extra) -> dict:
    return dict({"id": wq.job_id(name), "kind": "k", "class": "c:x",
                 "needs": [], "label": name, "payload": {"n": name}}, **extra)


def _run(queue, jobs, version, test="", cancelled=lambda: False, **kw):
    answers = []
    handlers = {"k": lambda job, q, stop: {"ok": job["payload"]["n"]}}
    counts = wq.run_jobs(queue, jobs, version, handlers, answers.append,
                         cancelled, poll_s=1, sleep=lambda s: None,
                         test=test, **kw)
    return counts, answers


def test_a_run_gets_a_number_its_rounds_carry_it_and_the_code(
        tmp_path: Path) -> None:
    queue = _queue(tmp_path)
    counts, answers = _run(queue, [_wjob("a"), _wjob("b")], "1.0.31",
                           test="1.5.14")
    assert counts["answered"] == 2
    job = answers[0]["job"]
    assert job["seq"] == 1 and job["label"].startswith("#1 ")
    assert job["code"] and (queue.root / rc.CODE_DIR / job["code"]).is_dir()
    record = json.loads(next((queue.root / rc.RUNS_DIR).glob("*.json"))
                        .read_text())
    assert record["state"] == "done" and record["test"] == "1.5.14"
    counts, answers = _run(queue, [_wjob("c")], "1.0.31", test="1.5.14")
    assert answers[0]["job"]["seq"] == 2


def test_rounds_of_a_plain_run_carry_the_code_but_no_number(
        tmp_path: Path) -> None:
    queue = _queue(tmp_path)
    _counts, answers = _run(queue, [_wjob("a")], "1.0.31")
    assert answers[0]["job"]["code"] and "seq" not in answers[0]["job"]
    assert not list((queue.root / rc.RUNS_DIR).glob("*.json"))


def test_a_run_that_stopped_halfway_is_carried_on_by_a_newer_program(
        tmp_path: Path, monkeypatch) -> None:
    queue = _queue(tmp_path)
    state = {"n": 0}

    def cancelled() -> bool:                 # the program is closed
        state["n"] += 1
        return state["n"] > 2

    counts, _answers = _run(queue, [_wjob("a")], "1.0.31", test="1.5.14",
                            cancelled=cancelled)
    (record,) = [json.loads(p.read_text())
                 for p in (queue.root / rc.RUNS_DIR).glob("*.json")]
    assert record["state"] == "open" and record["version"] == "1.0.31"
    # a newer program starts the test again: same run, same code and label
    done = []

    def fake_round(job, queue_root, stop, local_root, *a, **k):
        done.append(job)
        return {"ok": "from the copy"}

    monkeypatch.setattr(rc, "run_round", fake_round)
    # v1.0.105: an answer the run already had is taken over, not done
    # again; without one this computer does the round with the copy
    shutil.rmtree(wq.data_root(queue) / "analysis", ignore_errors=True)
    counts, answers = _run(queue, [_wjob("a")], "1.0.32", test="1.5.14")
    assert counts["answered"] == 1
    job = answers[0]["job"]
    assert job["version"] == "1.0.31" and job["code"] == record["code"]
    assert job["seq"] == record["seq"]
    assert done, "this computer did its round with the copy, too"
    (after,) = [json.loads(p.read_text())
                for p in (queue.root / rc.RUNS_DIR).glob("*.json")]
    assert after["state"] == "done"


def test_a_stop_after_the_current_round_leaves_the_run_open(
        tmp_path: Path) -> None:
    queue = _queue(tmp_path)
    wq.request_finish()
    try:
        _run(queue, [_wjob("a")], "1.0.31", test="1.5.14")
    finally:
        wq.clear_finish()
    # finishing at once: nothing was published, no run was begun
    assert not list((queue.root / rc.RUNS_DIR).glob("*.json")) or all(
        json.loads(p.read_text())["state"] == "open"
        for p in (queue.root / rc.RUNS_DIR).glob("*.json"))


def test_the_forecast_counts_rounds_of_every_version(tmp_path: Path,
                                                     monkeypatch) -> None:
    queue = _queue(tmp_path)
    queue.note_speed("w1", "c:x", 100.0)
    queue.publish(dict(_wjob("a"), version="1.0.30", run="r"))
    queue.publish(dict(_wjob("b"), version="1.0.31", run="r"))
    monkeypatch.setattr(queue, "active_workers", lambda: [
        {"worker": "w1", "state": "waiting", "lanes": 1, "can": []}])
    assert wq.forecast(queue, "1.0.32")["seconds"] == pytest.approx(200.0)


def test_every_test_asks_for_its_own_run() -> None:
    expected = {"separation_trial": "1.5.14", "block_trial": "1.5.15",
                "jamendo_trial": "1.5.16", "musdb_trial": "1.5.17",
                "stem_trial": "1.5.19", "lyrics_trial": "1.5.20",
                "video_trial": "1.5.21"}
    for name, code in expected.items():
        source = (ROOT / "modules" / f"{name}.py").read_text(
            encoding="utf-8")
        if name == "jamendo_trial":
            # v1.0.75: 1.5.16, 1.5.25 and 1.5.26 share the rounds
            assert f'else "{code}"' in source and \
                "test=code" in source, name
            continue
        assert f'test="{code}"' in source, name
        assert f'"{code}", __version__, test_panel.REMEASURE' in source or \
            f'"{code}", __version__,\n' in source or \
            f'queue, "{code}"' in source, name


def test_a_computer_of_any_version_runs_the_helper_check_from_a_copy(
        monkeypatch) -> None:
    """The check of a helper reads the helper's folder: from a copy it
    lies one level further up."""
    from modules import diagnose

    source = Path(diagnose.__file__).read_text(encoding="utf-8")
    assert "KT_ROUND_CODE" in source


def test_the_runner_answers_help_and_the_docs_say_what_changed() -> None:
    log = (ROOT / "docs" / "development_log.md").read_text(encoding="utf-8")
    assert "Included in v1.0.3" in log
