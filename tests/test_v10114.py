"""v1.0.114: a round answered is never put back and a second answer does
not count; the web site rests without web helpers; a block per lane in
the helper window; run numbers on the test blocks; the KaraFun download
with YouTube cookies and a look every two hours; E.10 on the Dutch
originals; the button "connect again" only while the helper waits."""
import inspect
import json
import os
import sqlite3
import time
from pathlib import Path

import pytest

from modules import work_queue


# -- rounds twice ---------------------------------------------------------------

def test_an_answered_claim_is_not_put_back(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    claim = queue.claimed / "a.json"
    claim.write_text(json.dumps({"id": "a", "kind": "k", "label": "#1 a"}))
    old = time.time() - work_queue.STALE_S - 60
    os.utime(claim, (old, old))
    (queue.done / "a.json").write_text("{}")
    seen: dict = {}
    queue.requeue_stale(seen)
    assert queue.requeue_stale(seen) == []
    assert not (queue.jobs / "a.json").exists()


def test_a_claim_that_stays_keeps_its_mark(tmp_path, monkeypatch) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    claim = queue.claimed / "a.json"
    claim.write_text("{}")
    (queue.claimed / "a.alive").write_text("{}")
    real = Path.unlink

    def held(self, *args, **kwargs):
        if self == claim:
            raise PermissionError("in use")
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", held)
    monkeypatch.setattr(work_queue.time, "sleep", lambda s: None)
    queue._clear_claim("a")
    assert claim.exists() and (queue.claimed / "a.answered").exists()
    assert not (queue.claimed / "a.alive").exists()


def test_a_second_answer_is_set_aside_and_put_backs_are_written() -> None:
    source = inspect.getsource(work_queue._run_jobs)
    assert 'if job["id"] in taken:' in source
    assert "log_round_republished" in source
    assert "_say_back(" in inspect.getsource(work_queue.Queue.requeue_stale)


# -- the web site rests -------------------------------------------------------------

def test_the_relay_rests_without_web_helpers(tmp_path) -> None:
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    from private import relay

    calls = []

    class Client:
        def workers(self):
            calls.append("workers")
            return [{"worker": "Web-cpu", "state": "stopped"}]

        def list(self, path):
            calls.append(f"list {path}")
            return []

        def claims(self):
            calls.append("claims")
            return {}

        def get(self, path):
            raise relay.RelayError("none")

        def ping(self):
            return {"version": "x"}

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    publisher = relay.Publisher(queue, Client(), tmp_path, "x")
    publisher.return_orphans = lambda claims: 0
    publisher.once()
    assert publisher.state["resting"]
    assert "list kt_work/jobs" in calls
    calls.clear()
    publisher.once()                    # within REST_S: only the look
    assert calls == ["workers"]


# -- the helper window -----------------------------------------------------------

def test_a_block_per_lane_extra_lanes_only_while_working() -> None:
    from modules import helper_window as hw

    working = {"state": "working", "since": time.time() - 60,
               "left_s": 60}
    text, busy = hw.lane_block("extra2", working)
    assert busy and text.startswith(hw.lane_label("extra2"))
    assert hw.lane_block("extra2", {"state": "waiting"}) == ("", False)
    text, busy = hw.lane_block("cpu", {"state": "waiting"})
    assert text and not busy
    from tools import helper

    assert "on_lanes" in inspect.signature(helper._supervise).parameters


def test_connect_again_only_while_waiting(tmp_path, monkeypatch) -> None:
    from tools import helper

    monkeypatch.setattr(helper, "HOME", tmp_path)
    seen = []
    helper._wait(2, sleep=lambda s: seen.append(
        (tmp_path / helper.WAITING_FLAG).exists()))
    assert seen and all(seen)
    assert not (tmp_path / helper.WAITING_FLAG).exists()
    from modules import helper_window

    assert helper_window.WAITING_FLAG == helper.WAITING_FLAG


# -- run numbers -------------------------------------------------------------------

def test_the_test_blocks_carry_the_run_number() -> None:
    from modules import test_board

    test_board.clear()
    heard = []
    test_board.listen(lambda code, seq: heard.append((code, seq)))
    try:
        test_board.running("K.1", 3, 10)
        test_board.run_number("K.1", 105)
        entry = test_board.snapshot()[0]
        assert test_board.chip_text(entry).startswith("K.1 #105")
        assert heard == [("K.1", 105)]
    finally:
        test_board.listen(None)
        test_board.clear()
    from modules import gui

    source = inspect.getsource(gui.MainWindow)
    assert "if len(now_running) == 1:" not in source


# -- the KaraFun download ------------------------------------------------------------

def _download():
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    from private import karafun_download

    return karafun_download


def _firefox(tmp_path: Path, names) -> Path:
    path = tmp_path / "cookies.sqlite"
    connection = sqlite3.connect(str(path))
    connection.execute("CREATE TABLE moz_cookies (name TEXT, value TEXT, "
                       "host TEXT)")
    for name in names:
        connection.execute("INSERT INTO moz_cookies VALUES (?, ?, ?)",
                           (name, "secret", ".youtube.com"))
    connection.commit()
    connection.close()
    return path


def test_cookies_from_firefox_when_logged_in(tmp_path) -> None:
    kd = _download()
    logged_in = _firefox(tmp_path, ["LOGIN_INFO", "VISITOR_INFO1_LIVE"])
    assert kd.youtube_login_names(logged_in) == {"LOGIN_INFO"}
    assert kd.cookie_args(tmp_path, {}, [logged_in]) == (
        ["--cookies-from-browser", "firefox"], "firefox")
    other = tmp_path / "other"
    other.mkdir()
    out = _firefox(other, ["VISITOR_INFO1_LIVE"])
    assert kd.cookie_args(tmp_path, {}, [out]) == ([], "none")
    (tmp_path / kd.COOKIES).write_text("# Netscape HTTP Cookie File\n")
    args, source = kd.cookie_args(tmp_path, {}, [out])
    assert source == "file" and args[0] == "--cookies"
    assert "--cookies-from-browser" in kd.command(
        "yt-dlp", "abc", tmp_path, tmp_path, tmp_path / "a.txt",
        ["--cookies-from-browser", "firefox"])


def test_the_download_looks_every_two_hours() -> None:
    kd = _download()
    assert kd.LOOK_MS == 2 * 3600 * 1000
    assert kd.EVERY_S == 7 * 86400
    assert not hasattr(kd, "update_links_file")


# -- E.10 on the top 2000 -----------------------------------------------------------

def test_e10_takes_the_dutch_originals(tmp_path, monkeypatch) -> None:
    from types import SimpleNamespace

    from modules import murmel_trial as mt
    from modules import video_trial

    folder = tmp_path / "karaokevideo"
    (folder / "originelen").mkdir(parents=True)
    (folder / "originelen" / "Doe Maar - Smoorverliefd.mp3").write_bytes(b"x")
    (folder / "originelen" / "Toto - Africa.mp3").write_bytes(b"x")
    monkeypatch.setattr(video_trial, "videos_folder", lambda context: folder)
    monkeypatch.setattr(mt, "dutch", lambda lines: lines == ["nl"])
    found = {"Doe Maar": SimpleNamespace(lines=["nl"]),
             "Toto": SimpleNamespace(lines=["en"])}
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    out = mt.top2000_folders(None, queue,
                             fetch=lambda artist, title: found.get(artist))
    assert [name for name, _ in out] == ["NL2000: Doe Maar - Smoorverliefd"]
    place = out[0][1]
    assert (place / "original.mp3").exists() and \
        (place / "lyrics.txt").exists()
    assert mt.totals([(out[0][0], "murmel", {"words": 1, "wer": 1.0})])[
        "murmel|top2000"]["songs"] == 1


def test_the_helper_can_keep_the_computer_awake(tmp_path) -> None:
    from modules import keep_awake

    asked = []
    assert keep_awake.apply(True, call=lambda flags: asked.append(flags) or 1)
    keep_awake.apply(False, call=lambda flags: asked.append(flags) or 1)
    assert asked == [0x80000001, 0x80000000]
    assert not keep_awake.wanted(tmp_path)
    keep_awake.remember(tmp_path, True)
    assert keep_awake.wanted(tmp_path)
    keep_awake.remember(tmp_path, False)
    assert not keep_awake.wanted(tmp_path)
