"""v1.0.187: C.11 goes on from the list of the last start; the computer
of the storage says how far it is; lyrics answers kept beside the line;
a quiet test says in the log where it is."""
import json
import threading
import time
import types


def test_the_host_says_how_far_it_is(monkeypatch, tmp_path) -> None:
    from modules import storage_host as sh
    from modules import test_board

    monkeypatch.setattr(sh, "PROGRESS_S", 0.05)
    queue = types.SimpleNamespace(root=tmp_path)
    seen = {}

    def task(**args):
        test_board.running("C.11", done=40, total=90,
                           phase="dubbelen zoeken")
        time.sleep(0.3)
        seen.update(sh.progress_of(tmp_path, "job1"))
        return {"to_read": [], "doubles": [], "waiting": 0}

    monkeypatch.setattr(sh, "_tasks", lambda: {"c11_prepare": task})
    try:
        answer = sh.run_round(
            {"id": "job1", "payload": {"task": "c11_prepare", "args": {},
                                       "share": r"\\h\g", "local": "G:\\"}},
            queue, threading.Event())
    finally:
        test_board.forget("C.11")
    assert answer["result"]["waiting"] == 0
    assert seen["done"] == 40 and seen["total"] == 90
    assert seen["phase"] == "dubbelen zoeken"
    assert sh.progress_of(tmp_path, "job1") == {}


def test_lyrics_answers_are_kept_beside_the_line() -> None:
    import inspect

    from modules import cdg_survey

    source = inspect.getsource(cdg_survey.run)
    answer = source[source.index("def on_answer"):]
    answer = answer[:answer.index("name = job[")]
    assert "lyric_answers.put(" in answer and "keep_lyrics" not in answer
    assert "if rounds_on:" in source and "if to_read:\n" not in source


def test_a_quiet_test_says_in_the_log_where_it_is(caplog) -> None:
    import logging

    from modules import test_child

    def deep():
        return test_child.stack_now(threading.get_ident())

    assert "test_child.stack_now" in deep() or deep() == "-"
    said, stop = [], threading.Event()
    heard = [time.monotonic() - 400]
    caplog.set_level(logging.INFO, logger="modules.test_child")

    def busy():
        stop.wait(3)

    worker = threading.Thread(target=busy)
    worker.start()
    teller = threading.Thread(target=test_child._tell,
                              args=(said.append, stop, heard))
    teller.start()
    time.sleep(1.2)
    stop.set()
    teller.join()
    worker.join()
    wheres = [item["where"] for item in said if "where" in item]
    assert all(minutes == 6 for _w, minutes in wheres)
    if wheres:
        assert any("6 min" in record.getMessage()
                   for record in caplog.records)


def test_is_cached_reads_nothing(tmp_path) -> None:
    from modules import lyrics_fetch

    assert not lyrics_fetch.is_cached("A", "B", tmp_path)
    folder = lyrics_fetch._folder("A", "B", tmp_path)
    folder.mkdir(parents=True)
    (folder / "reference.json").write_text("{}")
    assert lyrics_fetch.is_cached("A", "B", tmp_path)


def _relay():
    import os

    import pytest

    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    from private import relay

    return relay


def test_the_web_takes_no_rounds_from_helpers_at_home_that_wait(
        tmp_path) -> None:
    relay = _relay()
    from modules import work_queue

    queue = work_queue.Queue(tmp_path).ensure()
    for name, state, can in (("Dell-cpu", "waiting", ["ocr"]),
                             ("Pav-mixed", "waiting", ["ocr"]),
                             ("Dell-extra1", "waiting", []),
                             ("Probook-cpu", "working", ["ocr"])):
        (queue.workers / f"{name}.json").write_text(json.dumps(
            {"worker": name, "state": state, "can": can}))
    (queue.workers / "Nel-cpu.json").write_text(json.dumps(
        {"worker": "Nel-cpu", "state": "waiting", "can": ["ocr"],
         "via_relay": True}))

    class Client:
        def workers(self):
            return [{"worker": "Nel-cpu"}, {"worker": "Nel-extra1"},
                    {"worker": "Nel-extra2", "state": "stopped"}]

    publisher = relay.Publisher(queue, Client(), tmp_path, "1.0.187")
    assert publisher.idle_home() == 2
    # two lanes there: four rounds at most, minus what waits there
    assert publisher.room(0) == 4 and publisher.room(3) == 1
    # 5 waiting here, 2 helpers at home wait: 3 may go
    assert publisher.room(0, 5, 2) == 3
    assert publisher.room(0, 2, 2) == 0
