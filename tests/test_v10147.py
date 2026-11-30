"""v1.0.147: once a lane sees a new version no lane takes a round until it
is installed, web helpers grow extra lanes too, and the web site has a
users' link with a short code that only installs a web helper (see
tests/test_v10146.py)."""
import inspect
import json
import os
import urllib.parse
from pathlib import Path

import pytest

from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]


def test_a_lane_takes_nothing_once_another_saw_the_update(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    (queue.jobs / "a.json").write_text(json.dumps(
        {"id": "a", "kind": "k", "class": "c", "needs": [], "payload": {}}))
    ran = []
    outcome = wq.work(queue, "W-cpu", "cpu", "1.0.147",
                      {"k": lambda job, q, stop: ran.append(1) or {}},
                      lambda: False, sleep=lambda s: None, once=True,
                      hold_check=lambda: True)
    assert outcome == "update" and ran == []
    assert (queue.jobs / "a.json").exists()


def test_the_lane_that_saw_it_holds_the_others() -> None:
    from tools import helper

    lane = inspect.getsource(helper.run_lane)
    assert "hold_check=lambda: _flag(UPDATE_SEEN, home).exists()" in lane
    assert '_flag(UPDATE_SEEN, home).write_text("1"' in lane
    supervise = inspect.getsource(helper._supervise)
    assert "_flag(UPDATE_SEEN).exists()" in supervise   # no extra lanes


def test_web_helpers_grow_extra_lanes_and_the_flag_goes_at_start() -> None:
    from tools import helper

    serve = inspect.getsource(helper.serve)
    assert "grow = _grower(queue_dir)" in serve
    assert "grow = None if relay" not in serve
    assert "_flag(UPDATE_SEEN).unlink(missing_ok=True)" in serve


# -- the users' link ----------------------------------------------------------------------

if os.environ.get("KT_NO_PRIVATE") not in ("1", "true", "yes"):
    from tests import test_v1063 as base

    MAIN_KEY, _status = base.MAIN_KEY, base._status
    server, fresh = base.server, base.fresh      # its relay on PHP


@pytest.fixture
def site(request):
    _private()
    return request.getfixturevalue("fresh")


def _private():
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")


def _invite(site) -> str:
    status, body = _status(
        site["url"] + "index.php", {"X-KT-Key": MAIN_KEY},
        urllib.parse.urlencode({"do": "new_invite"}).encode())
    assert status == 200
    text = body.decode("utf-8")
    code = text.split("?k=", 1)[1][:12]
    assert len(code) == 12 and code.isalnum()
    return code


def test_the_users_link_only_installs(site) -> None:
    _private()
    code = _invite(site)
    status, body = _status(site["url"] + "index.php?k=" + code)
    assert status == 200 and b'value="new_helper"' in body
    assert b'name="codes"' not in body and b'"revoke"' not in body
    for action in ("ping", "workers", "keys", "take", "list"):
        assert _status(site["url"] + f"index.php?a={action}",
                       {"X-KT-Key": code})[0] == 404
    status, body = _status(
        site["url"] + "index.php", {"X-KT-Key": code},
        urllib.parse.urlencode({"do": "new_helper", "name": "Gast"}).encode())
    assert status == 200 and b"KT_KEY=" in body
    keys = json.loads((site["data"] / "keys.json").read_text())
    assert [k["name"] for k in keys.values()] == ["Gast"]
    # nothing else on the users' code
    status, _ = _status(
        site["url"] + "index.php", {"X-KT-Key": code},
        urllib.parse.urlencode({"do": "start", "codes": "C.3"}).encode())
    assert not (site["data"] / "kt_work" / "commands" / "start.json").exists()


def test_a_new_users_link_ends_the_old(site) -> None:
    _private()
    old = _invite(site)
    new = _invite(site)
    assert old != new
    assert _status(site["url"] + "index.php?k=" + old)[0] == 404
    assert _status(site["url"] + "index.php?k=" + new)[0] == 200
