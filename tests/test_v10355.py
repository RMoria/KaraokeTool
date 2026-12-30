"""v1.0.355: K.7 fetches the songs of a list; the lyrics sites beside each
other; Pav's small tasks before the large model."""
from __future__ import annotations

import json
import threading
import time
from types import SimpleNamespace

import pytest


def test_version() -> None:
    from modules import __version__

    assert __version__


def _said(videos):
    return SimpleNamespace(returncode=0, stderr="", stdout="\n".join(
        json.dumps(video) for video in videos))


def test_k7_takes_the_karaoke_video_first(tmp_path, monkeypatch) -> None:
    k7 = pytest.importorskip("private.karafun_download.wanted_songs")
    from modules import (download_route, lyrics_missing, tool_updates,
                         video_trial)
    from parts import youtube
    from private import karafun_download as kd

    config = tmp_path / "config"
    config.mkdir()
    (config / k7.WANTED).write_text(
        "Band - One\nBand - Two | known\nBand - Three | karaoke\nBand - Four\n",
        encoding="utf-8")
    videos = tmp_path / "videos"
    monkeypatch.setattr(lyrics_missing, "has_lyrics", lambda *_a: True)
    monkeypatch.setattr(video_trial, "videos_folder", lambda _c: videos)
    monkeypatch.setattr(tool_updates, "before_download", lambda _c: None)
    monkeypatch.setattr(kd, "find_ytdlp", lambda: "yt-dlp")
    monkeypatch.setattr(kd, "cookie_args", lambda *_a: ([], "none"))
    monkeypatch.setattr(kd, "here", lambda _f: {
        kd.song_key("Band - Four"): ("cdg", tmp_path)})
    monkeypatch.setattr(youtube, "load_settings", lambda: dict(
        youtube.DEFAULTS))
    monkeypatch.setattr(download_route, "own_ip", lambda **_k: "here")
    monkeypatch.setattr(download_route, "helpers_ready", lambda _c: False)
    there = {"One": [{"id": "k1", "title": "Band - One (Karaoke Version)",
                      "channel": "Sing King", "duration": 200},
                     {"id": "o1", "title": "Band - One", "channel": "Band"}],
             "Two": [{"id": "x", "title": "Two (Karaoke) - Others",
                      "channel": "Y", "duration": 200}],
             "Three": []}
    monkeypatch.setattr(k7, "search", lambda _y, words, **_k: next(
        (found for title, found in there.items() if title in words), []))
    monkeypatch.setattr(k7, "_karaoke", lambda _y, folder, _c, name, video,
                        _k: (folder / f"{name}.mp4", False))
    monkeypatch.setattr(k7.logger, "info", lambda *_a: None)
    sound = []
    monkeypatch.setattr(k7, "fetch_audio", lambda _y, video, folder, name,
                        *_a: sound.append((video, name)) or
                        (folder / f"{name}.mp3", False, 130))
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=config))
    k7.run(context, lambda *_a: None, lambda: False, pause=lambda _s: None)
    rows = k7.ledger(config)
    assert {name: row["result"] for name, row in rows.items()} == {
        "Band - One": "karaoke", "Band - Two": "mp3",
        "Band - Three": "none", "Band - Four": "had"}
    assert sound == [("known", "Band - Two")]
    # what gave nothing is tried once more, then let be
    assert [song[1] for song in k7.left(config)] == ["Three"]
    k7.run(context, lambda *_a: None, lambda: False, pause=lambda _s: None)
    assert k7.left(config) == []


def test_k7_goes_on_at_night_while_songs_are_left(tmp_path,
                                                  monkeypatch) -> None:
    k7 = pytest.importorskip("private.karafun_download.wanted_songs")
    from modules import portions

    asked = []
    monkeypatch.setattr(portions, "again", lambda _r, code:
                        asked.append(code) or True)
    now = time.mktime((2026, 12, 29, 17, 0, 0, 0, 0, -1))
    assert not k7.due(tmp_path, tmp_path, now)      # no list
    (tmp_path / k7.WANTED).write_text("Band - One\n", encoding="utf-8")
    assert not k7.due(tmp_path, tmp_path, now)      # the coming night
    assert k7.due(tmp_path, tmp_path, now + 9.2 * 3600)
    assert not k7.due(tmp_path, tmp_path, now + 10 * 3600)
    assert asked == ["K.7"]


def test_what_youtube_says_is_read() -> None:
    k7 = pytest.importorskip("private.karafun_download.wanted_songs")

    found = k7.search("yt-dlp", "x", run=lambda _c, _t: _said([
        {"id": "a", "title": "Song", "uploader": "U", "duration": 9},
        {"id": "b", "title": "Now", "live_status": "is_live"}]))
    assert found == [{"id": "a", "title": "Song", "channel": "U",
                      "duration": 9}]
    assert k7.search("yt-dlp", "x", run=lambda _c, _t: SimpleNamespace(
        returncode=1, stdout="", stderr="refused")) is None


def test_the_sites_are_asked_beside_each_other() -> None:
    from modules import lyrics_fetch

    gate = threading.Barrier(3, timeout=5)
    done = []

    def work(name: str) -> None:
        gate.wait()                     # only when all three are at it
        done.append(name)

    lyrics_fetch._beside(work, ("a", "b", "c"))
    assert sorted(done) == ["a", "b", "c"]
    with pytest.raises(ValueError):
        lyrics_fetch._beside(lambda _n: (_ for _ in ()).throw(ValueError()),
                             ("a",))


def test_the_small_tasks_before_the_large_model(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path).ensure()
    queue.publish({"id": "a", "kind": "storage_task", "for": "Pav",
                   "class": "storage:lib_listing", "label": "M.5",
                   "needs": [], "payload": {}})
    queue.publish({"id": "b", "kind": "storage_task", "for": "Pav",
                   "class": "storage:script", "label": "#1 C.16 LLM 35B",
                   "needs": [], "payload": {}})
    assert work_queue.own_tasks_of(queue, "pav") == 1
    assert work_queue.own_tasks_of(queue, "Dell") == 0


def test_the_lyrics_leave_a_place_for_the_tests_of_rounds() -> None:
    from modules import gui

    assert {"C.15", "C.18", "K.7"} <= set(gui.ASIDE_HERE)
