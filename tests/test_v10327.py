"""v1.0.327: C.19 never hears a song twice; listeners together against the
lyrics (E.25); the lyrics sites' hits held against the song asked."""
from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent


def test_the_version() -> None:
    from modules import HELPER_VERSION, __version__

    assert __version__
    assert HELPER_VERSION


def _song(root, stem, **data):
    timing = root / "nakijken" / "carnaval" / "timing"
    timing.mkdir(parents=True, exist_ok=True)
    (timing / f"{stem}.json").write_text(json.dumps(data), encoding="utf-8")


def test_a_song_heard_with_wrong_lyrics_is_not_heard_again(
        tmp_path, monkeypatch) -> None:
    from modules import (carnaval_listen, carnaval_mp3, heard_learning,
                         lyrics_fetch, work_queue)

    folder = tmp_path / "media" / carnaval_mp3.FOLDER
    folder.mkdir(parents=True)
    for stem in ("A - Heard", "B - One", "C - Two", "D - None"):
        (folder / f"{stem}.mp3").write_bytes(b"x")
    heard = [[f"w{n}", float(n)] for n in range(80)]
    _song(tmp_path, "A - Heard", whisper=heard, murmel_words=heard,
          murmel=True, heard=80, lyrics=False, lyrics_wrong=True, words=[],
          others={"parakeet": heard})
    sites = {"A": ["x"], "B": ["x"], "C": ["x", "y"]}
    monkeypatch.setattr(carnaval_mp3, "media_root",
                        lambda context: tmp_path / "media")
    monkeypatch.setattr(lyrics_fetch, "load_cached", lambda a, t_:
                        lyrics_fetch.Reference(a, t_, ["other words here"],
                                               sites[a], [], 100)
                        if a in sites else None)
    monkeypatch.setattr(carnaval_listen, "asked_nothing", lambda a, t_: True)
    monkeypatch.setattr(heard_learning, "update", lambda context: None)
    monkeypatch.setattr(carnaval_listen, "song_folder",
                        lambda queue, mp3: tmp_path / "q" / mp3.stem)
    queue = SimpleNamespace(root=tmp_path / "q" / "work",
                            ram_need=lambda cls: 8)
    queue.ensure = lambda: queue
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    monkeypatch.setattr(work_queue, "run_version", lambda *a, **k: "1")
    asked: list = []
    monkeypatch.setattr(work_queue, "run_jobs",
                        lambda q, jobs, *a, **k: asked.extend(jobs))
    context = SimpleNamespace(paths=SimpleNamespace(root=tmp_path))
    for _start in range(2):
        asked.clear()
        carnaval_listen.run(context, lambda *a: None, lambda: False)
        # the surest lyrics first, the song heard before not at all
        assert [job["payload"]["name"] for job in asked] == [
            "C - Two.mp3", "B - One.mp3", "D - None.mp3"]


def test_listeners_together() -> None:
    from modules import dutch_listeners, listener_mix

    lyric = ["een", "pilske", "voor", "iedereen"]
    heard = [{"word": "een", "start": 1.0}, {"word": "pilsje", "start": 1.5}]
    assert listener_mix.marks(lyric, heard) == "1100"
    assert listener_mix.marks(lyric, []) == "0000"
    assert listener_mix.share(["1100", "0110"]) == 0.75
    assert listener_mix.share(["1100", "0110"], 2) == 0.25
    limit, right = listener_mix.best_limit([0.8, 0.6], [0.1, 0.2])
    assert right == 1.0 and 0.2 < limit <= 0.6
    rows = []
    for n in range(6):
        rows += [(f"CV: {n}", "whisper", {"on": "1110", "on_other": "0000",
                                          "words": 4, "wer": 1.0}),
                 (f"CV: {n}", "buzz", {"on": "0011", "on_other": "1000",
                                       "words": 4, "wer": 1.0})]
    text = dutch_listeners.report_text(rows)
    assert "| buzz + whisper | 6 | 100% | 25% | 25% |" in text


def test_every_song_gets_the_lyrics_of_the_next(tmp_path) -> None:
    from modules import dutch_listeners as d

    places = []
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        places.append((name, tmp_path / name, "nl"))
    d.put_others(places, [["een"], ["twee", "drie"]])
    assert d.other_words(tmp_path / "a") == ["twee", "drie"]
    assert d.other_words(tmp_path / "b") == ["een"]


def test_a_hit_is_the_song_by_title_and_artist() -> None:
    from modules import lyrics_fetch as lf

    assert lf.same_song("Cats", "One Way Wind", "One Way Wind", ["The Cats"])
    assert lf.same_song("Band", "Song", "Song - Remastered 2009", ["Band"])
    assert lf.same_song("Song", "Band", "Song (Live)", ["Band"])   # turned
    assert lf.same_song("", "a moment some singer", "A Moment",
                        ["Some Singer"])
    assert lf.same_song("", "Naar huis", "Naar huis", ["Iemand"])
    assert not lf.same_song("", "a moment some singer", "Iets", ["Ander"])
    assert not lf.same_song("Dennis", "Flink zijn", "Flink zijn", ["Robert"])
    assert not lf.same_song("Band", "Een lang verhaal", "Iets", ["Band"])
    assert lf.best_named([(1, "Iets", ["Band"]), (2, "Song", ["Band"])],
                         "Band", "Song") == 2
    assert lf.best_named([], "Band", "Song") is None
    assert lf._best([("https://x/lena", "Lena - Orange Blue")],
                    "Frankie Boer", "Lena") is None


