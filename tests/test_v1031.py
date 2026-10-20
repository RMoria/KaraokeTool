"""v1.0.31: switches for a helper with little room, the videos through the
work queue, the laptop always taking part."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def qapp():
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


# -- helper switches ----------------------------------------------------------

def test_free_space_check_exits_by_the_room_there_is(tmp_path: Path) -> None:
    def run(gb: str) -> int:
        return subprocess.run(
            [sys.executable, str(ROOT / "tools" / "setup_check.py"),
             "--free-gb", str(tmp_path), gb], capture_output=True).returncode
    assert run("0.001") == 0
    assert run("99999999") == 1


def test_a_switch_off_takes_the_roformer_environment_away(
        tmp_path: Path) -> None:
    from modules import helper_options as ho

    for folder in ("venv_separator/Scripts", "models/audio_separator"):
        (tmp_path / "app" / folder).mkdir(parents=True)
        (tmp_path / "app" / folder / "x.bin").write_bytes(b"x")
    assert ho.is_on(tmp_path, "roformer")
    text = ho.set_on(tmp_path, "roformer", False)
    assert text and not ho.is_on(tmp_path, "roformer")
    assert (tmp_path / "no_roformer.txt").exists()
    assert not (tmp_path / "app" / "venv_separator").exists()
    assert not (tmp_path / "app" / "models" / "audio_separator").exists()
    assert not ho.reinstall_waiting(tmp_path)


def test_a_switch_on_leaves_the_installation_to_the_next_start(
        tmp_path: Path) -> None:
    from modules import helper_options as ho

    (tmp_path / "no_roformer.txt").write_text("1")
    ho.set_on(tmp_path, "roformer", True)
    assert ho.is_on(tmp_path, "roformer")
    assert ho.reinstall_waiting(tmp_path)


def test_the_text_reader_is_taken_out_with_pip(tmp_path: Path,
                                               monkeypatch) -> None:
    from modules import helper_options as ho

    asked = []

    class Done:
        returncode = 0

    monkeypatch.setattr(ho.proc, "run",
                        lambda cmd, **kw: asked.append(cmd) or Done())
    ho.set_on(tmp_path, "ocr", False)
    assert (tmp_path / "no_ocr.txt").exists()
    assert asked and asked[0][-3:] == ["uninstall", "-y", ho.OCR_PACKAGE]


def test_what_stays_in_use_is_left_to_the_installer(tmp_path: Path,
                                                    monkeypatch) -> None:
    from modules import helper_options as ho

    class Failed:
        returncode = 1

    monkeypatch.setattr(ho.proc, "run", lambda cmd, **kw: Failed())
    ho.set_on(tmp_path, "ocr", False)
    assert ho.reinstall_waiting(tmp_path)


def test_a_waiting_reinstall_counts_as_an_update(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT))
    from tools import helper
    from modules import helper_options as ho

    assert not helper.update_waiting(str(tmp_path / "nowhere"), tmp_path)
    (tmp_path / ho.REINSTALL_FLAG).write_text("1")
    assert helper.update_waiting(str(tmp_path / "nowhere"), tmp_path)


def test_the_installer_removes_the_flag_and_keeps_its_form() -> None:
    raw = (ROOT / "helper" / "install_helper.bat").read_bytes()
    assert b"reinstall.flag" in raw and b"\r\n" in raw
    assert b"\n" not in raw.replace(b"\r\n", b"")
    raw.decode("cp1252")
    assert b"no_ocr.txt" in raw and b"no_roformer.txt" in raw


def test_the_window_has_a_box_per_part(qapp, tmp_path: Path) -> None:
    import queue as queue_module

    from modules import helper_options as ho
    from modules import helper_window

    changes = []

    class Options:
        keys = tuple(ho.MARKERS)

        @staticmethod
        def is_on(key):
            return key != "ocr"

        @staticmethod
        def change(key, on):
            changes.append((key, on))
            return "done"

    lines: queue_module.Queue = queue_module.Queue()
    window = helper_window.HelperWindow(
        "t", [], lambda lane: None, lines, lambda on: None, lambda: None,
        lambda: False, options=Options)
    assert window._boxes["roformer"].isChecked()
    assert not window._boxes["ocr"].isChecked()
    window._boxes["roformer"].setChecked(False)
    assert not window._boxes["roformer"].isEnabled()
    import time

    for _ in range(100):
        if changes:
            break
        time.sleep(0.02)
    assert changes == [("roformer", False)]
    time.sleep(0.1)
    window._tick()
    assert window._boxes["roformer"].isEnabled()
    assert "done" in window._log.toPlainText()
    window.close_quietly()


def test_the_helper_keeps_roformer_and_reader_off_by_their_markers() -> None:
    from modules import helper_options as ho
    sys.path.insert(0, str(ROOT))
    from tools import helper

    assert helper.NO_ROFORMER == ho.MARKERS["roformer"]
    assert helper.NO_OCR == ho.MARKERS["ocr"]


# -- videos through the work queue ---------------------------------------------

def test_a_reading_survives_the_trip_as_plain_data() -> None:
    from modules import video_lyrics as vl

    read = vl.VideoLyrics("v.mp4", 30.0, [
        vl.LyricLine("Sing a song", 1.0, 4.0, "front",
                     [vl.WordTime("Sing", 1.0, 1.2),
                      vl.WordTime("a", 1.3, 1.5)], box=(1, 2, 30, 40)),
        vl.LyricLine("Maak tijd", 5.0, 7.0, "line")])
    again = vl.VideoLyrics.from_dict(read.as_dict())
    assert again.as_dict() == read.as_dict()
    assert again.kind == read.kind


def test_the_video_kind_is_taken_by_helpers_and_needs_the_reader() -> None:
    from modules import queue_jobs, video_trial

    assert queue_jobs.handlers()[video_trial.JOB_KIND] \
        is video_trial.run_round


def test_the_reader_is_a_capability_of_this_computer(monkeypatch) -> None:
    from modules import separation_trial, video_lyrics

    monkeypatch.setattr(video_lyrics, "ocr_available", lambda: True)
    assert "ocr" in separation_trial.local_capabilities()
    monkeypatch.setattr(video_lyrics, "ocr_available", lambda: False)
    assert "ocr" not in separation_trial.local_capabilities()


def test_a_video_round_reads_the_fetched_copy_and_answers_plain_data(
        tmp_path: Path, monkeypatch) -> None:
    from modules import video_lyrics as vl
    from modules import video_trial as vt
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "helper" / "kt_work")
    clip = tmp_path / "helper" / "kt_data" / "video" / "clips" / "a.mp4"
    clip.parent.mkdir(parents=True)
    clip.write_bytes(b"x")
    seen = {}

    def fake(path, ocr=None, **kw):
        seen["path"], seen["name"] = Path(path), kw.get("cache_name")
        # v1.0.36: what was measured is kept, and judged from there
        import numpy as np

        track = vl.Track("a b", (0, 0, 50, 20), np.arange(30) / 10.0,
                         np.ones(30, np.float32),
                         np.zeros((30, 50), np.uint8),
                         np.full(50, 3, np.int16), 15)
        vl.save_tracks(kw["tracks"], [track], 9.0)
        return vl.VideoLyrics("a.mp4", 9.0)

    monkeypatch.setattr(vl, "read_video", fake)
    job = {"id": "j1", "payload": {
        "video": "../kt_data/video/clips/a.mp4", "name": "Real name.mp4"}}
    answer = vt.run_round(job, queue, lambda: False)
    assert seen["path"].resolve() == clip.resolve()
    assert seen["name"] == "Real name.mp4"
    assert answer["read"]["lines"][0]["text"] == "a b"

    def broken(*a, **k):
        raise vl.VideoLyricsError("no picture")

    monkeypatch.setattr(vl, "read_video", broken)
    job["payload"]["name"] = "Other name.mp4"
    assert vt.run_round(job, queue, lambda: False) == {
        "failed": "no picture"}


def test_the_sightings_cache_can_be_named_by_the_real_video(
        tmp_path: Path) -> None:
    from modules import video_lyrics as vl

    clip = tmp_path / "0_copy.mp4"
    clip.write_bytes(b"x")
    a = vl._cache_file(tmp_path, clip, "Real name.mp4")
    clip.write_bytes(b"much longer")
    assert vl._cache_file(tmp_path, clip, "Real name.mp4") == a


def test_action_1_5_21_is_on_the_panel_and_explained() -> None:
    from modules import test_panel
    from modules.translations import t

    action = [a for a in test_panel.ACTIONS if a.code == "1.5.21"][0]
    assert action.on_request and not action.done
    assert action.function is test_panel.video_read_trial
    assert t(action.name_key) != action.name_key
    assert t(action.explanation_key) != action.explanation_key


def test_the_trial_stops_kindly_without_videos_or_reader(
        tmp_path: Path) -> None:
    from modules import video_trial as vt
    from modules import filesystem

    class Ctx:
        paths = filesystem.ProjectPaths(root=tmp_path)

    text = vt.run(Ctx, lambda *a: None, lambda: False)
    assert "karaokevideo" in text


# -- the end time ---------------------------------------------------------------

def _queue_with(tmp_path: Path, jobs: list[dict], version="9"):
    import json

    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "q").ensure()
    for number, job in enumerate(jobs):
        job = dict(job, version=version)
        (queue.jobs / f"{job['id']}.json").write_text(json.dumps(job))
    queue.note_speed("w1", "c", 100.0)
    return queue


def _one_worker(queue, monkeypatch) -> None:
    monkeypatch.setattr(queue, "active_workers", lambda: [
        {"worker": "w1", "state": "waiting", "lanes": 2, "can": ["x"]}])


def test_rounds_that_come_after_others_add_up_in_the_end_time(
        tmp_path: Path, monkeypatch) -> None:
    from modules import work_queue

    plain = [{"id": "a", "class": "c", "needs": []},
             {"id": "b", "class": "c", "needs": []}]
    chained = [{"id": "a", "class": "c", "needs": []},
               {"id": "b", "class": "c", "needs": [], "after": ["a"]}]
    first = _queue_with(tmp_path / "1", plain)
    _one_worker(first, monkeypatch)
    side_by_side = work_queue.forecast(first, "9")["seconds"]
    second = _queue_with(tmp_path / "2", chained)
    _one_worker(second, monkeypatch)
    one_after_the_other = work_queue.forecast(second, "9")["seconds"]
    assert side_by_side == pytest.approx(100.0)
    assert one_after_the_other == pytest.approx(200.0)


def test_a_circle_of_afters_does_not_hang_the_forecast(
        tmp_path: Path, monkeypatch) -> None:
    from modules import work_queue

    queue = _queue_with(tmp_path, [
        {"id": "a", "class": "c", "needs": [], "after": ["b"]},
        {"id": "b", "class": "c", "needs": [], "after": ["a"]}])
    _one_worker(queue, monkeypatch)
    assert work_queue.forecast(queue, "9")["seconds"] is not None


def test_the_speed_index_tells_how_slow_a_computer_is() -> None:
    from modules import work_queue

    speeds = {"slow": {"sep": [200.0, 1], "asr": [60.0, 1]},
              "fast": {"sep": [100.0, 1], "asr": [30.0, 1],
                       "ocr": [10.0, 1]}}
    assert work_queue.speed_index(speeds, "slow") == pytest.approx(2.0)
    assert work_queue.speed_index(speeds, "fast") == pytest.approx(0.5)
    assert work_queue.speed_index({"x": {"a": [1.0, 1]}}, "x") is None
    # a class the slow one never did: the fast one's time times 2
    assert work_queue.estimate(speeds, "slow", "ocr") == pytest.approx(20.0)
