"""v1.0.106: the working folder of a running round is never tidied away by
another lane; a busy log file does not end the look at the web site; the
window reads the helpers beside itself and the history once per change."""
import inspect
import json
import os
import time

import pytest

from modules import run_code, work_queue


def test_a_lane_that_starts_leaves_the_round_of_another_lane(
        tmp_path) -> None:
    queue_root = tmp_path / "kt_work"
    (queue_root / run_code.CODE_DIR / "abc").mkdir(parents=True)
    local = tmp_path / "home" / "code"
    (local / "abc").mkdir(parents=True)
    (local / "abc" / ".ready").write_text("")
    gone_copy = local / "old"                    # the queue no longer has it
    gone_copy.mkdir()
    working = local / f".round_{os.getpid()}_{time.time_ns()}"
    working.mkdir()
    (working / "job.json").write_text("{}")
    making = local / f".abc.{os.getpid()}.{time.time_ns()}.tmp"
    making.mkdir()
    gone = run_code.tidy_local(queue_root, local)
    assert gone == ["old"]
    assert working.is_dir() and making.is_dir() and (local / "abc").is_dir()
    # a working folder left two days ago is a leftover
    long_ago = time.time() - run_code.ROUND_LEFTOVER_S - 60
    os.utime(working, (long_ago, long_ago))
    assert run_code.tidy_local(queue_root, local) == [working.name]
    assert not working.exists() and making.is_dir()


def test_the_helper_tidies_with_the_rule_at_every_start() -> None:
    import tools.helper as helper

    assert "run_code.tidy_local(queue_dir, home / \"code\")" in \
        inspect.getsource(helper)
    assert run_code.ROUND_LEFTOVER_S >= 86400.0


def _private():
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    from private import relay
    return relay


class _Logs:
    """A web site with two helper logs."""

    def __init__(self):
        self.files = {"logs/helpers/A/one.log": b"one",
                      "logs/helpers/A/two.log": b"two"}

    def tree(self, relative):
        return [{"path": path, "size": len(data), "mtime": 1}
                for path, data in self.files.items()]

    def get(self, path):
        return self.files[path]


def test_a_busy_log_is_left_for_the_next_time(tmp_path, monkeypatch) -> None:
    relay = _private()
    real = os.replace

    def held(source, target):
        if str(target).endswith("one.log"):
            raise PermissionError(5, "Toegang geweigerd")
        return real(source, target)

    monkeypatch.setattr(relay.os, "replace", held)
    place = lambda rel: tmp_path / rel  # noqa: E731
    with pytest.raises(OSError):
        relay.download_tree(_Logs(), "logs/helpers", place)
    count = relay.download_tree(_Logs(), "logs/helpers", place,
                                skip_busy=True)
    assert count == 1
    assert (tmp_path / "logs/helpers/A/two.log").read_bytes() == b"two"
    assert not list(tmp_path.rglob("*.tmp"))
    source = inspect.getsource(relay.Publisher.once)
    assert "skip_busy=True" in source


def test_the_window_reads_the_helpers_beside_itself() -> None:
    from modules import gui

    show = inspect.getsource(gui.MainWindow._show_helpers)
    assert "active_workers" not in show
    assert "stopped_after_update" not in show
    assert "stopped_workers" not in show
    assert "_look_helpers()" in show
    look = inspect.getsource(gui.MainWindow._look_helpers)
    assert "threading.Thread" in look and "gather_helpers" in look
    gather = inspect.getsource(gui.gather_helpers)
    for name in ("active_workers", "stopped_after_update", "silent_workers",
                 "stopped_workers", "read_speeds"):
        assert name in gather
    assert "setText" not in gather and "QLabel" not in gather


def test_gather_helpers_gives_what_the_row_shows(tmp_path,
                                                 monkeypatch) -> None:
    from modules import gui

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    work_queue._write_json(queue.workers / "A-cpu.json",
                           {"worker": "A-cpu", "state": "working",
                            "job": "x", "since": time.time()})
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    found = gui.gather_helpers(None)
    assert [st["worker"] for st in found["statuses"]] == ["A-cpu"]
    for key in ("silent", "stopped", "stuck", "neatly"):
        assert isinstance(found[key], list)


def test_the_history_is_read_once_per_change(tmp_path, monkeypatch) -> None:
    from modules import test_history

    path = tmp_path / "history.json"
    path.write_text(json.dumps({"1.5.1|*": [{"version": "1", "seconds": 5}]}))
    monkeypatch.setattr(test_history, "HISTORY_FILE", path)
    monkeypatch.setattr(test_history, "_READ", {})
    reads = []
    real = type(path).read_text

    def counting(self, *a, **k):
        if self == path:
            reads.append(1)
        return real(self, *a, **k)

    monkeypatch.setattr(type(path), "read_text", counting)
    for _ in range(5):
        assert test_history.durations("1.5.1") == [("1", 5.0)]
    assert len(reads) == 1
    test_history.remember_duration("1.5.1", "2", 7)
    assert [v for v, _s in test_history.durations("1.5.1")] == ["1", "2"]
