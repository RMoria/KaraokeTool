"""v1.0.112: a new test first on two songs; the row of blocks divides its
own width; silent claims go back also while a test still feeds; a round
for one lane that hung once is taken again, one for a lane gone a day
fails; a test stopped by the closing window is paused; K.2 gone; the
best of several separations (and the voice by difference) per song;
1.5.21 per step; E.6 chooses; E.7's video text only the sung lines."""
import inspect
import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from modules import work_queue


# -- the trial on two songs ---------------------------------------------------

def _jobs():
    return [{"id": f"j{n}", "kind": "k", "label": f"#1 S{n // 2}",
             "payload": {"song": f"S{n // 2}"}} for n in range(8)]


def test_a_new_test_tries_two_songs_first() -> None:
    trial = work_queue.Trial(_jobs())
    assert [job["id"] for job in trial.first] == ["j0", "j1", "j2", "j3"]
    assert len(trial.rest) == 4
    seen = []
    answer = trial.wrap(seen.append)
    assert trial.feed() == []           # the trial is still out
    for job in trial.first:
        answer({"job": job, "result": {"x": 1}})
    assert len(seen) == 4
    assert [job["id"] for job in trial.feed()] == ["j4", "j5", "j6", "j7"]
    assert trial.feed() is None


def test_a_fault_in_the_trial_skips_the_rest() -> None:
    trial = work_queue.Trial(_jobs())
    answer = trial.wrap(lambda found: None)
    answer({"job": trial.first[0], "result": {"failed": "boom"}})
    for job in trial.first[1:]:
        answer({"job": job, "result": {"x": 1}})
    assert trial.feed() is None and trial.faults


def test_only_a_test_without_history_is_new(monkeypatch) -> None:
    from modules import test_history

    monkeypatch.setattr(test_history, "durations",
                        lambda code: [("1", 5.0)] if code == "OLD" else [])
    assert work_queue.is_new_test("NEW")
    assert not work_queue.is_new_test("OLD")
    assert not work_queue.is_new_test("")
    source = inspect.getsource(work_queue.run_jobs)
    assert "Trial(" in source and "StoppedEarly" in source


# -- the row of blocks ---------------------------------------------------------

def test_the_row_never_runs_out_of_the_window() -> None:
    from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

    from modules.chip_row import add_chip, make_row, share

    assert share([300, 300, 20], 400) == [190, 190, 20]
    app = QApplication.instance() or QApplication([])
    window = QWidget()
    outer = QVBoxLayout(window)
    row, layout = make_row()
    outer.addWidget(row)
    chips = [add_chip(layout) for _ in range(7)]
    for number, chip in enumerate(chips):
        chip.set_chip(f"{number} MiniPC3-cpu  #99 a long name of a video.mp4"
                      "  since 00:09, done 00:14", "tip")
    window.resize(600, 100)
    window.show()
    app.processEvents()
    assert all(chip.geometry().right() <= row.width() for chip in chips)
    assert not layout.more.isVisible()
    window.resize(300, 100)
    app.processEvents()
    assert layout.more.isVisible() and layout.more.text().startswith("+")
    assert layout.more.geometry().right() <= row.width()
    hidden = int(layout.more.text()[1:])
    assert sum(1 for chip in chips if chip.width() == 0) == hidden
    assert chips[-1].full_text() in layout.more.toolTip()
    assert row.minimumSizeHint().width() <= 0 or \
        layout.minimumSize().width() == 0
    window.close()


# -- the queue ------------------------------------------------------------------

