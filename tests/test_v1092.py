"""v1.0.92: the voice as original minus karaoke (E.8), a newer text
reader looks again only at the unsure stretches of a video, and a hand
link to found words 1, 2 and 4 keeps word 3 in its place."""
from __future__ import annotations

import inspect

import numpy as np
import pytest

from modules import difference, video_lyrics


@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_the_karaoke_is_found_and_taken_off() -> None:
    rate = 22050
    rng = np.random.default_rng(1)
    n = rate * 30
    music = np.zeros(n, np.float32)
    for at in np.sort(rng.integers(0, n - 800, 70)):
        music[at:at + 800] += rng.normal(0, 0.5, 800)
    moments = np.arange(n) / rate
    voice = (0.3 * np.sin(2 * np.pi * 440 * moments)
             * ((moments % 4) < 2)).astype(np.float32)
    original = music + voice
    karaoke = np.concatenate([np.zeros(int(1.25 * rate), np.float32),
                              music * 0.8])
    lag = difference.find_lag(original, karaoke, rate)
    assert abs(lag - 1.25) < 0.02
    found, figures = difference.voice_by_difference(
        original, difference.shifted(karaoke, lag, rate, len(original)))
    error = np.sum((found - voice) ** 2) / np.sum(voice ** 2)
    before = np.sum((original - voice) ** 2) / np.sum(voice ** 2)
    assert error < 0.6 * before and isinstance(figures["kept_db"], float)


def test_what_was_heard_of_the_lyrics() -> None:
    assert difference.heard_share(["I love you", "baby"],
                                  ["i", "love", "baby"]) == 75.0
    assert difference.heard_share([], ["x"]) is None


def test_the_report_and_the_panel() -> None:
    from modules import experiments, queue_jobs

    assert "E.8" in [a.code for a in experiments.actions()]
    assert queue_jobs.handlers()[difference.JOB_KIND] is difference.run_round
    text = difference.report_text([
        ("Song", {"difference": {"heard": 80.0}, "demucs": {"heard": 70.0},
                  "lag_s": 0.5, "kept_db": -6.0}),
        ("Other", {"failed": "x"})])
    assert "| Song | 0.5 | -6.0 | 70.0 | 80.0 | |" in text
    assert "1" in text.splitlines()[-3]


def test_only_the_unsure_stretches_are_read_again(monkeypatch) -> None:
    S = video_lyrics.Sighting
    sightings = [S(1.0, "sure", (0, 0, 9, 9), 0.99),
                 S(5.0, "unsure", (0, 0, 9, 9), 0.5),
                 S(5.5, "unsure too", (0, 0, 9, 9), 0.6),
                 S(9.0, "sure", (0, 0, 9, 9), 0.95)]
    windows = video_lyrics.unsure_windows(sightings)
    assert len(windows) == 1 and windows[0][0] < 5.0 < 5.5 < windows[0][1]
    asked = []

    def frames(path, start, length, fps, size, crop=None):
        asked.append((start, length))
        return [(5.0, np.zeros((4, 4)))]

    monkeypatch.setattr(video_lyrics, "read_frames", frames)

    def ocr(picture):
        return [video_lyrics.Reading("better", (0, 0, 9, 9), 0.97)]

    again = video_lyrics.sight_again("v.mp4", sightings, ocr, (640, 360))
    assert len(asked) == 1                       # one stretch, not the video
    assert [s.text for s in again] == ["sure", "better", "sure"]


def test_measure_again_looks_again_in_k1() -> None:
    from modules import karafun_check, video_trial

    assert 'payload["again"] = again' in inspect.getsource(karafun_check.run)
    assert "again=again" in inspect.getsource(video_trial.run_round)


def test_a_hand_link_with_a_gap_keeps_the_order(qapp) -> None:
    from modules.coupling_editor import CouplingCanvas

    words = [{"index": 0, "text": "w0", "line": 0,
              "transcript_indices": [0, 1, 3], "found": None, "sim": 0.0,
              "pinned": True, "status": "coupled"},
             {"index": 1, "text": "w1", "line": 0,
              "transcript_indices": [4], "found": None, "sim": 0.0,
              "pinned": False, "status": "coupled"}]
    canvas = CouplingCanvas(["a", "b", "c", "d", "e"], words,
                            lambda *_a: None)
    assert canvas._top_col == [0, 1, 2, 3, 4]
