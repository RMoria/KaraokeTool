"""v1.0.30: the lyrics and their timing read out of a karaoke video.

The pictures are drawn here: a line of text appears, fills with colour from
left to right while it is sung, and goes away. The text reader is a stand-in
that knows where the line stands; what is tested is everything after it.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from modules import video_lyrics as vl

WIDTH, HEIGHT = 640, 360
FPS = 10.0
TEXT = "Sing a song for me"
ORIGIN = (80, 150)
SIZE = 36


def _font(size: int = SIZE):
    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _box(text: str = TEXT, origin=ORIGIN) -> tuple[int, int, int, int]:
    draw = ImageDraw.Draw(Image.new("RGB", (WIDTH, HEIGHT)))
    return draw.textbbox(origin, text, font=_font())


BOX = _box()


def _picture(text: str | None, share: float, origin=ORIGIN,
             size: int = SIZE) -> np.ndarray:
    """A dark picture with ``text`` in white, the first ``share`` of its
    width filled yellow."""
    image = Image.new("RGB", (WIDTH, HEIGHT), (30, 20, 70))
    if text:
        font = _font(size)
        draw = ImageDraw.Draw(image)
        draw.text(origin, text, font=font, fill=(255, 255, 255))
        if share > 0:
            left, top, right, bottom = draw.textbbox(origin, text, font=font)
            cut = left + (right - left) * share
            sung = Image.new("RGB", (WIDTH, HEIGHT), (30, 20, 70))
            ImageDraw.Draw(sung).text(origin, text, font=font,
                                      fill=(255, 220, 0))
            region = (0, 0, int(cut), HEIGHT)
            image.paste(sung.crop(region), region[:2])
            # the part of the letters that is not sung stays white; paste
            # only the letter pixels of the sung layer
            layer = np.array(sung)
            back = np.array(image)
            letters = (layer != (30, 20, 70)).any(axis=2)
            columns = np.arange(WIDTH) < cut
            take = letters & columns[None, :]
            back[take] = layer[take]
            image = Image.fromarray(back)
    return np.array(image)


def _frames(text: str, *, appear=1.0, vanish=6.0, sing=(2.0, 4.0),
            start=0.0, end=7.0):
    """Frames of a line that appears, is sung between ``sing`` and goes."""
    frames = []
    for number in range(int(round(start * FPS)), int(round(end * FPS))):
        moment = number / FPS
        if appear <= moment < vanish:
            share = min(1.0, max(0.0, (moment - sing[0])
                                 / (sing[1] - sing[0])))
            frames.append((moment, _picture(text, share)))
        else:
            frames.append((moment, _picture(None, 0)))
    return frames


def _occurrence(first=1.0, last=5.0) -> vl.Occurrence:
    return vl.Occurrence(TEXT, BOX, first, last)


def test_a_front_gives_the_time_of_every_word() -> None:
    line = vl.follow(_occurrence(), _frames(TEXT))
    assert line is not None and line.kind == "front"
    assert line.appear == pytest.approx(1.0, abs=0.15)
    assert line.vanish == pytest.approx(6.0, abs=0.2)
    assert [w.text for w in line.words] == TEXT.split()
    starts = [w.start for w in line.words]
    assert starts == sorted(starts)
    # sung evenly between 2 s and 4 s: the first word is sung first, the last
    # one last, and the whole line takes about the two seconds it took
    assert line.sung_start == pytest.approx(2.0, abs=0.35)
    assert line.sung_end == pytest.approx(4.0, abs=0.35)
    assert line.words[0].end < line.words[-1].start


def test_a_line_that_only_shows_has_no_word_times() -> None:
    frames = _frames(TEXT, sing=(99.0, 100.0))
    line = vl.follow(_occurrence(), frames)
    assert line is not None and line.kind == "line"
    assert line.words == [] and line.sung_start is None
    assert line.appear == pytest.approx(1.0, abs=0.15)
    assert line.vanish == pytest.approx(6.0, abs=0.2)


def test_a_fade_is_not_a_front() -> None:
    """The line turning yellow all at once is not somebody singing it."""
    frames = []
    for number in range(70):
        moment = number / FPS
        if 1.0 <= moment < 6.0:
            frames.append((moment, _picture(TEXT, 1.0 if moment >= 3.0
                                            else 0.0)))
        else:
            frames.append((moment, _picture(None, 0)))
    line = vl.follow(_occurrence(), frames)
    assert line is not None and line.kind == "line"


def test_nothing_in_the_picture_gives_no_line() -> None:
    frames = [(n / FPS, _picture(None, 0)) for n in range(40)]
    assert vl.follow(_occurrence(0.5, 3.0), frames) is None
    assert vl.follow(_occurrence(), frames[:2]) is None


def test_words_are_found_by_the_gaps_and_by_length_otherwise() -> None:
    picture = _picture(TEXT, 0)
    x0, y0, x1, y1 = BOX
    mask = vl.letter_mask(picture[y0:y1, x0:x1])
    spans = vl.word_spans(mask, TEXT)
    assert [s[0] for s in spans] == TEXT.split()
    assert all(a[2] < b[1] for a, b in zip(spans, spans[1:]))
    # a text with another number of words than the picture holds
    other = vl.word_spans(mask, "een twee drie")
    assert [s[0] for s in other] == ["een", "twee", "drie"]
    assert other[0][1] <= other[1][1] <= other[2][1]
    assert vl.word_spans(mask, "") == []
    assert vl.word_spans(np.zeros((10, 10), bool), "a b") == []


def test_the_arrival_is_interpolated_between_columns() -> None:
    nan = float("nan")
    curve = np.array([nan, 0.0, 1.0, 3.0, 6.0, 10.0, 11.0, 12.0, 13.0, 14.0,
                      nan])
    assert vl._when(curve, 2.5) == pytest.approx(2.0)
    assert vl._when(curve, 4.0) == pytest.approx(6.0)
    assert vl._when(curve, 20.0) is None
    assert vl._when(np.full(5, nan), 2.0) is None


def test_the_front_never_goes_back() -> None:
    smooth = vl._isotonic(np.array([1.0, 3.0, 2.0, 2.0, 5.0, 4.0, 6.0]))
    assert list(smooth) == sorted(smooth)
    assert smooth[0] == 1.0 and smooth[-1] == 6.0


def test_columns_that_arrive_all_at_once_or_at_random_are_no_front() -> None:
    columns = np.full(40, np.nan)
    columns[5:35] = 12.0
    assert vl.front_curve(columns) is None
    rng = np.random.default_rng(1)
    columns[5:35] = rng.permutation(30) * 2.0
    assert vl.front_curve(columns) is None
    columns[5:35] = np.arange(30) * 2.0
    curve = vl.front_curve(columns)
    assert curve is not None and curve[5] == 0.0 and curve[34] == 58.0
    assert vl.front_curve(np.full(40, np.nan)) is None


def test_a_moving_background_does_not_hide_the_front() -> None:
    """The picture behind the letters changes in blocks all the time; the
    letters still take their colour once, from left to right."""
    rng = np.random.default_rng(3)
    moving = []
    for moment, picture in _frames(TEXT):
        picture = picture.astype(np.int16)
        for top in range(0, HEIGHT, 24):
            for left in range(0, WIDTH, 24):
                if rng.random() < 0.15:
                    picture[top:top + 24, left:left + 24] += int(
                        rng.integers(-50, 50))
        moving.append((moment, np.clip(picture, 0, 255).astype(np.uint8)))
    line = vl.follow(_occurrence(), moving)
    assert line is not None and line.kind == "front"
    assert line.sung_start == pytest.approx(2.0, abs=0.5)
    assert line.sung_end == pytest.approx(4.0, abs=0.5)


def test_a_line_typed_in_and_then_sung_gives_the_sung_front() -> None:
    """The line first appears letter by letter, then turns colour: the
    time that counts is the colour, not the typing."""
    frames = []
    for number in range(80):
        moment = number / FPS
        if moment < 1.0 or moment >= 7.0:
            frames.append((moment, _picture(None, 0)))
        elif moment < 2.0:
            cut = int(len(TEXT) * (moment - 1.0))
            frames.append((moment, _picture(TEXT[:max(cut, 1)], 0)))
        else:
            share = min(1.0, max(0.0, (moment - 4.0) / 2.0))
            frames.append((moment, _picture(TEXT, share)))
    line = vl.follow(_occurrence(1.0, 6.0), frames)
    assert line is not None and line.kind == "front"
    assert line.sung_start == pytest.approx(4.0, abs=0.5)
    assert line.sung_end == pytest.approx(6.0, abs=0.5)


def _readings(boxes_by_second: dict[int, list[vl.Reading]]):
    """A text reader that is asked once a second, in order."""
    calls = {"n": 0}

    def ocr(picture):
        second = calls["n"]
        calls["n"] += 1
        return boxes_by_second.get(second, [])
    return ocr


def test_sightings_become_occurrences_and_noise_is_left_out() -> None:
    line = vl.Reading(TEXT, BOX, 0.9)
    wobble = vl.Reading("Sing a song for m", BOX, 0.8)
    other = vl.Reading("Second line here", (120, 250, 520, 310), 0.9)
    weak = vl.Reading("zwak", (10, 10, 60, 30), 0.3)
    short = vl.Reading("a", (10, 40, 20, 60), 0.9)
    ocr = _readings({1: [line, weak, short], 2: [wobble, other],
                     3: [line, other], 6: [line]})
    frames = ((float(n), _picture(None, 0)) for n in range(8))
    sightings = vl.sight(frames, ocr)
    assert {s.text for s in sightings} == {TEXT, "Sing a song for m",
                                           "Second line here"}
    found = vl.group(sightings)
    # the line of seconds 1-3, the second line of 2-3, and the line again at 6
    assert [(o.first, o.last) for o in found] == [(1.0, 3.0), (2.0, 3.0),
                                                  (6.0, 6.0)]
    assert found[0].text == TEXT and len(found[0].sightings) == 3
    assert found[0].box == BOX


def test_a_line_at_another_place_is_another_occurrence() -> None:
    up = vl.Reading(TEXT, (120, 50, 520, 110), 0.9)
    down = vl.Reading(TEXT, (120, 250, 520, 310), 0.9)
    sightings = [vl.Sighting(1.0, TEXT, up.box, 0.9),
                 vl.Sighting(2.0, TEXT, down.box, 0.9)]
    assert len(vl.group(sightings)) == 2


def test_the_two_halves_of_a_moved_line_are_one_line() -> None:
    waiting = vl.LyricLine(TEXT, 1.0, 3.0, "line")
    sung = vl.LyricLine(TEXT, 3.0, 8.0, "front",
                        words=[vl.WordTime("Sing", 4.0, 4.5)])
    other = vl.LyricLine("Iets anders", 20.0, 22.0, "line")
    merged = vl._merge([sung, other, waiting])
    assert len(merged) == 2
    assert merged[0].kind == "front" and merged[0].appear == 1.0
    assert merged[0].vanish == 8.0 and merged[1].text == "Iets anders"


def test_a_video_reports_the_finest_timing_it_has() -> None:
    nothing = vl.VideoLyrics("v.mp4", 10.0)
    assert nothing.kind == "none"
    shown = vl.VideoLyrics("v.mp4", 10.0, [vl.LyricLine("a b", 1, 2, "line")])
    assert shown.kind == "line"
    sung = vl.VideoLyrics("v.mp4", 10.0, [
        vl.LyricLine("a b", 1, 2, "line"),
        vl.LyricLine("c d", 3, 5, "front",
                     words=[vl.WordTime("c", 3.5, 4.0),
                            vl.WordTime("d", 4.0, 4.6)])])
    assert sung.kind == "front"
    assert sung.text() == "a b\nc d"
    data = sung.as_dict()
    assert data["kind"] == "front" and data["lines"][1]["words"][0] == {
        "text": "c", "start": 3.5, "end": 4.0}


def test_the_text_reader_is_optional(monkeypatch) -> None:
    import builtins

    real = builtins.__import__

    def refuse(name, *args, **kwargs):
        if name.startswith("rapidocr"):
            raise ImportError(name)
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", refuse)
    with pytest.raises(vl.OcrUnavailable):
        vl.default_ocr()


def test_the_frame_height_is_even_and_keeps_the_shape() -> None:
    assert vl.frame_height(1920, 1080) == 360
    assert vl.frame_height(854, 474) % 2 == 0
    assert vl.frame_height(1080, 1080) == 640


needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg is not installed here")


def _video(tmp_path: Path, frames) -> Path:
    from modules import proc

    folder = tmp_path / "pictures"
    folder.mkdir()
    for number, (_, picture) in enumerate(frames):
        Image.fromarray(picture).save(folder / f"f{number:04d}.png")
    target = tmp_path / "karaoke.mp4"
    proc.run([shutil.which("ffmpeg"), "-v", "error", "-y", "-framerate",
              str(int(FPS)), "-i", str(folder / "f%04d.png"),
              "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "12",
              str(target)])
    return target


@needs_ffmpeg
def test_a_video_is_read_from_the_file(tmp_path: Path) -> None:
    video = _video(tmp_path, _frames(TEXT, end=8.0))
    reading = vl.Reading(TEXT, BOX, 0.9)
    ocr = _readings({n: [reading] for n in range(1, 6)})
    found = vl.read_video(video, ocr)
    assert found.duration == pytest.approx(8.0, abs=0.2)
    assert [line.text for line in found.lines] == [TEXT]
    line = found.lines[0]
    assert line.kind == "front"
    assert line.sung_start == pytest.approx(2.0, abs=0.4)
    assert line.sung_end == pytest.approx(4.0, abs=0.4)
    assert found.kind == "front"


@needs_ffmpeg
def test_a_file_without_a_picture_is_refused(tmp_path: Path) -> None:
    from modules import proc

    audio = tmp_path / "a.wav"
    proc.run([shutil.which("ffmpeg"), "-v", "error", "-y", "-f", "lavfi",
              "-i", "sine=frequency=440:duration=1", str(audio)])
    with pytest.raises(vl.VideoLyricsError):
        vl.read_video(audio, _readings({}))


@needs_ffmpeg
def test_a_logo_that_never_goes_away_is_not_a_line(tmp_path: Path) -> None:
    frames = [(n / FPS, _picture(TEXT, 0)) for n in range(120)]
    video = _video(tmp_path, frames)
    reading = vl.Reading(TEXT, BOX, 0.9)
    ocr = _readings({n: [reading] for n in range(0, 12)})
    found = vl.read_video(video, ocr, settings=vl.ReaderSettings(logo_s=8.0))
    assert found.lines == []
