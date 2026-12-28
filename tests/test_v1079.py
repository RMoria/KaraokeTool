"""v1.0.79: the KaraFun videos towards 100 % (K.1)."""
from __future__ import annotations

import json
from pathlib import Path

from modules import video_check, video_lyrics

ROOT = Path(__file__).resolve().parents[1]


class _Ref:
    def __init__(self, lines):
        self.lines = lines

    def words(self):
        return " ".join(self.lines).lower().split()


def _read(lines):
    out = []
    for number, (text, timed) in enumerate(lines):
        words = [video_lyrics.WordTime(w, number + i * 0.3,
                                       number + i * 0.3 + 0.2)
                 for i, w in enumerate(text.split())] if timed else []
        out.append(video_lyrics.LyricLine(text, number, number + 2,
                                          "front" if timed else "line",
                                          words, box=(0, 0, 10, 10)))
    return video_lyrics.VideoLyrics("v.mp4", 60.0, out)


def test_a_video_read_completely_is_complete() -> None:
    ref = _Ref(["I love you so", "hold me now"])
    found = video_check.check(_read([("I lave you so", True),
                                       ("hold me now", True)]), ref)
    assert found["numbers"]["complete"] == "yes"
    assert found["lines"][0]["text"] == "I love you so"
    assert found["lines"][0]["words"][1]["read"] == "lave"
    assert found["pairs"] == [("lave", "love")]
    assert found["review"] == []


def test_what_is_missing_is_to_be_checked() -> None:
    ref = _Ref(["I love you so", "hold me now", "never let go"])
    # v1.0.107 (I3): one unknown word in a gap of one becomes the lyrics'
    # word; two in a gap of one stay unconfirmed
    found = video_check.check(_read([("I love you so", True),
                                       ("hold me qzx wvt", False)]), ref)
    assert found["numbers"]["complete"] == ""
    whys = [row[-1] for row in found["review"]]
    # v1.0.80: a line without a colour front said so; v1.0.164: it gets
    # the timing of the line
    assert "unconfirmed" in whys and "no_front" not in whys
    assert found["lines"][1]["timing"] == "line"
    assert any(why.startswith("lines_missing") for why in whys)
    nothing = video_check.check(_read([("la", True)]), None)
    assert nothing["review"][-1][-1] == "no_lyrics"


def test_the_karafun_videos_and_the_new_ones(tmp_path) -> None:
    (tmp_path / "karafun").mkdir()
    (tmp_path / "karafun" / "Karaoke A - B.mp4").write_bytes(b"v")
    (tmp_path / "other.mp4").write_bytes(b"v")
    (tmp_path / "made.mp4").write_bytes(b"v")
    found = video_check.karafun_videos(tmp_path, {"made.mp4": "KaraFun"})
    assert sorted(p.name for p in found) == ["Karaoke A - B.mp4", "made.mp4"]
    place = video_check.check_folder(tmp_path)
    place.mkdir()
    (place / video_check.CHECKED).write_text(json.dumps(
        {"made.mp4": {"complete": ""}}))
    assert [p.name for p in video_check.new_videos(
        tmp_path, {"made.mp4": "KaraFun"})] == ["Karaoke A - B.mp4"]


def test_a_complete_video_moves_with_its_text_and_timing(
        tmp_path, monkeypatch) -> None:
    # v1.0.111: with its sound as it was (taken by ffmpeg, here by hand)
    monkeypatch.setattr(video_check, "keep_sound",
                        lambda video, folder, stem: (
                            folder / f"{stem}.m4a").write_bytes(b"m")
                        and folder / f"{stem}.m4a")
    videos = tmp_path / "karaokevideo"
    (videos / "karafun").mkdir(parents=True)
    video = videos / "karafun" / "A - B.mp4"
    video.write_bytes(b"v")
    lines = video_check.check(_read([("hold me now", True)]),
                                _Ref(["hold me now"]))["lines"]
    assert video_check.move_complete(videos, video, lines)
    target = tmp_path / "karafun_read"
    # v1.0.87: a ledger remembers the video; v1.0.125: it stays beside
    assert sorted(p.name for p in target.iterdir()) == [
        "A - B.m4a", "A - B.mp4", "A - B.timing.json", "A - B.txt",
        "read.json"]
    timing = json.loads((target / "A - B.timing.json").read_text())
    assert timing["lines"][0]["words"][2]["text"] == "now"
    # v1.0.124: both at 100 % - the better (here bigger) one stays, a
    # worse one goes aside
    video.write_bytes(b"again")
    assert video_check.move_complete(videos, video, lines)
    video.write_bytes(b"")
    assert not video_check.move_complete(videos, video, lines)
    assert not video.exists()


def test_k1_is_in_the_panel_and_new_videos_are_watched() -> None:
    import os as _os

    import pytest as _pytest

    if _os.environ.get("KT_NO_PRIVATE"):
        _pytest.skip("v1.0.271: the KaraFun tests are private")
    from modules import cdg_watch, experiments

    assert "K.1" in [a.code for a in experiments.actions()]
    assert "K.1" in cdg_watch.FIRST_CODES
    source = (ROOT / "modules" / "cdg_watch.py").read_text(encoding="utf-8")
    assert "video_check.new_videos" in source
