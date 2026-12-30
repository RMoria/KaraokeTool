"""v1.0.361: what subtitle makers do - a line begins with the sound of the
voice and breaks where a sentence may break; Qwen3-ASR as a listener."""
from __future__ import annotations

import ast
import json
import math
import struct
import wave as waves
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_version() -> None:
    from modules import __version__

    assert __version__


def _voice(path: Path, parts, length: float) -> Path:
    rate = 16000
    with waves.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes(b"".join(struct.pack("<h", int(
            12000 * math.sin(at * 0.2)) if any(
                a <= at / rate < b for a, b in parts) else 0)
            for at in range(int(rate * length))))
    return path


def test_where_the_voice_sounds(tmp_path) -> None:
    from modules import ffmpeg, voice_sound as v

    if ffmpeg.find_executable("ffmpeg") is None:
        pytest.skip("no ffmpeg here")
    # a blip of 0.05 s, and a breath of 0.08 s that is no silence
    path = _voice(tmp_path / "v.wav", [(1.0, 2.0), (2.08, 3.0), (4.0, 4.03),
                                       (5.0, 6.0)], 7.0)
    loud = v.loudness(path)
    assert len(loud) == 350 and v.unpacked(v.packed(loud)) == loud
    found = v.stretches(loud, 60)
    assert [(round(a, 1), round(b, 1)) for a, b in found] == [
        (1.0, 3.0), (5.0, 6.0)]
    assert v.for_songs({"a": str(path), "b": str(tmp_path / "no.mp3")}) == {
        "loud": {"a": v.packed(loud), "b": ""}}
    assert v.unpacked("nonsense") == b"" == v.unpacked(None)


def _loud(parts, length):
    return bytes(200 if any(a <= at * 0.02 < b for a, b in parts) else 0
                 for at in range(int(length / 0.02)))


def _line(*words):
    rows = [{"text": text, "start": start, "end": end, "syllables": [
        {"text": text, "start": start, "end": end}]}
        for text, start, end in words]
    return {"start": rows[0]["start"], "end": rows[-1]["end"], "words": rows}


def test_a_line_begins_and_ends_with_the_voice() -> None:
    from modules import voice_sound as v

    loud = _loud([(1.0, 3.0), (5.0, 6.5)], 9.0)
    lines = [_line(("een", 1.2, 1.5), ("twee", 2.0, 2.4)),
             _line(("drie", 4.8, 5.4), ("vier", 5.6, 8.0))]
    assert v.on_voice(lines, loud, v.Rule(20, 0.3, 0.3)) == 2
    assert lines[0]["start"] == pytest.approx(1.0)
    assert lines[0]["words"][0]["syllables"][0]["start"] == lines[0]["start"]
    assert lines[0]["end"] == pytest.approx(3.0)    # held till it is silent
    assert lines[1]["start"] == pytest.approx(5.0)
    assert lines[1]["end"] == pytest.approx(6.5)    # not on into the music
    # too far away, timed by somebody else, or no rule: as it was
    far = [_line(("een", 1.5, 1.9))]
    assert v.on_voice(far, loud, v.Rule(20, 0.3, 0.3)) == 0
    his = [_line(("een", 1.2, 1.5), ("twee", 2.0, 2.4))]
    v.on_voice(his, loud, v.Rule(20, 0.3, 0.3), {0})
    assert his[0]["start"] == 1.2
    assert v.on_voice(his, loud, None) == 0


def test_the_rule_is_learned_and_only_kept_when_it_helps(tmp_path) -> None:
    from modules import voice_sound as v

    def songs(late):
        out = []
        for number in range(20):
            begins = [2.0 + 4 * n + number * 0.01 for n in range(8)]
            loud = _loud([(b, b + 2.0) for b in begins], 40.0)
            out.append((loud, [(b + late, b) for b in begins]))
        return out
    found = v.learn(songs(0.25))
    assert found["rule"] and found["after"] > 0.95 > found["before"]
    (tmp_path / v.RULE_FILE).write_text(json.dumps(found))
    rule = v.rule_of(tmp_path)
    assert rule.back >= 0.25 and abs(rule.lag) <= 0.03
    assert v.learn(songs(0.0))["rule"] is None      # it was right already
    assert v.learn(songs(0.25)[:4])["rule"] is None     # too few
    assert v.rule_of(tmp_path / "nowhere") is None


