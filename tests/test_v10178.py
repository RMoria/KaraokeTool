"""v1.0.178: the program for helpers is put on the web site once a
version."""
import os

import pytest


@pytest.mark.skipif(os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
                    reason="private part left out")
def test_a_version_goes_once_and_through_the_site_when_unseen(
        tmp_path) -> None:
    from private import relay

    class Site:
        def __init__(self, seen):
            self.seen = seen

        def ping(self):
            return {"version": self.seen}

    sent = []
    publisher = relay.Publisher.__new__(relay.Publisher)
    publisher.version = "1.0.178"
    publisher.state = {}
    publisher.state_path = tmp_path / "relay_state.json"
    publisher.client = Site("1.0.177")          # never sees the storage
    storage = object()
    publisher.send_release = lambda out=None: sent.append(out)
    assert publisher.release_once(storage, now=10_000.0) is True
    assert sent == [storage, publisher.client]
    for _ in range(5):
        assert publisher.release_once(storage, now=10_100.0) is False
    assert len(sent) == 2
    # the site names it already: nothing sent, remembered
    other = relay.Publisher.__new__(relay.Publisher)
    other.version, other.state = "1.0.178", {}
    other.state_path = tmp_path / "s2.json"
    other.client = Site("1.0.178")
    other.send_release = lambda out=None: sent.append(out)
    assert other.release_once(storage) is False and len(sent) == 2
    assert other.state["released"] == "1.0.178"
