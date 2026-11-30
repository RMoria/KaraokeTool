"""v1.0.108: a run carried on takes back the rounds its test no longer asks
for. (Its blocks in a flow layout made way for one row in v1.0.110.)"""
import json

from modules import work_queue


def _job(name):
    return {"id": work_queue.job_id(name), "kind": "k", "class": "c:x",
            "needs": [], "label": name, "payload": {"n": name}}


def test_withdraw_keeps_what_is_asked_to_stay(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    for name in ("a", "b", "c"):
        job = dict(_job(name), run="r1")
        (queue.jobs / f"{job['id']}.json").write_text(json.dumps(job))
    keep = {work_queue.job_id("b")}
    assert queue.withdraw("r1", keep=keep) == 2
    assert [p.stem for p in queue.jobs.glob("*.json")] == list(keep)


def test_a_carried_on_run_takes_back_rounds_no_longer_asked(
        tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "helper" / "kt_work").ensure()
    state = {"n": 0}

    def cancelled() -> bool:
        state["n"] += 1
        return state["n"] > 2

    answers: list = []
    handler = {"k": lambda job, q, stop: {"ok": job["payload"]["n"]}}
    work_queue.run_jobs(queue, [_job("a"), _job("b"), _job("c")], "1.0.1",
                        handler, answers.append, cancelled, poll_s=1,
                        sleep=lambda s: None, test="1.5.21")
    from modules import run_code

    (record,) = [json.loads(p.read_text())
                 for p in (queue.root / run_code.RUNS_DIR).glob("*.json")]
    assert record["state"] == "open"
    # rounds of the run still waiting (as 1.5.21's KaraFun rounds were)
    for name in ("b", "c"):
        job = dict(_job(name), run=record["run"])
        (queue.jobs / f"{job['id']}.json").write_text(json.dumps(job))
    waiting = {p.stem for p in queue.jobs.glob("*.json")}
    assert len(waiting) >= 2
    # the test now asks for "a" only (say, the others are K.1's now)

    done = []

    def fake_round(job, queue_root, stop, local_root, *a, **k):
        done.append(job["payload"]["n"])
        return {"ok": job["payload"]["n"]}

    real = run_code.run_round
    run_code.run_round = fake_round
    try:
        work_queue.run_jobs(queue, [_job("a")], "1.0.2", handler,
                            answers.append, lambda: False, poll_s=1,
                            sleep=lambda s: None, test="1.5.21")
    finally:
        run_code.run_round = real
    left = {p.stem for p in queue.jobs.glob("*.json")}
    assert not left, f"rounds no longer asked for still wait: {left}"
    assert set(done) <= {"a"}
