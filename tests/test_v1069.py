"""v1.0.69: the time of a new kind of round for every computer at once,
web helpers seen in the program, the program's own memory, and an
installation done by the program itself after its own round."""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest

from modules import memory_watch, self_update, work_queue

ROOT = Path(__file__).resolve().parents[1]


# -- the meter: a new kind of round ------------------------------------------

def test_the_first_finished_round_sets_the_time_for_everyone() -> None:
    speeds = {"slow": {"sep": [200.0, 1]},
              "fast": {"sep": [100.0, 1], "new": [60.0, 1]},
              "never": {}}
    # the slow one takes twice as long as the fast one
    assert work_queue.estimate(speeds, "slow", "new") == pytest.approx(120.0)
    # v1.0.132: a computer nothing is known of takes what the others took
    assert work_queue.estimate(speeds, "never", "new") == 60.0
    # one that only shares nothing with the finisher counts as as fast
    speeds["other"] = {"ocr": [5.0, 1]}
    assert work_queue.estimate(speeds, "other", "new") == pytest.approx(60.0)
    # more rounds in: the median of what the others say
    speeds["slow"]["new"] = [130.0, 1]
    speeds["mid"] = {"sep": [150.0, 1]}
    assert work_queue.estimate(speeds, "mid", "new") == pytest.approx(
        sorted([60.0 * 1.5, 130.0 * 0.75])[1])


def test_a_round_that_began_unknown_gets_its_time_later() -> None:
    speeds = {"fast": {"new": [60.0, 1]}, "slow": {"x": [5.0, 1]}}
    status = {"state": "working", "worker": "slow", "class": "new",
              "since": 1000.0, "left_s": None}
    assert work_queue.expected_left(status, speeds, now=1020.0) == \
        pytest.approx(40.0)
    found = work_queue.round_progress(status, now=1030.0, speeds=speeds)
    assert found["share"] == 50
    assert work_queue.expected_left(dict(status, state="waiting"),
                                    speeds) is None


# -- web helpers in the program ------------------------------------------------

