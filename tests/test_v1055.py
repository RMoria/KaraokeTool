"""v1.0.55: test rounds run the later models, a choice by the own score
(B762), hallucinations kept from the aligner (B763), room before a
download (B764), twins at the end (B765), tests that overlap (B766) and
the computers compared (B767)."""
from __future__ import annotations

import json

import pytest

from modules import disk
from modules import jamendo_trial as jt
from modules import pc_compare as pc
from modules import self_score as ss
from modules import work_queue


def test_the_test_round_runs_the_later_models() -> None:
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "tools" /
            "timing_regression.py").read_text(encoding="utf-8")
    for name in ("_words_by_two_aligners", "_lines_to_beats",
                 "_words_on_notes"):
        assert name in text


def test_the_own_score_chooses_by_the_rise() -> None:
    selfs = {"baseline": {"rise": 0.5}, "a": {"rise": 0.7},
             "b": {"rise": 0.6}, "c": {"total": 0.9}}
    name, lines = ss.choose("made", {"a": "A", "b": "B", "c": "C"}, selfs)
    assert (name, lines) == ("a", "A")
    assert ss.choose("made", {"a": "A"}, {"baseline": {"rise": 0.8},
                                          "a": {"rise": 0.8}}) == \
        ("baseline", "made")
    assert ss.choose("made", {}, {}) is None


def test_only_word_timed_own_songs_count_their_words(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    jt.set_word_timed(queue, ["Hebbie"])
    assert jt.word_timed(queue) == {"Hebbie"}
    row = {"starts": [1.0], "hand": [1.0], "words": [10, 9],
           "variant_words": {"x": [10, 8]},
           "diagnosis": {"lines": [], "causes": {"ok": 1},
                         "words_compared": 10, "words_within": 9}}
    listed = [{"name": "Hebbie", "language": "nl", "key": "h"},
              {"name": "Other", "language": "nl", "key": "o"}]
    text = jt.own_report({"h": dict(row), "o": dict(row)}, listed,
                         {"Hebbie"})
    assert "| 10 | 90.0% |" in text          # only Hebbie's ten words


def test_a_download_that_does_not_fit_is_not_started(tmp_path,
                                                     monkeypatch) -> None:
    monkeypatch.setattr(disk, "free_gb", lambda path: 1.5)
    with pytest.raises(disk.NotEnoughRoom):
        disk.check(tmp_path, 1.0, "model x")
    monkeypatch.setattr(disk, "free_gb", lambda path: 10.0)
    disk.check(tmp_path, 1.0, "model x")


def test_the_status_says_the_room(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.status("A-cpu", "waiting", "cpu")
    status = json.loads((queue.workers / "A-cpu.json").read_text())
    assert "free_gb" in status


def _smart(tmp_path, holder_left, beat=1):
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.status("Slow-cpu", "working", "cpu", {"label": "x"}, 0,
                 holder_left)
    queue.status("Fast-cpu", "waiting", "cpu")
    smart = work_queue.Smart(queue, "Fast-cpu")
    job = {"id": "j", "kind": "k", "class": "c"}
    return smart, job, {"worker": "Slow-cpu", "beat": beat}


def test_a_round_past_its_estimate_is_twinned(tmp_path) -> None:
    smart, job, beat = _smart(tmp_path, 0.0)
    assert smart.twin_worth_it(job, beat)


def test_a_round_nearly_done_is_not_twinned(tmp_path) -> None:
    smart, job, beat = _smart(tmp_path, 60.0)
    assert not smart.twin_worth_it(job, beat)


def test_a_long_round_is_twinned_by_one_of_unknown_speed(tmp_path) -> None:
    smart, job, beat = _smart(tmp_path, 3600.0)
    assert smart.twin_worth_it(job, beat)


def test_two_twins_at_most(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.claimed / "j.json").write_text(json.dumps(
        {"id": "j", "kind": "k"}))
    (queue.claimed / "j.alive").write_text(json.dumps(
        {"worker": "Slow", "beat": 3}))

    def yes(job, beat):
        return True

    first = queue.claim_twin("A", "1", lambda job: True, yes)
    second = queue.claim_twin("B", "1", lambda job: True, yes)
    third = queue.claim_twin("C", "1", lambda job: True, yes)
    again = queue.claim_twin("A", "1", lambda job: True, yes)
    assert first and second and third is None and again is None
    assert {first["twin_mark"], second["twin_mark"]} == set(
        work_queue.TWIN_MARKS)
    queue.release(first)
    assert not (queue.claimed / f"j{first['twin_mark']}").exists()


def test_the_computer_does_one_round_at_a_time() -> None:
    assert work_queue.local_free()
    with work_queue._LOCAL_ROUND:
        assert not work_queue.local_free()
    assert work_queue.local_free()


def test_hallucinations_do_not_go_to_the_aligner(monkeypatch) -> None:
    from types import SimpleNamespace

    from modules import pipeline, word_alignment
    from modules.whisper import Segment

    segments = tuple(Segment(index=n, text=text, start=float(n),
                             end=n + 0.5, words=())
                     for n, text in enumerate(["sung", "MUZIEK", "sung"]))
    sent = []

    def refine(path, asked, language):
        sent.append([s.text for s in asked])
        return tuple(Segment(index=k, text=s.text + "!", start=s.start,
                             end=s.end, words=()) for k, s in
                     enumerate(asked))

    monkeypatch.setattr(word_alignment, "refine", refine)
    monkeypatch.setattr(pipeline, "_filter_hallucinations",
                        lambda segs, *a, **k: tuple(
                            s for s in segs if s.text != "MUZIEK"))
    monkeypatch.setattr(pipeline, "chanted_keys", lambda context: set())
    context = SimpleNamespace(paths=SimpleNamespace(
        input_dir=__import__("pathlib").Path("/nonexistent")))
    out = pipeline._refine_sung(context, "x.wav", segments, "nl")
    assert sent == [["sung", "sung"]]
    assert [s.text for s in out] == ["sung!", "MUZIEK", "sung!"]
    assert [s.index for s in out] == [0, 1, 2]


def test_the_computers_are_put_side_by_side() -> None:
    times = [["a1", 1.0], ["b2", 2.0]]
    answers = {
        "A-cpu": {"steps": {"sound": {"hash": "s"}, "voice": {"hash": "v"},
                            "heard": {"hash": "h1", "times": times}},
                  "environment": {"processor": "x", "versions":
                                  {"ctranslate2": "4.5"}}},
        "B-gpu": {"steps": {"sound": {"hash": "s"}, "voice": {"hash": "v"},
                            "heard": {"hash": "h2", "times": [["a1", 1.2],
                                                              ["b2", 2.0]]}},
                  "environment": {"processor": "y", "versions":
                                  {"ctranslate2": "4.6"}}}}
    text = pc.report_text(answers, "Song")
    assert "| A | A |" in text and "| A | B |" in text
    assert "ctranslate2" in text
    assert pc.word_shift(answers["A-cpu"]["steps"]["heard"],
                         answers["B-gpu"]["steps"]["heard"]) == \
        "100% / 0.10 s"
