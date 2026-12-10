"""v1.0.256: an update keeps the computer awake only with the tick, in a
process apart until the new helper takes over; the next test begins when
the helpers have room beside one lyrics round; lyrics stay one at a time."""
from __future__ import annotations

import inspect
import json
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_an_update_is_kept_awake_only_with_the_tick(tmp_path) -> None:
    from modules import keep_awake

    started = []
    assert not keep_awake.hold_during_update(tmp_path, start=started.append)
    assert not started
    keep_awake.remember(tmp_path, True)
    assert keep_awake.hold_during_update(tmp_path, start=started.append)
    command = started[0]
    assert command[command.index("-Signal") + 1] == keep_awake.SIGNAL
    bat = (ROOT / "helper" / "install_helper.bat").read_text(
        encoding="utf-8")
    assert 'if exist "%HOME_DIR%\\keep_awake.flag" if exist' in bat
    assert "-Signal KaraokeToolHelperAwake" in bat
    script = (ROOT / "helper" / "keep_awake.ps1").read_text(encoding="utf-8")
    assert "EventWaitHandle" in script and "WaitOne" in script


def test_the_keeper_starts_before_the_helper_stops() -> None:
    from tools import helper

    source = inspect.getsource(helper.launch_update)
    assert source.index("keep_awake.hold_during_update(home)") < \
        source.index("subprocess.Popen")


def test_the_new_helper_ends_the_keeper(monkeypatch) -> None:
    from modules import helper_window, keep_awake

    heard = []
    assert keep_awake.taken_over(signal=heard.append) is False
    assert heard == [keep_awake.SIGNAL]
    assert "keep_awake.taken_over()" in inspect.getsource(helper_window)


def _status(queue, name: str, **extra) -> None:
    host = name.rsplit("-", 1)[0]
    data = {"worker": name, "host": host, "state": "working",
            "class": "lyrics", "can": ["processor"], "lanes": 1,
            "load": {"at": time.time(), "cpu": 10.0, "ram_mb": 3000,
                     "ram_total_mb": 12000}}
    data.update(extra)
    (queue.workers / f"{name}.json").write_text(json.dumps(data),
                                                encoding="utf-8")


def test_a_helper_with_room_beside_a_lyrics_round_counts_as_spare(
        tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    _status(queue, "Dell-cpu")
    _status(queue, "Busy-cpu", load={"at": time.time(), "cpu": 90.0,
                                     "ram_mb": 3000, "ram_total_mb": 12000})
    _status(queue, "Heavy-cpu", **{"class": "sep:roformer"})
    _status(queue, "Full-cpu", load={"at": time.time(), "cpu": 5.0,
                                     "ram_mb": 11000, "ram_total_mb": 12000})
    found = work_queue.spare_waiting(queue)
    assert "Dell-cpu" in found
    assert not {"Busy-cpu", "Heavy-cpu", "Full-cpu"} & set(found)
    # a light round waits for it: its extra lanes have work already
    (queue.jobs / "a.json").write_text(json.dumps(
        {"id": "a", "kind": "cdg_read", "class": "cdg:read", "needs": []}),
        encoding="utf-8")
    assert "Dell-cpu" not in work_queue.spare_waiting(queue)


def test_a_kept_computer_is_not_spare(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    _status(queue, "Pav-mixed")
    queue.reserve("Pav", "C.16", 1.0)
    assert "Pav-mixed" not in work_queue.spare_waiting(queue)


def test_lyrics_stay_one_at_a_time_however_light() -> None:
    from modules import extra_lanes

    light = extra_lanes.light_classes([{"lyrics": {"samples": 999,
                                                   "cpu": 5.0},
                                        "cdg:x": {"samples": 999,
                                                  "cpu": 5.0}}])
    assert "lyrics" not in light and "cdg:x" in light
