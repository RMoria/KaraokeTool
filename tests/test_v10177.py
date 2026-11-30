"""v1.0.177: K.12 stops asking YouTube at "too many" (429), keeps a
refused artist for the next day, and takes an artist of the discs as
Dutch only from two Dutch discs."""
import json
import os
import types
import urllib.error
from pathlib import Path

import pytest


def _nl():
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    import importlib

    return importlib.import_module("private.karafun_download.nl_karaoke")


def test_too_many_ends_the_looking(tmp_path) -> None:
    nl = _nl()
    from private import youtube

    def refuse():
        raise urllib.error.HTTPError("u", 429, "x", {}, None)

    with pytest.raises(youtube.QuotaUsedUp):
        nl.Day(tmp_path).get("artist:A", refuse)


def test_a_refused_artist_is_not_marked(tmp_path, monkeypatch) -> None:
    nl = _nl()
    monkeypatch.setattr(nl, "dutch_artists", lambda context, items=():
                        {"A": 3, "B": 2})
    monkeypatch.setattr(nl, "_lines", lambda path, first: [])

    def search(term, key, pages=2, source=""):
        if term.startswith("A "):
            raise urllib.error.HTTPError("u", 400, "x", {}, None)
        return [{"id": term}]

    monkeypatch.setattr(nl, "search_items", search)
    monkeypatch.setattr(nl, "FIRST_SEARCHES", ())
    items, asked, quota = nl.collect(tmp_path, "k", None, lambda: False,
                                     lambda *a: None)
    assert asked["artists"] == 1 and not quota
    state = json.loads((tmp_path / nl.STATE).read_text())
    assert list(state["artists"]) == ["B"]


def test_an_artist_of_one_dutch_disc_does_not_count(tmp_path,
                                                    monkeypatch) -> None:
    nl = _nl()
    from modules import cdg_survey, video_trial

    monkeypatch.setattr(video_trial, "videos_folder", lambda c: tmp_path)
    monkeypatch.setattr(cdg_survey, "load_languages", lambda folder: {
        "Adele - Hello.cdg": "nl", "Frans Bauer - A.cdg": "nl",
        "Frans Bauer - B.cdg": "nl", "Guus Meeuwis - C.cdg": "en"})
    found = nl.dutch_artists(types.SimpleNamespace())
    assert found == {"Frans Bauer": 2}


def test_a_video_youtube_never_gives_is_not_tried_again(tmp_path) -> None:
    nl = _nl()
    from private import karafun_download as kd

    nl._refused(tmp_path, "abc")
    assert kd.load_archive(tmp_path / nl.REFUSED) == {"abc"}
    assert nl.reason("ERROR: [youtube] abc: Video unavailable. It was "
                     "blocked due to the claim") in nl.NEVER
    import inspect

    assert "load_archive(config_dir / REFUSED)" in inspect.getsource(nl.run)


def test_the_console_is_written_beside_the_program(tmp_path) -> None:
    import logging
    import sys
    from logging.handlers import QueueHandler

    from modules import logger as log_setup

    if sys.stderr is None:
        pytest.skip("no console")
    root = log_setup.setup_logging(tmp_path)
    try:
        assert any(isinstance(h, QueueHandler) for h in root.handlers)
        assert not any(type(h) is logging.StreamHandler
                       for h in root.handlers)
    finally:
        for listener in log_setup._LISTENER:
            listener.stop()
        root.handlers.clear()


# -- the move to the storage ------------------------------------------------

def _setup_move(tmp_path, monkeypatch, enabled=True):
    from modules import media_mirror as mm

    config = tmp_path / "config"
    config.mkdir()
    target = tmp_path / "nas" / "kt_media"
    (config / mm.CONFIG).write_text(json.dumps({"target": str(target)}))
    (config / mm.MOVE).write_text(json.dumps({"enabled": enabled}))
    tools = tmp_path / "Tools"
    videos = tools / "karaokevideo"
    (videos / "karafun").mkdir(parents=True)
    (videos / "karafun" / "A - B.mp4").write_bytes(b"video")
    (tools / "karafun_read").mkdir()
    (tools / "karafun_read" / "C - D.mp3").write_bytes(b"sound")
    clips = tmp_path / "clips"
    clips.mkdir()
    (clips / "a.mp4").write_bytes(b"clip")
    sources = mm.sources_of(videos, clips)
    return mm, config, str(target), sources, videos


def test_nothing_moves_before_the_copy_or_when_not_asked(
        tmp_path, monkeypatch) -> None:
    mm, config, target, sources, videos = _setup_move(tmp_path, monkeypatch)
    assert set(sources) == {"karaokevideo", "karafun_read", "video_clips"}
    assert mm.move(sources, target, config) == {}       # nothing there yet
    assert (videos / "karafun" / "A - B.mp4").exists()
    assert mm.switched("karaokevideo", config) is None
    (config / mm.MOVE).write_text(json.dumps({"enabled": False}))
    mm.sync(sources, target)
    assert mm.move(sources, target, config) == {}
    assert (videos / "karafun" / "A - B.mp4").exists()