def test_doubtful_lyrics_give_way_to_what_the_sites_say_now(tmp_path) -> None:
    from modules import cdg_survey, lyrics_fetch as lf

    def old(name, sources, **more):
        (tmp_path / name).mkdir()
        (tmp_path / name / "reference.json").write_text(json.dumps(
            {"artist": "A", "title": name, "lines": ["la"] * 8,
             "sources": sources, **more}), encoding="utf-8")
        (tmp_path / name / f"{sources[0]}.txt").write_text("la")

    old("one", ["ytmusic"])
    old("two", ["ytmusic", "genius"])
    old("sure", ["ytmusic"], checked=True)
    old("gone", ["ytmusic"])
    old("away", ["qqmusic"])
    assert lf.doubtful(lf.load_cached("", "one", tmp_path))
    assert not lf.doubtful(lf.load_cached("", "two", tmp_path))
    new = json.dumps({"artist": "A", "title": "one", "lines": ["do"] * 8,
                      "sources": ["lrclib"], "checked": True,
                      "asked": ["ytmusic", "lrclib"]})
    files = {"reference.json": new}
    cdg_survey.keep_lyrics({"folders": {
        "one": files, "two": files, "sure": files,
        "gone": {"nothing.json": json.dumps({"asked": ["ytmusic"], "at": 1})},
        # a site that gave an error says nothing of its lyrics
        "away": {"nothing.json": json.dumps({"asked": ["genius", "qqmusic"],
                                             "failed": ["qqmusic"],
                                             "at": 1})},
    }}, tmp_path, drop=True)
    assert lf.load_cached("", "one", tmp_path).sources == ["lrclib"]
    assert not (tmp_path / "one" / "ytmusic.txt").exists()
    assert len(lf.load_cached("", "two", tmp_path).sources) == 2
    assert lf.load_cached("", "sure", tmp_path).sources == ["ytmusic"]
    assert lf.load_cached("", "gone", tmp_path) is None
    assert lf.load_cached("", "away", tmp_path).sources == ["qqmusic"]


@pytest.mark.skipif(bool(os.environ.get("KT_NO_PRIVATE")) or not
                    (ROOT / "private" / "synced_sources").is_dir(),
                    reason="private part")
def test_youtube_music_takes_the_song_of_the_name(monkeypatch) -> None:
    import sys

    from private import synced_sources as e4

    class Music:
        def search(self, *_args, **_kw):
            return [{"title": "Hit", "artists": [{"name": "Famous"}],
                     "videoId": "a", "duration_seconds": 100},
                    {"title": "Song", "artists": [{"name": "Band"}],
                     "videoId": "b", "duration_seconds": 100}]

        def get_watch_playlist(self, video):
            return {"lyrics": video}

        def get_lyrics(self, browse, timestamps=False):
            return {"hasTimestamps": False, "lyrics": f"words of {browse}"}

    monkeypatch.setattr(e4, "_ensure_yt", lambda: True)
    monkeypatch.setitem(sys.modules, "ytmusicapi",
                        SimpleNamespace(YTMusic=Music))
    monkeypatch.setattr(e4, "_YT", [Music()])
    assert e4._ytmusic([("Band", "Song")], None, plain=True) == "words of b"
    assert e4._ytmusic([("Band", "Song")], None) == ""
    assert e4._ytmusic([("Nobody", "Nothing")], None, plain=True) == ""


def test_canary_words_without_times_are_kept(tmp_path, monkeypatch) -> None:
    import sys

    from modules import dutch_listeners, side_install

    part = SimpleNamespace(tokens=[" een", " twee"], timestamps=None,
                           text="een twee", start=2.0, end=4.0)
    model = SimpleNamespace(recognize=lambda *a, **k: [part])
    model.with_timestamps = lambda: model
    model.with_vad = lambda vad: model
    monkeypatch.setitem(sys.modules, "onnx_asr", SimpleNamespace(
        load_model=lambda name: model, load_vad=lambda name: None))
    out = tmp_path / "out.json"
    monkeypatch.setattr(sys, "argv", ["x", str(tmp_path),
                                      "nemo-canary-1b-v2", "a.wav", str(out)])
    monkeypatch.setattr(sys, "path", list(sys.path))
    with pytest.raises(SystemExit) as done:
        exec(side_install.PREAMBLE + dutch_listeners.ONNX_RUNNER,
             {"__name__": "runner"})
    assert done.value.code == 0
    assert json.loads(out.read_text())["words"] == [
        {"word": "een", "start": 2.0}, {"word": "twee", "start": 3.0}]


