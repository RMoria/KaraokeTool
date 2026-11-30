"""v1.0.80: CD rounds per test, B800 freer, KaraFun: the echo lines, the
word times between the measured ones, the sound."""
from __future__ import annotations

from pathlib import Path

from modules import karafun_check, video_lyrics

ROOT = Path(__file__).resolve().parents[1]


def test_cd_rounds_are_named_and_kept_per_test() -> None:
    source = (ROOT / "modules" / "cdg_survey.py").read_text(encoding="utf-8")
    assert 'job_id(f"cdg|{code}|{version}|{disc.name}")' in source
    assert 'queue.files / "cdg" / slug / job_id' in source
    assert '_clear_files(queue, f"cdg/{slug}")' in source


def _line(text, kind, words=(), at=0.0):
    return video_lyrics.LyricLine(text, at, at + 3, kind, [
        video_lyrics.WordTime(w, s, e) for w, s, e in words])


def test_a_line_shown_before_it_is_sung_is_no_line_to_time() -> None:
    sung = _line("hold me now", "front",
                 [("hold", 1.0, 1.3), ("me", 1.3, 1.5), ("now", 1.5, 2.0)])
    read = video_lyrics.VideoLyrics("v", 10, [
        _line("hold me now", "line"), sung, _line("never let go", "line")])
    class Ref:
        lines = ["hold me now", "never let go"]

        def words(self):
            return " ".join(self.lines).split()
    found = karafun_check.check(read, Ref())
    assert found["numbers"]["echoes"] == 1
    assert [line["text"] for line in found["lines"]] == ["hold me now",
                                                        "never let go"]
    # v1.0.164: the line without a front is timed by the line
    assert found["lines"][1]["timing"] == "line"


def test_words_the_front_missed_get_a_time_between() -> None:
    line = _line("hold me right now", "front",
                 [("hold", 1.0, 1.3), ("now", 2.0, 2.4)])
    times = karafun_check._word_times(line, line.text.split())
    assert times[0] == (1.0, 1.3, False) and times[3] == (2.0, 2.4, False)
    assert times[1][2] and times[2][2]
    assert 1.3 <= times[1][0] < times[2][0] < 2.0
    assert karafun_check._word_times(_line("a b", "line"), ["a", "b"]) == \
        [None, None]


def test_the_sound_is_kept_as_it_was(monkeypatch, tmp_path) -> None:
    # v1.0.111: no mp3 any more - the sound is copied, its type by codec
    from modules import ffmpeg, proc

    calls = []

    class Sound:
        def __init__(self, codec, duration):
            self.codec, self.duration = codec, duration

    sounds = {"v.mp4": Sound("aac", 200.0), "w.mp4": Sound("opus", 200.0),
              "x.mp4": Sound("aac", 260.0)}

    def probe(path):
        return sounds.get(Path(path).name) or Sound("x", 199.8)

    def run(command, **kw):
        calls.append(command)
        Path(command[-1]).write_bytes(b"sound")

    monkeypatch.setattr(ffmpeg, "probe", probe)
    monkeypatch.setattr(ffmpeg, "_tool", lambda name: name)
    monkeypatch.setattr(proc, "run", run)
    made = karafun_check.keep_sound(tmp_path / "v.mp4", tmp_path, "v")
    assert made == tmp_path / "v.m4a" and made.exists()
    assert calls[-1][calls[-1].index("-c:a") + 1] == "copy"
    assert karafun_check.keep_sound(tmp_path / "w.mp4", tmp_path, "w") \
        == tmp_path / "w.opus"
    # too short: nothing kept
    assert karafun_check.keep_sound(tmp_path / "x.mp4", tmp_path, "x") \
        is None
    assert not list(tmp_path.glob("x.*"))
    assert karafun_check.sound_of(tmp_path, "w") == tmp_path / "w.opus"


def test_b800_may_move_past_the_first_syllable() -> None:
    from modules import pipeline

    assert pipeline.VOICE_MARGIN <= 0.08
    source = (ROOT / "modules" / "pipeline.py").read_text(encoding="utf-8")
    assert "nxt - VOICE_WORD_LEAST_S" in source
