"""v1.0.205: a task for one computer keeps it free until it began
(longer time-outs); the line goes on beside a test that went first."""
from __future__ import annotations

from pathlib import Path


def test_a_task_for_the_storage_keeps_its_computer_free(tmp_path) -> None:
    from modules import storage_host, work_queue

    queue = work_queue.Queue(tmp_path / "q").ensure()
    jobs = [{"id": "a1", "kind": "k6", "class": "k6:read", "run": "225",
             "label": "#225 K.6 x"},
            {"id": "b1", "kind": "cdg", "class": "cdg:read", "run": "246",
             "label": "#246 C.11 1-20"},
            {"id": "t1", "kind": storage_host.JOB_KIND,
             "class": "storage:k_listing", "run": "262", "for": "Pav",
             "label": "#262 K.6 k_listing"}]
    for job in jobs:
        queue.publish(job)
    assert storage_host.reserve(queue, "Pav", "t1") == 2
    queue._excluded_seen = None
    assert queue.is_excluded("Pav-extra1", jobs[1])
    assert queue.is_excluded("Pav-mixed", jobs[0])
    assert not queue.is_excluded("Pav-mixed", jobs[2])   # the task itself
    assert not queue.is_excluded("Probook-cpu", jobs[1])  # only Pav
    storage_host.release(queue, "Pav")
    assert not queue.is_excluded("Pav-extra1", jobs[1])
    assert storage_host.WAIT_TAKEN_S >= 1800
    assert storage_host.BUSY_WAIT_S >= 3 * 3600


def test_a_round_for_one_computer_goes_before_all() -> None:
    from modules import round_order

    def item(job):
        return (0.0, 1.0, job["id"], Path(job["id"]), job)

    found = [item({"id": "k", "label": "#225 K.6 x", "seq": 225}),
             item({"id": "t", "label": "#262 K.6 k_listing", "seq": 262,
                   "for": "Pav"}),
             item({"id": "c", "label": "#246 C.11 1-20", "seq": 246})]
    ids = [entry[4]["id"] for entry in round_order.order(found, {}, False,
                                                          None)]
    assert ids == ["t", "k", "c"]


def test_the_line_goes_on_beside_a_test_that_went_first() -> None:
    source = (Path(__file__).resolve().parents[1] / "modules" /
              "gui.py").read_text(encoding="utf-8")
    assert 'all(item[1].get("beside") for item in active)' in source
    assert 'box["beside"] = beside' in source
