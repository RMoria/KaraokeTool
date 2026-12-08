"""v1.0.234: an update of a helper keeps the computer awake also without
the tick (Ede-I fell asleep in the middle of one), and so does fetching
the new version from the web site; E.18 looks for llama.cpp's builds in
the newest release that has them."""
from __future__ import annotations

import inspect
from pathlib import Path


def test_an_update_is_kept_awake_without_the_tick(tmp_path) -> None:
    from modules import keep_awake

    started = []
    assert not keep_awake.wanted(tmp_path)
    assert keep_awake.hold_during_update(tmp_path, start=started.append)
    assert started and started[0][0] == "powershell"
    bat = (Path(__file__).resolve().parents[1] / "helper" /
           "install_helper.bat").read_text(encoding="utf-8")
    assert 'if exist "%HOME_DIR%\\keep_awake.flag" if exist' not in bat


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
