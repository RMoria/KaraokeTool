"""v1.0.68: karaoke CDs straight into videos (C.4), the letters made
smooth before they are read, and tests going on in the order they ran."""
from __future__ import annotations

import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from modules import cdg, cdg_render, cdg_text, cdg_videos


def _packet(instruction: int, data: list[int]) -> bytes:
    return bytes([0x09, instruction, 0, 0]) + bytes(
        (list(data) + [0] * 16)[:16]) + bytes(4)


def _palette() -> bytes:
    colours = {0: (0, 0, 0), 2: (0, 15, 15), 1: (15, 0, 15)}
    data = []
    for k in range(8):
        r, g, b = colours.get(k, (0, 0, 0))
        data += [((r & 15) << 2) | ((g >> 2) & 3), ((g & 3) << 4) | (b & 15)]
    return _packet(30, data)


def _song(seconds: float = 3.0) -> bytes:
    """A line of eight tiles in colour 2, lit one by one (XOR to 1)."""
    stream = _palette() + _packet(1, [0])
    letter = [0b011110] * 12
    for col in range(8):
        stream += _packet(6, [0, 2, 8, 10 + col] + letter)
    for col in range(8):
        target = int((0.5 + 0.2 * col) * cdg.RATE)
        while len(stream) // 24 < target:
            stream += bytes(24)
        stream += _packet(38, [0, 3, 8, 10 + col] + letter)
    while len(stream) // 24 < int(seconds * cdg.RATE):
        stream += bytes(24)
    return stream


def _audio(path: Path, seconds: float = 3.0) -> Path:
    import soundfile

    soundfile.write(str(path), np.zeros(int(44100 * seconds)), 44100)
    return path


# -- tests go on in the order they ran ------------------------------------------

def test_a_resume_keeps_the_order_of_the_run() -> None:
    from modules import gui

    source = inspect.getsource(gui.MainWindow._resume_tests)
    assert 'found["codes"]' in source


# -- smooth letters before reading --------------------------------------------

def test_the_reader_reads_smooth_letters() -> None:
    mask = np.zeros((12, 12), bool)
    mask[2:10, 3:5] = True
    picture = np.asarray(cdg._picture(mask))
    assert picture.shape == (48, 48)
    assert set(np.unique(picture)) <= {0, 255}
    assert cdg.READER_VERSION >= "2"


def test_a_reading_of_an_older_reader_is_read_again(tmp_path) -> None:
    disc = tmp_path / "SF001-01 - A - B.cdg"
    disc.write_bytes(b"x" * 48)
    song = {"lines": [], "singers": {}}
    cdg_text.save(tmp_path, disc, song, {}, "1:tesseract", "A", "B")
    assert cdg_text.load(tmp_path, disc, "1") is not None
    assert cdg_text.load(tmp_path, disc, "1:rapidocr") is not None
    assert cdg_text.load(tmp_path, disc, "2") is None


# -- the disc drawn straight --------------------------------------------------

def test_the_player_plays_the_disc() -> None:
    player = cdg_render.Player(_song())
    assert player.play_to(0.1)
    assert (player.screen == 2).sum() > 0
    player.play_to(3.0)
    assert (player.screen == 1).sum() > 0          # lit
    assert not player.play_to(3.0)


def test_the_colours_get_their_part() -> None:
    reading = cdg.read(_song())
    look = cdg_render.Look()
    parts = cdg_render.colour_parts(reading, {}, look)
    assert parts[(0, 255, 255)] == tuple(look.before)      # waiting
    assert parts[(255, 0, 255)] == tuple(look.sung)        # sung
    from modules import video

    duet = cdg_render.colour_parts(reading, {(0, 255, 255): "B"}, look)
    assert duet[(0, 255, 255)] == video.singer_colour("B")