def test_a_web_helper_counts_as_long_as_the_relay_keeps_it(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    for name, via in (("Home-cpu", False), ("Far-cpu", True)):
        path = queue.workers / f"{name}.json"
        path.write_text(json.dumps({"worker": name, "via_relay": via,
                                    "state": "working"}))
        old = time.time() - 300
        os.utime(path, (old, old))
    (queue.workers / "Now-cpu.json").write_text(
        json.dumps({"worker": "Now-cpu", "state": "waiting"}))
    names = {status["worker"] for status in queue.active_workers()}
    assert names == {"Far-cpu", "Now-cpu"}


def test_the_publisher_mirrors_the_web_helpers_often() -> None:
    import inspect

    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    from private import relay

    source = inspect.getsource(relay.Publisher)
    assert "def mirror_workers" in source
    assert source.count("self.mirror_workers()") >= 3


# -- the program's own memory ----------------------------------------------------

def test_too_much_memory_stops_the_own_rounds(monkeypatch) -> None:
    values = iter([1000.0, 9000.0, 6000.0])
    said = []
    watch = memory_watch.Watch(16000.0, said.append,
                               measure=lambda: next(values))
    monkeypatch.setattr(work_queue, "MEMORY_HIGH", False)
    monkeypatch.setattr(memory_watch, "TRACE_FROM_MB", 1e9)
    monkeypatch.setattr(memory_watch, "TELL_FROM_MB", 1e9)
    watch.look()
    assert work_queue.MEMORY_HIGH is False
    watch.look()                             # above half
    assert work_queue.MEMORY_HIGH is True and said
    watch.look()                             # 6000 < 0.4 * 16000
    assert work_queue.MEMORY_HIGH is False


def test_where_the_memory_sits_is_logged(monkeypatch, caplog) -> None:
    import logging
    import tracemalloc

    monkeypatch.setattr(memory_watch, "TRACE_FROM_MB", 0.0)
    monkeypatch.setattr(memory_watch, "TELL_FROM_MB", 0.0)
    watch = memory_watch.Watch(None, measure=lambda: 10.0)
    try:
        with caplog.at_level(logging.INFO):
            watch.look(now=0.0)
            held = [bytearray(1_000_000) for _ in range(5)]
            watch.look(now=10_000.0)
        assert held and memory_watch.top_lines()
    finally:
        tracemalloc.stop()
    assert memory_watch.own_mb() is None or memory_watch.own_mb() > 0


def test_the_own_rounds_obey_memory_and_installation() -> None:
    import inspect

    source = inspect.getsource(work_queue._run_jobs)
    assert "MEMORY_HIGH or INSTALL_WAITING" in source


# -- installation after the own round -------------------------------------------

def _zip(path: Path, files: dict) -> Path:
    with zipfile.ZipFile(path, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return path


def test_the_newest_zip_that_is_newer(tmp_path) -> None:
    for version in ("1.0.68", "1.0.70", "1.0.69", "1.0.9"):
        (tmp_path / f"KaraokeTool_v{version}.zip").write_bytes(b"x")
    (tmp_path / "KaraokeTool_private_v1.0.70.zip").write_bytes(b"x")
    found = self_update.newest_zip(tmp_path, "1.0.69")
    assert found[1] == "1.0.70"
    assert self_update.newest_zip(tmp_path, "1.0.70") is None
    assert self_update.private_zip(tmp_path, "1.0.70").name == \
        "KaraokeTool_private_v1.0.70.zip"


def test_a_request_waits_for_the_own_round(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(work_queue, "INSTALL_WAITING", False)
    archive = tmp_path / "KaraokeTool_v1.0.99.zip"
    archive.write_bytes(b"zip")
    commands = tmp_path / "commands"
    order = self_update.request(commands, archive, "1.0.99")
    assert len(order["sha256"]) == 64
    waiter = self_update.Waiter(commands, "1.0.69")
    assert waiter.look(busy=True) == "waiting"
    assert work_queue.INSTALL_WAITING is True
    assert waiter.look(busy=False) == "go"
    command = self_update.updater_command(waiter.order, 1234, "nl")
    assert "self_update.py" in command[1] and "--zip" in command
    (commands / self_update.COMMAND).unlink()        # taken back
    assert waiter.look(busy=False) == ""
    assert work_queue.INSTALL_WAITING is False
    # an older one is refused and taken away (v1.0.201: no receipt)
    self_update.request(commands, archive, "1.0.10")
    assert self_update.Waiter(commands, "1.0.69").look(False) == ""
    assert not (commands / self_update.COMMAND).exists()
    assert not list(commands.glob("install.*.json"))


def _updater():
    spec = importlib.util.spec_from_file_location(
        "kt_self_update", ROOT / "tools" / "self_update.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _dead_pid() -> int:
    process = subprocess.Popen([sys.executable, "-c", "pass"])
    process.wait()
    return process.pid


def test_the_updater_puts_the_files_in_place(tmp_path) -> None:
    updater = _updater()
    root = tmp_path / "KaraokeTool"
    (root / "modules").mkdir(parents=True)
    (root / "config").mkdir()
    (root / "modules" / "a.py").write_text("old")
    (root / "config" / "config.json").write_text("mine")
    archive = _zip(tmp_path / "KaraokeTool_v9.9.9.zip", {
        "KaraokeTool/modules/a.py": "new",
        "KaraokeTool/modules/b.py": "added",
        "KaraokeTool/config/config.json": "theirs"})
    code = updater.main(["--root", str(root), "--pid", str(_dead_pid()),
                         "--zip", str(archive), "--version", "9.9.9",
                         "--sha", updater.sha256(archive), "--no-start",
                         "--language", "en"])
    assert code == 0
    assert (root / "modules" / "a.py").read_text() == "new"
    assert (root / "modules" / "b.py").read_text() == "added"
    assert (root / "config" / "config.json").read_text() == "mine"
    backups = list((tmp_path / "_to_delete").glob("update_backup_*"))
    assert (backups[0] / "modules" / "a.py").read_text() == "old"
    assert "9.9.9" in (root / "logs" / "self_update.log").read_text()


def test_the_updater_refuses_a_wrong_zip(tmp_path) -> None:
    updater = _updater()
    root = tmp_path / "KaraokeTool"
    (root / "modules").mkdir(parents=True)
    (root / "modules" / "a.py").write_text("old")
    archive = _zip(tmp_path / "z.zip", {"KaraokeTool/modules/a.py": "new"})
    code = updater.main(["--root", str(root), "--pid", str(_dead_pid()),
                         "--zip", str(archive), "--sha", "0" * 64,
                         "--no-start"])
    assert code == 3
    assert (root / "modules" / "a.py").read_text() == "old"


def test_a_half_installation_is_undone(tmp_path) -> None:
    updater = _updater()
    root = tmp_path / "KaraokeTool"
    (root / "modules").mkdir(parents=True)
    (root / "modules" / "a.py").write_text("old")
    (root / "tools").mkdir()
    (root / "tools" / "x").mkdir()       # a folder where a file must go
    archive = _zip(tmp_path / "z.zip", {
        "KaraokeTool/modules/a.py": "new",
        "KaraokeTool/modules/c.py": "added",
        "KaraokeTool/tools/x": "a file"})
    code = updater.main(["--root", str(root), "--pid", str(_dead_pid()),
                         "--zip", str(archive), "--no-start"])
    assert code == 4
    assert (root / "modules" / "a.py").read_text() == "old"
    assert not (root / "modules" / "c.py").exists()
