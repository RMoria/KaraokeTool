"""v1.0.294: the publisher to the web site starts anew when a round hangs;
a restart from afar may come while tests run."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest


def test_restart_now(tmp_path) -> None:
    remote = pytest.importorskip("parts.remote_start")
    path = tmp_path / "restart.json"
    path.write_text("{}")
    assert not remote._wants_now(path)
    path.write_text(json.dumps({"now": True}))
    assert remote._wants_now(path)


def test_a_hanging_round_gets_a_new_publisher(monkeypatch) -> None:
    relay = pytest.importorskip("parts.relay")
    calls = []
    release = threading.Event()

    class Publisher:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def once(self) -> dict:
            calls.append(threading.current_thread().name)
            if len(calls) == 1:
                release.wait(5)            # the first round hangs
            return {"sent": 0, "claimed": 0, "answers": 0, "withdrawn": 0}

    monkeypatch.setattr(relay, "Publisher", Publisher)
    monkeypatch.setattr(relay, "Client", lambda *a, **k: None)
    monkeypatch.setattr(relay, "storage_folder", lambda config: None)
    monkeypatch.setattr(relay, "STUCK_S", 0.2)
    monkeypatch.setattr(relay, "WATCH_S", 0.1)
    monkeypatch.setattr(relay, "_STATE", {})
    relay.start_publisher(None, {"url": "x", "key": "y"}, Path("."), "1",
                          every_s=0.05)
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and not any(
            name.startswith("relay-") for name in calls):
        time.sleep(0.05)
    release.set()
    assert any(name.startswith("relay-") for name in calls)
