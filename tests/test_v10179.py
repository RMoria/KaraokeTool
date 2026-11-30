"""v1.0.179: a version the web site refuses is not sent again."""
import os

import pytest


@pytest.mark.skipif(os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
                    reason="private part left out")
def test_a_refusing_site_gets_one_try(tmp_path) -> None:
    from private import relay

    class Site:
        def ping(self):
            return {"version": "1.0.178"}

    sent = []
    publisher = relay.Publisher.__new__(relay.Publisher)
    publisher.version, publisher.state = "1.0.179", {}
    publisher.state_path = tmp_path / "relay_state.json"
    publisher.client = Site()
    storage = object()

    def send(out=None):
        sent.append(out)
        if out is publisher.client:
            raise relay.RelayError("relay put: HTTP 500")

    publisher.send_release = send
    assert publisher.release_once(storage, now=10_000.0) is True
    for _ in range(4):        # within the hour (v1.0.180: then again)
        assert publisher.release_once(storage, now=10_100.0) is False
    assert sent == [storage, publisher.client]