@pytest.mark.parametrize("smoother", cdg_render.SMOOTHERS)
def test_a_disc_becomes_a_video(tmp_path, smoother, monkeypatch) -> None:
    from modules import ffmpeg

    if ffmpeg.find_executable("ffmpeg") is None:
        pytest.skip("no ffmpeg here")
    monkeypatch.setattr(cdg, "reader", lambda: None)
    disc = tmp_path / "disc.cdg"
    disc.write_bytes(_song(3.0))
    look = cdg_render.Look(width=320, height=180, fps=10, smoother=smoother)
    target = tmp_path / "out" / "video.mp4"
    found = cdg_render.render(disc, _audio(tmp_path / "a.wav"), target,
                              look, "Title", "Artist")
    assert target.is_file() and target.stat().st_size > 1000
    assert found["duration"] == pytest.approx(3.0, abs=0.1)
    assert not list(target.parent.glob("*.part.mp4"))


def test_a_disc_without_lines_says_so(tmp_path) -> None:
    disc = tmp_path / "empty.cdg"
    disc.write_bytes(bytes(24 * 300))
    with pytest.raises(cdg.CdgError):
        cdg_render.render(disc, tmp_path / "a.wav", tmp_path / "v.mp4",
                          cdg_render.Look())


# -- C.4 ------------------------------------------------------------------------

def test_the_order_and_what_is_left_to_make(tmp_path) -> None:
    discs = tmp_path / "karaokecd"
    discs.mkdir()
    for name in ("SF001-01 - A - One", "SF001-02 - B - Two",
                 "SF001-03 - C - Three"):
        (discs / f"{name}.cdg").write_bytes(b"x")
    (discs / "SF001-01 - A - One.mp3").write_bytes(b"x")
    (discs / "SF001-02 - B - Two.mp3").write_bytes(b"x")
    cdg_videos.write_order(discs, {"all": True})
    left = cdg_videos.chosen_discs(discs, cdg_videos.read_order(discs))
    assert [disc.stem for disc in left] == ["SF001-01 - A - One",
                                            "SF001-02 - B - Two"]
    cdg_videos.target_of(discs, left[0]).parent.mkdir(exist_ok=True)
    cdg_videos.target_of(discs, left[0]).write_bytes(b"made")
    cdg_videos.write_order(discs, {"discs": ["SF001-01 - A - One.cdg",
                                             "SF001-02 - B - Two.cdg"]})
    left = cdg_videos.chosen_discs(discs, cdg_videos.read_order(discs))
    assert [disc.stem for disc in left] == ["SF001-02 - B - Two"]


def test_a_round_makes_one_video(tmp_path, monkeypatch) -> None:
    from modules import ffmpeg, queue_jobs

    if ffmpeg.find_executable("ffmpeg") is None:
        pytest.skip("no ffmpeg here")
    monkeypatch.setattr(cdg, "reader", lambda: None)
    folder = tmp_path / "files" / "cdg_video" / "x"
    folder.mkdir(parents=True)
    (folder / "disc.cdg").write_bytes(_song(2.0))
    _audio(folder / "audio.wav", 2.0)
    from dataclasses import asdict

    look = asdict(cdg_render.Look(width=320, height=180, fps=10))
    queue = SimpleNamespace(root=tmp_path,
                            out_dir=lambda job: tmp_path / "out" / job)
    answer = cdg_videos.run_round(
        {"id": "x", "payload": {"folder": "files/cdg_video/x",
                                "files": {"cdg": "disc.cdg",
                                          "audio": "audio.wav"},
                                "look": json.loads(json.dumps(look)),
                                "title": "T", "artist": "A"}},
        queue, lambda: False)
    assert answer["video"] == "video.mp4"
    assert (tmp_path / "out" / "x" / "video.mp4").is_file()
    assert queue_jobs.handlers()[cdg_videos.JOB_KIND] is \
        cdg_videos.run_round


def test_c4_is_an_experiment_with_a_choice() -> None:
    from modules import experiments, gui, test_panel

    # v1.0.83: a button on the video tab, run like a test
    assert "C.4" not in [action.code for action in experiments.actions()]
    assert "C.4" in [a.code for a in test_panel.runnable_actions()]
    assert "_make_cdg_videos" in inspect.getsource(gui)
