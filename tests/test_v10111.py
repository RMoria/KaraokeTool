"""v1.0.111: LRCLIB asked once per song (its search answer holds the times),
a busy LRCLIB asked once more and an error never kept; K.1 keeps the sound
of a finished video as it was (m4a/opus, no mp3) and a better video takes
the place of a song at 100 % only at 100 %; the weekly KaraFun download
(private part, off until the owner switches it on)."""
import json
import os
from collections import Counter
from pathlib import Path

import pytest

from modules import cdg_videos, from_hundred, video_check
from modules import lyrics_fetch as lf


def _hit(number, **more):
    return dict({"id": number, "artistName": "Band One",
                 "trackName": "Long Track", "duration": 240.0,
                 "syncedLyrics": "[00:01.00]one\n[00:02.00]two"}, **more)


# -- LRCLIB ------------------------------------------------------------------

def test_lrclib_is_asked_once_when_the_search_holds_the_times() -> None:
    asked = []

    def fetch(url):
        asked.append(url)
        if "/api/search" in url:
            return json.dumps([_hit(7)])
        raise AssertionError("the hit's own address is not needed")

    raw = lf.lrclib_raw("Band One", "Long Track", fetch, 240.0)
    assert json.loads(raw)["id"] == 7
    assert all("/api/search" in url for url in asked)


def test_word_times_missing_from_the_search_are_asked_for() -> None:
    def fetch(url):
        if "/api/search" in url:
            return json.dumps([_hit(8, hasWordSync=True)])
        assert url.endswith("/api/get/8")
        return json.dumps(_hit(8, hasWordSync=True, lyricsfile="x"))

    assert json.loads(lf.lrclib_raw("Band One", "Long Track",
                                    fetch))["lyricsfile"] == "x"


def test_a_busy_lrclib_is_asked_once_more(monkeypatch) -> None:
    waits = []
    monkeypatch.setattr(lf.time, "sleep", waits.append)
    answers = [lf.FetchError("busy", 503), json.dumps([_hit(3)])]

    def fetch(url):
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    assert json.loads(lf.lrclib_raw("Band One", "Long Track",
                                    fetch))["id"] == 3
    assert waits == [lf.BUSY_WAIT_S]
    # another error is not waited for
    with pytest.raises(lf.FetchError):
        lf.lrclib_fetch(lambda url: (_ for _ in ()).throw(
            lf.FetchError("gone", 404)), "x")
    assert len(waits) == 1


def test_lrclib_that_does_not_answer_is_not_nothing(monkeypatch) -> None:
    monkeypatch.setattr(lf.time, "sleep", lambda s: None)

    def fetch(url):
        raise lf.FetchError("busy", 503)

    with pytest.raises(lf.FetchError):
        lf.lrclib_hits("Band One", "Long Track", fetch)


def _synced():
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    from private import synced_sources
    return synced_sources


def test_e4_keeps_no_error_and_asks_an_old_one_again(tmp_path,
                                                     monkeypatch) -> None:
    sources = _synced()
    monkeypatch.setattr(sources.time, "sleep", lambda s: None)
    folder = tmp_path / "song"
    folder.mkdir()
    (folder / "Lrclib.state").write_text("error")      # kept by 1.0.110

    def failing(terms, duration):
        raise lf.FetchError("busy", 503)

    monkeypatch.setattr(sources, "_lrclib", failing)
    assert sources.ask("Lrclib", [("A", "B")], folder) == ("error", None)
    assert not (folder / "Lrclib.state").exists()
    monkeypatch.setattr(sources, "_lrclib", lambda terms, d: "")
    assert sources.ask("Lrclib", [("A", "B")], folder) == ("none", None)
    assert (folder / "Lrclib.state").read_text() == "none"


def test_e4_says_its_errors_once(caplog) -> None:
    from modules import plugins

    plugins.registry()          # (its texts; run alone they were not there)
    sources = _synced()
    rows = {"a": {"state": "error"}, "b": {"state": "found"}}
    with caplog.at_level("WARNING"):
        sources.say_errors({"Lrclib": rows}, {"Lrclib": {"v": {
            "state": "error"}}})
    warned = [r for r in caplog.records if r.levelname == "WARNING"]
    assert len(warned) == 1 and "2" in warned[0].getMessage()


# -- K.1: the sound as it was ------------------------------------------------

def test_the_100_percent_songs_are_found_with_m4a_and_opus(tmp_path) -> None:
    videos = tmp_path / "karaokevideo"
    videos.mkdir()
    done = tmp_path / "karafun_read"
    done.mkdir()
    for stem, ext in (("A - B", ".m4a"), ("C - D", ".opus")):
        (done / f"{stem}{ext}").write_bytes(b"s")
        (done / f"{stem}.timing.json").write_text('{"lines": []}')
    names = sorted(item["music"].name for item in
                   from_hundred.sources(videos))
    assert names == ["A - B.m4a", "C - D.opus"]
    discs = videos / "karaokecd"
    discs.mkdir()
    found = cdg_videos.karafun_read_discs(discs)
    assert sorted(p.name for p in found) == ["A - B.m4a", "C - D.opus"]
    assert cdg_videos.audio_of(found[0]) == found[0]


