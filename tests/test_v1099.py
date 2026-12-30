"""v1.0.99: extra lanes on a helper while there is room, a forecast that
counts rounds still running, progress of the finishing steps, C.3 learns
only what is new, the right lyrics for film and collection names, the
lead of a disc in 1.5.27, discs without voice out of C.8, and E.9 held
against the original words."""
from __future__ import annotations

import inspect
import json

from modules import aligners, cdg_glyphs, cdg_survey, cdg_vocals
from modules import counterparts, extra_lanes, video_check, load_watch
from modules import lyrics_fetch, test_board, work_queue
from modules.translations import TRANSLATIONS


def _samples(cpu, used=4000, total=16000, n=5):
    return [{"cpu": cpu, "ram_mb": used, "ram_total_mb": total}] * n


def test_an_extra_lane_while_there_is_room() -> None:
    assert extra_lanes.decide(_samples(20), 0, 10, 8) == 1
    assert extra_lanes.decide(_samples(20), 0, 0, 8) == 0, "nothing waits"
    assert extra_lanes.decide(_samples(80), 0, 10, 8) == 0, "busy enough"
    assert extra_lanes.decide(_samples(95), 1, 10, 8) == -1
    assert extra_lanes.decide(_samples(20, used=15500), 1, 10, 8) == -1
    assert extra_lanes.decide(_samples(20), 4, 10, 8) == 0, "at most four"
    assert extra_lanes.decide(_samples(20), 1, 10, 2) == 0, "two cores"
    assert extra_lanes.decide(_samples(20, n=2), 0, 10, 8) == 0
    assert extra_lanes.is_extra("extra2") and not extra_lanes.is_extra("cpu")


def test_light_rounds_are_known_and_measured(tmp_path) -> None:
    assert "cdg:finish" in extra_lanes.light_classes()
    found = extra_lanes.light_classes([{"vid:read": {"samples": 50,
                                                     "cpu": 70.0},
                                        "tag": {"samples": 40, "cpu": 8.0},
                                        "few": {"samples": 3, "cpu": 1.0}}])
    assert "tag" in found and "vid:read" not in found and "few" not in found
    jobs = tmp_path / "jobs"
    jobs.mkdir()
    for number, cls in enumerate(["cdg:finish", "cdg:finish", "vid:read"]):
        (jobs / f"{number}.json").write_text(json.dumps({"class": cls}))
    line = [json.loads(path.read_text()) for path in jobs.glob("*.json")]
    assert extra_lanes.light_waiting(line, {"cdg:finish"}) == 2


def test_the_helper_starts_and_stops_extra_lanes() -> None:
    import tools.helper as helper

    source = inspect.getsource(helper._supervise)
    assert "helper_extra_lane_on" in source and "STOP_FLAG" in source
    assert "BELOW_NORMAL" in inspect.getsource(helper.serve)
    run = inspect.getsource(helper.run_lane)
    assert "light_from_logs" in run and "extra_lanes.STOP_FLAG" in run
    assert load_watch.LOG_EVERY_S == 600.0


