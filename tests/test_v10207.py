"""v1.0.207: two tasks waiting for the storage's computer never shut each
other out."""
from __future__ import annotations


def test_two_tasks_for_pav_do_not_shut_each_other_out(tmp_path) -> None:
    from modules import storage_host, work_queue

    queue = work_queue.Queue(tmp_path / "q").ensure()
    one = {"id": "t1", "kind": storage_host.JOB_KIND, "run": "262",
           "class": "storage:k_listing", "for": "Pav"}
    two = {"id": "t2", "kind": storage_host.JOB_KIND, "run": "268",
           "class": "storage:c14_scan", "for": "Pav"}
    other = {"id": "c1", "kind": "cdg", "run": "246", "class": "cdg:read"}
    for job in (one, two, other):
        queue.publish(job)
    assert storage_host.reserve(queue, "Pav", "t1") == 1
    assert storage_host.reserve(queue, "Pav", "t2") == 1
    queue._excluded_seen = None
    assert not queue.is_excluded("Pav-mixed", one)
    assert not queue.is_excluded("Pav-mixed", two)
    assert queue.is_excluded("Pav-mixed", other)


def test_any_lane_takes_a_round_meant_for_its_computer() -> None:
    from pathlib import Path

    from modules import work_queue

    assert work_queue.meant_for({"for": "Pav"}, "Pav-extra2")
    assert work_queue.meant_for({"for": "ninkear-freek"}, "Ninkear-Freek-cpu")
    assert not work_queue.meant_for({"for": "Pav"}, "Probook-extra1")
    assert not work_queue.meant_for({}, "Pav-extra1")
    source = (Path(__file__).resolve().parents[1] / "tools" /
              "helper.py").read_text(encoding="utf-8")
    assert "not work_queue.meant_for(job, worker)" in source
