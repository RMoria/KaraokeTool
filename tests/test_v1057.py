"""v1.0.57: rounds not left to a computer past its estimate (B772),
Whisper on the processor in float32 as a switch (B773)."""
from __future__ import annotations

import json

from modules import whisper, work_queue
from modules.config import WhisperSettings


def _queue_with(tmp_path, statuses, speeds):
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    for status in statuses:
        (queue.workers / f"{status['worker']}.json").write_text(
            json.dumps(status))
    (queue.root / "speeds.json").write_text(json.dumps(speeds))
    return queue


def test_a_worker_past_its_estimate_is_not_nearly_free(tmp_path) -> None:
    # v1.0.75: not so much faster that the round is too big for Slow
    speeds = {"Slow": {"c": [3600.0, 1]}, "Fast": {"c": [1600.0, 1]}}
    queue = _queue_with(tmp_path, [
        {"worker": "Slow", "state": "waiting"},
        {"worker": "Fast", "state": "working", "left_s": 0.0}], speeds)
    smart = work_queue.Smart(queue, "Slow")
    assert not smart.leave({"id": "j", "kind": "k", "class": "c"})


def test_a_round_meant_for_this_worker_is_never_left(tmp_path) -> None:
    speeds = {"Slow": {"c": [3600.0, 1]}, "Fast": {"c": [600.0, 1]}}
    queue = _queue_with(tmp_path, [
        {"worker": "Slow", "state": "waiting"},
        {"worker": "Fast", "state": "waiting"}], speeds)
    smart = work_queue.Smart(queue, "Slow")
    job = {"id": "j", "kind": "k", "class": "c"}
    (queue.jobs / "j.json").write_text(json.dumps(job))
    assert smart.leave(job)
    assert not smart.leave(dict(job, prefer="Slow"))


def test_a_worker_idle_long_enough_takes_it_after_all(tmp_path) -> None:
    speeds = {"Slow": {"c": [3600.0, 1]}, "Fast": {"c": [600.0, 1]}}
    queue = _queue_with(tmp_path, [
        {"worker": "Slow", "state": "waiting"},
        {"worker": "Fast", "state": "waiting"}], speeds)
    now = [1000.0]
    smart = work_queue.Smart(queue, "Slow", clock=lambda: now[0])
    job = {"id": "j", "kind": "k", "class": "c"}
    (queue.jobs / "j.json").write_text(json.dumps(job))
    assert smart.leave(job)
    smart._idle_since = now[0]
    now[0] += work_queue.IDLE_TAKE_S + 1
    assert not smart.leave(job)


def test_float32_on_the_processor_is_a_switch(monkeypatch) -> None:
    from modules import cuda

    monkeypatch.setattr(cuda, "whisper_device", lambda: ("cpu", "int8"))
    monkeypatch.setattr(whisper, "_CUDA_FAILED", False)
    monkeypatch.setattr(whisper, "cpu_float32", lambda: False)
    assert whisper._resolve_device(WhisperSettings()) == ("cpu", "int8")
    monkeypatch.setattr(whisper, "cpu_float32", lambda: True)
    assert whisper._resolve_device(WhisperSettings()) == ("cpu", "float32")
    monkeypatch.setattr(cuda, "whisper_device", lambda: ("cuda", "float16"))
    assert whisper._resolve_device(WhisperSettings()) == ("cuda", "float16")


def test_b773_is_off_by_default() -> None:
    from modules import model_register

    model = model_register.by_code("B773")
    assert model is not None and not model.default_on


