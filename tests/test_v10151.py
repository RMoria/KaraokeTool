"""v1.0.151: the rounds by weight only - the big computers take the
heaviest first, the small ones and the extra lanes the lightest; no
priority, no share per run (see tests/test_v10150.py)."""
import inspect
import json
from pathlib import Path

from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]


def _put(queue, key, cls, needs=(), **more):
    job = {"id": key, "kind": "k", "class": cls, "needs": list(needs),
           "payload": {}, **more}
    (queue.jobs / f"{key}.json").write_text(json.dumps(job))


def _queue(tmp_path):
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    queue.note_speed("Big-cpu", "heavy", 1000)
    queue.note_speed("Big-cpu", "light", 10)
    queue.note_speed("Small-cpu", "heavy", 3000)
    queue.note_speed("Small-cpu", "light", 30)
    _put(queue, "a", "light", priority=10)
    _put(queue, "b", "heavy")
    _put(queue, "c", "light")
    return queue


def test_the_top_takes_the_heaviest_the_rest_the_lightest(tmp_path
                                                          ) -> None:
    queue = _queue(tmp_path)
    job, _newer = queue.claim("Big-cpu", "1.0", top=True)
    assert job["id"] == "b"
    job, _newer = queue.claim("Small-cpu", "1.0")
    assert job["id"] == "a"            # the lightest, the oldest of them


def test_a_class_not_timed_is_the_heaviest_and_memory_weighs_too() -> None:
    found = [(0.0, 1.0, "x", None, {"class": "new", "needs": []}),
             (0.0, 2.0, "y", None, {"class": "c", "needs": ["ram16"]}),
             (0.0, 3.0, "z", None, {"class": "c", "needs": ["ram4"]})]
    weights = {"c": 50.0}
    assert [i[2] for i in wq.weight_order(found, weights, True)] == \
        ["x", "y", "z"]
    assert [i[2] for i in wq.weight_order(found, weights, False)] == \
        ["z", "y", "x"]


def test_big_and_small_computers(tmp_path) -> None:
    queue = _queue(tmp_path)
    speeds = queue.read_speeds()
    assert wq.on_top(speeds, "Big-cpu", ["Small-cpu"])
    assert not wq.on_top(speeds, "Small-cpu", ["Big-cpu"])
    assert wq.on_top(speeds, "Small-cpu", [])            # alone
    assert not wq.on_top(speeds, "Big-extra1", ["Small-cpu"])
    assert wq.size_order(speeds, ["Big-extra1", "Small-cpu", "Big-cpu"]) \
        == ["Big-cpu", "Small-cpu", "Big-extra1"]
    queue.status("Small-cpu", "waiting", "cpu")
    assert wq.Smart(queue, "Big-cpu").on_top()


def test_no_priority_and_no_share_per_run_any_more() -> None:
    from modules import cdg_survey, diagnose, karafun_check

    for gone in ("fair_order", "FAIR_SHARE", "priority_open",
                 "PRIORITY_KINDS", "_priority"):
        assert not hasattr(wq, gone)
    assert not hasattr(wq.Smart, "waits_for_priority")
    for module in (cdg_survey, diagnose, karafun_check):
        assert not hasattr(module, "PRIORITY")
    assert "top=top" in inspect.getsource(wq.Smart.claim)


def test_the_window_shows_the_computers_big_to_small() -> None:
    from modules import gui

    assert '"order": work_queue.size_order(' in inspect.getsource(
        gui.gather_helpers)
    assert 'found.get("order")' in inspect.getsource(
        gui.MainWindow._show_helpers)


def test_a_check_of_this_computer_comes_when_it_comes(tmp_path) -> None:
    queue = _queue(tmp_path)
    _put(queue, "check", "check", **{"for": "Big"})
    job, _newer = queue.claim("Big-cpu", "1.0", top=True)
    assert job["id"] == "check"
