"""v1.0.49: heard judged on what the original sings (B746) and LRCLIB as
a safety net through the original's lines (B740, second form)."""
from __future__ import annotations

from modules import jamendo_trial as jt
from modules import line_repair as lr
from modules import timing as tim


def _line(text, start, end, index=0):
    return tim.TimedLine(index, text, False,
                         (tim.Syllable(text, start, end),), quality="high")


def test_heard_is_judged_on_the_original_text() -> None:
    lines = [_line("our own new words", 10.0, 12.0)]
    heard = [("the", 10.5), ("old", 10.8), ("song", 11.0)]
    assert lr.heard_shares(lines, heard) == [0.0]
    assert lr.heard_shares(lines, heard, ["the old song"]) == [1.0]


def test_lrclib_lines_find_the_lines_of_the_original() -> None:
    originals = ["first line of the song", "second line here",
                 "and the third one", "fourth"]
    lrc = [("First line of the song!", 1.0), ("something else", 2.0),
           ("second line here", 3.0), ("and the third one", 5.0)]
    assert lr.pair_with_original(lrc, originals) == {0: 1.0, 1: 3.0,
                                                     2: 5.0}


def test_a_line_far_off_goes_to_its_lrclib_time() -> None:
    starts = [10.0 + 8.0 * n for n in range(14)]
    lines = [_line(f"l{n}", s, s + 1.0, n) for n, s in enumerate(starts)]
    lines[6] = _line("l6", starts[6] - 4.0, starts[6] - 3.0, 6)  # 4 s off
    lines[9] = _line("l9", starts[9] + 1.0, starts[9] + 2.0, 9)  # 1 s off
    paired = {n: s - 20.0 for n, s in enumerate(starts)}  # LRCLIB 20 s off
    out, info = lr.lrclib_safety_net(lines, list(range(14)), starts, paired)
    assert info["moved"] == 1 and abs(info["a"] - 1.0) < 0.01
    assert abs(out[6].start - starts[6]) < 0.05
    assert abs(out[9].start - (starts[9] + 1.0)) < 0.05     # too near


def test_without_a_fit_nothing_moves() -> None:
    lines = [_line(f"l{n}", 10.0 + 4 * n, 11.0 + 4 * n, n) for n in range(10)]
    paired = {n: 3.0 + 7.3 * n for n in range(10)}
    out, info = lr.lrclib_safety_net(lines, list(range(10)),
                                     [10.0 + 4 * n for n in range(10)],
                                     paired)
    assert info["moved"] == 0 and info.get("why") == "no_fit"


def test_the_trial_judges_heard_on_the_coupled_original_line() -> None:
    fresh = [_line("new words", 10.0, 12.0, 0)]
    coupling = {"original_items": [{"text": "old words", "start": 10.0,
                                    "end": 12.0}], "mapping": {0: 0}}
    sung = jt.sung_by_hand(fresh, [(0, 0)], coupling)
    assert sung == {0: "old words"}
    hand = [{"text": "new words", "syllables": [{"text": "new", "start": 10.0,
                                                 "end": 11.0}]}]
    found = jt.diagnose(hand, fresh, [(0, 0)], [("old", 10.2),
                                                ("words", 10.6)], sung)
    assert found["lines"][0]["heard"] == 1.0 and found["judged_on_original"]
    check = jt.heard_check(hand, [("old", 10.2), ("words", 10.6)], coupling)
    assert check["in_original"] == 1.0 and check["in_text"] == 0.5