def test_a_claim_silent_on_disk_goes_back(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    claim = queue.claimed / "a.json"
    claim.write_text(json.dumps({"id": "a", "kind": "k"}))
    old = time.time() - work_queue.STALE_S - 60
    os.utime(claim, (old, old))
    done = queue.claimed / "b.json"
    done.write_text(json.dumps({"id": "b", "kind": "k"}))
    os.utime(done, (old, old))
    (queue.done / "b.json").write_text("{}")
    seen: dict = {}
    queue.requeue_stale(seen)          # v1.0.117: noted at the first look
    assert queue.requeue_stale(seen) == ["a"]
    assert (queue.jobs / "a.json").exists()
    assert (queue.claimed / "b.json").exists()      # answered: not again


def test_a_round_for_a_lane_gone_a_day_fails(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    work_queue._write_json(queue.jobs / "p.json", {
        "id": "p", "kind": "k", "for": "Pav-extra1", "label": "x"})
    work_queue._write_json(queue.jobs / "q.json", {
        "id": "q", "kind": "k", "for": "MiniPC3-cpu", "label": "y"})
    work_queue._write_json(queue.workers / "Pav-extra1.json", {})
    work_queue._write_json(queue.workers / "MiniPC3-cpu.json", {})
    old = time.time() - work_queue.PINNED_SILENT_S - 60
    os.utime(queue.workers / "Pav-extra1.json", (old, old))
    assert queue.fail_orphaned_pinned() == ["p"]
    found = json.loads((queue.done / "p.json").read_text())
    assert "Pav-extra1" in found["result"]["failed"]
    assert (queue.jobs / "q.json").exists()
    # looked at once per PINNED_LOOK_S
    assert queue.fail_orphaned_pinned() == []


def test_a_round_for_one_computer_is_taken_again_after_a_hang() -> None:
    source = inspect.getsource(work_queue)
    assert 'if answer.get("too_long") and not job.get("for"):' in source


def test_a_closing_window_pauses_the_test() -> None:
    from modules import gui

    source = inspect.getsource(gui.MainWindow)
    assert "raise _paused.Paused() from exc" in source


# -- K.2 gone --------------------------------------------------------------------

def test_k2_is_gone_and_the_download_has_the_channels() -> None:
    root = Path(__file__).resolve().parents[1]
    assert not (root / "private" / "karafun_links").exists()
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    from private import karafun_download as kd

    assert kd.norm("Joe Dassin (live)") == " joe dassin "
    pages = iter([
        json.dumps({"items": [{"contentDetails": {"relatedPlaylists": {
            "uploads": "U"}}}]}),
        json.dumps({"items": [{"snippet": {"title": "A - B | Karaoke",
                                           "resourceId": {"videoId": "v1"}}}]
                    })])
    found, units = kd.fetch_videos("key", ["@karafunnl"],
                                   get=lambda url: next(pages))
    assert found == [{"id": "v1", "title": "A - B | Karaoke",
                      "channel": "@karafunnl"}] and units == 2
    assert "karafun_links" not in (root / "private" / "karafun_download"
                                   / "plugin.json").read_text()


# -- the best separation ----------------------------------------------------------

def test_the_best_voice_and_music_are_chosen() -> None:
    from modules import best_separation as bs

    voice, music = bs.choose(
        {"music_clean": 70.0, "demucs": 75.0, "difference": 80.5},
        {"music_clean": 12.0, "demucs_music_clean": 9.5, "demucs": 20.0})
    assert (voice, music) == ("difference", "demucs_music_clean")
    # no scores: the order of WAY_NAMES
    assert bs.choose({"demucs": None, "music_clean": None},
                     {"demucs": None, "music_clean": None}) == \
        ("music_clean", "music_clean")
    assert bs.lyric_words(["oh", "Hello", "zzz"], ["hello there oh"]) == 2


def test_best_is_a_way_with_a_fallback_and_the_profiles_use_it() -> None:
    from modules import pipeline, profiles, separation

    assert "best" in separation.METHODS
    assert separation.FALLBACK["best"] == "music_clean"
    assert separation.way_for("best") == separation.BLENDS["music_clean"]
    assert profiles.PROFILES["high"]["separation"] == "best"
    assert profiles.PROFILES["normal"]["separation"] == "best"
    assert profiles.PROFILES["quick"]["separation"] == "standard"
    assert "best_separation.separate(" in inspect.getsource(
        pipeline._separate)


def test_the_choice_is_kept_and_used_again(tmp_path) -> None:
    from modules import best_separation as bs

    folder = tmp_path / bs.folder_name("original")
    folder.mkdir()
    (folder / "vocals.wav").write_bytes(b"v")
    (folder / "no_vocals.wav").write_bytes(b"m")
    (folder / bs.CHOICE).write_text(json.dumps({"checksum": "abc"}))
    assert bs.kept(folder, "abc")["vocals"].name == "vocals.wav"
    assert bs.kept(folder, "other") is None


def test_the_trio_is_no_way_any_more() -> None:
    from modules import separation_trial as st

    # v1.0.133: it crashed too often
    assert "roformer_karaoke_trio" not in {way.key for way in st.WAYS}
    assert all(not need.startswith("ram") for way in st.WAYS
               for need in st.needs_of(way))


# -- 1.5.21, E.6, E.7 -------------------------------------------------------------

def test_steps_can_be_left_out() -> None:
    from modules import text_check

    lyrics = ["ik hou van jou"]
    words = ["ikhou", "van", "jou"]
    split = text_check.correct_words(words, lyrics)
    kept = text_check.correct_words(words, lyrics,
                                    off=set(text_check.STEPS))
    assert [w for g in split for w in g[2]][:2] == ["ik", "hou"]
    assert [w for g in kept for w in g[2]] == words


def test_e6_lets_the_program_choose(monkeypatch) -> None:
    from modules import self_score
    from modules import video_on_original as vo

    project = SimpleNamespace(paths=SimpleNamespace(output_dir="p"))
    monkeypatch.setattr(vo, "_SIGNALS", {})
    monkeypatch.setattr(self_score, "signals",
                        lambda p: ([], [1.0, 5.0], None))
    chosen, scores = vo.choose_timing(project, {0: 3.0, 1: 7.0},
                                      {0: 1.0, 1: 5.0})
    assert chosen == "video" and scores["video"] > scores["program"]
    assert vo.choose_timing(project, {0: 1.0}, {0: 9.0})[0] == "program"


def test_e7_takes_only_the_sung_lines_of_a_video() -> None:
    from modules import video_on_original as vo

    line = lambda text, kind: SimpleNamespace(text=text, kind=kind)  # noqa
    lines = [line("Dancing Queen", "line"), line("you can dance", "line"),
             line("you can dance", "front"), line("you can dance", "front"),
             line("you can jive", "front"),
             line("Music and lyrics by X", "front")]
    assert vo.sung_text(lines) == ["you can dance", "you can jive"]
