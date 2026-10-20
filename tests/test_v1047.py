"""v1.0.47: LRCLIB's times - read, laid on a video by what the reader saw
being sung, and held against the hand timing (B738)."""
from __future__ import annotations

import json

import numpy as np

from modules import lyrics_fetch as lf
from modules import song_catalog as sc
from modules import synced_lyrics as sl
from modules import video_learning as vlearn


def test_lrc_lines_words_repeats_and_offset() -> None:
    text = "\n".join([
        "[ar:Somebody]", "[offset:+500]",
        "[00:10.00]first line here",
        "[00:20.00][01:20.00]a line sung twice",
        "[00:30.00]<00:30.00> one <00:30.50> two <00:31.20> three",
        "no time at all"])
    lines = sl.parse_lrc(text)
    assert [round(line.start, 2) for line in lines] == [9.5, 19.5, 29.5, 79.5]
    assert lines[2].text == "one two three"
    assert [round(s, 2) for _w, s in lines[2].words] == [29.5, 30.0, 30.7]


def test_the_newer_file_gives_word_times() -> None:
    lyricsfile = "\n".join([
        "version: '1.0'", "lines:",
        "- text: one two", "  start_ms: 1000", "  end_ms: 2000",
        "  words:", "  - text: one", "    start_ms: 1000",
        "  - text: two", "    start_ms: 1500"])
    raw = json.dumps({"syncedLyrics": "", "hasWordSync": True,
                      "lyricsfile": lyricsfile, "duration": 100})
    lines = sl.parse_lyricsfile(lyricsfile)
    assert lines[0].words == [("one", 1.0), ("two", 1.5)]
    assert sl.from_lrclib(raw) is None          # too short to be a song
    many = "\n".join(lyricsfile.splitlines()[:2] + [
        f"- text: line {n}\n  start_ms: {n * 3000}\n  words:\n"
        f"  - text: line\n    start_ms: {n * 3000}\n"
        f"  - text: x{n}\n    start_ms: {n * 3000 + 500}"
        for n in range(1, 12)])
    synced = sl.from_lrclib(json.dumps({"hasWordSync": True,
                                        "lyricsfile": many,
                                        "duration": 60}))
    assert synced is not None and synced.has_words and synced.duration == 60


def _song(n=30, seed=1):
    rng = np.random.default_rng(seed)
    return list(np.cumsum(rng.uniform(2.5, 6.0, n)) + 15.0)


def test_line_times_are_laid_on_the_fronts_of_a_video() -> None:
    times = _song()
    rng = np.random.default_rng(2)
    fronts = [1.01 * s + 22.0 + rng.normal(0, 0.08) for s in times[:24]]
    fronts += list(rng.uniform(0, 200, 6))        # lines read wrongly
    fitted = sl.fit(times, fronts)
    assert fitted["ok"] and abs(fitted["a"] - 1.01) < 0.005
    assert abs(fitted["b"] - 22.0) < 0.6 and fitted["hit"] >= 0.75


def test_times_of_another_song_are_not_believed() -> None:
    fitted = sl.fit(_song(seed=1), _song(seed=5))
    assert not fitted["ok"]
    assert sl.fit([1.0, 2.0], _song())["ok"] is False


def test_words_are_laid_on_too() -> None:
    synced = sl.Synced([sl.SyncedLine("one two", 10.0, [("one", 10.0),
                                                         ("two", 10.5)]),
                        sl.SyncedLine("three", 12.0, [("three", 12.0)])])
    lines = sl.laid_on(synced, 1.0, 5.0)
    assert lines[0]["start"] == 15.0
    assert [p["start"] for p in lines[0]["syllables"]] == [15.0, 15.5]
    assert lines[0]["syllables"][0]["end"] == 15.5
    assert lines[0]["syllables"][1]["text"] == " two"


def test_a_text_truth_becomes_a_timed_one(monkeypatch, tmp_path) -> None:
    times = _song()
    synced = sl.Synced([sl.SyncedLine(f"line {n}", s)
                        for n, s in enumerate(times)])
    monkeypatch.setattr(sl, "load", lambda *names: synced)
    monkeypatch.setattr(vlearn, "fronts_of",
                        lambda path, settings=None: np.array(
                            [s + 12.0 for s in times]))
    text = {"kind": "text", "source": "sites",
            "lines": [{"text": "a line"}]}
    assert vlearn.lrclib_wanted(text)
    new = vlearn.lrclib_truth(text, ["Band", "Song"], tmp_path / "t.npz")
    assert new["kind"] == "lines" and new["source"] == "lrclib"
    assert abs(new["starts"][0] - (times[0] + 12.0)) < 0.3
    assert new["text"]["lines"] == text["lines"]
    assert not vlearn.lrclib_wanted(new)


def test_without_times_the_truth_stays_and_is_not_tried_again(
        monkeypatch, tmp_path) -> None:
    monkeypatch.setattr(sl, "load", lambda *names: None)
    monkeypatch.setattr(sl, "fetch", lambda *names: None)
    monkeypatch.setattr(vlearn, "fronts_of",
                        lambda path, settings=None: np.arange(20.0))
    text = {"kind": "text", "lines": [{"text": "x"}]}
    new = vlearn.lrclib_truth(text, ["Band", "Song"], tmp_path / "t.npz")
    assert new["kind"] == "text" and new["lrclib_tried"]
    monkeypatch.setattr(vlearn, "fronts_of", lambda path, settings=None: None)
    assert vlearn.lrclib_truth(text, ["B", "S"], tmp_path / "t.npz") is None


def test_a_failed_harmony_gets_lrclib_and_the_jamendo_truth_not() -> None:
    assert vlearn.lrclib_wanted({"kind": "lines", "skip": "unclear"})
    assert not vlearn.lrclib_wanted({"kind": "lines", "starts": [1.0]})
    assert not vlearn.lrclib_wanted({"kind": "words", "lines": []})
    assert not vlearn.lrclib_wanted({"kind": "text", "skip": "no_reference"})


def test_lrclib_hits_with_times_come_first() -> None:
    hits = [{"id": 1, "artistName": "Band One", "trackName": "Long Track",
             "syncedLyrics": None},
            {"id": 2, "artistName": "Band One", "trackName": "Long Track",
             "syncedLyrics": "[00:01.00]x"}]
    page = lf.lrclib_page("Band One", "Long Track",
                          lambda url: json.dumps(hits))
    assert page.endswith("/2")


def test_the_list_finds_names_without_apostrophes() -> None:
    catalog = sc.Catalog("x", [("Some Singer", "Et si tu n'existais pas")])
    hit = catalog.lookup("Et si tu nexistais pas Some Singer")
    assert hit is not None and hit[1] == "Et si tu n'existais pas"
