"""v1.0.227: a release the storage refuses no longer stops the web site's
sync (4 December: the web helpers got no rounds); a helper that never
found the laptop scans its networks once an hour; M.3 puts old copies of
K.6 aside."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import pytest


def test_old_k6_copies_go_aside_unless_a_round_needs_them(tmp_path) -> None:
    from modules import housekeeping

    queue = tmp_path / "kt_work"
    copies = queue / "files" / "k6"
    for name in ("0003d1c9b7bd6432", "002ee652ce704684", "00b3c7cf65018610",
                 "notacopy"):
        (copies / name).mkdir(parents=True)
    (copies / "rows_1.0.155.jsonl").write_text("{}")
    (queue / "claimed").mkdir()
    (queue / "claimed" / "002ee652ce704684.json").write_text("{}")
    old = time.time() - 10 * 86400
    for path in copies.iterdir():
        os.utime(path, (old, old))
    young = copies / "00b3c7cf65018610"
    os.utime(young, None)
    found = housekeeping.left_overs(queue)
    assert found == [copies / "0003d1c9b7bd6432"]


def _helper():
    import importlib

    return importlib.import_module("tools.helper")


def test_a_helper_that_never_found_the_laptop_scans_once_an_hour(
        tmp_path, monkeypatch) -> None:
    hulp = _helper()
    monkeypatch.setattr(hulp, "HOME", tmp_path)
    monkeypatch.setattr(hulp, "_own_networks", lambda: ["10.9.9"])
    monkeypatch.setattr(hulp, "_LAST_SCAN", [-hulp.SCAN_NEVER_S])
    scans: list = []
    monkeypatch.setattr(hulp, "scan", lambda rest, networks, **_: (
        scans.append(networks), None)[1])
    share = r"\\MainPC\Tools\KaraokeTool"
    assert hulp.find_share(share, lambda path: False) is None
    assert hulp.find_share(share, lambda path: False) is None
    assert scans == [["10.9.9"]]
    # one that found it once looks for it every time
    (tmp_path / "known.json").write_text(json.dumps({"share": share}))
    assert hulp.find_share(share, lambda path: False) is None
    assert len(scans) == 2


_NO_PRIVATE = pytest.mark.skipif(
    os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
    reason="no private part")


def _relay():
    return pytest.importorskip("parts.relay")


class _Refusing:
    def put_bytes(self, path, data, mtime=None):
        raise PermissionError(5, "Toegang geweigerd")


class _Site:
    def __init__(self):
        self.put = []

    def put_bytes(self, path, data):
        self.put.append(path)

    def ping(self):
        return {"version": "1.0.221"}


@_NO_PRIVATE
def test_a_refused_release_goes_through_the_site_and_the_pass_goes_on(
        tmp_path, monkeypatch) -> None:
    relay = _relay()
    publisher = relay.Publisher.__new__(relay.Publisher)
    publisher.state = {}
    publisher.version = "1.0.227"
    publisher.client = _Site()
    publisher.program_root = tmp_path
    publisher._save = lambda: None
    monkeypatch.setattr(relay, "release_zip", lambda root: b"zip")
    assert publisher.release_once(_Refusing()) is True
    assert publisher.client.put == [relay.RELEASE, relay.VERSION]
    assert publisher.state["released"] == "1.0.227"
    assert not publisher.state.get("site_wait")


@_NO_PRIVATE
def test_when_the_site_refuses_too_it_is_tried_next_pass(
        tmp_path, monkeypatch) -> None:
    relay = _relay()
    publisher = relay.Publisher.__new__(relay.Publisher)
    publisher.state = {}
    publisher.version = "1.0.227"
    publisher.client = _Site()
    publisher.client.put_bytes = _Refusing().put_bytes
    publisher.program_root = tmp_path
    publisher._save = lambda: None
    monkeypatch.setattr(relay, "release_zip", lambda root: b"zip")
    assert publisher.release_once(_Refusing()) is False
    assert "released" not in publisher.state