def test_a_line_does_not_end_on_an_article() -> None:
    from modules import sure_words as w

    said = ("ik loop door de straat en ik zie een huis met mijn "
            "naam want daar woon ik al een tijd met de kat").split()
    words = [[word, 0.4 * at] for at, word in enumerate(said)]
    for line in w.lines_of(words):
        assert line[-1][0] not in ("de", "een", "mijn", "en", "met")
    assert len(w.LINE_WEIGHTS) == len(w.LINE_WEIGHTS_PLAIN) == 19 == len(
        (1,) * 11 + (1,) * 3 * len(w.BESIDE) + (1, 1))


def test_the_other_listeners_say_where_a_line_begins() -> None:
    from modules import sure_words as w

    said = "zij lopen samen naar buiten daar schijnt altijd weer zon".split()
    words = [[word, 0.4 * at] for at, word in enumerate(said)]
    written = ["Zij", "lopen", "samen", "naar", "buiten.", "Daar", "schijnt",
               "altijd", "weer", "zon."]
    others = {name: [[word, 0.4 * at] for at, word in enumerate(written)]
              for name in w.BESIDE}
    assert [len(line) for line in w.lines_of(words, others)] == [5, 5]


def test_the_lines_of_the_lyrics_are_the_lines(tmp_path, monkeypatch) -> None:
    from modules import heard_timing as h, lyrics_fetch

    text = ["een twee drie", "vier vijf", "zes zeven acht negen", "tien elf"]
    monkeypatch.setattr(lyrics_fetch, "load_cached", lambda *_a:
                        lyrics_fetch.Reference("A", "B", text, [], []))
    monkeypatch.setattr(h, "_heard_sheet", lambda _s: [])
    sheets = h.sheet(tmp_path / "A - B.mp3")
    assert [len(line) for line in sheets[0]] == [3, 2, 4, 2]
    words = " ".join(text).split()
    data = {"words": [[word, None] for word in words], "lyrics": True,
            "whisper": [[word, 0.5 * at] for at, word in enumerate(words)]}
    made = h.time_song(data, [], {}, sheets)
    assert [len(line["words"]) for line in made["lines"]] == [3, 2, 4, 2]
    # another text is not it
    assert h.by_sheet(["heel", "iets", "anders"] * 5, sheets) == []


def test_the_voice_goes_into_the_times(tmp_path, monkeypatch) -> None:
    from modules import heard_timing as h, voice_sound as v

    monkeypatch.setattr(h, "timed_before", lambda _m: [])
    words = "een twee drie vier".split()
    data = {"words": [[word, None] for word in words],
            "whisper": [[word, 0.8 + 0.5 * at]
                        for at, word in enumerate(words)],
            "loud": v.packed(_loud([(1.0, 3.4)], 6.0))}
    plain = dict(data)
    assert h.give(tmp_path / "A - B.mp3", plain, {})
    assert h.give(tmp_path / "A - B.mp3", data, {}, v.Rule(20, 0.6, 0.3))
    assert data["lines"][0]["start"] == pytest.approx(1.0)
    assert plain["lines"][0]["start"] > 1.05
    assert not h.give(tmp_path / "A - B.mp3", data, {}, v.Rule(20, 0.6, 0.3))


def test_a_song_to_measure_by_is_laid_again_for_its_voice(monkeypatch,
                                                          tmp_path) -> None:
    from modules import heard_timing as h

    mp3 = tmp_path / "A - B.mp3"
    mp3.write_bytes(b"x")
    laid = {"of": h.of_words(["een"]), "mms": [[1.0, 1]],
            "whisperx": [[1.0, 1]]}
    data = {"words": [["een", 1.0]], "lyrics": True, "laid": laid,
            "timed_from": {"usdb": 1.0}, "loud": ""}
    monkeypatch.setattr(h, "_read", lambda _p: data)
    songs = [(tmp_path / "x.json", mp3)]
    assert h.to_lay(songs, lambda: False) == songs
    data["loud"] = "x"
    assert h.to_lay(songs, lambda: False) == []


def test_qwen_listens_in_the_trial() -> None:
    from modules import dutch_listeners as d

    ast.parse(d.QWEN_RUNNER)
    assert {"qwen3", "qwen3s"} <= set(d.SYSTEMS) & set(d.MODEL_ROOM) == \
        set(d.SYSTEMS)
    assert "qwen3" in d.BIG and "qwen3s" not in d.BIG


def test_the_task_is_known_on_the_storage() -> None:
    from modules import storage_host, voice_sound

    assert "voice_loud" in storage_host.TASKS
    assert storage_host._tasks()["voice_loud"] is voice_sound.for_songs
