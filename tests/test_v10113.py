"""v1.0.113: a stop from afar stops every test and none resumes; the row
of blocks no longer divides its width again and again; extra lanes only
for rounds the computer may take; no rounds for extra lanes in 1.5.23;
a shut-out ends after some hours; K.1 hands out the unknown videos first;
E.10 with Dutch songs and EDE; a disc without lyrics looks further; a
KaraFun word without a time gets one."""
import inspect
import json
import os
import time

import pytest

from modules import extra_lanes, video_check, work_queue



@pytest.fixture(autouse=True)
def _one_fault_shuts_out(monkeypatch):
    # v1.0.129: shut out after SHUT_OUT_AFTER faults; these tests are of
    # what a shut-out does, so one fault is enough here
    monkeypatch.setattr(work_queue.Queue, "SHUT_OUT_AFTER", 1)

def test_stop_all_is_asked_and_seen() -> None:
    work_queue.request_stop_all()
    assert work_queue.stopping_all()
    work_queue.clear_stop_all()
    assert not work_queue.stopping_all()
    from modules import gui

    source = inspect.getsource(gui.MainWindow)
    assert "work_queue.stopping_all()" in source
    assert "work_queue.clear_stop_all()" in source
    assert "work_queue.NO_RESUME" in source


def test_a_stop_from_afar_forgets_the_tests(tmp_path) -> None:
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    from types import SimpleNamespace

    from parts import remote_start

    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "tests_running.json").write_text('{"codes": ["K.1"]}')
    (tmp_path / "stop.json").write_text("{}")
    stopped = []
    window = SimpleNamespace(
        tests_busy=lambda: True, _stop_current=lambda: stopped.append(1),
        _context=SimpleNamespace(paths=SimpleNamespace(logs_dir=logs)))
    try:
        assert remote_start.stop_due(window, tmp_path)
        assert stopped and work_queue.stopping_all()
        assert not (logs / "tests_running.json").exists()
    finally:
        work_queue.clear_stop_all()


def test_the_row_divides_once_per_change() -> None:
    from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

    from modules import chip_row

    app = QApplication.instance() or QApplication([])
    window = QWidget()
    outer = QVBoxLayout(window)
    row, layout = chip_row.make_row()
    outer.addWidget(row)
    chips = [chip_row.add_chip(layout) for _ in range(7)]
    for chip in chips:
        chip.set_chip("BarWin10-cpu  #99 a long name of a video.mp4  since",
                      "tip")
    window.resize(500, 100)
    window.show()
    app.processEvents()
    calls = []
    real = chip_row.ShareLayout.setGeometry

    def counted(self, rect):
        calls.append(1)
        return real(self, rect)

    chip_row.ShareLayout.setGeometry = counted
    try:
        chips[2].set_chip("MiniPC3-cpu  #99 another long name.mp4", "tip")
        app.processEvents()
        app.processEvents()
    finally:
        chip_row.ShareLayout.setGeometry = real
    assert len(calls) <= 2
    assert chips[0].text().endswith("…")
    window.close()


def test_extra_lanes_count_only_what_the_computer_may_take(tmp_path) -> None:
    jobs = tmp_path / "jobs"
    jobs.mkdir()
    workers = tmp_path / "workers"
    workers.mkdir()
    (workers / "Pav-mixed.json").write_text(json.dumps(
        {"can": ["ffmpeg", "ocr"]}))
    for name, job in {
            "a": {"class": "cdg:finish", "needs": ["ffmpeg"]},
            "b": {"class": "cdg:finish", "for": "MiniPC3-cpu"},
            "c": {"class": "cdg:finish", "for": "Pav-extra2"},
            "d": {"class": "cdg:finish", "needs": ["roformer"]},
            "e": {"class": "cdg:finish", "for": "Pav"}}.items():
        (jobs / f"{name}.json").write_text(json.dumps(dict(job, id=name)))
    accept = extra_lanes.taker(workers, "Pav")
    line = [json.loads(path.read_text()) for path in jobs.glob("*.json")]
    assert extra_lanes.light_waiting(line, {"cdg:finish"},
                                     accept=accept) == 2
    samples = [{"cpu": 10.0, "ram_mb": 1000, "ram_total_mb": 16000}] * 5
    assert extra_lanes.decide(samples, 2, 0, 8) == -1
    assert extra_lanes.decide(samples, 0, 0, 8) == 0


