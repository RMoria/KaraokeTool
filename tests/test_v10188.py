"""v1.0.188: a quiet test says where it is in the log once, and then
every few minutes - not at every change of place."""
import logging
import threading
import time


def test_a_loop_that_moves_is_said_once(monkeypatch, caplog) -> None:
    from modules import test_child

    places = iter(["a.x", "b.y"] * 100)
    monkeypatch.setattr(test_child, "where_now", lambda: next(places))
    caplog.set_level(logging.INFO, logger="modules.test_child")
    said, stop = [], threading.Event()
    heard = [time.monotonic() - 400]
    teller = threading.Thread(target=test_child._tell,
                              args=(said.append, stop, heard))
    teller.start()
    time.sleep(2.2)
    stop.set()
    teller.join()
    logged = [record for record in caplog.records
              if "6 min" in record.getMessage()]
    assert len([item for item in said if "where" in item]) >= 3
    assert len(logged) == 1


def test_c11_has_more_rounds_ready() -> None:
    from modules import cdg_survey

    assert cdg_survey.AHEAD == 200
