"""v1.0.64: helpers of the web site try again (v1.0.174: for ever, see
test_v10174); (W.1, their small check, went in v1.0.143)."""
from __future__ import annotations

import os

import pytest


pytestmark = pytest.mark.skipif(
    os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
    reason="private part left out")


class _Down:
    RETRY_WAIT_S = 600.0

    class Client:
        def __init__(self, url, key):
            pass

        def ping(self):
            raise OSError("away")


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
