"""v1.0.51: LRCLIB's version of the original's length, the project's own
names, E.4 by more names and over the videos, the helpers in the window
(B749) and a chorus found by its music (B750)."""
from __future__ import annotations

import json

import numpy as np
import pytest

from modules import line_repair as lr
from modules import lyrics_fetch as lf
from modules import plugins
from modules import synced_lyrics as sl
from modules import timing as tim


def _hits(*rows):
    return json.dumps([{"id": i, "artistName": "Band One",
                        "trackName": "Long Track", "duration": d,
                        "syncedLyrics": "[00:01.00]x" if timed else None}
                       for i, d, timed in rows])


def test_lrclib_takes_the_version_of_the_originals_length() -> None:
    answer = _hits((1, 240.0, True), (2, 300.0, True), (3, 301.0, False))

    def fetch(url):
        return answer

    assert lf.lrclib_page("Band One", "Long Track", fetch, 299.0)\
        .endswith("/2")
    assert lf.lrclib_page("Band One", "Long Track", fetch, 241.5)\
        .endswith("/1")
    # no length known: as before, a version with times
    assert lf.lrclib_page("Band One", "Long Track", fetch)[-2:] in ("/1",
                                                                    "/2")


def test_times_of_another_length_are_not_used(tmp_path) -> None:
    raw = json.dumps({"syncedLyrics": "\n".join(
        f"[00:{n:02d}.00]line {n}" for n in range(10)), "duration": 240})
    folder = lf._folder("Band", "Song", tmp_path)
    folder.mkdir(parents=True)
    (folder / "lrclib.json").write_text(raw)
    assert sl.load("Band", "Song", tmp_path) is not None
    assert sl.load("Band", "Song", tmp_path, duration=241.0) is not None
    assert sl.load("Band", "Song", tmp_path, duration=300.0) is None


def test_a_tag_cut_off_in_its_bracket_is_cleaned() -> None:
    assert lf.clean_title("Band - Song [Official Video") == ("Band", "Song")


def test_the_projects_own_credits_name_the_song(tmp_path) -> None:
    from modules import pipeline
    from modules.config import default_config
    from modules.filesystem import ProjectPaths, ProjectStore, \
        ensure_directories

    paths = ProjectPaths(root=tmp_path, song="s")
    ensure_directories(paths)
    context = pipeline.AppContext(paths=paths, config=default_config(),
                                  store=ProjectStore(paths.project_file))
    context.store.set_meta("video_titles", {"orig_artist": "Band One",
                                            "orig_title": "Long Track"})
    assert pipeline.song_names(context) == ("Band One", "Long Track")


# -- B750 ---------------------------------------------------------------------------------

def _line(text, start, index):
    return tim.TimedLine(index, text, False,
                         (tim.Syllable(text, start, start + 1.5),),
                         quality="high")


def test_a_chorus_not_heard_goes_where_its_music_comes_back() -> None:
    rate = 10.0
    rng = np.random.default_rng(4)
    chroma = rng.random((12, 1200))                      # 120 s of music
    chorus = rng.random((12, 80))                        # 8 s of chorus
    chroma[:, 200:280] = chorus                          # at 20 s
    chroma[:, 700:780] = chorus                          # again at 70 s
    chroma /= np.linalg.norm(chroma, axis=0)
    texts = ["verse a", "we sing this", "all night long", "verse b",
             "we sing this", "all night long", "the end"]
    starts = [10.0, 20.5, 24.0, 60.0, 74.0, 77.5, 90.0]  # 66.5 s wanted
    lines = [_line(text, s, n) for n, (text, s) in enumerate(zip(texts,
                                                                 starts))]
    shares = [1.0, 1.0, 1.0, 1.0, 0.0, 0.0, 1.0]
    moved, info = lr.place_by_music(lines, shares, texts, chroma, rate)
    assert info["moved"] == 2
    assert abs(moved[4].start - 70.5) < 0.15
    assert abs(moved[5].start - 74.0) < 0.15


def test_without_its_music_nothing_moves() -> None:
    rng = np.random.default_rng(5)
    chroma = rng.random((12, 1200))
    chroma /= np.linalg.norm(chroma, axis=0)
    texts = ["a", "we sing this", "b", "we sing this", "c"]
    lines = [_line(t, s, n) for n, (t, s) in enumerate(
        zip(texts, [10.0, 20.0, 40.0, 60.0, 80.0]))]
    moved, info = lr.place_by_music(lines, [1, 1, 1, 0, 1], texts, chroma,
                                    10.0)
    assert info["moved"] == 0


# -- E.4 ---------------------------------------------------------------------------------------

def test_e4_asks_by_the_file_name_too() -> None:
    if not plugins.installed():
        pytest.skip("private parts not installed")
    e4 = pytest.importorskip("private.synced_sources")
    terms = e4.terms_of("Band One", "Long Track",
                        "Other Band - Other Song (Official Video)")
    assert terms == [("Band One", "Long Track"),
                     ("Other Band", "Other Song")]


def test_e4_tells_an_error_from_nothing(tmp_path, monkeypatch) -> None:
    if not plugins.installed():
        pytest.skip("private parts not installed")
    e4 = pytest.importorskip("private.synced_sources")
    monkeypatch.setattr(e4, "PAUSE_S", 0.0)

    class Broken:
        def get_lrc(self, term):
            raise ConnectionError("refused")

    monkeypatch.setattr(e4, "_provider", lambda source: Broken())
    assert e4.ask("NetEase", [("A", "B")], tmp_path) == ("error", None)
    assert e4.ask("NetEase", [("A", "B")], tmp_path) == ("error", None)
