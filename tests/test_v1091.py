"""v1.0.91: listening measured against the karaoke CDs with vocals (C.8),
and the own songs held against the owner's word timing of the original."""
from __future__ import annotations

import json
from pathlib import Path

from modules import cdg_vocals, jamendo_trial

ROOT = Path(__file__).resolve().parents[1]


def test_the_discs_with_vocals(tmp_path) -> None:
    for name in ("ABBA (with vocals) - Dancing Queen", "ABBA - Dancing Queen",
                 "Aqua - Barbie Girl (with male vocals)",
                 "X (with vocals) - No Music"):
        (tmp_path / f"{name}.cdg").write_bytes(b"c")
    for name in ("ABBA (with vocals) - Dancing Queen", "ABBA - Dancing Queen",
                 "Aqua - Barbie Girl (with male vocals)"):
        (tmp_path / f"{name}.mp3").write_bytes(b"m")
    found = [p.name for p in cdg_vocals.vocal_discs([tmp_path])]
    assert found == ["ABBA (with vocals) - Dancing Queen.cdg",
                     "Aqua - Barbie Girl (with male vocals).cdg"]
    assert cdg_vocals.music_of(tmp_path / found[0]).suffix == ".mp3"


def test_the_set_is_fixed(tmp_path) -> None:
    discs = [tmp_path / f"S{n:03d} (with vocals) - T.cdg" for n in range(200)]
    read = [discs[150]]
    chosen = cdg_vocals.the_set(tmp_path, discs, read)
    assert len(chosen) == cdg_vocals.SET_SIZE and chosen[0] == discs[150]
    assert len(set(chosen)) == len(chosen)
    again = cdg_vocals.the_set(tmp_path, list(reversed(discs)), [])
    assert again == chosen
    assert json.loads((tmp_path / cdg_vocals.SET_FILE).read_text())[0] == \
        discs[150].name


def test_what_was_heard() -> None:
    song = {"lines": [{"words": [{"text": "I"}, {"text": "love"},
                                 {"text": "you"}, {"text": "baby"}]}]}
    assert cdg_vocals.heard_share(song, [("i", 1.0), ("love", 1.2),
                                         ("baby", 2.0)]) == 75.0


def test_a_disc_is_its_own_truth() -> None:
    song = {"lines": [{"start": 10.0, "words": [
        {"text": w, "start": 10.0 + i} for i, w in enumerate(
            "one two three four five six seven eight".split())]}]}
    heard = [[w, 10.05 + i] for i, w in enumerate(
        "one two three four five six seven eight".split())]
    made = [{"text": "one two three four five six seven eight",
             "start": 10.1, "words": [[w, 10.1 + i] for i, w in enumerate(
                 "one two three four five six seven eight".split())]}]
    row = cdg_vocals.measure_song(song, {"heard": heard, "lines": made})
    assert row["heard"] == 100.0
    assert row["words"]["within"] == 100.0 and row["lines"]["count"] == 1
    assert "why" not in row


def test_c8_is_in_the_panel() -> None:
    from modules import experiments

    assert "C.8" in [action.code for action in experiments.actions()]
    text = cdg_vocals.report_text([{"song": "A - B", "why": "x"}])
    assert "C.8" in text


def test_the_original_word_timing_as_hand_lines() -> None:
    kept = [{"text": "a b", "words": [
        {"text": "a", "start": 5.0, "end": 5.4, "o_start": 7.0, "o_end": 7.4},
        {"text": "b", "start": 5.5, "end": 6.0, "o_start": 7.5,
         "o_end": 8.0}]},
        {"text": "c", "words": []}]
    lines = jamendo_trial.original_hand_lines(kept)
    assert len(lines) == 1 and lines[0]["text"] == "a b"
    assert [p["start"] for p in lines[0]["syllables"]] == [7.0, 7.5]


def test_the_round_and_the_report_know_it() -> None:
    import inspect

    assert 'out["original"]' in inspect.getsource(jamendo_trial.run_round)
    results = {"k": {"original": {"starts": [1.0, 2.0], "hand": [1.1, 3.0],
                                  "words": [4, 3]}}}
    text = jamendo_trial.original_text(results, [{"name": "Song",
                                                  "key": "k"}])
    assert "| Song | 50% (2) | 75% (4) |" in text
    assert jamendo_trial.original_text({}, [{"name": "S", "key": "k"}]) == ""


def test_the_last_pass_leaves_complete_discs_alone() -> None:
    import inspect

    from modules import cdg_survey

    source = inspect.getsource(cdg_survey.final_pass)
    assert 'numbers.get("complete") == "yes"' in source
    assert "not test_panel.REMEASURE" in source