def test_the_status_says_since_when(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.status("A", "working", "cpu", {"id": "j", "label": "x",
                                         "began_at": 1234.0})
    status = json.loads((queue.workers / "A.json").read_text())
    assert status["since"] == 1234.0


def test_the_log_says_when_a_round_began() -> None:
    from modules.translations import t

    assert "{at}" in t("helper_job") and "{minutes}" in t("helper_job_done")


# ---- B775: a restart through the command file -------------------------

def _restart_setup(monkeypatch, tmp_path, busy=False, fail=False):
    from tests.test_v1056 import _remote, _Window
    from modules import proc

    remote = _remote()
    launched = []

    def launch(command, cwd=None):
        if fail:
            raise OSError("no")
        launched.append((list(command), cwd))

    monkeypatch.setattr(proc, "launch_detached", launch)
    window = _Window(busy=busy)
    window.closed = 0
    window.close = lambda: setattr(window, "closed", window.closed + 1)
    (tmp_path / remote.RESTART).write_text("{}")
    return remote, window, launched


def test_a_restart_file_starts_the_program_anew(tmp_path, monkeypatch) -> None:
    remote, window, launched = _restart_setup(monkeypatch, tmp_path)
    (tmp_path / remote.COMMAND).write_text(json.dumps({"tests": ["1.5.22"]}))
    remote.look(window, tmp_path)
    assert len(launched) == 1 and window.closed == 1
    assert not (tmp_path / remote.RESTART).exists()
    answer = json.loads((tmp_path / remote.RESTART_ANSWER).read_text())
    assert answer["restarted"] is True
    # the start waits for the new window
    assert (tmp_path / remote.COMMAND).exists() and window.started == []


def test_a_restart_waits_while_busy(tmp_path, monkeypatch) -> None:
    remote, window, launched = _restart_setup(monkeypatch, tmp_path, busy=True)
    remote.look(window, tmp_path)
    assert launched == [] and window.closed == 0
    assert (tmp_path / remote.RESTART).exists()


def test_a_failed_restart_keeps_the_window(tmp_path, monkeypatch) -> None:
    remote, window, _ = _restart_setup(monkeypatch, tmp_path, fail=True)
    remote.look(window, tmp_path)
    assert window.closed == 0
    answer = json.loads((tmp_path / remote.RESTART_ANSWER).read_text())
    assert answer["restarted"] is False


def test_the_restart_goes_the_way_of_the_batch_file(monkeypatch) -> None:
    from tests.test_v1056 import _remote
    from modules import proc

    remote = _remote()
    monkeypatch.setattr(proc, "is_windows", lambda: True)
    command = remote.launch_command()
    assert command[-1].endswith("KaraokeToolGUI.bat")
    monkeypatch.setattr(proc, "is_windows", lambda: False)
    assert remote.launch_command()[-1].endswith("KaraokeTool.py")


def test_a_detached_program_is_not_stopped_with_this_one() -> None:
    import sys
    from modules import proc

    child = proc.launch_detached([sys.executable, "-c", "pass"])
    child.wait(timeout=30)
    assert child.pid not in proc._TREES


# ---- B776: the private parts stay apart ------------------------------

def test_the_public_code_never_imports_a_private_part() -> None:
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    pattern = re.compile(r"^\s*(from\s+private\b|import\s+private\b)", re.M)
    found = []
    for path in root.rglob("*.py"):
        rel = path.relative_to(root).parts
        if rel[0] in ("private", "tests", "venv", "_to_delete"):
            continue
        if pattern.search(path.read_text(encoding="utf-8", errors="replace")):
            found.append("/".join(rel))
    assert found == []


# ---- B777: the expected end of a round --------------------------------

def test_the_expected_end_of_a_round() -> None:
    import time

    began = time.mktime((2026, 10, 14, 11, 20, 0, 0, 0, -1))
    assert work_queue.end_at(began, 45 * 60) == "12:05"
    assert work_queue.end_at(began, None) == "?"
    assert work_queue.end_at(None, 60) == "?"


def test_the_status_says_until_when(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.status("A", "working", "cpu", {"id": "j", "label": "x",
                                         "began_at": 1000.0,
                                         "until": 3700.0})
    status = json.loads((queue.workers / "A.json").read_text())
    assert status["until"] == 3700.0


def test_the_log_says_when_a_round_should_end() -> None:
    from modules.translations import t

    for key in ("helper_job", "helper_twin"):
        assert "{end}" in t(key)
    assert "{end}" in t("helper_chip_until")
    assert t("log_own_round").count("%s") == 3