def test_a_better_video_replaces_the_old_set_only_at_100(
        tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(video_check, "keep_sound",
                        lambda video, folder, stem: (
                            folder / f"{stem}.opus").write_bytes(b"new")
                        and folder / f"{stem}.opus")
    videos = tmp_path / "karaokevideo"
    (videos / "karafun").mkdir(parents=True)
    done = video_check.read_folder(videos)
    done.mkdir()
    for name in ("A - B.mp3", "A - B.txt", "A - B.timing.json"):
        (done / name).write_text("old")
    video = videos / "karafun" / "A - B.mp4"
    video.write_bytes(b"better" * 10)
    lines = [{"text": "la", "appear": 1.0, "vanish": 2.0,
              "words": [{"text": "la", "start": 1.0, "end": 1.5}]}]
    # not marked: the old set stays and the video too
    assert not video_check.move_complete(videos, video, lines)
    assert video.exists()
    video_check.mark_replace(videos, "A - B", {"height": 360})
    assert video_check.move_complete(videos, video, lines)
    assert (done / "A - B.opus").read_bytes() == b"new"
    assert not (done / "A - B.mp3").exists()
    old = list((tmp_path / "_to_delete" / video_check.REPLACED)
               .rglob("A - B.mp3"))
    assert len(old) == 1
    assert video_check.replace_marks(videos) == {}
    assert video_check.read_ledger(videos)["A - B"]["sound"] == \
        "A - B.opus"


def test_k1_can_read_only_some_videos_under_a_code_of_its_own() -> None:
    import inspect

    source = inspect.getsource(video_check.run)
    assert "only: Sequence[str] | None = None" in source
    assert "code: str = CODE" in source
    assert "overzicht{own}.csv" in source


# -- the weekly KaraFun download ----------------------------------------------

def _download():
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    from private import karafun_download
    return karafun_download


def test_the_names_follow_the_renaming_rules() -> None:
    kd = _download()
    assert kd.song_name("Wonderwall - Oasis | Karaoke Version | KaraFun") \
        == "Oasis - Wonderwall"
    assert kd.song_name("House of the Rising Sun, The - The Animals | "
                        "Karaoke Version | KaraFun") == \
        "Animals, The - The House of the Rising Sun"
    assert kd.song_name("Hard Fought Hallelujah (feat. Jelly Roll) - "
                        "Brandon Lake | Karaoke Version | KaraFun") == \
        "Brandon Lake (feat. Jelly Roll) - Hard Fought Hallelujah"
    assert kd.song_name("Karaoke Ik hou van jou - Frans Bauer *") == \
        "Frans Bauer - Ik hou van jou"
    assert kd.song_name("Aquarius / Let the Sun Shine In - The 5th "
                        "Dimension | Karaoke Version | KaraFun") == \
        "5th Dimension, The - Aquarius ⧸ Let the Sun Shine In"
    assert kd.song_name("How it works - KaraFun") is None
    assert kd.song_key("Animals, The - House.mp4") == \
        kd.song_key("The Animals - House (Karaoke Version)")
    assert kd.song_key("A - B (live)") != kd.song_key("A - B")


def test_which_songs_are_wanted() -> None:
    kd = _download()
    english = frozenset({"wonderwall", "song", "new"})
    french = frozenset({"ma", "vie", "les"})
    lists = {"en": english, "nl": frozenset({"lied"}), "fr": french}
    words = lambda lang: lists.get(lang, frozenset())     # noqa: E731
    known = kd.known_songs(None)
    assert kd.language_ok("Oasis - Wonderwall", "@karafun", known, words)[0]
    assert kd.language_ok("Joe Dassin - Les Champs-Élysées", "@karafun",
                          known, words)[0]
    assert kd.language_ok("Alain Barrière - Ma vie", "@karafun", known,
                          words) == (False, "language")
    assert kd.language_ok("PSY - Gangnam Style", "@karafun", known,
                          words)[0]
    assert kd.language_ok("Nieuw - Ma vie", "@karafunnl", known, words)[0]
    assert kd.language_ok("New - Song", "@karafun", known, words) == \
        (True, "")
    # without word lists nothing is left out
    assert kd.language_ok("A - Ma vie", "@karafun", known,
                          lambda lang: frozenset())[0]


def test_the_plan_leaves_out_what_is_here(tmp_path) -> None:
    kd = _download()
    rows = [("1", "Wonderwall - Oasis"), ("2", "Wonderwall - Oasis"),
            ("3", "Creep - Radiohead"), ("4", "Yellow - Coldplay"),
            ("5", "Hello - Adele"), ("6", "Help - The Beatles"),
            ("7", "Fix You - Coldplay")]
    videos = [{"id": i, "title": f"{name} | Karaoke Version | KaraFun",
               "channel": "@karafun"} for i, name in rows]
    present = {kd.song_key("Radiohead - Creep"): ("cdg", Path("x")),
               kd.song_key("Coldplay - Yellow"): ("karafun", Path("y")),
               kd.song_key("Adele - Hello"): ("read", Path("z")),
               kd.song_key("Coldplay - Fix You"): ("read", Path("w"))}
    ledger = {"Adele - Hello": {"height": 720},
              "Coldplay - Fix You": {"height": 360}}
    known = [(" oasis ", " wonderwall "), (" beatles ", " help "),
             (" radiohead ", " creep "), (" coldplay ", " yellow "),
             (" adele ", " hello "), (" coldplay ", " fix you ")]
    todo, skipped = kd.plan(videos, {"6"}, present, known, ledger,
                            lambda lang: frozenset())
    assert [(item["id"], item["replace"]) for item in todo] == [
        ("1", False), ("7", True)]
    assert skipped == Counter(twice=1, cdg=1, karafun=1, read=1, archive=1)


def test_the_archive_and_switching_on(tmp_path) -> None:
    kd = _download()
    archive = tmp_path / "downloaded.txt"
    archive.write_text("youtube abcdefghijk\nyoutube ABCDEFGHIJK\n")
    assert kd.load_archive(archive) == {"abcdefghijk", "ABCDEFGHIJK"}
    # off until the owner switches it on, with his archive
    assert not kd.active(tmp_path)
    kd.save_settings(tmp_path, {"enabled": True})
    assert not kd.active(tmp_path)
    archive.rename(tmp_path / kd.ARCHIVE)
    assert kd.active(tmp_path)


def test_a_fetched_video_is_put_in_place(tmp_path) -> None:
    kd = _download()
    videos = tmp_path / "karaokevideo"
    (videos / "karafun").mkdir(parents=True)

    def made(data: bytes) -> Path:
        path = tmp_path / "klaar.mp4"
        path.write_bytes(data)
        return path

    assert kd.put_in_place(videos, made(b"one"), "A - B", False)[0] == "new"
    assert kd.put_in_place(videos, made(b"one"), "A - B", False)[0] == \
        "same"
    # v1.0.124: another video of the song stays beside it until one of
    # them is at 100 %
    outcome, placed = kd.put_in_place(videos, made(b"two"), "A - B", False)
    assert outcome == "twin" and placed.name == "A - B (2).mp4"
    assert (videos / "karafun" / "A - B.mp4").read_bytes() == b"one"
    aside = tmp_path / "_to_delete" / kd.ASIDE
    assert len(list((aside / "zelfde").iterdir())) == 1


def test_youtube_refusing_is_seen(tmp_path) -> None:
    kd = _download()

    class Result:
        stdout = ""
        stderr = ("ERROR: HTTPSConnectionPool(host='rr3---sn.googlevideo"
                  ".com', port=443): Read timed out.")

    made, refused, _said = kd.fetch_one("yt-dlp", "abcdefghijk",
                                        tmp_path / "t", tmp_path / "d",
                                        tmp_path / "a.txt",
                                        run=lambda cmd: Result())
    assert made is None and refused
    command = kd.command("yt-dlp", "x", tmp_path, tmp_path, tmp_path / "a")
    assert command[command.index("-f") + 1] == \
        "bv*[height<=720][ext=mp4]+ba/bv*[height<=720]+ba/b[height<=720]"
    assert "--download-archive" in command


def test_doubles_are_only_listed(tmp_path) -> None:
    kd = _download()
    folder = tmp_path / "karaokevideo" / "karafun"
    folder.mkdir(parents=True)
    for name in ("A - B.mp4", "A - B (Karaoke Version).mp4",
                 "A - B (live).mp4", "C - D.mp4", "C - D (Karaoke).mp4"):
        (folder / name).write_bytes(b"v")
    lengths = {"C - D.mp4": 100.0, "C - D (Karaoke).mp4": 160.0}
    groups = kd.doubles(folder.parent,
                        probe=lambda path: lengths.get(path.name, 200.0))
    assert groups == [["A - B (Karaoke Version).mp4", "A - B.mp4"]]
    assert len(list(folder.iterdir())) == 5
    path = kd.write_doubles(tmp_path, groups)
    assert path.read_text(encoding="utf-8-sig").count("A - B") == 2


def test_k3_reads_the_waiting_videos_and_forgets_them(tmp_path,
                                                     monkeypatch) -> None:
    kd = _download()
    kd.add_pending(tmp_path, ["karafun/A - B.mp4"])
    kd.add_pending(tmp_path, ["karafun/A - B.mp4", "karafun/C - D.mp4"])
    seen = {}

    def run(context, report, cancelled, only=None, code=""):
        seen.update(only=only, code=code)
        return "ok"

    monkeypatch.setattr(video_check, "run", run)
    context = type("C", (), {"paths": type("P", (), {
        "config_dir": tmp_path})()})()
    assert kd.run_read(context, lambda *a: None, lambda: False) == "ok"
    assert seen == {"only": ["karafun/A - B.mp4", "karafun/C - D.mp4"],
                    "code": "K.3"}
    assert kd.take_pending(tmp_path) == []
