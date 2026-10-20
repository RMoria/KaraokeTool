"""v1.0.53: words laid again in a line a source placed (B752), the margin
of the hand timing (B753), a broken model file set aside (B754) and music
dips where the voice sings alone left out (B755)."""
from __future__ import annotations

import numpy as np

from modules import jamendo_trial as jt
from modules import model_register
from modules import pipeline
from modules import separation
from modules import separation_trial as st
from modules import timing as tim


def _line(start, end, index=0):
    return tim.TimedLine(index, "one two", False,
                         (tim.Syllable("one ", start, start + 0.5),
                          tim.Syllable("two", start + 0.5, end)),
                         quality="high")


def test_the_lines_a_repair_moved_are_found() -> None:
    before = [_line(1.0, 2.0), _line(3.0, 4.0, 1), _line(5.0, 6.0, 2)]
    after = [before[0], _line(3.5, 4.5, 1), before[2]]
    assert pipeline.moved_rows(before, after) == [1]


def test_b752_is_off_and_measured() -> None:
    assert not model_register.enabled("B752") or \
        "B752" in jt.MEASURED_VARIANTS["sources_words"]
    assert "B752" not in jt.MEASURED_VARIANTS["sources"]


def _hand(texts, starts):
    return [{"text": text, "hand": start} for text, start in
            zip(texts, starts)]


def test_the_hands_margin_comes_from_its_repeats() -> None:
    rng = np.random.default_rng(1)
    texts, starts, at = [], [], 0.0
    for chorus in range(6):
        for n, text in enumerate(("we sing", "all night", "so long")):
            texts.append(text)
            starts.append(at + 2.5 * n + rng.normal(0.0, 0.1))
        texts.append(f"verse {chorus}")
        starts.append(at + 9.0)
        at += 20.0
    pairs = jt.noise_pairs(_hand(texts, starts))
    assert len(pairs) >= 10
    margin = jt.hand_margin(pairs)
    assert 0.05 < margin < 0.2


def test_too_few_repeats_give_no_margin() -> None:
    assert jt.hand_margin([0.1, -0.1]) is None


def test_a_broken_model_file_is_set_aside(tmp_path) -> None:
    model = tmp_path / "model_x.ckpt"
    model.write_bytes(b"half")
    moved = separation.set_aside_broken_models(
        tmp_path, "PytorchStreamReader failed reading zip archive: failed "
        "finding central directory", ["model_x.ckpt"])
    assert moved and not model.exists()
    assert separation.set_aside_broken_models(
        tmp_path, "something else", ["model_y.ckpt"]) == []


def test_a_dip_where_the_voice_sings_alone_is_left_out() -> None:
    rate = 8000
    seconds = 10
    t = np.arange(rate * seconds) / rate
    voice = (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
    band = (0.3 * np.sin(2 * np.pi * 110 * t)).astype(np.float32)
    band[2 * rate:4 * rate] = 0.0                    # band stops: sung alone
    mix = voice + band
    spans = [(2.0, 4.0), (6.0, 7.0)]
    voice2 = voice.copy()
    voice2[6 * rate:7 * rate] *= 0.01                # here the voice is gone
    kept = st.without_voice_alone(spans, voice2[:, None], rate,
                                  mix[:, None], rate)
    assert kept == [(6.0, 7.0)]


# -- E.5 ----------------------------------------------------------------------

def _e5():
    import pytest

    from modules import plugins

    if not plugins.installed():
        pytest.skip("private parts not installed")
    return pytest.importorskip("private.karaoke_subtitles")


def test_e5_reads_subtitles_and_joins_a_lit_line() -> None:
    e5 = _e5()
    vtt = ("WEBVTT\n\n00:00:01.000 --> 00:00:02.000\n<c>la</c> la\n\n"
           "00:00:02.000 --> 00:00:03.500\nla <c>la</c>\n\n"
           "00:00:04.000 --> 00:00:06.000\nother line\n")
    cues = e5.parse_vtt(vtt)
    assert [(a, b) for a, b, _ in cues] == [(1.0, 3.5), (4.0, 6.0)]
    assert e5.as_lrc(cues).startswith("[00:01.00]")


def test_e5_keeps_only_karaoke_videos_with_subtitles() -> None:
    import json

    e5 = _e5()
    asked = []

    def get(url):
        asked.append(url)
        return json.dumps({"items": [
            {"id": {"videoId": "a"}, "snippet": {"title": "Song (Karaoke)",
                                                 "channelTitle": "K"}},
            {"id": {"videoId": "b"}, "snippet": {"title": "Song live",
                                                 "channelTitle": "L"}}]})

    found = e5.search("Band", "Song", {"api_key": "x"}, get)
    assert [v["id"] for v in found] == ["a"]
    assert "videoCaption=closedCaption" in asked[0]


# -- B756 ---------------------------------------------------------------------

def test_a_note_begins_where_the_voice_starts_or_steps() -> None:
    from modules import note_onsets as no

    hop = 0.02
    f0 = [np.nan] * 10 + [220.0] * 30 + [262.0] * 30 + [np.nan] * 5
    voiced = [not np.isnan(x) for x in f0]
    found = no.note_starts_of(f0, voiced, hop)
    assert found[0] == pytest_approx(0.2)
    assert any(abs(s - 0.8) < 0.03 for s in found)


def pytest_approx(value):
    import pytest

    return pytest.approx(value, abs=0.03)


def test_a_syllable_moves_onto_a_near_note() -> None:
    from modules import note_onsets as no

    line = tim.TimedLine(0, "la la", False,
                         (tim.Syllable("la ", 1.0, 1.5),
                          tim.Syllable("la", 1.5, 2.0)), quality="high")
    out, moved = no.snap_syllables([line], [1.58, 3.0])
    assert moved == 1
    assert out[0].syllables[1].start == 1.58
    assert out[0].syllables[0].end == 1.58


# -- B758 / B759 --------------------------------------------------------------

def test_two_aligners_meet_in_the_middle_when_they_agree() -> None:
    from modules import mms_align

    first = [["één", 1.0, 1.4, 0.9], ["twee", 2.0, 2.4, 0.9]]
    second = [["een", 1.2, 1.5, 0.8], ["twee", 3.0, 3.3, 0.8]]
    both = mms_align.together(first, second)
    assert both[0][1] == 1.1
    assert both[1][1] == 2.0                          # too far apart
    assert mms_align.romanize("Één's") == "een's"


def test_a_doubtful_line_goes_onto_the_beat() -> None:
    sure = tim.TimedLine(0, "a", False, (tim.Syllable("a", 1.0, 2.0),),
                         quality="high")
    doubt = tim.TimedLine(1, "b", False, (tim.Syllable("b", 3.1, 4.0),),
                          quality="sentence")
    grid = pipeline.beat_grid([0.0, 1.0, 2.0, 3.0, 4.0])
    out, moved = pipeline.lines_to_grid([sure, doubt], grid)
    assert moved == 1 and out[1].start == 3.0 and out[0] is sure


def test_a_time_warp_follows_a_karaoke_that_runs_later() -> None:
    from modules import align
    from modules.config import AlignSettings

    rng = np.random.default_rng(3)
    song = rng.random((12, 4000)).astype(np.float32)
    later = np.concatenate([song[:, :1] * 0 + song[:, :86],        # 2 s lead
                            song], axis=1)[:, :4000]
    windows = align._dtw_windows(song, later, AlignSettings())
    assert windows
    middle = [w.offset for w in windows[2:-2]]
    assert abs(float(np.median(middle)) - 86 * align._FRAME_S) < 0.4
