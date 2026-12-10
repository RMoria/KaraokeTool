"""v1.0.234: an update of a helper keeps the computer awake also without
the tick (Ede-I fell asleep in the middle of one), and so does fetching
the new version from the web site; E.18 looks for llama.cpp's builds in
the newest release that has them."""
from __future__ import annotations

import inspect
from pathlib import Path


def test_the_fetch_from_the_web_site_is_kept_awake(monkeypatch) -> None:
    from modules import keep_awake
    from tools import helper

    asked = []
    monkeypatch.setattr(keep_awake, "apply", lambda on, call=None:
                        asked.append(on) or True)

    class Relay:
        @staticmethod
        def fetch_release(client, target):
            asked.append("fetch")
            return target

    helper._fetch_awake(Relay, None)
    assert asked[0] is True and asked[1] == "fetch"
    assert "relay.fetch_release(client" not in inspect.getsource(
        helper.relay_session)


def test_e18_looks_through_the_releases() -> None:
    source = (Path(__file__).resolve().parents[1] / "tools" /
              "llm_host.py").read_text(encoding="utf-8")
    assert "/releases\"\n" in source or "releases\"" in source
    assert "for release in releases" in source
