"""v1.0.61: B793 (the memory a round needs as measured now), B794 (words
laid anew in the timing editor)."""
from __future__ import annotations

import json

from modules import work_queue
from modules.timing_editor import apply_relaid, line_bounds
from modules.timing import Syllable, TimedLine


def _queue(tmp_path):
    return work_queue.Queue(tmp_path / "kt_work").ensure()


def _job(queue, jid, cls, needs):
    (queue.jobs / f"{jid}.json").write_text(json.dumps(
        {"id": jid, "kind": "jamendo_round", "class": cls, "needs": needs}))


def _accept_with(have):
    return lambda job: set(job.get("needs") or ()) <= set(have)


# ---- B793 ---------------------------------------------------------------------

def test_a_small_computer_takes_a_round_once_it_fits(tmp_path) -> None:
    queue = _queue(tmp_path)
    _job(queue, "a", "jam:baseline", ["whisper", "ram12"])
    small = _accept_with({"whisper", "ram4", "ram6", "ram8"})
    job, _ = queue.claim("Small-cpu", "1.0.61", small)
    assert job is None                          # nothing measured yet
    queue.note_peak("jam:baseline", 4000)       # 3.9 + 2.5 GB -> ram8
    job, _ = queue.claim("Small-cpu", "1.0.61", small)
    assert job is not None and job["id"] == "a"


def test_a_round_too_big_stays_for_a_big_computer(tmp_path) -> None:
    queue = _queue(tmp_path)
    _job(queue, "a", "jam:baseline", ["whisper", "ram12"])
    queue.note_peak("jam:baseline", 7000)       # -> ram10
    small = _accept_with({"whisper", "ram4", "ram6", "ram8"})
    assert queue.claim("Small-cpu", "1.0.61", small)[0] is None
    big = _accept_with({"whisper", "ram8", "ram10", "ram12"})
    assert queue.claim("Big-cpu", "1.0.61", big)[0] is not None


def test_an_unmeasured_song_round_takes_the_most_of_the_others() -> None:
    peaks = {"jam:baseline": 3000, "own:baseline": 5000, "vid:read": 900}
    assert work_queue.class_peak(peaks, "alone:video") == 5000
    assert work_queue.class_peak(peaks, "vid:wide") is None
    assert work_queue.class_peak(peaks, "jam:baseline") == 3000
    assert work_queue.class_peak(None, "jam:x") is None


def test_needs_without_memory_are_left_alone(tmp_path) -> None:
    queue = _queue(tmp_path)
    job = {"class": "jam:x", "needs": ["whisper"]}
    assert queue.with_ram_need(job, {"jam:x": 100}) is job


def test_new_rounds_ask_by_the_most_of_any_song_round(tmp_path) -> None:
    queue = _queue(tmp_path)
    assert queue.ram_need("own:baseline") == "ram12"
    queue.note_peak("jam:baseline", 3000)
    assert queue.ram_need("own:baseline") == "ram6"


# ---- B794 ---------------------------------------------------------------------------

def _line(times):
    return TimedLine(index=0, text="a b c", crowd=False, syllables=tuple(
        Syllable(text=str(n), start=a, end=b) for n, (a, b) in
        enumerate(times)))


def _dict(times):
    return {"syllables": [{"text": str(n), "start": a, "end": b,
                           "held": False, "stress": True}
                          for n, (a, b) in enumerate(times)]}


def test_new_word_times_come_in_and_the_marks_stay() -> None:
    lines = [_dict([(1.0, 1.5), (1.5, 2.0), (2.0, 3.0)])]
    laid = [_line([(1.0, 1.2), (1.4, 2.4), (2.5, 3.0)])]
    assert apply_relaid(lines, laid, [0]) == 1
    pieces = lines[0]["syllables"]
    assert [p["start"] for p in pieces] == [1.0, 1.4, 2.5]
    assert all(p["stress"] for p in pieces)
    assert line_bounds(lines[0]) == (1.0, 3.0)


def test_a_line_whose_bounds_would_move_is_left() -> None:
    lines = [_dict([(1.0, 1.5), (1.5, 3.0)])]
    laid = [_line([(1.1, 1.5), (1.5, 3.0)])]
    assert apply_relaid(lines, laid, [0]) == 0
    assert lines[0]["syllables"][0]["start"] == 1.0
    assert apply_relaid(lines, [_line([(1.0, 3.0)])], [0]) == 0


def test_relay_words_touches_only_the_moved_lines(monkeypatch) -> None:
    from modules import pipeline

    seen = []

    def fake(context, timed):
        seen.append(len(timed))
        return [line for line in timed]

    monkeypatch.setattr(pipeline, "words_within_lines", fake)
    lines = [_line([(n, n + 0.5)]) for n in range(4)]
    out = pipeline.relay_words(None, lines, [2, 0, 9])
    assert seen == [2] and len(out) == 4
    assert pipeline.relay_words(None, lines, []) == lines


def test_the_editor_offers_it() -> None:
    import inspect

    from modules import gui, timing_editor

    assert "on_relay_words" in inspect.signature(
        timing_editor.TimingEditorDialog.__init__).parameters
    assert "pipeline.relay_words(" in inspect.getsource(gui)
