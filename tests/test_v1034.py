"""v1.0.34: the laptop in the check of the helpers, no temperature rules,
and experiment E.1 - the video reader against the JamendoLyrics hand
timing, in a place of its own."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from modules import video_experiment as vx
from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]

HAND = [
    {"index": 0, "text": "one two three", "block": 0, "syllables": [
        {"text": "one", "start": 1.0, "end": 1.4},
        {"text": " two", "start": 1.5, "end": 1.9},
        {"text": " three", "start": 2.0, "end": 2.6}]},
    {"index": 1, "text": "four five", "block": 1, "syllables": [
        {"text": "four", "start": 3.0, "end": 3.4},
        {"text": " five", "start": 3.5, "end": 4.0}]},
]


# -- the look of a video --------------------------------------------------------------

def test_contrast_follows_wcag() -> None:
    assert vx.contrast((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0)
    assert vx.contrast((10, 10, 10), (10, 10, 10)) == pytest.approx(1.0)


def test_an_unreadable_look_is_never_used() -> None:
    black = {"background": (0, 0, 0), "before": (5, 5, 5),
             "vocal": (250, 250, 250), "after": (200, 200, 200)}
    assert not vx.readable(black)
    alike = {"background": (0, 0, 0), "before": (250, 250, 250),
             "vocal": (240, 240, 240), "after": (200, 200, 200)}
    assert not vx.readable(alike), "sung must differ from still to sing"


def test_every_song_gets_its_own_readable_look_and_keeps_it() -> None:
    fonts = [Path("A.ttf"), Path("B.ttf"), Path("C.ttf")]
    looks = [vx.style_for(f"song{n}", fonts) for n in range(40)]
    assert all(vx.readable(look) for look in looks)
    assert vx.style_for("song3", fonts) == looks[3], "the same each time"
    assert len({look["id"] for look in looks}) == 40
    assert len({look["font"] for look in looks}) > 1
    assert {(look["width"], look["height"]) for look in looks} <= \
        set(vx.SIZES)


def test_the_fonts_are_the_programs_own() -> None:
    assert vx.fonts() and all(path.suffix == ".ttf" for path in vx.fonts())


# -- the hand timing and the comparison -------------------------------------------------

def test_the_hand_timing_becomes_lines_of_the_program() -> None:
    lines = vx.timed_lines(HAND)
    assert len(lines) == 2
    assert lines[0].syllables[1].text == " two"
    assert lines[1].start == pytest.approx(3.0)


def _read(shift: float = 0.0, words: bool = True) -> dict:
    lines = []
    for line in HAND:
        pieces = [{"text": p["text"].strip(), "start": p["start"] + shift,
                   "end": p["end"] + shift} for p in line["syllables"]]
        lines.append({"text": line["text"], "appear": 0.0, "vanish": 9.0,
                      "kind": "front" if words else "line",
                      "words": pieces if words else []})
    return {"path": "v.mp4", "duration": 9.0, "lines": lines}


def test_a_reading_on_time_scores_full() -> None:
    got = vx.compare(_read(), HAND)
    assert got["lines_found"] == 2 and got["words_paired"] == 5
    assert got["median_error"] == 0.0 and got["on_time"] == 1.0


def test_a_late_reading_shows_its_error() -> None:
    got = vx.compare(_read(shift=0.5), HAND)
    assert got["median_error"] == pytest.approx(0.5)
    assert got["on_time"] == 0.0


def test_lines_without_word_times_are_found_but_not_timed() -> None:
    got = vx.compare(_read(words=False), HAND)
    assert got["lines_found"] == 2 and got["words_paired"] == 0
    assert got["median_error"] is None


def test_noise_is_not_paired() -> None:
    read = _read()
    read["lines"].append({"text": "www.karaoke.example", "words": []})
    assert vx.compare(read, HAND)["lines_found"] == 2


# -- the experiment through the queue ------------------------------------------------------

def _context(tmp_path: Path):
    from tests.test_v0149 import _project

    return _project(tmp_path / "Tools" / "KaraokeTool", "One")


def _songs(queue) -> list[dict]:
    from modules import jamendo_trial

    folder = jamendo_trial.data_dir(queue) / "songs" / "Song_A"
    folder.mkdir(parents=True)
    (folder / "hand.json").write_text(json.dumps(HAND), encoding="utf-8")
    (folder / "original.mp3").write_bytes(b"x")
    return [{"name": "Song_A", "language": "en",
             "folder": "songs/Song_A"}]


def test_the_video_is_made_first_and_read_after_it(tmp_path, monkeypatch):
    from modules import jamendo_trial, separation_trial, video_trial

    context = _context(tmp_path)
    queue = wq.queue_for(context).ensure()
    monkeypatch.setattr(jamendo_trial, "prepare",
                        lambda q, report=None: _songs(q))
    monkeypatch.setattr(separation_trial, "local_capabilities",
                        lambda: {"ffmpeg", "processor", "ocr"})
    asked = {}

    def fake_run_jobs(q, jobs, version, handlers, on_answer, cancelled,
                      **kw):
        asked["jobs"], asked["test"] = jobs, kw.get("test")
        read = [job for job in jobs if job["kind"] == video_trial.JOB_KIND]
        on_answer({"job": read[0], "worker": "helper1",
                   "result": {"read": _read()}})

    monkeypatch.setattr(wq, "run_jobs", fake_run_jobs)
    text = vx.run(context, lambda *a: None, lambda: False)
    render, read = asked["jobs"]
    assert render["kind"] == vx.RENDER_KIND and asked["test"] == vx.CODE
    assert read["after"] == [render["id"]]
    assert "processor" in render["needs"] and "ocr" in read["needs"]
    assert "Song_A__" in text
    # kept: the next time nothing is done again
    asked.clear()
    vx.run(context, lambda *a: None, lambda: False)
    assert "jobs" not in asked
    stored = json.loads((vx.data_dir(queue) / "results.json").read_text())
    (entry,) = stored.values()
    assert entry["on_time"] == 1.0 and entry["style"]["song"] == "Song_A"


def test_a_video_that_is_there_is_only_read(tmp_path, monkeypatch) -> None:
    from modules import jamendo_trial, separation_trial

    context = _context(tmp_path)
    queue = wq.queue_for(context).ensure()
    monkeypatch.setattr(jamendo_trial, "prepare",
                        lambda q, report=None: _songs(q))
    monkeypatch.setattr(separation_trial, "local_capabilities",
                        lambda: {"ffmpeg", "processor", "ocr"})
    style = vx.style_for("Song_A")
    made = vx.data_dir(queue) / "videos" / vx.video_name("Song_A", style)
    made.parent.mkdir(parents=True)
    made.write_bytes(b"video")
    asked = {}
    monkeypatch.setattr(wq, "run_jobs", lambda q, jobs, *a, **k:
                        asked.setdefault("jobs", jobs))
    vx.run(context, lambda *a: None, lambda: False)
    (read,) = asked["jobs"]
    assert read["after"] == []


def test_helpers_know_how_to_make_the_videos() -> None:
    from modules import queue_jobs

    assert queue_jobs.handlers()[vx.RENDER_KIND] is vx.render_round


needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None,
                                  reason="ffmpeg is not installed here")


@needs_ffmpeg
def test_a_video_is_made_in_its_look(tmp_path: Path) -> None:
    queue = wq.Queue(tmp_path / "helper" / "kt_work").ensure()
    song = tmp_path / "helper" / "kt_data" / "song"
    song.mkdir(parents=True)
    (song / "hand.json").write_text(json.dumps(HAND), encoding="utf-8")
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=5", str(song /
                                                         "original.mp3")],
                   check=True)
    style = dict(vx.style_for("x"), width=320, height=180, intro=False,
                 moving="none")
    job = {"id": "r1", "payload": {"song": "../kt_data/song",
                                   "video": "../kt_data/out/x.mp4",
                                   "style": style, "title": "x"}}
    answer = vx.render_round(job, queue, lambda: False)
    made = tmp_path / "helper" / "kt_data" / "out" / "x.mp4"
    assert answer.get("made") and made.stat().st_size > 0
    frame = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", "0.2", "-i", str(made),
         "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True).stdout
    corner = tuple(frame[:3])
    assert all(abs(a - b) <= 12 for a, b in zip(corner, style["background"]))
    again = vx.render_round(job, queue, lambda: False)
    assert again.get("kept"), "a video that is there is not made again"


def test_the_report_groups_by_font_and_background() -> None:
    results = {
        "a__1.mp4": {"style": {"font": "A.ttf", "background": (250, 250, 250),
                               "width": 960, "height": 540},
                     "kind": "front", "lines_found": 2, "hand_lines": 2,
                     "words_paired": 5, "hand_words": 5,
                     "median_error": 0.1, "on_time": 0.9},
        "b__2.mp4": {"style": {"font": "B.ttf"}, "failed": "no picture"}}
    text = vx.report_text(results)
    assert "a__1.mp4" in text and "A.ttf" in text and "90%" in text
    assert "no picture" in text


# -- the place of the experiment ---------------------------------------------------------

def test_the_experiment_stands_apart_from_the_tests() -> None:
    from modules import experiments, test_panel

    codes = [action.code for action in experiments.actions()]
    assert codes[0] == vx.CODE and len(codes) == len(set(codes))
    assert vx.CODE not in [a.code for a in test_panel.visible_actions()]
    assert vx.CODE in [a.code for a in test_panel.runnable_actions()]
    assert all(action.on_request for action in experiments.actions())


@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_the_panel_shows_the_experiment_in_its_own_box(qapp) -> None:
    from modules import test_panel

    panel = test_panel.TestPanel()
    assert len(panel._experiment_ticks) >= 1
    assert not any(tick.isChecked() for tick in panel._experiment_ticks)
    panel._toggle_all()
    assert not panel._experiment_ticks[0].isChecked(), "not with all"
    panel._experiment_ticks[0].setChecked(True)
    assert vx.CODE in [action.code for action in panel.chosen()]
    panel.close()


# -- the check of the helpers, and no heat rules ------------------------------------------

def test_the_check_runs_its_card_tasks_without_waiting_to_cool() -> None:
    from modules import diagnose

    assert not hasattr(diagnose, "COOL_TO_C") and not hasattr(diagnose,
                                                              "_cool")
    from modules.translations import TRANSLATIONS

    for table in TRANSLATIONS.values():
        assert table["check_profile_cols"].count("|") == 7


def test_no_lane_watches_the_temperature() -> None:
    import inspect

    assert "heat" not in inspect.signature(wq.work).parameters
    assert not (ROOT / "modules" / "heat_guard.py").exists()


def test_the_mixed_lane_says_that_the_check_tests_the_card_itself() -> None:
    import sys

    sys.path.insert(0, str(ROOT))
    from tools import helper

    said = []
    wrapped = helper.mixed_handlers({"k": lambda job, q, stop: {}}, {}, {},
                                    lambda key, values: said.append(key))
    wrapped["k"]({"own_heat": True, "needs": []}, None, lambda: False)
    wrapped["k"]({"needs": ["demucs"]}, None, lambda: False)
    assert said == ["helper_tests_card", "helper_on_card"]