def test_a_round_past_its_time_is_not_done_in_a_moment(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.publish({"id": work_queue.job_id("a"), "kind": "k", "class": "c",
                   "version": "1.0", "needs": [], "label": "a",
                   "payload": {}})
    queue.claim("Pav-cpu", "1.0")
    queue.status("Pav-cpu", "working", "cpu",
                 {"label": "a", "class": "c"}, left_s=0.0)
    found = work_queue.forecast(queue, "1.0")
    assert found["seconds"] is None or found["seconds"] >= \
        work_queue.OVERDUE_S


def test_a_finishing_step_shows_progress() -> None:
    test_board.clear()
    sent = []
    phase = test_board.Phase("K.1", "afronden", 4,
                             lambda *a: sent.append(a), log_every=2)
    phase.tick()
    phase.tick()
    entry = test_board.snapshot()[0]
    assert entry["state"] == "running" and entry["done"] == 2
    assert "2/4" in test_board.chip_text(entry)
    assert sent[-1][2:] == (2, 4)
    assert "test_board.Phase" in inspect.getsource(
        video_check.finish_on_helpers)
    test_board.clear()


def test_c3_learns_only_what_is_new() -> None:
    table = cdg_glyphs.Table()
    assert not table.fully_learned("a.cdg", "r", True, False)
    table.learned["a.cdg"] = "r|ocr"
    table.learned["a.cdg|near"] = "r"
    assert table.fully_learned("a.cdg", "r", True, False)
    assert not table.fully_learned("a.cdg", "r2", True, False)
    assert not table.fully_learned("a.cdg", "r", True, True), "intro"
    assert "fully_learned" in inspect.getsource(cdg_survey.learn)


def test_the_singer_in_brackets_is_asked() -> None:
    assert lyrics_fetch.performer("8 Mile (Eminem)") == "Eminem"
    assert lyrics_fetch.performer(
        "A Star is Born (2018 film) (Lady Gaga & Bradley Cooper)") == \
        "Lady Gaga & Bradley Cooper"
    assert lyrics_fetch.performer("Across The Universe (film)") == ""
    assert lyrics_fetch.performer("Adele (live)") == ""
    assert ("Across The Universe", "Let It Be") not in \
        lyrics_fetch.search_variants("Across The Universe (film)",
                                     "Let It Be")
    assert lyrics_fetch.search_variants("8 Mile (Eminem)",
                                        "Lose Yourself")[0] == \
        ("Eminem", "Lose Yourself")
    assert "_other_lyrics" in inspect.getsource(video_check.finish_one)


def test_the_lead_of_a_disc_in_the_counterparts() -> None:
    import numpy as np

    clock = np.array([0.0, 100.0])
    signed = counterparts.signed_errors([10, 20, 30, 40, 50, 60],
                                        [9.75, 19.75, 29.75, 39.75,
                                         49.75, 59.75], clock, clock)
    assert round(counterparts.disc_lead(signed), 2) == 0.25
    assert counterparts.disc_lead(signed[:3]) is None
    text = counterparts.report_text([{"project": "P", "disc": "d",
                                      "lead": 0.25}])
    header, line = text.splitlines()[4:6]
    assert header.count("|") == line.count("|")


def test_a_disc_without_voice_is_not_counted() -> None:
    rows = [{"song": "A - B", "heard": 5.0,
             "words": {"count": 3, "within": 0.0, "median": 2.0}}]
    text = cdg_vocals.report_text(rows)
    assert TRANSLATIONS["nl"]["cdg_vocals_no_voice"] in text
    assert cdg_vocals.MIN_HEARD == 15.0


def test_e9_holds_the_aligners_against_the_original_words() -> None:
    found = aligners.compare(
        [{"word": "a", "start": 1.0, "line": 0},
         {"word": "b", "start": 2.0, "line": 0},
         {"word": "c", "start": 3.0, "line": 1}], [1.5, 2.5, 3.5])
    assert found["within"] == 0.0 and found["within_shifted"] == 100.0
    assert found["shift"] == 0.5
    truth = aligners.disc_truth({"lines": [{"words": [
        {"text": "hi", "start": 1.0, "end": 1.2}]}]})
    assert truth[0]["syllables"][0]["start"] == 1.0
    source = inspect.getsource(aligners.run_round)
    assert "TRUTH_FILE" in source and "hand_original.json" in source
    assert "disc_folders" in inspect.getsource(aligners.run)
    assert "return_complex" in aligners.RUNNER


def test_the_useful_updates_and_the_ones_held_back() -> None:
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1]
            / "requirements.txt").read_text(encoding="utf-8")
    for line in ("librosa>=1.0,<2", "pillow>=13.0", "numpy>=2.5.4",
                 "ctranslate2>=4.8.4,<5"):
        assert line in text
    # PyAV 19 breaks faster-whisper; torch/torchaudio are not in the file
    # (torchaudio 2.9 removed the MMS forced aligner)
    assert "av>=11,<19" in text
    assert "torchaudio" not in text.replace("# ", "")


