"""v1.0.284: C.20 - the songs without text on the screen, listened to."""
import json
from pathlib import Path

from modules import listen_rest, video_check


def test_silent_videos(tmp_path: Path):
    videos = tmp_path / "videos"
    place = video_check.check_folder(videos)
    place.mkdir(parents=True)
    for name in ("a.mp4", "b.mp4", "c.mp4"):
        (videos / name).write_bytes(b"x")
    (place / "overzicht_V.1.csv").write_text(
        "video;lines_read\na.mp4;0\nb.mp4;12\nc.mp4;\ngone.mp4;0\n",
        encoding="utf-8-sig")
    found = [path.name for path in listen_rest.silent_videos(videos)]
    assert found == ["a.mp4", "c.mp4"]


def test_unseen_discs_and_back(tmp_path: Path):
    folder = tmp_path / "_to_delete" / "no_graphics_20261215" / "Disc 1"
    folder.mkdir(parents=True)
    (folder / "Song (No Graphics).mp3").write_bytes(b"x")
    (folder / "Song (No Graphics).cdg").write_bytes(b"y")
    (folder / "note.txt").write_text("z")
    found = listen_rest.unseen_discs(tmp_path)
    assert [path.name for path in found] == ["Song (No Graphics).mp3"]
    back = listen_rest.back_out(found[0], tmp_path)
    assert back == tmp_path / "luisteren" / "Song (No Graphics).mp3"
    assert back.exists() and back.with_suffix(".cdg").exists()
    assert not found[0].exists()


def test_summary(tmp_path: Path):
    timing = tmp_path / "timing"
    timing.mkdir()
    (timing / "a.json").write_text(json.dumps(
        {"kind": "video", "sung": True, "heard": 80, "lyrics": True,
         "words": [["x", 1, True, True]] * 10}))
    (timing / "b.json").write_text(json.dumps(
        {"kind": "disc", "sung": False, "heard": 3, "words": []}))
    text = listen_rest.summary(tmp_path, timing)
    assert "C.20" in text and (tmp_path / "c20.csv").exists()


def test_registered_and_together():
    from modules import experiments, round_order

    assert "C.20" in [action.code for action in experiments.actions()]
    assert any("C.20" in group and "C.19" in group
               for group in round_order.TOGETHER)
