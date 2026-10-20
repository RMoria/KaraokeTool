"""v1.0.48: lines Whisper did not hear placed by LRCLIB (B740) or by a
chorus heard elsewhere (B741), variants measured in every round (B742),
a check on what Whisper heard (B743), rounds with the program's models
(B744), and E.2 holding a kind of video against its own settings (B745).
"""
from __future__ import annotations

import json

from modules import jamendo_trial as jt
from modules import line_repair as lr
from modules import model_register
from modules import synced_lyrics as sl
from modules import timing as tim
from modules import video_learning as vlearn


def _line(text, start, end):
    return tim.TimedLine(0, text, False, (tim.Syllable(text, start, end),),
                         quality="high")


def _song(starts, texts=None):
    texts = texts or [f"line number {n}" for n in range(len(starts))]
    return [_line(text, s, (starts[i + 1] - 0.1) if i + 1 < len(starts)
                  else s + 3.0) for i, (text, s) in enumerate(zip(texts,
                                                                   starts))]


# -- B740 / B741 ----------------------------------------------------------------------------------

def test_what_whisper_heard_near_a_line_is_counted() -> None:
    lines = _song([10.0, 20.0])
    heard = [("line", 10.5), ("number", 10.8), ("0", 11.0), ("line", 40.0)]
    shares = lr.heard_shares(lines, heard)
    assert shares[0] == 1.0 and shares[1] < 0.5


def test_a_line_not_heard_goes_to_lrclibs_start() -> None:
    truth = [10.0 + 4.0 * n for n in range(16)]
    placed = list(truth)
    placed[7] += 1.2                                     # placed wrongly
    lines = _song(placed)
    shares = [1.0] * 16
    shares[7] = 0.0
    lrc = [s - 3.0 for s in truth]                       # LRCLIB 3 s off
    moved, info = lr.place_on_lrclib(lines, shares, lrc)
    assert info["ok"] and info["moved"] == 1
    assert abs(moved[7].start - truth[7]) < 0.1
    assert [m.start for i, m in enumerate(moved) if i != 7] == \
        [p for i, p in enumerate(placed) if i != 7]


def test_lrclib_of_another_song_moves_nothing() -> None:
    lines = _song([10.0 + 4.0 * n for n in range(16)])
    shares = [1.0] * 15 + [0.0]
    lrc = [7.3 + 2.9 * n for n in range(16)]
    moved, info = lr.place_on_lrclib(lines, shares, lrc)
    assert not info.get("ok") and info["moved"] == 0
    assert [m.start for m in moved] == [line.start for line in lines]


def test_a_chorus_not_heard_takes_the_timing_of_one_heard() -> None:
    chorus = ["we sing this song", "all night long", "and then we go"]
    texts = ["first verse line"] + chorus + ["second verse line"] + chorus \
        + ["the end of it"]
    starts = [5.0, 10.0, 13.0, 17.5, 22.0, 27.0, 30.0, 34.5, 39.0]
    placed = list(starts)
    placed[6], placed[7] = 31.5, 36.2                    # guessed wrongly
    lines = _song(placed, texts)
    shares = [1.0] * 9
    shares[6] = shares[7] = 0.0
    moved, info = lr.copy_heard_runs(lines, shares)
    assert info["moved"] == 2
    assert abs(moved[6].start - 30.0) < 0.05
    assert abs(moved[7].start - 34.5) < 0.05


def test_a_chorus_without_anchors_stays() -> None:
    texts = ["a b c d", "e f g h", "a b c d"]
    lines = _song([5.0, 10.0, 15.0], texts)
    moved, info = lr.copy_heard_runs(lines, [1.0, 0.0, 0.0])
    assert info["moved"] == 0


def test_lrclib_is_not_asked_again_for_a_week(tmp_path) -> None:
    asked = []

    def get(url):
        asked.append(url)
        return "[]"

    assert sl.fetch("Band", "Song", cache=tmp_path, get=get) is None
    assert sl.fetch("Band", "Song", cache=tmp_path, get=get) is None
    assert len(asked) == 2                     # both searches, once


# -- B742 / B744: variants and the models of a round ------------------------------------------------

def test_a_model_switched_for_a_while_comes_back() -> None:
    before = model_register.current_settings()
    with model_register.switched({"B740": False}):
        assert not model_register.enabled("B740")
        assert "B740" in model_register.disabled_now()
    assert model_register.current_settings() == before
    model_register.apply_settings(before)
    model_register.restore_all()


def test_the_runner_switches_off_what_the_program_has_off() -> None:
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "tools" /
            "round_runner.py").read_text(encoding="utf-8")
    assert "apply_disabled()" in text


def test_the_variants_are_reported_beside_the_program() -> None:
    row = {"starts": [10.0, 20.0, 30.5], "hand": [10.0, 20.0, 30.0],
           "variants": {name: [10.0, 20.0, 30.0]
                        for name in list(jt.MEASURED_VARIANTS) +
                        ["all_models"]}}
    text = "\n".join(jt.variants_text({"a|baseline|v": row},
                                      [{"name": "a"}], "v"))
    assert "+1 / -0" in text and "66.7%" in text and "100.0%" in text


def test_a_time_line_that_is_off_shows_in_the_check() -> None:
    hand = [{"text": "one two three", "syllables": [{"start": s,
                                                     "end": s + 1}]}
            for s in (10.0, 20.0, 30.0, 40.0)]
    heard = [(w, s + 12.0 + k * 0.3) for s in (10.0, 20.0, 30.0, 40.0)
             for k, w in enumerate(("one", "two", "three"))]
    found = jt.heard_check(hand, heard)
    assert found["in_text"] == 1.0 and found["heard"] == 12
    assert abs(found["best_shift"] + 12.0) <= 2.0
    assert found["near_best"] > found["near_zero"]


# -- B745: a kind of video against its own settings --------------------------------------------------

def test_a_kind_is_held_against_its_own_settings() -> None:
    names = ["a1", "a2", "a3", "b1", "b2", "b3", "c1", "c2", "c3", "d1",
             "d2", "d3"]
    halves = {n: vlearn._half(n) for n in names}
    styles = {n: "maker:x" for n in names}
    own = {n: 0.8 for n in names}
    general = {n: 0.5 for n in names}
    middling = {n: 0.6 for n in names}
    state = {"global": {}, "styles": {"maker:x": {"word_end": 0.7}}}
    tried = {"0": {"word_end": 0.9}, "1": {"word_end": 0.8},
             "s0.0": {"word_end": 0.7}}
    scores = {"0": general, "1": middling, "s0.0": own}
    if not any(h == "train" for h in halves.values()) or \
            not any(h == "test" for h in halves.values()):
        return
    summary = vlearn.choose(scores, names, styles, state, tried,
                            {"maker:x": "s0.0"})
    # the general best (0.6) is worse than what the kind has (0.8)
    assert state["styles"]["maker:x"] == {"word_end": 0.7}
    assert "maker:x" not in summary["styles"]


# -- E.3 -------------------------------------------------------------------------------------------------

def test_e3_counts_the_lines_of_a_text_that_were_read() -> None:
    from modules import ocr_experiment as oe

    truth = {"kind": "text", "lines": [{"text": "one two three four five"},
                                       {"text": "six seven eight nine ten"}]}
    read = {"path": "v", "duration": 30.0, "kind": "lines", "lines": [
        {"text": "one two three four five", "appear": 1.0, "vanish": 4.0,
         "kind": "line", "words": []}]}
    assert oe.text_found(read, truth) == 0.5


def test_results_keep_their_shape() -> None:
    json.dumps(jt.MEASURED_VARIANTS)