def test_after_the_copy_the_group_switches_and_leaves_here(
        tmp_path, monkeypatch) -> None:
    mm, config, target, sources, videos = _setup_move(tmp_path, monkeypatch)
    assert mm.sync(sources, target)["failed"] == 0
    freed = mm.move(sources, target, config)
    assert freed == {"media": 10, "clips": 4}
    assert not (videos / "karafun" / "A - B.mp4").exists()
    assert not (videos / "karafun").exists()          # empty folder gone
    assert videos.is_dir()                            # the top stays
    there = mm.switched("karaokevideo", config)
    assert there and Path(there, "karafun", "A - B.mp4").read_bytes() == \
        b"video"
    assert mm.switched("karafun_read", config).endswith("karafun_read")
    state = mm.move_state(config)
    assert set(state["done"]) == {"media", "clips"}


def test_a_file_not_on_the_storage_keeps_the_group_here(
        tmp_path, monkeypatch) -> None:
    mm, config, target, sources, videos = _setup_move(tmp_path, monkeypatch)
    mm.sync(sources, target)
    (tools := videos.parent / "karafun_read").joinpath("new.mp3")\
        .write_bytes(b"new")
    freed = mm.move(sources, target, config)
    assert "media" not in freed and freed["clips"] == 4
    assert (videos / "karafun" / "A - B.mp4").exists()
    assert (tools / "new.mp3").exists()
    assert mm.switched("karaokevideo", config) is None


def test_the_program_reads_the_videos_there_once_switched(
        tmp_path, monkeypatch) -> None:
    import types

    from modules import video_trial

    mm, config, target, sources, videos = _setup_move(tmp_path, monkeypatch)
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        root=videos.parent / "KaraokeTool", config_dir=config))
    assert video_trial.videos_folder(context) == videos
    mm.sync(sources, target)
    mm.move(sources, target, config)
    assert video_trial.videos_folder(context) == Path(target,
                                                      "karaokevideo")
    assert video_trial.local_videos_folder(context) == videos


def test_a_file_on_the_storage_gets_no_mirror_entry(tmp_path) -> None:
    from modules import media_mirror as mm

    target = tmp_path / "nas"
    (target / "karaokevideo").mkdir(parents=True)
    video = target / "karaokevideo" / "x.mp4"
    video.write_bytes(b"v")
    mirror = mm.Mirror(str(target), {"karaokevideo": tmp_path / "here"})
    payload = mirror.tag({"video": str(video)}, "video", video)
    assert "mirror" not in payload


def test_the_login_is_given_without_saying_the_password(
        tmp_path, monkeypatch, caplog) -> None:
    import logging

    from modules import media_mirror as mm

    (tmp_path / mm.LOGIN).write_text(json.dumps(
        {"user": "rob", "password": "geheim\"x"}))
    monkeypatch.setattr(mm.sys, "platform", "win32")
    monkeypatch.setattr(mm, "_answers", lambda path, wait_s=8.0: False)
    asked = []

    class Done:
        returncode = 0

    with caplog.at_level(logging.DEBUG):
        assert mm.login(tmp_path, r"\\10.0.0.242\g\kt_media",
                        run=lambda args: asked.append(args) or Done())
    assert asked[0][:3] == ["net", "use", r"\\10.0.0.242\g"]
    assert "/user:rob" in asked[0]
    assert "geheim" not in caplog.text
    assert mm.share_of(r"\\10.0.0.242\g\kt_media") == r"\\10.0.0.242\g"


def test_the_helpers_get_the_login_beside_the_share(tmp_path) -> None:
    from modules import media_mirror as mm

    config = tmp_path / "config"
    config.mkdir()
    (config / mm.CONFIG).write_text(json.dumps(
        {"target": r"\\10.0.0.242\g\kt_media"}))
    (config / mm.LOGIN).write_text(json.dumps({"user": "u",
                                               "password": "p"}))
    work = tmp_path / "kt_work"
    work.mkdir()
    mm.publish_login(config, work)
    found = json.loads((work / mm.LOGIN).read_text())
    assert found["share"] == r"\\10.0.0.242\g" and found["user"] == "u"


@pytest.mark.skipif(os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
                    reason="private part left out")
def test_the_web_site_gets_a_file_of_the_storage_under_kt_data(
        tmp_path) -> None:
    from private import relay

    publisher = relay.Publisher.__new__(relay.Publisher)
    publisher._media_target = r"\\10.0.0.242\g\kt_media"
    value = r"\\10.0.0.242\g\kt_media\video_clips\a.mp4"
    assert publisher.media_relative(value) == \
        "kt_data/kt_media/video_clips/a.mp4"
    assert publisher.media_relative(r"\\other\x\a.mp4") == ""
    assert publisher.media_relative(
        r"\\10.0.0.242\g\kt_media\..\secret") == ""
    payload = publisher._media_payload({"video": value, "name": "a",
                                        "mirror": {"x": {"path": value}}})
    assert payload["video"] == "../kt_data/kt_media/video_clips/a.mp4"
    assert payload["mirror"]["x"]["path"] == value
    assert str(publisher._place("kt_data/kt_media/video_clips/a.mp4")) \
        .replace("/", "\\") == value
