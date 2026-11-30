"""v1.0.129: a helper is shut out of a kind of round only after three
faults in a test, for an hour, and not after it starts anew
(see tests/test_v10128.py); close.json closes the program after its own
round, the tests going on at the next start."""


def test_a_helper_is_shut_out_only_after_three_faults(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    job = {"run": "r1", "class": "sep:roformer", "kind": "x"}
    assert work_queue.Queue.SHUT_OUT_AFTER == 3
    assert work_queue.Queue.EXCLUDE_KEEP_S == 3600.0
    for fault in range(3):
        assert not queue.is_excluded("BarWin10-cpu", job)
        queue.exclude("r1", "BarWin10-cpu", "sep:roformer", "failed")
        queue._excluded_seen = None
    assert queue.is_excluded("BarWin10-extra1", job)
    assert queue.forgive("BarWin10-cpu") == 1
    assert not queue.is_excluded("BarWin10-cpu", job)


def test_close_json_finishes_the_round_and_closes(tmp_path) -> None:
    import os

    import pytest

    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    from private import remote_start

    class Window:
        def __init__(self):
            self.asked = 0
            self.closed = False

        def _finish_tests(self):
            self.asked += 1

        def close(self):
            self.closed = True

    window = Window()
    (tmp_path / remote_start.CLOSE).write_text("{}")
    assert not remote_start.close_when_done(window, tmp_path, True)
    assert not remote_start.close_when_done(window, tmp_path, True)
    assert window.asked == 1 and not window.closed
    assert remote_start.close_when_done(window, tmp_path, False)
    assert window.closed and not (tmp_path / remote_start.CLOSE).exists()
    assert (tmp_path / remote_start.CLOSE_ANSWER).exists()
