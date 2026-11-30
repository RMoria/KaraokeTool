"""v1.0.104: work apart, helpers shown, website causes, storage and more."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

from modules import apart, karafun_check, test_panel


def _context(tmp_path):
    return SimpleNamespace(paths=SimpleNamespace(
        root=tmp_path, cache_root=tmp_path / "cache", output_base=None,
        song=""))


def test_apart_in_the_program_runs_a_child(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(apart, "ENABLED", True)
    said = []
    answer = apart.run_function("modules.apart:selftest",
                                _context(tmp_path),
                                lambda *a: said.append(a),
                                lambda: False, data={"number": 21})
    assert answer == {"twice": 42} and said == [(0, "halfway")]


def test_apart_without_the_switch_runs_here(tmp_path) -> None:
    assert not apart.ENABLED
    answer = apart.run_function("modules.apart:selftest",
                                _context(tmp_path), lambda *a: None,
                                lambda: False, data={"number": 2})
    assert answer == {"twice": 4}


def test_apart_a_failing_child_says_why(tmp_path, monkeypatch) -> None:
    import pytest

    monkeypatch.setattr(apart, "ENABLED", True)
    with pytest.raises(RuntimeError):
        apart.run_function("modules.apart:nothing_here",
                           _context(tmp_path), lambda *a: None,
                           lambda: False, data={})


def test_1_5_2_and_the_lyrics_go_apart() -> None:
    assert "apart.run_function" in inspect.getsource(
        test_panel.check_all_projects)
    assert hasattr(test_panel, "_check_all_projects_here")
    assert "apart.run_function" in inspect.getsource(
        karafun_check.lyrics_along)
    from modules import gui

    assert "_apart.ENABLED = True" in inspect.getsource(gui.run_gui)


def test_the_lyrics_job_answers_by_key(monkeypatch) -> None:
    from modules import lyrics_fetch

    def fetch(artist, title):
        if title == "boom":
            raise OSError("down")
        return None

    monkeypatch.setattr(lyrics_fetch, "fetch_reference", fetch)
    got = karafun_check._lyrics_job(
        {"items": [{"key": "a", "artist": "x", "title": "ok"},
                   {"key": "b", "artist": "x", "title": "boom"}]},
        lambda *a: None, lambda: False)
    assert got == {"a": {"lyrics": None, "sites": {}}}


# -- helpers shown, silent ones logged ----------------------------------

def test_silent_and_registered_helpers(tmp_path) -> None:
    import json
    import os
    import time

    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    old = queue.workers / "Gone-cpu.json"
    old.write_text(json.dumps({"worker": "Gone-cpu", "state": "working"}))
    past = time.time() - 1500          # v1.0.156: shown half an hour
    os.utime(old, (past, past))
    nicely = queue.workers / "Done-cpu.json"
    nicely.write_text(json.dumps({"worker": "Done-cpu",
                                  "state": "stopped"}))
    os.utime(nicely, (past, past))
    extra = queue.workers / "Gone-extra1.json"
    extra.write_text(json.dumps({"worker": "Gone-extra1",
                                 "state": "working"}))
    os.utime(extra, (past, past))
    queue.register_helper("Fresh", {"version": "1.0.104", "via": "web"})
    silent = dict(queue.silent_workers())
    assert silent["Gone-cpu"] >= 24
    assert silent["Fresh (web)"] == -1
    assert "Done-cpu" not in silent and "Gone-extra1" not in silent
    assert queue.registered_helpers()[0]["host"] == "Fresh"


def test_the_window_shows_helpers_that_update() -> None:
    from modules import gui

    source = inspect.getsource(gui.MainWindow._show_helpers)
    assert '"updating"' in source and "_log_silent_helpers" in source


# -- the helper: try now, the web site, registration ---------------------

def test_try_again_now_ends_a_wait(tmp_path, monkeypatch) -> None:
    from tools import helper

    monkeypatch.setattr(helper, "HOME", tmp_path)
    (tmp_path / "retry_now.flag").write_text("1")
    slept = []
    assert helper._wait(600, slept.append) is False
    assert not (tmp_path / "retry_now.flag").exists() and not slept
    from modules import helper_window

    assert helper_window.RETRY_FLAG == "retry_now.flag"


def test_the_update_comes_from_the_web_when_the_share_cannot(
        tmp_path, monkeypatch) -> None:
    from tools import helper

    monkeypatch.setattr(helper, "HOME", tmp_path)

    def make_client(url, key):
        return object()

    class Relay:
        Client = staticmethod(make_client)

        @staticmethod
        def newer_offered(client, version):
            return "1.0.104"

        @staticmethod
        def fetch_release(client, target):
            return tmp_path / "web_src" / "KaraokeTool"

    started = []

    def launch(source):
        started.append(source)
        return True

    assert helper.update_from_web(Relay, {"url": "u", "key": "k"},
                                  launch) is True
    assert started == [str(tmp_path / "web_src" / "KaraokeTool")]

    class Same(Relay):
        @staticmethod
        def newer_offered(client, version):
            return ""

    assert helper.update_from_web(Same, {"url": "u", "key": "k"},
                                  launch) is False
    source = inspect.getsource(helper.session)
    assert "update_from_web(relay, config" in source
    assert "--web-update" in inspect.getsource(helper.main)


def test_a_helper_registers_at_its_installation(tmp_path,
                                                monkeypatch) -> None:
    from modules import work_queue
    from tools import helper

    share = tmp_path / "laptop"
    queue_dir = work_queue.queue_folder(share)
    queue_dir.mkdir(parents=True)
    home = tmp_path / "home"
    home.mkdir()
    (home / "share.txt").write_text(str(share))
    assert helper.register_helper("1.0.104", home) == "share"
    kept = work_queue.Queue(queue_dir).registered_helpers()
    assert kept[0]["version"] == "1.0.104" and kept[0]["via"] == "share"
    assert "register_helper(args.installed" in inspect.getsource(
        helper.main)


# -- the web site: duplicate keys, storage -------------------------------

def test_the_site_marks_and_removes_duplicate_keys() -> None:
    from pathlib import Path as P

    php = (P(__file__).resolve().parents[1] / "private" / "relay"
           / "web_relay" / "index.php").read_text(encoding="utf-8")
    for needle in ("function duplicate_keys", "function note_seen",
                   "dedupe_keys", "'last_used'", "kt_work/helpers/"):
        assert needle in php
    setup = (P(__file__).resolve().parents[1] / "private" / "relay"
             / "server_setup.sh.in").read_text(encoding="utf-8")
    assert "soft,echo_interval=10" in setup


# -- unknown pieces ---------------------------------------------------------

def test_unknown_pieces_general_or_once(tmp_path) -> None:
    from modules import unknown_pieces

    def piece(letter, how="lyrics"):
        return {"glyph": "g1", "shape": "", "letter": letter, "how": how}

    for number in range(3):
        unknown_pieces.keep(tmp_path, "C.3", f"disc{number}.cdg",
                            [piece("e")])
    unknown_pieces.keep(tmp_path, "C.3", "once.cdg",
                        [{"glyph": "g2", "shape": "", "letter": "x",
                          "how": "lyrics"}])
    unknown_pieces.keep(tmp_path, "K.1", "v.mp4",
                        [{"glyph": "g3", "shape": "", "letter": "",
                          "how": "open"}])
    found = unknown_pieces.analyse(unknown_pieces.load(tmp_path))
    assert found["g1"] == {"verdict": "general", "letter": "e"}
    assert found["g2"]["verdict"] == "single"
    assert found["g3"]["verdict"] == "open"
    assert unknown_pieces.general_letters(tmp_path) == {"g1": "e"}

    class Table:
        def __init__(self):
            self.voted = []

        @staticmethod
        def choice(glyph):
            return (None, [])

        def _vote(self, glyph, letter, weight):
            self.voted.append((glyph, letter, weight))

    table = Table()
    assert unknown_pieces.apply_general(table, tmp_path) == 1
    assert table.voted[0][:2] == (["g1"], "e")


def test_collect_takes_the_pieces_out_of_the_song() -> None:
    from modules import unknown_pieces

    song = {"unknown_pieces": [
        {"glyph": "a", "letter": "n", "how": "lyrics"},
        {"glyph": "a", "letter": "n", "how": "lyrics"}]}
    got = unknown_pieces.collect(song)
    assert "unknown_pieces" not in song and got[0]["count"] == 2


# -- the media to the storage ---------------------------------------------

def test_media_to_the_storage_moves_and_keeps(tmp_path) -> None:
    from tools import media_to_storage as tool

    videos = tmp_path / "karaokevideo"
    (videos / "karaokecd").mkdir(parents=True)
    (videos / "karaokecd" / "a.cdg").write_bytes(b"1234")
    (videos / "karafun").mkdir()
    (videos / "karafun" / "b.mp4").write_bytes(b"12")
    storage = tmp_path / "pav"
    items = tool.plan(videos, storage)
    assert len(items) == 2
    trash = tmp_path / "_to_delete" / "x"
    assert tool.move(items, videos, trash, say=lambda *a: None) == (2, 0)
    assert (storage / "karaokecd" / "a.cdg").read_bytes() == b"1234"
    assert (trash / "karaokecd" / "a.cdg").exists()
    assert not (videos / "karaokecd" / "a.cdg").exists()
    assert tool.plan(videos, storage) == []
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "tests_running.json").write_text(
        '{"codes": ["K.1"]}')
    assert tool.tests_running(tmp_path / "logs") == ["K.1"]


# -- a project from a song at 100 % ------------------------------------------

def _hundred(tmp_path):
    import json

    videos = tmp_path / "karaokevideo" / "karaokecd"
    videos.mkdir(parents=True)
    read = tmp_path / "karaokevideo" / "karaokecd_read"
    read.mkdir()
    (read / "Artist - Title.mp3").write_bytes(b"music")
    (read / "Artist - Title.timing.json").write_text(json.dumps({"lines": [
        {"start": 1.0, "end": 3.0, "text": "one two", "words": [
            {"text": "one", "start": 1.0, "end": 2.0},
            {"text": "two", "start": 2.0, "end": 3.0}]},
        {"start": 4.0, "end": 6.0, "text": "three", "words": [
            {"text": "three", "start": 4.0, "end": 6.0}]}]}))
    return videos


def test_a_project_from_a_hundred_percent_song(tmp_path) -> None:
    from modules import filesystem, from_hundred, timing

    videos = _hundred(tmp_path)
    found = from_hundred.sources(videos)
    assert [item["name"] for item in found] == ["Artist - Title"]
    assert from_hundred.search(found, "title artist") == found
    assert from_hundred.search(found, "nothing") == []
    paths = filesystem.ProjectPaths(root=tmp_path / "app", song="Parody")
    done = from_hundred.make_project(paths, found[0],
                                     ["new words here", "more"], lead=0.5)
    assert "timing_original.json" in done["made"]
    assert "timing_auto.json" in done["made"]
    assert (paths.input_dir / "karaoke.mp3").read_bytes() == b"music"
    lines = timing.load_timing(paths.timing_auto_file)
    assert len(lines) == 2 and lines[0].syllables[0].start == 1.5
    assert not paths.timing_file.exists()       # hand timing is never made
    again = from_hundred.make_project(paths, found[0], ["x"], lead=0.5)
    assert again["made"] == [] and "timing_auto.json" in again["kept"]
    from modules import gui

    assert "_from_hundred" in inspect.getsource(gui.MainWindow)


# -- the counterpart's timing ----------------------------------------------

def test_a_counterpart_gives_a_project_without_hand_timing(
        tmp_path, monkeypatch) -> None:
    import json

    import numpy as np

    from modules import counterparts

    project = tmp_path / "output" / "Song"
    (project / "settings").mkdir(parents=True)
    disc = tmp_path / "d.cdg"
    monkeypatch.setattr(counterparts, "disc_words", lambda d: [
        {"text": "a b", "start": 10.0, "end": 12.0, "words": [
            {"text": "a", "start": 10.0, "end": 11.0},
            {"text": "b", "start": 11.0, "end": 12.0}]}])
    ours = np.array([0.0, 100.0])
    theirs = np.array([0.0, 100.0])
    done = counterparts.adopt_timing(project, disc, ours, theirs, 0.5)
    assert done["adopted"] is True
    data = json.loads((project / "settings"
                       / "timing_original.json").read_text())
    assert data["lines"][0]["start"] == 10.5 and data["source"] == "d.cdg"
    (project / "settings" / "timing.json").write_text("{}")
    assert counterparts.adopt_timing(project, disc, ours, theirs, 0.5) == {
        "adopted": False, "why": "hand_timing"}


# -- K.1: a judgement kept per video ----------------------------------------

def test_k1_keeps_the_judgement_per_video(tmp_path, monkeypatch) -> None:
    from modules import karafun_check, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    video = tmp_path / "v.mp4"
    video.write_bytes(b"abc")
    learned = {"ignore": ["qzxvw"]}
    print_ = karafun_check.read_print(video, learned)
    assert karafun_check.kept_read(queue, "v.mp4", print_) is None
    karafun_check.keep_read(queue, "v.mp4", print_, {"read": {"a": 1}})
    assert karafun_check.kept_read(queue, "v.mp4", print_) == {
        "read": {"a": 1}}
    other = karafun_check.read_print(video, {"ignore": []})
    assert karafun_check.kept_read(queue, "v.mp4", other) is None
    video.write_bytes(b"abcd")
    assert karafun_check.read_print(video, learned) != print_
    assert "skip_kept" in inspect.getsource(karafun_check.run)


def test_the_new_texts_exist_in_both_languages() -> None:
    from modules.translations import TRANSLATIONS

    for key in ("apart_no_answer", "log_helpers_silent",
                "log_helpers_never", "helper_retry_now",
                "from_hundred_title", "counterparts_adopted",
                "log_unknown_report"):
        assert key in TRANSLATIONS["nl"] and key in TRANSLATIONS["en"]