def test_k1_finishes_on_the_helpers_and_keeps_what_it_finished(
        tmp_path, monkeypatch) -> None:
    from modules import queue_jobs

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    monkeypatch.setattr(work_queue, "data_root",
                        lambda q: tmp_path / "store")
    read = {"lines": [{"text": "hello"}]}
    mark = video_check.fingerprint(read, "A", "B")
    assert mark != video_check.fingerprint(read, "A", "C")
    assert video_check.kept_finish(queue, "v.mp4", mark) is None
    sheet = tmp_path / "s.png"
    sheet.write_bytes(b"png")
    video_check.keep_finish(queue, "v.mp4", {"fingerprint": mark,
                                               "numbers": {"x": 1}}, [sheet])
    kept = video_check.kept_finish(queue, "v.mp4", mark)
    # v1.0.100: every page of the sheet is kept
    assert kept["numbers"] == {"x": 1} and kept["sheets"] == 1
    assert video_check.kept_finish(queue, "v.mp4", "other") is None
    assert queue_jobs.handlers()[video_check.FINISH_KIND] is \
        video_check.run_finish_round
    assert video_check.FINISH_CLASS in extra_lanes.LIGHT_DEFAULT
    source = inspect.getsource(video_check.run)
    assert "kept_finish" in source and "finish_on_helpers" in source


def test_a_finish_round_answers_per_video(tmp_path, monkeypatch) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.files / "r").mkdir(parents=True)
    (queue.files / "r" / "0.json").write_text(json.dumps({"lines": []}))
    monkeypatch.setattr(video_check, "finish_one",
                        lambda read, a, b, clip, sheet, *more, **named: {
                            "numbers": {"complete": "no"}, "lines": [],
                            "review": [], "pairs": [["a", "b"]]})
    job = {"id": "j1", "payload": {"videos": [{
        "key": "v.mp4", "artist": "A", "title": "B", "clip": "",
        "read": "files/r/0.json"}]}}
    found = video_check.run_finish_round(job, queue, None)
    assert found["done"] == [0]
    answer = json.loads((queue.out_dir("j1") / "0.json").read_text())
    assert answer["key"] == "v.mp4" and answer["pairs"] == [["a", "b"]]


def test_e10_measures_murmel_against_whisper(tmp_path) -> None:
    from modules import experiments, murmel_trial, queue_jobs

    assert murmel_trial.word_error_rate(["a", "b", "c"],
                                        ["a", "x", "c", "d"]) == 66.7
    truth = [{"word": "hallo", "start": 1.0}, {"word": "daar", "start": 2.0},
             {"word": "jij", "start": 3.0}]
    heard = murmel_trial.heard_words([{"word": "Hallo,", "start": 1.1},
                                      {"word": "jij!", "start": 3.5}])
    found = murmel_trial.measure(truth, heard)
    assert found["matched"] == 66.7 and found["within"] == 50.0
    assert found["median"] == 0.3
    meta = tmp_path / "murmel_flash-1.0.dist-info"
    meta.mkdir()
    (meta / "METADATA").write_text(
        "Requires-Dist: torch>=2.4\nRequires-Dist: numpy\n"
        "Requires-Dist: surely-not-installed-pkg>=1\n"
        "Requires-Dist: sounddevice; extra == \"mic\"\n")
    specs = murmel_trial.requirements_of(tmp_path)
    assert len(specs) == 3
    assert murmel_trial.missing(specs) == ["surely-not-installed-pkg>=1"]
    assert "no_access" in murmel_trial.RUNNER
    assert queue_jobs.handlers()[murmel_trial.JOB_KIND] is \
        murmel_trial.run_round
    assert "E.10" in [a.code for a in experiments.actions()]
    text = murmel_trial.report_text([
        ("Song", "murmel", {"words": 3, "wer": 10.0, "matched": 90.0,
                            "within": 70.0, "median": 0.1, "seconds": 5}),
        ("CD: x", "whisper", {"failed": "no"})])
    header = text.splitlines()[4]
    assert all(line.count("|") == header.count("|")
               for line in text.splitlines()[4:8])


def test_pytorch_stays_below_2_9_in_the_installers() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    for name in ("helper/install_helper.bat", "KaraokeToolGUI.bat"):
        text = (root / name).read_text(encoding="cp1252")
        assert 'whisperx "torch<2.9" "torchaudio<2.9"' in text


def test_e6_e7_show_the_videos_lead_taken_off() -> None:
    from modules import video_on_original as vo

    found = vo.compare({1: 10.0, 2: 20.0, 3: 30.0}, {1: 9.6, 2: 19.6,
                                                     3: 29.65})
    assert found["within"] == 0.0 and found["within_shifted"] == 100.0
    assert found["shift"] == -0.4
    assert "[100% -0.40 s]" in vo._cell(found)
    total = vo._total([{"video": found}], "video")
    assert total["within_shifted"] == 100.0