def test_no_rounds_for_extra_lanes(tmp_path) -> None:
    from modules import pc_compare

    assert "extra_lanes.is_extra(" in inspect.getsource(pc_compare.run)
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    work_queue._write_json(queue.jobs / "x.json", {
        "id": "x", "kind": "pc_compare_round", "class": "pc_compare_round",
        "for": "Pav-extra1", "label": "x"})
    work_queue._write_json(queue.workers / "Pav-extra1.json", {})
    assert queue.fail_orphaned_pinned() == ["x"]
    found = json.loads((queue.done / "x.json").read_text())
    assert "extra" in found["result"]["failed"]


def test_a_shut_out_ends_after_some_hours(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.exclude("r1", "Pav-mixed", "e10:murmel", "failed")
    job = {"run": "r1", "class": "e10:murmel", "kind": "murmel_round"}
    assert queue.is_excluded("Pav-extra1", job)
    path = next(queue.excluded_dir.glob("*.json"))
    record = json.loads(path.read_text())
    record["at"] = time.time() - work_queue.Queue.EXCLUDE_KEEP_S - 60
    path.write_text(json.dumps(record))
    queue._excluded_seen = None
    assert not queue.is_excluded("Pav-extra1", job)


def test_k1_hands_out_the_unknown_videos_first() -> None:
    source = inspect.getsource(video_check.run)
    assert "order = sorted(videos, key=lambda video: not unknown(video))" \
        in source


def test_a_word_without_a_time_gets_one() -> None:
    times = [(1.0, 1.5, False), None, None, (3.0, 3.4, False), None]
    out = video_check.fill_times(["aa", "b", "cccc", "dd", "ee"], times,
                                   0.5, 5.0)
    assert out[0] == times[0] and out[3] == times[3]
    assert out[1][0] == 1.5 and out[2][1] == pytest.approx(3.0, abs=0.01)
    assert out[1][2] and out[2][2] and out[4][2]
    assert out[1][1] < out[2][1]
    assert 3.4 <= out[4][0] < out[4][1] <= 5.0
    # nothing to go by: left as it was
    assert video_check.fill_times(["a"], [None], 0, 1) == [None]
    assert video_check.FINISH_VERSION >= "2"


def test_a_disc_without_lyrics_looks_further(monkeypatch) -> None:
    from modules import cdg_survey, lyrics_fetch

    asked = []

    class Found:
        lines = ["x"]

    def fetch(artist, title):
        asked.append((artist, title))
        return Found() if (artist, title) == ("Song", "Singer") else None

    monkeypatch.setattr(lyrics_fetch, "fetch_reference", fetch)
    assert cdg_survey.lyrics_for("Singer", "Song", {}, False) is not None
    assert asked == [("Singer", "Song"), ("Song", "Singer")]
    asked.clear()
    monkeypatch.setattr(lyrics_fetch, "search_by_text",
                        lambda text: [("Song", "Singer")])
    monkeypatch.setattr(cdg_survey, "exact_text", lambda song: "words")
    from modules import cdg_text

    # v1.0.120: a song found by text only when the disc fits it
    monkeypatch.setattr(cdg_text, "compare",
                        lambda song, lines, clean=False: {"match_share": 90})
    assert cdg_survey.lyrics_for("A", "B", {}, True) is not None


def test_e10_takes_dutch_songs_by_their_lyrics() -> None:
    from modules import murmel_trial as mt

    assert mt.DUTCH_SONGS <= 10
    truth = [{"word": w, "start": None}
             for w in mt.lyric_words("[refrein]\nIk hou van jou\n")]
    assert [w["word"] for w in truth] == ["ik", "hou", "van", "jou"]
    found = mt.measure(truth, [{"word": "ik", "start": 1.0},
                               {"word": "hou", "start": 1.2}])
    assert found["matched"] == 50.0 and found["within"] is None
