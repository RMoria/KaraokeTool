"""v1.0.144: a helper not heard of for a week is lost - registration,
statuses and times go, and it is no longer reported; a web helper after
three weeks, when the site revokes its key too; a web helper that is
installed already only gets the new key (see tests/test_v10143.py)."""
import json
import os
import time
from pathlib import Path

import pytest

from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]
DAY = 24 * 3600.0


def _status(queue, name, age, web=False):
    path = queue.workers / f"{name}.json"
    path.write_text(json.dumps({"worker": name, "state": "idle",
                                "via_relay": web}), encoding="utf-8")
    moment = time.time() - age
    os.utime(path, (moment, moment))


def _register(queue, host, age, via="share"):
    at = time.strftime("%Y-%m-%d %H:%M", time.localtime(time.time() - age))
    queue.register_helper(host, {"via": via, "at": at})


def test_a_week_silent_is_lost_and_its_data_goes(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    _register(queue, "LAPTOP-OLD", 20 * DAY)          # never heard
    _status(queue, "BarWin10-cpu", 8 * DAY)
    _status(queue, "MiniPC3-cpu", 2 * DAY)
    _status(queue, "Web1-cpu", 10 * DAY, web=True)     # web: 3 weeks
    wq._write_json(queue.speeds_path, {"BarWin10-cpu": {"a": [1.0, 1]},
                                       "MiniPC3-cpu": {"a": [2.0, 1]}})
    assert queue.lost_helpers() == ["barwin10", "laptop-old"]
    assert queue.forget_lost() == ["barwin10", "laptop-old"]
    assert not (queue.workers / "BarWin10-cpu.json").exists()
    assert (queue.workers / "MiniPC3-cpu.json").exists()
    assert (queue.workers / "Web1-cpu.json").exists()
    assert queue.registered_helpers() == []
    assert set(wq._read_json(queue.speeds_path)) == {"MiniPC3-cpu"}
    names = [name for name, _ in queue.silent_workers()]
    assert not any("LAPTOP-OLD" in n or "BarWin10" in n for n in names)


def test_a_web_helper_is_lost_after_three_weeks(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    _status(queue, "Web1-cpu", 22 * DAY, web=True)
    _register(queue, "Web2", 25 * DAY, via="web")
    assert queue.lost_helpers() == ["web1", "web2"]


def test_one_that_comes_back_is_there_again(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    _status(queue, "BarWin10-cpu", 9 * DAY)
    queue.forget_lost()
    _status(queue, "BarWin10-cpu", 0)
    assert queue.lost_helpers() == []
    _register(queue, "BarWin10", 30 * DAY)              # old registration
    assert queue.lost_helpers() == []                  # heard just now


def _relay():
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    return pytest.importorskip("private.relay")


def test_old_registrations_on_the_relay_are_not_taken() -> None:
    relay = _relay()
    queue = wq.Queue(Path("unused"))
    old = time.strftime("%Y-%m-%d %H:%M",
                        time.localtime(time.time() - 30 * DAY))
    new = time.strftime("%Y-%m-%d %H:%M")
    assert relay._registered_long_ago({"at": old}, queue)
    assert not relay._registered_long_ago({"at": new}, queue)
    assert not relay._registered_long_ago({}, queue)


def test_the_site_revokes_lost_keys_and_reinstalls_with_a_key_only() -> None:
    relay = _relay()
    text = (relay.WEB_FOLDER / "index.php").read_text(encoding="utf-8")
    assert "const KT_KEY_LOST_S = 21 * 24 * 3600;" in text
    assert "sweep_lost_keys();" in text
    assert text.count("only the new key is set") == 2
    assert "goto key_only" in text and "':key_only'," in text
