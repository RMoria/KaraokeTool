"""v1.0.157: the tests of the queue in a process of their own (the
window first), and the karaoke media copied to the storage, where the
helpers on the network read them."""
import json
import os
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import pytest

from modules import local_copy, media_mirror, test_board, test_child
from modules import work_queue as wq

SRC = Path(__file__).resolve().parents[1]


def _context(tmp_path):
    from modules import config, filesystem
    from modules.pipeline import AppContext

    paths = filesystem.ProjectPaths(root=tmp_path)
    return AppContext(config=config.default_config(), paths=paths,
                      store=None)


def _run(tmp_path, monkeypatch, mode, cancelled=lambda: False):
    monkeypatch.setenv("KT_CHILD_SELFTEST", mode)
    got = []
    wq.NEWEST[0] = "action:X.1"
    wq.TAIL.clear()
    text = test_child.run(types.SimpleNamespace(code="X.1"),
                          _context(tmp_path), lambda *a: got.append(a),
                          cancelled, target="modules.test_child:_selftest")
    return text, got


def test_a_test_runs_in_a_child_and_the_program_sees_it(tmp_path,
                                                         monkeypatch):
    text, got = _run(tmp_path, monkeypatch, "quick")
    assert text.startswith("done")
    assert got == [(0, "child", 1, 2)]
    assert test_board.is_running("X.1")
    assert wq.TAIL.is_set()
    assert "busy" not in wq.doing_now()     # gone with the child
    test_board.forget("X.1")


def test_the_stop_reaches_the_child(tmp_path, monkeypatch):
    began = time.monotonic()
    text, _got = _run(tmp_path, monkeypatch, "slow",
                      cancelled=lambda: time.monotonic() - began > 3)
    assert text == "stopped"
    test_board.forget("X.1")


def test_a_pause_of_the_program_pauses_the_child(tmp_path, monkeypatch):
    timer = threading.Timer(3, wq.request_pause)
    timer.start()
    try:
        with pytest.raises(wq.Paused):
            _run(tmp_path, monkeypatch, "slow")
    finally:
        timer.cancel()
        wq.clear_pause()
        test_board.forget("X.1")


def test_without_the_program_the_child_pauses(tmp_path):
    job = tmp_path / "job.json"
    job.write_text(json.dumps({"code": "X.1", "root": str(tmp_path),
                               "target": "modules.test_child:_selftest"}),
                   encoding="utf-8")
    out = subprocess.run([sys.executable, "-m", "modules.test_child",
                          str(job), "--test=X.1"], cwd=str(SRC),
                         stdin=subprocess.DEVNULL, capture_output=True,
                         text=True, timeout=60)
    last = [line for line in out.stdout.split("\n")
            if line.startswith(test_child.MARK)][-1]
    assert json.loads(last[1:])["result"]["kind"] == test_child.PAUSED


def test_which_tests_run_apart(tmp_path, monkeypatch):
    assert "C.10" in test_child.codes(tmp_path)
    monkeypatch.setattr(test_child, "ENABLED", False)
    assert not test_child.wanted("C.10", tmp_path)
    monkeypatch.setattr(test_child, "ENABLED", True)
    assert test_child.wanted("K.6", tmp_path)
    assert not test_child.wanted("1.5.2", tmp_path)
    (tmp_path / test_child.CONFIG).write_text('{"codes": ["1.5.2"]}')
    assert test_child.wanted("1.5.2", tmp_path)
    (tmp_path / test_child.CONFIG).write_text('{"enabled": false}')
    assert not test_child.wanted("C.10", tmp_path)


