"""v1.0.115: C.3 and K.1 live through an update - every part of a test
(the reading, the last pass) its own run that goes on with the code it
began with; a run given up takes all it has out back and stops what is
worked on; a round of a run that is over never comes back; the last pass
does not learn again after a restart and keeps its rounds out; a stop on
a helper adds no lanes any more."""
import inspect
import json
import os
import time

from modules import run_code, work_queue


def _run(root, seq, test, kinds, state="open", run=None):
    folder = root / run_code.RUNS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    code = root / run_code.CODE_DIR / f"c{seq}"
    code.mkdir(parents=True, exist_ok=True)
    (code / "manifest.json").write_text("{}")
    record = {"seq": seq, "test": test, "version": f"1.0.{seq}",
              "code": f"c{seq}", "run": run or f"r{seq}", "kinds": kinds,
              "state": state, "started": time.time(),
              "touched": time.time()}
    (folder / f"run_{seq:04d}.json").write_text(json.dumps(record))
    return record


def test_every_part_of_a_test_has_its_own_run(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    _run(queue.root, 7, "C.3", ["cdg_read"])
    _run(queue.root, 8, "C.3", ["cdg_finish"])
    assert run_code.open_run(queue.root, "C.3",
                             kinds={"cdg_read"})["seq"] == 7
    assert run_code.open_run(queue.root, "C.3",
                             kinds={"cdg_finish"})["seq"] == 8
    assert work_queue.run_version(queue, "C.3", "1.0.115",
                                  kinds={"cdg_read"}) == "1.0.7"
    assert sorted(work_queue.tests_with_rounds(queue, ["C.3"])) == []
    work_queue._write_json(queue.jobs / "a.json", {"id": "a", "run": "r7"})
    assert work_queue.tests_with_rounds(queue, ["C.3"]) == ["C.3"]


def test_a_run_given_up_takes_all_it_has_out_back(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    _run(queue.root, 8, "C.3", ["cdg_finish"])
    work_queue._write_json(queue.jobs / "w.json", {"id": "w", "run": "r8"})
    work_queue._write_json(queue.jobs / "o.json", {"id": "o", "run": "r9"})
    work_queue._write_json(queue.claimed / "c.json",
                           {"id": "c", "run": "r8"})
    assert work_queue.run_version(queue, "C.3", "1.0.115", fresh=True,
                                  kinds={"cdg_finish"}) == "1.0.115"
    assert not (queue.jobs / "w.json").exists()
    assert (queue.jobs / "o.json").exists()
    assert (queue.claimed / "c.answered").exists()   # its worker stops
    assert run_code.run_state(queue.root, "r8") == "closed"


def test_a_round_of_a_run_that_is_over_never_comes_back(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    _run(queue.root, 6, "C.3", ["cdg_finish"], state="closed")
    claim = queue.claimed / "a.json"
    claim.write_text(json.dumps({"id": "a", "run": "r6", "label": "x"}))
    old = time.time() - work_queue.STALE_S - 60
    os.utime(claim, (old, old))
    seen: dict = {}
    queue.requeue_stale(seen)
    assert queue.requeue_stale(seen) == []
    assert not (queue.jobs / "a.json").exists()
    assert not claim.exists()


def test_a_round_its_worker_still_works_on_stays(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    _run(queue.root, 6, "C.3", ["cdg_finish"])
    claim = queue.claimed / "a.json"
    claim.write_text(json.dumps({"id": "a", "run": "r6",
                                 "label": "#6 C.3 1-20"}))
    old = time.time() - work_queue.STALE_S - 60
    os.utime(claim, (old, old))
    work_queue._write_json(queue.workers / "Pav-mixed.json", {
        "worker": "Pav-mixed", "state": "working", "job": "#6 C.3 1-20"})
    seen: dict = {}
    queue.requeue_stale(seen)
    assert queue.requeue_stale(seen) == []
    assert claim.exists()


def test_the_last_pass_keeps_its_rounds_out(tmp_path) -> None:
    from modules import cdg_survey

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    base = queue.files / "cdg_finish" / "c3"
    folder = base / "old" / "k1"
    folder.mkdir(parents=True)
    job = {"id": "k1", "kind": cdg_survey.FINISH_KIND, "run": "r8",
           "label": "#8 C.3 1-20", "tries": 2,
           "payload": {"folder": folder.relative_to(queue.root).as_posix(),
                       "table": "files/cdg_finish/c3/old/glyphs.json",
                       "discs": [{"name": "A.cdg", "file": "x"}]}}
    work_queue._write_json(queue.jobs / "k1.json", job)
    work_queue._write_json(queue.jobs / "k2.json", dict(
        job, id="k2", run="r5"))
    out = cdg_survey.rounds_out(queue, "r8")
    assert [j["id"] for j in out] == ["k1"]
    assert out[0]["label"] == "C.3 1-20" and "tries" not in out[0]
    assert cdg_survey.withdraw_finish_rounds(queue, base, keep={"k1"}) == 1
    assert (queue.jobs / "k1.json").exists() and folder.exists()
    source = inspect.getsource(cdg_survey.finish_on_helpers)
    assert "rounds_out(" in source and "kinds={FINISH_KIND}" in source


def test_the_last_pass_does_not_learn_again(tmp_path) -> None:
    from modules import cdg_survey

    discs = tmp_path / "karaokecd"
    discs.mkdir()
    progress = cdg_survey.FinalProgress(discs, "C.3")
    assert not progress.learned()
    progress.mark_learned()
    assert cdg_survey.FinalProgress(discs, "C.3").learned()
    assert "progress.learned()" in inspect.getsource(cdg_survey.final_pass)


def test_c3_and_k1_carry_on_after_an_update() -> None:
    from modules import cdg_survey, karafun_check

    source = inspect.getsource(cdg_survey.run)
    assert "kinds={JOB_KIND}" in source and ", True)" not in source
    assert not hasattr(karafun_check, "_fresh_finishing")
    source = inspect.getsource(karafun_check.run)
    assert "kinds={video_trial.JOB_KIND}" in source
    assert "kinds={FINISH_KIND}" in source
    assert "kinds=kinds" in inspect.getsource(work_queue._run_jobs)


def test_a_stop_adds_no_lanes_any_more() -> None:
    from tools import helper

    assert "stopped_once[0] = stopped_once[0] or" in inspect.getsource(
        helper._supervise)
