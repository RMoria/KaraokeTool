"""v1.0.128: the program's own round that stands still goes back to the
helpers, with where it stood in the log; a run older than the rules it
may not mix with is not carried on; a helper is shut out of a kind of
round only after three faults, for an hour, and not after it restarts
(see tests/test_v10127.py)."""
import inspect
import threading
import time


def test_an_own_round_far_over_its_time_goes_back(caplog) -> None:
    from modules import work_queue

    assert work_queue.own_hang_s(None) == work_queue.OWN_HANG_LEAST_S
    assert work_queue.own_hang_s(600.0) == 6000.0
    source = inspect.getsource(work_queue._run_jobs)
    assert "own_hang_s(expected)" in source and "say_where(" in source
    stop = threading.Event()
    thread = threading.Thread(target=stop.wait, daemon=True)
    thread.start()
    time.sleep(0.05)
    with caplog.at_level("WARNING"):
        work_queue.say_where(thread, {"id": "x", "label": "a round"})
    stop.set()
    assert "a round" in caplog.text and "wait" in caplog.text


def test_a_run_from_before_the_rules_is_given_up(tmp_path) -> None:
    from modules import run_code, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    code = queue.root / run_code.CODE_DIR / "abc"
    code.mkdir(parents=True)
    (code / "manifest.json").write_text("{}")
    run_code.start_run(queue.root, "K.1", "1.0.123", "abc",
                       kinds={"karafun_finish"})
    assert work_queue.run_version(queue, "K.1", "1.0.128",
                                  kinds={"karafun_finish"}) == "1.0.123"
    assert work_queue.run_version(queue, "K.1", "1.0.128",
                                  kinds={"karafun_finish"},
                                  least="1.0.126") == "1.0.128"
    assert run_code.open_run(queue.root, "K.1",
                             kinds={"karafun_finish"}) is None
