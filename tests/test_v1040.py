"""v1.0.40: a fair score for the video reader, lines that slide into place,
own songs in E.1, small E.1 videos, where and why 1.5.16 goes wrong, and
tests that keep what they found and stop when they find nothing."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from modules import jamendo_trial as jt
from modules import video_experiment as vx
from modules import video_learning as vlearn
from modules import video_lyrics as vl
from modules import video_trial
from modules import work_queue as wq
from modules.timing import Syllable, TimedLine

needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None,
                                  reason="ffmpeg is not installed here")


def _hand(text: str, start: float, step: float = 0.3) -> dict:
    words = text.split()
    return {"text": text, "syllables": [
        {"text": ("" if n == 0 else " ") + w, "start": start + n * step,
         "end": start + (n + 1) * step} for n, w in enumerate(words)]}


def _read(text: str, start: float | None, appear: float = 0.0,
          top: int = 0, step: float = 0.3) -> dict:
    words = [] if start is None else [
        {"text": w, "start": start + n * step, "end": start + (n + 1) * step}
        for n, w in enumerate(text.split())]
    return {"text": text, "appear": appear, "vanish": appear + 5,
            "kind": "front" if words else "line", "box": [0, top, 10, 10],
            "words": words}


# -- B707: the score ---------------------------------------------------------------

def test_a_line_read_four_times_counts_once() -> None:
    hand = [_hand("one two three four", 10.0)]
    read = {"lines": [_read("one two three four", 10.0),
                      _read("one two three four", 4.0),
                      _read("one two three four", None),
                      _read("one two three four", 16.0)]}
    found = vlearn.compare_words(read, hand)
    assert found["words_paired"] == 4 <= found["hand_words"]
    assert found["on_time"] == 1.0 and found["starts_on_time"] == 1.0
    assert found["copies"] == 3 and found["lines_found"] == 1
    assert found["score"] <= 1.0


def test_the_nearest_reading_in_time_is_taken_for_a_repeat() -> None:
    hand = [_hand("la la la", 10.0), _hand("la la la", 30.0)]
    read = {"lines": [_read("la la la", 29.9), _read("la la la", 10.1)]}
    found = vlearn.compare_words(read, hand, detail=True)
    assert found["starts_on_time"] == 1.0
    assert [row["read"] for row in found["detail"]] == [10.1, 29.9]


def test_a_sentence_shown_on_two_rows_is_one_line() -> None:
    hand = [_hand("maybe i just thought that you were talking on the phone",
                  27.0)]
    read = {"lines": [
        _read("maybeijustthoughtthat", None, appear=26.0, top=120),
        _read("you were talking on the phone", 28.5, appear=26.0, top=150)]}
    found = vlearn.compare_words(read, hand)
    assert found["lines_found"] == 1 and found["copies"] == 0
    assert vlearn.compare_words(read, hand, collect=True)["noise"] == []


# -- B708: lines that slide into their place ------------------------------------------------

def _wipe_crops(frames: int = 40, width: int = 120, slide_at: int = 3,
                sing_from: int = 10, sing_to: int = 30, end_flip: int = 35):
    """A line of 'letters' (vertical bars) that slides in, is sung by a
    soft wipe (a little colour change per picture), and then takes the
    colour of a sung line all at once."""
    crops = []
    for number in range(frames):
        picture = np.zeros((30, width, 3), np.uint8)
        # it comes up from below: rows lower while it slides
        drop = 0 if number >= slide_at + 2 else 7 * (slide_at + 2 - number)
        top, bottom = 9 + drop, min(30, 21 + drop)
        for column in range(4, width - 6, 8):
            if number >= end_flip:
                colour = (40, 200, 40)
            elif sing_from <= number < sing_to:
                passed = (number - sing_from) / (sing_to - sing_from)
                done = min(1.0, max(0.0, (passed * width - column) / 12.0))
                colour = (int(200 - 150 * done), 200, 200)
            elif number >= sing_to:
                colour = (50, 200, 200)
            else:
                colour = (200, 200, 200)
            if top < 30:
                picture[top:bottom, column:column + 4] = colour
        crops.append(picture)
    return crops


def test_a_slow_wipe_is_seen_and_the_slide_and_the_flip_are_not() -> None:
    crops = _wipe_crops()
    mask = vl.letter_mask(crops[20])
    strengths = vl._strengths(crops, mask)
    first, last = vl.steady_span(strengths)
    assert first >= 4                       # not while it slides in
    drift = vl.drift_shares(crops, mask, first, last)
    track = vl.Track("one two three", (0, 0, 120, 30),
                     np.arange(40) / vl.TRACK_FPS, strengths,
                     vl.change_shares(crops, mask),
                     mask.sum(axis=0).astype(np.int16), 12, 2, 0.9,
                     drift, (first, last))
    line = vl.judge(track)
    assert line is not None and line.kind == "front"
    starts = [w.start for w in line.words]
    assert starts == sorted(starts)
    assert 0.9 <= starts[0] <= 1.6 and starts[-1] < 3.2


def test_the_longest_rising_run_leaves_the_odd_columns_out() -> None:
    values = np.array([27, 27, 27, 1, 2, 2, 3, 5, 6, 8, 9, 11, 12, 14], float)
    rising = vl._longest_rising(values)
    assert list(values[rising]) == [1, 2, 2, 3, 5, 6, 8, 9, 11, 12, 14]


def test_tracks_measured_the_old_way_are_measured_again(tmp_path) -> None:
    track = vl.Track("one", (0, 0, 10, 10), np.arange(5.0),
                     np.ones(5, np.float32), np.zeros((5, 10), np.uint8),
                     np.ones(10, np.int16), 8)
    file = tmp_path / "t.npz"
    vl.save_tracks(file, [track], 5.0)
    assert vl.load_tracks(file) is not None
    data = dict(np.load(file))
    meta = json.loads(str(data["meta"]))
    meta["measure"] = 1
    data["meta"] = np.array(json.dumps(meta))
    np.savez_compressed(file, **data)
    assert vl.load_tracks(file) is None
    assert vl.load_tracks(file, old_too=True) is not None


def _line(text, appear, vanish, start=None):
    words = [] if start is None else [vl.WordTime(text.split()[0], start,
                                                  start + 0.3)]
    return vl.LyricLine(text, appear, vanish, "front" if words else "line",
                        words)


def test_a_line_that_moves_up_through_its_places_is_one_line() -> None:
    lines = [_line("first line here", 0, 5), _line("second line", 0, 5),
             _line("first line here", 5, 10, start=6.0),
             _line("second line", 5, 10), _line("second line", 10, 15, 11.0)]
    merged = vl._merge(lines)
    assert [(m.text, m.kind) for m in merged] == [
        ("first line here", "front"), ("second line", "front")]


def test_the_same_words_sung_twice_stay_two_lines() -> None:
    merged = vl._merge([_line("oh yeah", 0, 5, 1.0),
                        _line("oh yeah", 5, 10, 6.0)])
    assert len(merged) == 2


# -- B710: measured but not kept --------------------------------------------------------

def test_a_video_measured_while_the_laptop_was_away_still_answers(
        tmp_path, monkeypatch) -> None:
    from contextlib import contextmanager

    from modules import local_copy

    queue = wq.Queue(tmp_path / "helper" / "kt_work").ensure()
    track = vl.Track("one two three", (0, 0, 10, 10), np.arange(5.0),
                     np.ones(5, np.float32), np.zeros((5, 10), np.uint8),
                     np.ones(10, np.int16), 8)

    def reading(path, measured_into=None, **kw):
        measured_into[:] = [[track], 30.0]
        return vl.judge_tracks([track], 30.0)

    @contextmanager
    def here(root, job_id, paths, **_more):
        yield [tmp_path / "video.mp4"]

    monkeypatch.setattr(vl, "read_video", reading)
    monkeypatch.setattr(local_copy, "fetched", here)
    answer = video_trial.run_round(
        {"id": "j", "payload": {"video": "v.mp4", "name": "v.mp4"}},
        queue, lambda: False)
    assert "read" in answer and answer["tracks_lost"] is True


# -- B706 / B709: E.1 ---------------------------------------------------------------------

def test_a_timing_per_syllable_becomes_one_per_word() -> None:
    hand = [{"text": "lovely day", "syllables": [
        {"text": "love", "start": 1.0, "end": 1.2},
        {"text": "ly", "start": 1.2, "end": 1.4},
        {"text": " day", "start": 1.5, "end": 2.0}]}]
    words = vx.as_words(hand)[0]["syllables"]
    assert [(w["text"], w["start"], w["end"]) for w in words] == [
        ("lovely", 1.0, 1.4), (" day", 1.5, 2.0)]
    truth = vlearn.jamendo_truth(None, "x", vx.as_words(hand), 2.0,
                                 source="rendered_own")
    assert truth["source"] == "rendered_own"
    assert truth["lines"][0]["syllables"][0]["start"] == 3.0


@needs_ffmpeg
def test_a_big_video_is_shrunk_once(tmp_path, monkeypatch) -> None:
    video = tmp_path / "song__abc.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc=size=1280x720:rate=5", "-t", "1", str(video)],
                   check=True)
    monkeypatch.setattr(vx, "SHRINK_ABOVE_MB", 0.0)
    assert vx.shrink_big(tmp_path, lambda *a: None) == 1
    seconds, width, height = vl.video_info(video)
    assert width == vx.KEEP_WIDTH
    monkeypatch.setattr(vx, "SHRINK_ABOVE_MB", 100.0)
    assert vx.shrink_big(tmp_path, lambda *a: None) == 0


def test_e1_counts_a_made_or_read_video_as_useful() -> None:
    assert vx._useful({"result": {"made": "x"}})
    assert vx._useful({"result": {"read": {"lines": [{"text": "a"}]}}})
    assert not vx._useful({"result": {"read": {"lines": []}}})
    assert not vx._useful({"result": {"failed": "no"}})


# -- B711: where and why 1.5.16 goes wrong -------------------------------------------------

def _timed(text: str, start: float, quality: str = "syllable") -> TimedLine:
    words = text.split()
    return TimedLine(index=0, text=text, crowd=False, syllables=tuple(
        Syllable(text=("" if n == 0 else " ") + w, start=start + n * 0.3,
                 end=start + (n + 1) * 0.3) for n, w in enumerate(words)),
        quality=quality)


def test_every_line_gets_its_cause() -> None:
    hand = [_hand("first words here", 10.0), _hand("then the chorus", 14.0),
            _hand("never heard", 20.0), _hand("guessed line now", 24.0),
            _hand("then the chorus", 40.0), _hand("after a pause", 50.0),
            _hand("no line made", 60.0)]
    fresh = [_timed("first words here", 10.1), _timed("then the chorus", 14.0),
             _timed("never heard", 21.0), _timed("guessed line now", 25.0,
                                                  "even"),
             _timed("then the chorus", 14.2), _timed("after a pause", 48.0)]
    heard = [(w, 10.0 + n) for n, w in enumerate(
        "first words here then the chorus".split())] + \
        [(w, 24.5) for w in "guessed line now".split()] + \
        [(w, 40.0) for w in "then the chorus".split()] + \
        [(w, 50.0) for w in "after a pause".split()]
    found = jt.diagnose(hand, fresh, [(i, i) for i in range(6)], heard)
    causes = [row["cause"] for row in found["lines"]]
    assert causes == ["ok", "ok", "not_heard", "guessed", "repeat",
                      "after_gap", "missing"]
    assert found["words_compared"] == 17 and found["words_within"] == 6


def test_the_report_names_the_causes_and_the_worst_songs() -> None:
    songs = [{"name": "a", "language": "en"}, {"name": "b", "language": "de"}]
    results = {f"{s['name']}|baseline|1": {
        "starts": [1.0], "hand": [1.0], "lines": 1, "diagnosis": {
            "lines": [], "causes": {"ok": 3, "repeat": 1 if s["name"] == "a"
                                    else 4}, "words_compared": 10,
            "words_within": 7}} for s in songs}
    text = "\n".join(jt.causes_text(results, songs, "1"))
    assert "70.0%" in text and "| b | de | 43% |" in text


# -- B712: what every test found is kept, and nothing is waited for for nothing ---------

def _queue(tmp_path: Path) -> wq.Queue:
    return wq.Queue(tmp_path / "helper" / "kt_work").ensure()


def _jobs(count: int) -> list[dict]:
    return [{"id": wq.job_id(f"j{n}"), "kind": "k", "class": "c:x",
             "needs": [], "label": f"j{n}", "payload": {"n": n}}
            for n in range(count)]


def test_every_answer_is_kept_for_analysis(tmp_path) -> None:
    queue = _queue(tmp_path)
    handlers = {"k": lambda job, q, stop: {"value": job["payload"]["n"]}}
    counts = wq.run_jobs(queue, _jobs(3), "1.0.40", handlers,
                         lambda a: None, lambda: False, poll_s=1,
                         sleep=lambda s: None, test="9.9")
    kept = Path(counts["analysis"])
    assert kept.parent.name == "9.9" and kept.parent.parent.name == "analysis"
    rows = [json.loads(line) for line in kept.read_text().splitlines()]
    assert sorted(row["result"]["value"] for row in rows) == [0, 1, 2]
    assert all(row["payload"] is not None for row in rows)


def test_a_test_whose_first_rounds_give_nothing_stops(tmp_path) -> None:
    queue = _queue(tmp_path)
    ran = []

    def broken(job, q, stop):
        ran.append(job["id"])
        return {"failed": "the reader is missing"}

    with pytest.raises(wq.StoppedEarly) as stopped:
        wq.run_jobs(queue, _jobs(20), "1.0.40", {"k": broken},
                    lambda a: None, lambda: False, poll_s=1,
                    sleep=lambda s: None, test="9.8")
    assert "the reader is missing" in str(stopped.value)
    assert len(ran) <= wq.EARLY_LOOK + 1           # not all twenty
    assert not list(queue.jobs.glob("*.json"))     # the rest taken back


def test_a_test_judges_usefulness_its_own_way(tmp_path) -> None:
    queue = _queue(tmp_path)
    handlers = {"k": lambda job, q, stop: {"lines": []}}
    with pytest.raises(wq.StoppedEarly):
        wq.run_jobs(queue, _jobs(8), "1.0.40", handlers, lambda a: None,
                    lambda: False, poll_s=1, sleep=lambda s: None,
                    test="9.7", useful=lambda a: bool(
                        (a.get("result") or {}).get("lines")))
