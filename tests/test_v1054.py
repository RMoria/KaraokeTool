"""v1.0.54: the program's own score (B760), words per variant, rounds
to the computer of the last time (B761)."""
from __future__ import annotations

import json
import os
import time

from modules import jamendo_trial as jt
from modules import self_score as ss
from modules import timing as tim
from modules import work_queue


def _line(text, start, end=None, index=0):
    return tim.TimedLine(index, text, False,
                         (tim.Syllable(text, start, end or start + 1.0),),
                         quality="high")


def test_the_own_score_counts_heard_words_onsets_and_rises() -> None:
    import numpy as np

    lines = [_line("hello there", 10.0), _line("good night", 20.0, index=1)]
    heard = [("hello", 10.1), ("good", 21.5)]
    times = np.arange(0, 30, 0.05)
    rms = np.where(((times >= 10.0) & (times < 11)) |
                   ((times >= 20.0) & (times < 21)), 1.0, 0.1)
    found = ss.score(lines, heard, [10.05, 25.0], (times, rms))
    assert found["heard"] == 0.5 and found["heard_lines"] == 2
    assert found["onset"] == 0.5
    assert found["rise"] == 1.0
    assert abs(found["total"] - (0.5 + 0.5 + 1.0) / 3) < 1e-3


def test_words_are_compared_per_variant() -> None:
    hand = [{"text": "one two", "syllables": [
        {"text": "one", "start": 1.0, "end": 1.4},
        {"text": " two", "start": 1.5, "end": 2.0}]}]
    made = tim.TimedLine(0, "one two", False,
                         (tim.Syllable("one", 1.05, 1.4),
                          tim.Syllable(" two", 2.0, 2.4)), quality="high")
    assert jt.word_hits(hand, [made], [(0, 0)]) == [2, 1]


def test_a_song_goes_to_the_computer_of_the_last_time() -> None:
    results = {"S|baseline|1.0.47": {"worker": "A-cpu"},
               "S|baseline|1.0.53": {"worker": "B-cpu"},
               "T|baseline|1.0.53": {"worker": "C-cpu"}}
    assert jt.last_worker(results, "S", "baseline") == "B-cpu"
    assert jt.last_worker(results, "U", "baseline") == ""


def _queue(tmp_path):
    return work_queue.Queue(tmp_path / "kt_work").ensure()


def test_a_round_waits_for_its_computer_while_it_is_there(tmp_path) -> None:
    queue = _queue(tmp_path)
    queue.jobs.mkdir(parents=True, exist_ok=True)
    queue.claimed.mkdir(parents=True, exist_ok=True)
    queue.workers.mkdir(parents=True, exist_ok=True)
    (queue.workers / "B-cpu.json").write_text(json.dumps(
        {"worker": "B-cpu", "state": "working"}))
    (queue.jobs / "j1.json").write_text(json.dumps(
        {"id": "j1", "kind": "x", "prefer": "B-cpu"}))
    job, _ = queue.claim("A-cpu", "1.0")
    assert job is None
    # waited long enough: another may take it
    old = time.time() - work_queue.PREFER_WAIT_S - 5
    os.utime(queue.jobs / "j1.json", (old, old))
    work_queue._WAITING.clear()
    os.utime(queue.workers / "B-cpu.json", None)
    job, _ = queue.claim("A-cpu", "1.0")
    assert job is not None and job["id"] == "j1"


def test_a_round_for_a_computer_that_is_gone_is_taken(tmp_path) -> None:
    queue = _queue(tmp_path)
    queue.jobs.mkdir(parents=True, exist_ok=True)
    queue.claimed.mkdir(parents=True, exist_ok=True)
    queue.workers.mkdir(parents=True, exist_ok=True)
    (queue.jobs / "j2.json").write_text(json.dumps(
        {"id": "j2", "kind": "x", "prefer": "Gone-cpu"}))
    job, _ = queue.claim("A-cpu", "1.0")
    assert job is not None


def _row(starts, hand, own, variants=None):
    return {"starts": starts, "hand": hand, "worker": "A",
            "variants": variants or {},
            "self": own}


def test_the_own_score_is_held_against_the_hand() -> None:
    hand = [10.0, 20.0, 30.0, 40.0]
    rows, songs = {}, []
    for n in range(6):
        good = [10.0, 20.0, 30.0, 40.0]
        bad = [10.0, 20.0, 31.0, 41.0]
        better_variant = n % 2 == 0
        base, var = (bad, good) if better_variant else (good, bad)
        own_base = {"rise": 0.5}
        own_var = {"rise": 0.6 if better_variant else 0.4}
        rows[f"s{n}|baseline|v"] = _row(base, hand, {"baseline": own_base,
                                                      "notes": own_var},
                                        {"notes": var})
        songs.append({"name": f"s{n}", "language": "en"})
    text = "\n".join(jt.self_text(rows, songs, "v"))
    assert "100% (6)" in text
    assert "| 75.0% | 75.0% | 100.0% | 100.0% |" in text


def test_the_run_before_is_shown_per_computer() -> None:
    hand = [10.0, 20.0]
    results = {"s|baseline|1.0.53": {"starts": [10.0, 20.0], "hand": hand,
                                     "worker": "A"},
               "s|baseline|1.0.54": {"starts": [10.0, 21.0], "hand": hand,
                                     "worker": "A"}}
    text = "\n".join(jt.drift_text(results, [{"name": "s"}], "1.0.54"))
    assert "1.0.53" in text and "-50.0" in text
