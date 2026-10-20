"""v1.0.38: a slow computer does not take a round it would finish more
than a few minutes after the others are done with everything."""
from __future__ import annotations

from modules import work_queue as wq


def _queue(tmp_path, jobs: int, needs=()) -> wq.Queue:
    queue = wq.Queue(tmp_path / "q").ensure()
    for number in range(jobs):
        queue.publish({"id": f"j{number}", "kind": "k", "class": "c",
                       "needs": list(needs), "version": "1", "label": "x"})
    return queue


def _speeds(queue, slow_s=1000.0, fast_s=100.0) -> None:
    queue.note_speed("slow", "c", slow_s)
    queue.note_speed("fast", "c", fast_s)


def test_the_slow_one_leaves_the_last_rounds(tmp_path) -> None:
    queue = _queue(tmp_path, 2)
    _speeds(queue)
    queue.status("fast", "waiting", "cpu", can=["ffmpeg"])
    job, _ = wq.Smart(queue, "slow").claim("1", lambda job: True)
    assert job is None, "it would be busy 1000 s, the others are done in 200"


def test_with_plenty_of_work_the_slow_one_helps(tmp_path) -> None:
    queue = _queue(tmp_path, 20)
    _speeds(queue)
    queue.status("fast", "waiting", "cpu", can=["ffmpeg"])
    job, _ = wq.Smart(queue, "slow").claim("1", lambda job: True)
    assert job is not None


def test_a_few_minutes_later_is_still_fine(tmp_path) -> None:
    queue = _queue(tmp_path, 2)
    _speeds(queue, slow_s=400.0)
    queue.status("fast", "waiting", "cpu", can=["ffmpeg"])
    job, _ = wq.Smart(queue, "slow").claim("1", lambda job: True)
    assert job is not None, "400 s against 200 s + five minutes"


def test_a_computer_whose_speed_is_unknown_does_its_first_round(
        tmp_path) -> None:
    queue = _queue(tmp_path, 1)
    queue.note_speed("fast", "c", 10.0)
    queue.status("fast", "waiting", "cpu", can=["ffmpeg"])
    job, _ = wq.Smart(queue, "new").claim("1", lambda job: True)
    assert job is not None


def test_a_round_nobody_else_can_do_is_not_left(tmp_path) -> None:
    queue = _queue(tmp_path, 1, needs=["roformer"])
    queue.note_speed("slow", "c", 1000.0)
    queue.note_speed("slow", "d", 100.0)
    queue.note_speed("fast", "d", 10.0)
    queue.status("fast", "waiting", "cpu", can=["ffmpeg"])
    smart = wq.Smart(queue, "slow")
    smart._look()
    assert smart.others_done() is None
    job, _ = smart.claim("1", lambda job: True)
    assert job is not None


def test_what_the_others_still_work_on_counts(tmp_path) -> None:
    queue = _queue(tmp_path, 1)
    _speeds(queue)
    queue.status("fast", "working", "cpu", {"label": "y", "class": "c"},
                 left_s=2000.0, can=["ffmpeg"])
    job, _ = wq.Smart(queue, "slow").claim("1", lambda job: True)
    assert job is not None, "the fast one is busy for another 2000 s"
