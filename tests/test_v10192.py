"""v1.0.192: a quiet test is logged after a minute; a helper away from
the store is named with its own path."""
import logging
import threading
import time


def _quiet(monkeypatch, caplog, seconds):
    from modules import test_child

    monkeypatch.setattr(test_child, "where_now", lambda: "a.x")
    caplog.set_level(logging.INFO, logger="modules.test_child")
    said, stop = [], threading.Event()
    heard = [time.monotonic() - seconds]
    teller = threading.Thread(target=test_child._tell,
                              args=(said.append, stop, heard))
    teller.start()
    time.sleep(1.2)
    stop.set()
    teller.join()
    return said, [record for record in caplog.records
                  if "a.x" in record.getMessage()]


def test_half_a_minute_quiet_is_shown_not_logged(monkeypatch,
                                                 caplog) -> None:
    said, logged = _quiet(monkeypatch, caplog, 30)
    assert any("where" in item for item in said) and logged == []


def test_a_minute_quiet_is_logged_once(monkeypatch, caplog) -> None:
    said, logged = _quiet(monkeypatch, caplog, 70)
    assert len(logged) == 1


def test_the_status_says_where_the_store_was_looked_for(monkeypatch,
                                                        tmp_path) -> None:
    from modules import result_store, work_queue

    monkeypatch.setattr(result_store, "root", lambda: tmp_path / "store")
    assert work_queue._store_at() == str(tmp_path / "store")
    monkeypatch.setattr(result_store, "root", lambda: None)
    assert work_queue._store_at() == ""


def test_the_program_names_the_helpers_own_path() -> None:
    import inspect

    from modules import result_store

    assert 'status.get("store_at") or root()' in inspect.getsource(
        result_store.start_keeper)
