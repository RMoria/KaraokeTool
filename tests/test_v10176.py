"""v1.0.176: a test that says nothing shows where it is; K.10 takes the
rows it measured before instead of measuring all again."""
import csv
import json
import threading
import time


def test_where_names_our_own_code() -> None:
    from modules import test_child

    space: dict = {}
    exec(compile("def wait_here(event, ready):\n    ready.set()\n"
                 "    event.wait(5)\n", "/x/modules/fake.py", "exec"),
         space)
    event, ready = threading.Event(), threading.Event()
    thread = threading.Thread(target=space["wait_here"],
                              args=(event, ready))
    thread.start()
    ready.wait(2.0)
    try:
        assert test_child.where_now(thread.ident) == "fake.wait_here"
    finally:
        event.set()
        thread.join()
    assert test_child.where_now(-1) == ""


def test_a_quiet_test_says_where_it_is(monkeypatch) -> None:
    from modules import test_child

    said = []
    stop = threading.Event()
    monkeypatch.setattr(test_child, "QUIET_S", 0.0)
    monkeypatch.setattr(test_child, "where_now",
                        lambda thread_id=None: "karafun_colour_check.run")
    heard = [time.monotonic() - 130.0]
    thread = threading.Thread(target=test_child._tell,
                              args=(said.append, stop, heard))
    thread.start()
    time.sleep(1.2)
    stop.set()
    thread.join()
    wheres = [part["where"] for part in said if "where" in part]
    assert wheres == [["karafun_colour_check.run", 2]]


def test_the_window_puts_it_on_the_last_bar() -> None:
    import inspect

    from modules import test_child

    source = inspect.getsource(test_child.run)
    assert '"where" in body' in source and "child_busy_in" in source


def test_k10_takes_the_rows_of_before(tmp_path) -> None:
    from modules import karafun_colour_check as k10

    with (tmp_path / k10.OVERVIEW).open("w", encoding="utf-8-sig",
                                         newline="") as handle:
        writer = csv.DictWriter(handle, k10.COLUMNS, delimiter=";")
        writer.writeheader()
        writer.writerow({"file": "A - B", "lyric_lines": 20,
                         "k1_lines": 18, "colour_lines": 19, "k1": 90.5,
                         "colour": 88.0, "together": 92.0,
                         "from_colour": 2, "missed": 1, "appear_off": 3})
        writer.writerow({"file": "C - D", "lyric_lines": "x"})
    rows = k10.rows_before(tmp_path)
    assert list(rows) == ["A - B"]
    assert rows["A - B"]["missed"] == 1 and rows["A - B"]["k1"] == 90.5
    assert json.dumps(rows)          # plain numbers
    assert k10.rows_before(tmp_path / "none") == {}


def test_k10_says_what_it_does() -> None:
    import inspect

    from modules import karafun_colour_check as k10

    source = inspect.getsource(k10.run)
    assert "k10_looking" in source and "k10_counting" in source
    assert "rows_before(" in source
