"""v1.0.64: helpers of the web site try again (ten minutes, five times)
and then switch themselves off; W.1, a small check only they take."""
from __future__ import annotations

import json
import os

import pytest

from modules import work_queue

pytestmark = pytest.mark.skipif(
    os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
    reason="private part left out")


class _Down:
    RETRY_TIMES = 5
    RETRY_WAIT_S = 600.0

    class Client:
        def __init__(self, url, key):
            pass

        def ping(self):
            raise OSError("away")


def test_a_web_helper_tries_five_times_then_stops(monkeypatch,
                                                  tmp_path) -> None:
    import tools.helper as helper

    monkeypatch.setattr(helper, "HOME", tmp_path)
    monkeypatch.setattr(helper, "_relay_failures", [0])
    waits = []
    monkeypatch.setattr(helper, "_wait", lambda s, sleep=None: waits.append(s))
    config = {"url": "https://x/", "key": "k", "always": True}
    codes = [helper.relay_session("auto", {}, _Down, config, None, None)
             for _ in range(6)]
    assert codes[:5] == [None] * 5 and codes[5] == helper.RELAY_GAVE_UP
    assert waits == [600.0] * 5


def test_a_helper_of_the_share_keeps_looking_every_minute(monkeypatch,
                                                          tmp_path) -> None:
    import tools.helper as helper

    monkeypatch.setattr(helper, "_relay_failures", [0])
    waits = []
    monkeypatch.setattr(helper, "_wait", lambda s, sleep=None: waits.append(s))
    config = {"url": "https://x/", "key": "k", "always": False}
    for _ in range(8):
        assert helper.relay_session("auto", {}, _Down, config, None,
                                    None) is None
    assert waits == [60.0] * 8


def test_giving_up_ends_the_session(monkeypatch, tmp_path) -> None:
    from private import relay

    import tools.helper as helper

    monkeypatch.setattr(helper, "HOME", tmp_path)
    (tmp_path / relay.CONFIG).write_text(json.dumps(
        {"url": "https://x/", "key": "k", "always": True}))
    monkeypatch.setattr(helper, "relay_session",
                        lambda *a, **k: helper.RELAY_GAVE_UP)
    monkeypatch.setattr(helper, "_installing", lambda *a: False)
    monkeypatch.setattr(helper, "_owner_asked", lambda: False)
    ended = []
    code = helper.session("auto", {"ended": lambda: ended.append(1)},
                          find=lambda s: None, serve_=None,
                          update=None, sleep=lambda s: None)
    assert code == 0 and ended == [1]


def test_lanes_on_the_relay_end_when_it_stays_away() -> None:
    import inspect

    import tools.helper as helper

    assert "down_for()" in inspect.getsource(helper.run_lane)


def test_the_relay_queue_knows_how_long_it_is_down(tmp_path) -> None:
    from private import relay

    class Away:
        def ping(self):
            raise relay.RelayError("x")

    queue = relay.RelayQueue(tmp_path / "kt_work", Away())
    assert queue.down_for() == 0.0
    with pytest.raises(OSError):
        queue.ensure()
    assert queue.down_for() >= 0.0 and queue.down_since is not None


def test_rounds_for_the_web_site_are_left_by_the_share(tmp_path) -> None:
    from private import relay

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    work_queue._write_json(queue.jobs / "w.json",
                           {"id": "w", "kind": "relay_check",
                            "relay_only": True})
    assert queue.claim("Home-cpu", "1.0.64")[0] is None
    mirror = relay.RelayQueue(tmp_path / "kt_work", None)
    assert mirror.via_relay and not queue.via_relay


def test_the_check_round_is_small_and_says_who(tmp_path) -> None:
    from private import relay

    answer = relay.check_round({"payload": {"seconds": 2}}, None,
                               lambda: False)
    assert answer["ok"] and answer["host"] and answer["seconds"] < 10
    assert relay.check_round({"payload": {"seconds": 5}}, None,
                             lambda: True) == {"cancelled": True}


def test_the_check_is_a_test_and_its_rounds_a_kind() -> None:
    from modules import plugins, queue_jobs

    plugins.reset()
    assert "relay_check" in queue_jobs.handlers()
    assert any(build().code == "W.1" for build in plugins.registry().tests)