def test_one_own_round_at_a_time_across_processes(tmp_path):
    lock = wq.OwnRoundLock()
    lock.use(tmp_path / "own.lock")
    holder = subprocess.Popen(
        [sys.executable, "-c",
         "import sys,time; sys.path.insert(0, '.');"
         "from modules import work_queue as w; l=w.OwnRoundLock();"
         f"l.use(r'{tmp_path / 'own.lock'}'); l.acquire();"
         "print('held', flush=True); time.sleep(30)"],
        cwd=str(SRC), stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        assert lock.locked()
        assert not lock.acquire(blocking=False)
    finally:
        holder.kill()
        holder.wait()
    assert not lock.locked()
    assert lock.acquire(blocking=False)
    assert lock.locked()
    lock.release()


def test_what_child_processes_do_and_rest(monkeypatch):
    wq.note_other_doing("C.10", "handing out")
    wq.note_other_resting("C.10", True)
    try:
        assert "handing out" in wq.doing_now()
        assert "handing out" not in wq.doing_now(own=True)
        assert wq.resting()
        assert not wq.resting(skip="C.10")
        assert not wq.resting(own=True)
    finally:
        wq.note_other_doing("C.10", "")
        wq.note_other_resting("C.10", False)
    assert not wq.resting()


def test_the_copy_adds_and_never_removes(tmp_path):
    source = tmp_path / "karaokevideo"
    (source / "karaokecd").mkdir(parents=True)
    (source / "a.mp4").write_bytes(b"x" * 10)
    (source / "karaokecd" / "b.cdg").write_bytes(b"y" * 5)
    (source / "half.part").write_bytes(b"z")
    target = str(tmp_path / "nas" / "kt_media")
    first = media_mirror.sync(media_mirror.sources_of(source), target)
    assert (first["files"], first["copied"]) == (2, 2)
    assert media_mirror.sync(media_mirror.sources_of(source),
                             target)["copied"] == 0
    (source / "a.mp4").unlink()
    (source / "karaokecd" / "b.cdg").write_bytes(b"y" * 6)
    again = media_mirror.sync(media_mirror.sources_of(source), target)
    assert again["copied"] == 1
    assert (Path(target) / "karaokevideo" / "a.mp4").exists()
    assert not (Path(target) / "karaokevideo" / "half.part").exists()


def test_where_the_copy_goes(tmp_path):
    assert media_mirror.target_of(tmp_path) is None
    (tmp_path / "relay.json").write_text(
        json.dumps({"home": "\\\\10.0.0.242\\g"}))
    assert media_mirror.target_of(tmp_path) == "\\\\10.0.0.242\\g\\kt_media"
    (tmp_path / "media_mirror.json").write_text('{"target": "X:\\\\m"}')
    assert media_mirror.target_of(tmp_path) == "X:\\m"
    (tmp_path / "media_mirror.json").write_text('{"enabled": false}')
    assert media_mirror.target_of(tmp_path) is None
    mirror = media_mirror.Mirror("\\\\nas\\g\\kt_media",
                                 {"karaokevideo": tmp_path})
    assert mirror.path_of(tmp_path / "karaokecd" / "x.cdg") == \
        "\\\\nas\\g\\kt_media\\karaokevideo\\karaokecd\\x.cdg"
    assert mirror.path_of(Path("/elsewhere/x.cdg")) is None


def test_a_helper_reads_the_copy_on_the_storage(tmp_path, monkeypatch):
    monkeypatch.setattr(local_copy, "base", lambda: tmp_path / "temp")
    work = tmp_path / "work"
    (work / "files").mkdir(parents=True)
    (work / "files" / "disc.cdg").write_bytes(b"queue")
    source = tmp_path / "karaokevideo"
    source.mkdir()
    (source / "s.cdg").write_bytes(b"store")
    nas = str(tmp_path / "nas")
    media_mirror.sync(media_mirror.sources_of(source), nas)
    mirror = media_mirror.Mirror(nas, media_mirror.sources_of(source))
    payload = mirror.tag({"disc": "files/disc.cdg"}, "disc",
                         source / "s.cdg")
    with local_copy.fetched(work, "j", ["files/disc.cdg"], copy=True,
                            mirror=payload["mirror"]) as (path,):
        assert path.read_bytes() == b"store"
    # not the same any more: the work folder's copy
    os.utime(Path(nas) / "karaokevideo" / "s.cdg", (1, 1))
    with local_copy.fetched(work, "j", ["files/disc.cdg"], copy=True,
                            mirror=payload["mirror"]) as (path,):
        assert path.read_bytes() == b"queue"
    # on the laptop itself nothing is copied
    with local_copy.fetched(work, "j", ["files/disc.cdg"], copy=False,
                            mirror=payload["mirror"]) as (path,):
        assert path == work / "files" / "disc.cdg"
