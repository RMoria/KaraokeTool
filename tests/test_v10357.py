"""v1.0.357: K.7 fetches only songs that have lyrics; C.15 looks those of
the list up first."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest


def test_version() -> None:
    from modules import __version__

    assert __version__


def test_whether_a_song_has_lyrics(monkeypatch) -> None:
    from modules import lyrics_fetch, lyrics_missing as lm

    texts = {"Sung": "a few words to sing for all of us tonight",
             "Tune": "Instrumental"}

    def kept(artist, title):
        return lyrics_fetch.Reference(artist, title, [texts[title]], [], []) \
            if title in texts else None
    monkeypatch.setattr(lyrics_fetch, "load_cached", kept)
    monkeypatch.setattr(lyrics_fetch, "nothing_lately",
                        lambda _a, title: title == "None")
    assert lm.has_lyrics("Band", "Sung", {}) is True
    assert lm.has_lyrics("Band", "Tune", {}) is False
    assert lm.has_lyrics("Band", "None", {}) is False
    assert lm.has_lyrics("Band", "New", {}) is None
    assert lm.has_lyrics("Band", "New", {"Band - New": 1.0}) is False


def test_c15_begins_with_the_songs_that_wait(tmp_path, monkeypatch) -> None:
    from modules import (library, lyrics_fetch, lyrics_missing as lm,
                         lyrics_sites, song_db, work_queue)

    lm.ask_first(tmp_path, [("Band", "New"), ("Band", "Known")])
    monkeypatch.setattr(library, "connect", lambda _p: SimpleNamespace(
        close=lambda: None))
    monkeypatch.setattr(lyrics_fetch, "is_cached", lambda *_a: False)
    monkeypatch.setattr(lyrics_fetch, "nothing_lately", lambda *_a: False)
    monkeypatch.setattr(song_db, "path_of", lambda _c: tmp_path / "x.db")
    monkeypatch.setattr(lm, "linked", lambda _db: 0)
    monkeypatch.setattr(lm, "wanted", lambda _db: [("k", "Singer - Song.cdg")])
    monkeypatch.setattr(lm, "_by_words", lambda *_a: set())
    monkeypatch.setattr(lm, "collections", lambda *_a: [])
    monkeypatch.setattr(lm, "medleys", lambda *_a: (set(), []))
    monkeypatch.setattr(lm, "single", lambda _db: [])
    monkeypatch.setattr(lm, "has_lyrics", lambda _a, title, _d:
                        None if title == "New" else True)
    monkeypatch.setattr(lm.logger, "info", lambda *_a: None)
    monkeypatch.setattr(lyrics_sites, "active_sources", lambda: ["site"])
    monkeypatch.setattr(work_queue, "queue_for", lambda _c: SimpleNamespace(
        ensure=lambda: tmp_path))
    monkeypatch.setattr(work_queue, "run_version", lambda *_a, **_k: "v")
    given = []
    monkeypatch.setattr(work_queue, "run_jobs", lambda _q, rounds, *_a, **_k:
                        given.extend(rounds))
    lm.run(SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path)),
           lambda *_a: None, lambda: False)
    songs = [song[:3] for one in given for song in one["payload"]["songs"]]
    assert songs[0] == ["Band - New", "Band", "New"]
    assert [song[2] for song in songs] == ["New", "Song"]


def test_k7_leaves_a_song_without_lyrics(tmp_path, monkeypatch) -> None:
    k7 = pytest.importorskip("private.karafun_download.wanted_songs")
    from modules import (download_route, lyrics_missing as lm, tool_updates,
                         video_trial)
    from private import karafun_download as kd

    (tmp_path / k7.WANTED).write_text("Band - Tune\nBand - New\n",
                                      encoding="utf-8")
    monkeypatch.setattr(lm, "has_lyrics", lambda _a, title, _d:
                        False if title == "Tune" else None)
    monkeypatch.setattr(video_trial, "videos_folder", lambda _c: tmp_path)
    monkeypatch.setattr(tool_updates, "before_download", lambda _c: None)
    monkeypatch.setattr(kd, "find_ytdlp", lambda: "yt-dlp")
    monkeypatch.setattr(kd, "cookie_args", lambda *_a: ([], "none"))
    monkeypatch.setattr(kd, "here", lambda _f: {})
    monkeypatch.setattr(k7, "search", lambda *_a, **_k: pytest.fail("asked"))
    monkeypatch.setattr(download_route, "helpers_ready", lambda _c: False)
    k7.run(SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path)),
           lambda *_a: None, lambda: False, pause=lambda _s: None)
    assert {name: row["result"] for name, row in k7.ledger(
        tmp_path).items()} == {"Band - Tune": "no_lyrics",
                               "Band - New": "waits"}
    # both stay on the list: looked at again once somebody has the lyrics
    k7.lyrics_first(tmp_path)
    assert json.loads((tmp_path / lm.FIRST).read_text(
        encoding="utf-8")) == [["Band", "New"]]


def test_every_download_of_a_location_counts(tmp_path) -> None:
    import subprocess
    import sys
    from pathlib import Path

    from modules import download_route as dr

    code = ("import sys; from pathlib import Path; "
            "from modules import download_route as d; "
            "[d.youtube_take(Path(sys.argv[1]), 'karafun', '1.2.3.4') "
            "for _ in range(40)]")
    ran = [subprocess.Popen([sys.executable, "-c", code, str(tmp_path)],
                            cwd=Path(dr.__file__).parents[1])
           for _ in range(4)]
    assert [one.wait(60) for one in ran] == [0, 0, 0, 0]
    assert dr.used_today(tmp_path, "1.2.3.4") == 160
    # the address not known just now is no new location
    assert dr.used_today(tmp_path, "here") == 160
    assert not list(tmp_path.glob("*.lock")) + list(tmp_path.glob("*.tmp"))


def test_each_kind_fills_the_day_up(tmp_path) -> None:
    import time

    from modules import download_route as dr

    ip = "1.2.3.4"
    night = time.mktime((2026, 12, 30, 2, 5, 0, 0, 0, -1))

    def room(who, now=night):
        return dr.youtube_room(tmp_path, ip, who, now)
    # at two each has its share; what one took of it is no longer kept
    assert [room(who) for who in ("karafun", "usdb", "carnaval", "other")
            ] == [450, 350, 290, 230]
    assert dr.youtube_take(tmp_path, "usdb", ip, night)
    assert room("other") == 230 and room("karafun") == 449
    # one that is done leaves the rest of its share to the others
    dr.youtube_done(tmp_path, "usdb", night)
    assert room("other") == 289
    dr.youtube_done(tmp_path, "karafun", night)
    dr.youtube_done(tmp_path, "carnaval", night)
    assert room("other") == 449
    # one that comes back has its share again; silent for an hour: not
    dr.youtube_take(tmp_path, "carnaval", ip, night)
    assert room("other") == 448 - 59
    assert room("other", night + 3700) == 448
    # and who has not come by four has nothing
    late = time.mktime((2026, 12, 31, 4, 1, 0, 0, 0, -1))
    assert room("other", late) == 450


def test_one_waits_for_the_share_of_another(tmp_path) -> None:
    import time

    from modules import download_route as dr

    night = time.mktime((2026, 12, 30, 2, 5, 0, 0, 0, -1))
    dr.youtube_used(tmp_path, "a", 230, night)
    assert not dr.youtube_take(tmp_path, "other", "a", night)
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        if len(slept) == 20:
            dr.youtube_done(tmp_path, "karafun", night)
    assert dr.youtube_take(tmp_path, "other", "a", night,
                           cancelled=lambda: False, sleep=sleep)
    assert len(slept) == 24
    # stopped, or the day itself full: no waiting
    dr.youtube_used(tmp_path, "a", 219, night)
    assert not dr.youtube_take(tmp_path, "other", "a", night,
                               cancelled=lambda: False, sleep=None)
    dr.youtube_used(tmp_path, "b", 330, night)
    assert not dr.youtube_take(tmp_path, "other", "b", night,
                               cancelled=lambda: True, sleep=None)


def test_a_refused_address_rests_and_a_full_one_till_midnight(tmp_path
                                                              ) -> None:
    from modules import download_route as dr

    now = 1_800_000_000.0
    dr.youtube_used(tmp_path, "1.2.3.4", 450, now)
    assert dr.youtube_room(tmp_path, "1.2.3.4", "karafun", now) == 0
    assert dr.youtube_room(tmp_path, "1.2.3.4", "karafun",
                           now + 86400) == 450
    assert not dr.blocked(tmp_path, dr.YOUTUBE, now)
    dr.hit(tmp_path, dr.YOUTUBE, "5.6.7.8", now)
    assert not dr.youtube_take(tmp_path, "karafun", "5.6.7.8", now)
    assert dr.youtube_take(tmp_path, "karafun", "9.9.9.9", now)