def test_a_song_of_one_site_gets_the_others(tmp_path, monkeypatch) -> None:
    from modules import lyrics_fetch as lf

    song = [f"line {n} of a song sung by all of us" for n in range(12)]
    asked = []

    def finder(name):
        def find(artist, title, fetch):
            asked.append((name, title))
            if name == "error":
                raise lf.FetchError("500")
            if name == "one" or (name == "two" and title == "Song"):
                return lf.Text("\n".join(song))
            return None
        return find

    monkeypatch.setattr(lf, "finder_for", finder)
    monkeypatch.setattr(lf, "slow_sites", lambda *a, **k: set())
    monkeypatch.setattr(lf, "_note_health", lambda *a: None)
    monkeypatch.setattr(lf, "parse_lyrics", lambda n, raw: raw.splitlines())
    ways = {"cache": tmp_path, "pause": lambda s: None,
            "fetch": lambda url: "", "sources": ("one", "two", "error")}
    found = lf.fetch_reference("Band", "Song (Live)", **ways)
    assert set(found.sources) == {"one", "two"} and "error" in found.failed
    kept = lf.load_cached("Band", "Song (Live)", tmp_path)
    assert len(kept.versions) == 2 and "error" not in kept.asked
    # two sites agree: the one that failed is not needed (v1.0.328)
    asked.clear()
    lf.fetch_reference("Band", "Song (Live)", **ways)
    assert not asked
    box = lf.box("Band", "Song (Live)", tmp_path)
    data = json.loads(box.read("reference.json"))
    data["failed"] = {"error": 1}
    box.write("reference.json", json.dumps(data))
    lf.fetch_one("Band", "Song (Live)", **ways)
    assert not asked
    data["sources"] = ["one"]
    box.write("reference.json", json.dumps(data))
    lf.fetch_one("Band", "Song (Live)", **ways)
    assert asked == [("error", "Song (Live)")]


def _agreeing(one, two):
    from modules import lyrics_fetch as lf

    return lf.Reference("Band", "Song", one, ["a", "b"], [], 95.0,
                        {"a": one, "b": two})


def test_the_site_that_is_right_most_often_leads() -> None:
    from modules import lyrics_fetch as lf

    same = [f"we sing line {n} together tonight" for n in range(10)]
    one = same + ["he took his hat and left her there"]
    two = same + ["she took her hat and left him there"]
    read = " ".join(two).split()
    assert lf.leading(_agreeing(one, two), read).sources[0] == "b"
    assert lf.leading(_agreeing(one, two), []).sources[0] == "a"
    other = [f"nothing alike here number {n}" for n in range(11)]
    assert lf.leading(_agreeing(one, other), read) is None
    assert lf.leading(None, read) is None


def test_the_leading_text_puts_a_reading_right() -> None:
    from modules import leading_lyrics as ll

    lines = [f"Hello my love number {n} again" for n in range(8)]
    words = [{"text": w, "confirmed": "lyrics", "exact": True}
             for line in lines for w in line.split()]
    words[1].update(text="me", confirmed="lexicon")
    words[2] = {"text": "l?ve,"}
    words[6].update(text="HELLO")
    assert ll.settle(words, lines) == 2
    assert words[1]["text"] == "my" and words[1]["read"] == "me"
    assert words[2]["text"] == "love," and words[2]["filled"] == "sites"
    assert words[6]["text"] == "HELLO"
    # a site's blanked word, and an apostrophe, once
    words[7].update(text="fine")
    words[13].update(text="Lovin")
    blanked = list(lines)
    blanked[1] = "Hello f**k love number 1 again"
    blanked[2] = "Hello lovin' love number 2 again"
    assert ll.settle(words, blanked) == 0
    assert words[7]["text"] == "fine" and words[13]["text"] == "Lovin"
    # another song: nothing
    assert ll.settle(words, ["quite another text " * 20]) == 0


def test_the_songs_read_before_come_by_in_parts(tmp_path, monkeypatch
                                                ) -> None:
    from modules import leading_lyrics as ll, song_store

    at = {"a": 5.0, "b": 0.0, "c": 5.0, "d": 5.0}
    monkeypatch.setattr(song_store, "connect", lambda: object())
    monkeypatch.setattr(ll, "_lyrics_at", lambda db, artist, title: at[title])
    names = lambda name: ("", name)                       # noqa: E731
    look = lambda: ll.waiting(tmp_path, "cd", list("abcd"), names, 2)  # noqa
    assert look() == ["a", "c"]
    assert look() == ["d"]
    assert look() == []                       # nothing newer
    at["b"] = 9e12
    while not (found := look()):
        pass
    assert found == ["b"]


def test_a_complete_video_stays_as_its_screen_says() -> None:
    from modules import leading_lyrics as ll

    assert ll.settle_video([], {"complete": "yes"}, "A - B.mp4") == 0
