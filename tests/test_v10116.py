"""v1.0.116: K.1 has at most AHEAD reading rounds out; a run carried on
that feeds takes its waiting rounds back and hands them out again."""
import inspect
import json
import time

from modules import karafun_check, run_code, work_queue


def test_k1_has_a_portion_out_at_most() -> None:
    assert karafun_check.AHEAD == 200
    source = inspect.getsource(karafun_check.run)
    assert "queue_module.Queue(maxsize=AHEAD)" in source
    assert 'fed["out"] + len(more) - fed["in"] < AHEAD' in source


def test_a_run_carried_on_takes_its_waiting_rounds_back(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    folder = queue.root / run_code.RUNS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    code = queue.root / run_code.CODE_DIR / "c1"
    code.mkdir(parents=True)
    (code / "manifest.json").write_text("{}")
    (folder / "run_0001.json").write_text(json.dumps({
        "seq": 1, "test": "K.9", "version": "1.0.1", "code": "c1",
        "run": "r1", "kinds": ["k"], "state": "open",
        "started": time.time(), "touched": time.time()}))
    work_queue._write_json(queue.jobs / "old.json",
                           {"id": "old", "kind": "k", "run": "r1"})
    portions = iter([[{"id": "new", "kind": "k", "label": "n"}], None])
    seen = []
    work_queue.run_jobs(queue, [], "1.0.1", {"k": lambda job, q, s: {
        "x": 1}}, seen.append, lambda: len(seen) >= 1, test="K.9",
        feed=lambda: next(portions), feed_kinds=["k"], poll_s=0.05)
    assert not (queue.jobs / "old.json").exists()
    assert "job[\"id\"] in taken" in inspect.getsource(work_queue._run_jobs)
