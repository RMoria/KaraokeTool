"""v1.0.156: the rounds of the run that began first come first (within a
run the weight), the program leaves every round to the helpers while two
or more are there, a silent helper goes from view after half an hour,
more rounds out for the web helpers, E.3 on a large sample (see
tests/test_v10155.py)."""
import inspect

from modules import work_queue as wq


def test_the_first_run_comes_first_then_the_weight() -> None:
    found = [(0.0, 1.0, "a", None, {"class": "heavy", "seq": 223}),
             (0.0, 2.0, "b", None, {"class": "light", "seq": 220}),
             (0.0, 3.0, "c", None, {"class": "heavy", "seq": 220}),
             (0.0, 4.0, "d", None, {"class": "light"})]
    weights = {"heavy": 300.0, "light": 30.0}
    assert [i[2] for i in wq.weight_order(found, weights, True)] == \
        ["c", "b", "a", "d"]
    assert [i[2] for i in wq.weight_order(found, weights, False)] == \
        ["b", "c", "a", "d"]


def test_the_program_leaves_its_rounds_to_the_helpers() -> None:
    # v1.0.250: all but the light rounds
    source = inspect.getsource(wq._run_jobs)
    assert "if _helpers_there(queue) >= HEAVY_HELPERS and not " \
        "light_round(job):" in source


def test_more_rounds_for_the_web_helpers() -> None:
    import os

    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        return
    from parts import relay

    assert relay.Publisher.WEB_AHEAD == 20
    assert "PER_HELPER * lanes" in inspect.getsource(relay.Publisher.room)


def test_a_web_lane_goes_back_to_the_share_only_after_a_while(
        monkeypatch) -> None:
    import types

    from tools import helper

    fake = types.SimpleNamespace(helper_config=lambda home: {"url": "x"},
                                 SWITCH_S=900.0)
    monkeypatch.setattr(helper, "_relay", lambda: fake)
    monkeypatch.setattr(helper, "_stored_share", lambda: r"\\laptop\kt")
    monkeypatch.setattr(helper, "_reachable", lambda place, timeout: True)
    monkeypatch.setattr(helper, "_live", lambda place: True)
    clock = [1000.0]
    monkeypatch.setattr(helper.time, "monotonic", lambda: clock[0])
    check = helper._switch_watch(r"\\laptop\kt", True, False)
    assert check() is False                    # answers, but not long yet
    clock[0] += helper.SWITCH_BACK_S + 31
    assert check() is True
