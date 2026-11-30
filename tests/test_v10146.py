"""v1.0.146: the web helpers' queue takes the same arguments as the queue
itself (since v1.0.140 every web helper fell over on ``stretch``)."""
import inspect
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _relay():
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    return pytest.importorskip("private.relay")


def test_every_override_takes_the_queues_arguments() -> None:
    from modules import work_queue as wq

    relay = _relay()
    for name, own in inspect.getmembers(relay.RelayQueue,
                                        inspect.isfunction):
        base = getattr(wq.Queue, name, None)
        if base is None or own is base or name in ("__init__", "status"):
            continue
        assert list(inspect.signature(own).parameters) == \
            list(inspect.signature(base).parameters), name


def test_a_web_helper_claims_a_round_beyond_its_memory(tmp_path,
                                                      monkeypatch) -> None:
    relay = _relay()
    queue = relay.RelayQueue.__new__(relay.RelayQueue)
    seen = {}
    monkeypatch.setattr(relay.RelayQueue, "pull", lambda self: None)

    def base(self, worker, version, accept=lambda job: True,
             stretch=False, top=False):
        seen["stretch"] = stretch
        return None, False

    monkeypatch.setattr(relay.work_queue.Queue, "claim", base)
    assert queue.claim("W-cpu", "1.0.146", lambda job: True,
                       stretch=True) == (None, False)
    assert seen == {"stretch": True}
