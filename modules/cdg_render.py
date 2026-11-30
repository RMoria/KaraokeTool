"""A karaoke CD (CD+G) drawn straight into a video, in our colours
(v1.0.68).

The other way to make a video of a disc (:mod:`tools.cdg_video`) reads
the text and draws it anew - with reading errors. This one reads
nothing: the disc's own picture is drawn frame by frame, and only its
colours are ours. Every colour of the disc has a known part (the reader
of :mod:`modules.cdg` finds it):

* the background goes - our background picture or colour shows;
* the colour a line waits in becomes our "before" colour, or for a
  duet the colour of its singer (A, B, together...);
* the colour of what has been sung becomes our singing colour;
* everything else (title pictures, effects) keeps its own colour.

The picture of a disc is 300x216 pixels of blocky letters. They are
enlarged and made smooth (:data:`SMOOTHERS`): "smooth" blurs the shape
of the letters at the full size and cuts it again with a soft edge, and
puts a black rim of its own round them - the steps of the pixels go;
"xbr" is ffmpeg's pixel-art enlarger (crisper, with small kinks in
curves). Before the first lines our own intro stands: title, artist and
for a duet the legend.

The shape of the letters only changes when the disc draws (a new
screen); the wipe only changes colours. So the smooth shape is made
once per screen and every frame only colours it in.
"""
from __future__ import annotations

import hashlib
import logging
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import cdg, proc
from .translations import t

logger = logging.getLogger(__name__)

SMOOTHERS = ("smooth", "xbr")
#: The part of the disc's screen that is shown (its edge is a border).
SAFE = (6, 12, 294, 204)          # x0, y0, x1, y1
#: Room left above and below the picture of the disc (pixels at 720).
MARGIN = 40
#: The intro ends this long before the first sung line.
INTRO_BEFORE_S = 4.0
INTRO_MIN_S = 3.0
_SHIFTS = np.array([0x20, 0x10, 0x08, 0x04, 0x02, 0x01],
                   np.uint8)[None, :]
_BLACK = (0, 0, 0)


@dataclass
class Look:
    """How the video looks: our colours and the picture behind it."""

    width: int = 1280
    height: int = 720
    fps: int = 50
    before: tuple = (255, 255, 255)
    sung: tuple = (60, 176, 67)
    background_colour: tuple = (10, 10, 14)
    background_path: str = ""
    font_path: str = ""
    smoother: str = "smooth"
    #: v1.0.83: the encoder's speed (faster: larger file, sooner done)
    preset: str = "veryfast"


def look_from_settings(settings, background_path: str = "",
                       fps: int | None = None,
                       smoother: str = "smooth") -> Look:
    """Our look from the video settings of the program."""
    from . import fonts, video

    colours = video.colors_from_settings(settings)
    return Look(width=int(settings.width), height=int(settings.height),
                fps=int(fps or settings.fps), before=colours["voor"],
                sung=colours["zang"],
                background_colour=colours["background"],
                background_path=str(background_path or ""),
                font_path=fonts.resolve_font(settings.font),
                smoother=smoother if smoother in SMOOTHERS else "smooth")


# ---------------------------------------------------------------------------
# The disc, packet by packet
# ---------------------------------------------------------------------------

class Player:
    """The disc's screen at a moment, played forward."""

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.count = len(data) // cdg.PACKET
        self.at = 0
        self.screen = np.zeros((cdg.HEIGHT, cdg.WIDTH), np.uint8)
        self.palette = np.zeros((16, 3), np.int32)
        self.background = 0

    def play_to(self, moment: float) -> bool:
        """Play the packets up to ``moment``; True when something
        changed."""
        stop = min(self.count, int(moment * cdg.RATE))
        changed = False
        while self.at < stop:
            packet = self.data[self.at * 24:(self.at + 1) * 24]
            self.at += 1
            if packet[0] & 0x3F != 9:
                continue
            instruction = packet[1] & 0x3F
            values = [byte & 0x3F for byte in packet[4:20]]
            if instruction == 1:
                self.screen[:] = values[0] & 15
                self.background = values[0] & 15
                changed = True
            elif instruction in (30, 31):
                cdg._palette_load(values, self.palette,
                                  0 if instruction == 30 else 8)
                changed = True
            elif instruction in (6, 38):
                y, x = (values[2] & 31) * 12, (values[3] & 63) * 6
                if y + 12 > cdg.HEIGHT or x + 6 > cdg.WIDTH:
                    continue
                bits = np.array(values[4:16], np.uint8)[:, None]
                block = np.where((bits & _SHIFTS) > 0, values[1] & 15,
                                 values[0] & 15).astype(np.uint8)
                if instruction == 6:
                    self.screen[y:y + 12, x:x + 6] = block
                else:
                    self.screen[y:y + 12, x:x + 6] ^= block
                changed = True
        return changed


# ---------------------------------------------------------------------------
# Which colour is what
# ---------------------------------------------------------------------------

def colour_parts(reading: cdg.Reading, codes: dict, look: Look) -> dict:
    """Disc colour (0-255 RGB) -> our colour."""
    from . import video

    out: dict = {}
    for line in reading.lines:
        last = line.last_index
        if last is None:
            continue
        edge = cdg._outline(last, line.background)
        for value in set(np.unique(last[last != line.background]).tolist()):
            rgb = tuple(int(c) * 17 for c in line.palette[value])
            out[rgb] = _BLACK if value == edge else tuple(look.sung)
    for line in reading.lines:
        colour = cdg.waiting_colour(line)
        if colour is None:
            continue
        code = codes.get(colour)
        out[colour] = video.singer_colour(code) if code \
            else tuple(look.before)
    return out


# ---------------------------------------------------------------------------
# The frames
# ---------------------------------------------------------------------------

class Smooth:
    """The "smooth" enlarger: the shape once per screen, colours per
    frame (see the module text)."""

    def __init__(self, look: Look, backdrop: np.ndarray) -> None:
        self.look = look
        x0, y0, x1, y1 = SAFE
        self.lh = look.height - 2 * MARGIN * look.height // 720
        self.lw = round((x1 - x0) * self.lh / (y1 - y0))
        self.left = (look.width - self.lw) // 2
        self.top = (look.height - self.lh) // 2
        self.rows = (np.arange(self.lh) * (y1 - y0)) // self.lh
        self.cols = (np.arange(self.lw) * (x1 - x0)) // self.lw
        self.region = backdrop[self.top:self.top + self.lh,
                               self.left:self.left + self.lw].astype(
                                   np.float32)
        self.scale = self.lh / (y1 - y0)
        self._key = None

    def _shape(self, text: np.ndarray) -> None:
        from PIL import Image, ImageFilter

        key = hashlib.md5(np.packbits(text).tobytes()).digest()
        if key == self._key:
            return
        self._key = key
        size = (self.lw, self.lh)
        radius = 0.6 * self.scale
        shape = Image.fromarray((text * 255).astype(np.uint8)).resize(
            size, Image.NEAREST).filter(ImageFilter.GaussianBlur(radius))
        shape = shape.point(lambda v: 0 if v < 100 else (
            255 if v > 156 else int((v - 100) * 255 / 56)))
        rim = 2 * max(1, round(0.9 * self.scale)) + 1
        ring = shape.filter(ImageFilter.MaxFilter(rim)).filter(
            ImageFilter.GaussianBlur(1))
        alpha = np.asarray(shape, np.float32)[..., None] / 255.0
        ringa = np.asarray(ring, np.float32)[..., None] / 255.0
        self.alpha = alpha
        self.base = self.region * (1.0 - ringa) * (1.0 - alpha)
        # every pixel round a letter takes the colour of a letter pixel
        # beside it, so the soft edge has the letter's colour
        source = np.arange(text.size).reshape(text.shape)
        filled = text.copy()
        for _ in range(3):
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                moved = np.roll(np.roll(source, dy, 0), dx, 1)
                moved_on = np.roll(np.roll(filled, dy, 0), dx, 1)
                take = ~filled & moved_on
                source[take] = moved[take]
                filled = filled | take
        self.source = source[self.rows][:, self.cols]

    def paint(self, frame: np.ndarray, crop: np.ndarray, background: int,
              lut: np.ndarray) -> None:
        self._shape(crop != background)
        colours = lut[crop.ravel()[self.source]].astype(np.float32)
        frame[self.top:self.top + self.lh, self.left:self.left + self.lw] = \
            (self.base + colours * self.alpha).astype(np.uint8)


def _backdrop(look: Look):
    from PIL import Image

    from . import video

    picture = video._load_background(look.background_path, look.width,
                                     look.height)
    if picture is None:
        picture = Image.new("RGB", (look.width, look.height),
                            tuple(look.background_colour))
    return picture


def intro_picture(backdrop, look: Look, title: str, artist: str,
                  legend: list):
    """Our intro: title, artist and the legend, over the background."""
    from PIL import ImageDraw

    from . import video

    picture = backdrop.copy()
    draw = ImageDraw.Draw(picture)
    width, height = look.width, look.height
    title_font = video._fit_title_font(look.font_path, title,
                                       int(width * 0.9), int(height * 0.09))
    credit_font = video._load_font(look.font_path, int(height * 0.05))
    video._draw_centered(draw, title, title_font, width, int(height * 0.36),
                         (255, 255, 255), outline=_BLACK,
                         stroke=video._stroke_width(title_font))
    if artist:
        video._draw_centered(draw, artist, credit_font, width,
                             int(height * 0.50), (220, 220, 220),
                             outline=_BLACK,
                             stroke=video._stroke_width(credit_font))
    if legend:
        legend_font = video._load_font(look.font_path, int(height * 0.045))
        video._draw_legend(draw, legend, legend_font, width,
                           int(height * 0.64))
    return picture


def legend_of(codes: dict, names: dict) -> list:
    """The legend for the intro, as :mod:`modules.video` draws it."""
    from . import karaoke_text, video

    used = sorted(set(codes.values()), key=lambda code: (len(code), code))
    out = []
    for code in used:
        name = names.get(code, "")
        if not name and len(code) > 1:
            name = t("video_legend_together")
        colour = video.singer_colour(code)
        out.append((karaoke_text.singer_label(code), name, colour,
                    video.contra_colour(colour)))
    return out


def centre_shift(reading) -> int:
    """v1.0.75 (the owner: the text more in the middle): how many rows the
    disc's screen moves down (negative: up) so the band its sung lines use,
    over the whole song, stands in the middle of the picture. One shift
    per song - lines never jump - and the band stays on the screen."""
    lines = getattr(reading, "lines", None) or []
    if not lines:
        return 0
    x0, y0, x1, y1 = SAFE
    top = min(line.top for line in lines)
    bottom = max(line.bottom for line in lines)
    shift = round((y0 + y1) / 2 - (top + bottom + 1) / 2)
    return int(max(y0 - top, min(y1 - 1 - bottom, shift)))


def shifted(screen: np.ndarray, background: int, shift: int) -> np.ndarray:
    """The part of the screen that is shown (:data:`SAFE`), its rows moved
    by ``shift``; what comes in from outside is background."""
    x0, y0, x1, y1 = SAFE
    if not shift:
        return screen[y0:y1, x0:x1]
    out = np.full((y1 - y0, x1 - x0), background, dtype=screen.dtype)
    for row in range(y1 - y0):
        source = y0 + row - shift
        if 0 <= source < screen.shape[0]:
            out[row] = screen[source, x0:x1]
    return out


def intro_until(reading, first: float) -> float:
    """How long our intro stands. v1.0.75 (the owner: our own intro, not
    the disc's title screen): until the disc wipes its title screen to
    draw the lyrics - the last wipe before the first sung line - and at
    least until :data:`INTRO_BEFORE_S` before that line. In Summer Of '69
    the title screen stood after our intro until the wipe."""
    end = max(INTRO_MIN_S, first - INTRO_BEFORE_S)
    wipes = [moment for moment in getattr(reading, "clears", [])
             if moment < first - 0.3]
    if wipes:
        end = max(end, wipes[-1])
    return min(end, max(0.0, first - 0.3))


def render(cdg_path: Path, audio_path: Path, target: Path, look: Look,
           title: str = "", artist: str = "", progress=None,
           stop=None, intro_end: float | None = None) -> dict:
    """The video of one disc. Returns what it found (singers, seconds).

    Raises:
        cdg.CdgError: When the disc or ffmpeg cannot be used.
    """
    from . import ffmpeg as ffmpeg_module

    began = time.monotonic()
    data = Path(cdg_path).read_bytes()
    reading = cdg.read(data)
    if not reading.lines:
        raise cdg.CdgError(t("cdg_render_no_lines").format(
            name=Path(cdg_path).name))
    waits = [cdg.waiting_colour(line) for line in reading.lines]
    read_band = cdg.reader()
    named = (cdg.legend(reading, {c for c in waits if c}, read_band)
             if read_band is not None else [])
    codes, names = cdg.singer_codes(waits, named)
    parts = colour_parts(reading, codes, look)
    first = min(line.start for line in reading.lines)
    # v1.0.84: the end the owner fixed for this disc, else measured
    intro_end = intro_until(reading, first) if intro_end is None \
        else max(0.0, min(float(intro_end), first))
    duration = ffmpeg_module.probe(Path(audio_path)).duration
    executable = ffmpeg_module.find_executable("ffmpeg")
    if executable is None:
        raise cdg.CdgError(t("err_video_ffmpeg_missing"))
    backdrop = _backdrop(look)
    intro = intro_picture(backdrop, look, title, artist,
                          legend_of(codes, names))
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    scratch = target.with_name(target.stem + ".part.mp4")
    shift = centre_shift(reading)
    if look.smoother == "xbr":
        _render_xbr(executable, data, parts, backdrop, intro, intro_end,
                    look, audio_path, scratch, duration, progress, stop,
                    shift)
    else:
        _render_smooth(executable, data, parts, backdrop, intro, intro_end,
                       look, audio_path, scratch, duration, progress, stop,
                       shift)
    if stop is not None and stop():
        scratch.unlink(missing_ok=True)
        raise cdg.CdgError(t("cancelling"))
    scratch.replace(target)
    return {"singers": names, "codes": sorted(set(codes.values())),
            "seconds": round(time.monotonic() - began, 1),
            "duration": round(duration, 1),
            "intro_end": round(intro_end, 2), "first": round(first, 2),
            "last": round(max(getattr(line, "end", line.start)
                              for line in reading.lines), 2)}


def _encoder(executable: str, look: Look, audio_path: Path, scratch: Path,
             duration: float, inputs: list, graph: list) -> list:
    command = [executable, "-v", "error", "-y"] + inputs + [
        "-i", str(audio_path)]
    command += graph
    command += ["-c:v", "libx264", "-preset", look.preset or "veryfast",
                "-crf", "20",
                "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                "-t", f"{duration:.3f}", "-movflags", "+faststart",
                str(scratch)]
    return command


def _lut(player: Player, parts: dict) -> np.ndarray:
    lut = np.zeros((16, 3), np.uint8)
    for value in range(16):
        rgb = tuple(int(c) * 17 for c in player.palette[value])
        lut[value] = parts.get(rgb, rgb)
    return lut


def _render_smooth(executable, data, parts, backdrop, intro, intro_end,
                   look, audio_path, scratch, duration, progress, stop,
                   shift: int = 0):
    width, height = look.width, look.height
    back = np.asarray(backdrop, np.uint8)
    intro_bytes = np.asarray(intro.convert("RGB"), np.uint8).tobytes()
    painter = Smooth(look, back)
    inputs = ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
              f"{width}x{height}", "-r", str(look.fps), "-i", "-"]
    graph = ["-map", "0:v", "-map", "1:a"]
    process = subprocess.Popen(
        _encoder(executable, look, audio_path, scratch, duration, inputs,
                 graph),
        stdin=subprocess.PIPE, stderr=subprocess.PIPE,
        **proc.no_window_kwargs())
    proc.register(process)
    player = Player(data)
    x0, y0, x1, y1 = SAFE
    last = b""
    frame = back.copy()
    try:
        total = int(duration * look.fps)
        for number in range(total):
            if stop is not None and stop():
                break
            moment = number / look.fps
            changed = player.play_to(moment + 1.0 / look.fps)
            if moment < intro_end:
                process.stdin.write(intro_bytes)
                continue
            if changed or not last:
                crop = shifted(player.screen, player.background, shift)
                painter.paint(frame, crop, player.background,
                              _lut(player, parts))
                last = frame.tobytes()
            process.stdin.write(last)
            if progress is not None and number % (look.fps * 2) == 0:
                progress(moment, duration)
    finally:
        try:
            process.stdin.close()
        except OSError:
            pass
        process.wait()
        proc.unregister(process)
    if process.returncode not in (0, None) and not (stop and stop()):
        error = (process.stderr.read() or b"").decode("utf-8", "replace")
        raise cdg.CdgError(t("cdg_render_ffmpeg_failed").format(
            error=error[-300:]))


def _render_xbr(executable, data, parts, backdrop, intro, intro_end, look,
                audio_path, scratch, duration, progress, stop,
                shift: int = 0):
    import tempfile

    x0, y0, x1, y1 = SAFE
    lh = look.height - 2 * MARGIN * look.height // 720
    with tempfile.TemporaryDirectory(prefix="kt_cdg_") as folder:
        back_path = Path(folder) / "back.png"
        intro_path = Path(folder) / "intro.png"
        backdrop.save(back_path)
        intro.convert("RGB").save(intro_path)
        inputs = ["-f", "rawvideo", "-pix_fmt", "rgba", "-s",
                  f"{x1 - x0}x{y1 - y0}", "-r", str(look.fps), "-i", "-",
                  "-loop", "1", "-r", str(look.fps), "-i", str(back_path),
                  "-loop", "1", "-r", str(look.fps), "-i", str(intro_path)]
        graph = [
            "-filter_complex",
            "[0:v]split[c][m];"
            "[m]alphaextract,format=rgb32,xbr=4,format=gray[mx];"
            "[c]format=rgb32,xbr=4,format=rgb24[cx];"
            f"[cx][mx]alphamerge,scale=-2:{lh}:flags=bicubic[t];"
            "[1:v][t]overlay=(W-w)/2:(H-h)/2:shortest=1[v1];"
            f"[v1][2:v]overlay=0:0:enable='lt(t,{intro_end:.2f})'[v]",
            "-map", "[v]", "-map", "3:a"]
        process = subprocess.Popen(
            _encoder(executable, look, audio_path, scratch, duration,
                     inputs, graph),
            stdin=subprocess.PIPE, stderr=subprocess.PIPE,
            **proc.no_window_kwargs())
        proc.register(process)
        player = Player(data)
        last = b""
        empty = bytes((x1 - x0) * (y1 - y0) * 4)
        try:
            total = int(duration * look.fps)
            for number in range(total):
                if stop is not None and stop():
                    break
                moment = number / look.fps
                changed = player.play_to(moment + 1.0 / look.fps)
                if moment < intro_end:
                    process.stdin.write(empty)
                    continue
                if changed or not last:
                    crop = shifted(player.screen, player.background, shift)
                    lut = np.zeros((16, 4), np.uint8)
                    lut[:, :3] = _lut(player, parts)
                    lut[:, 3] = 255
                    lut[player.background] = 0
                    layer = lut[crop].copy()
                    text = layer[..., 3] > 0
                    near = np.zeros_like(text)
                    near[1:] |= text[:-1]
                    near[:-1] |= text[1:]
                    near[:, 1:] |= text[:, :-1]
                    near[:, :-1] |= text[:, 1:]
                    layer[near & ~text] = (0, 0, 0, 255)
                    last = layer.tobytes()
                process.stdin.write(last)
                if progress is not None and number % (look.fps * 2) == 0:
                    progress(moment, duration)
        finally:
            try:
                process.stdin.close()
            except OSError:
                pass
            process.wait()
            proc.unregister(process)
        if process.returncode not in (0, None) and not (stop and stop()):
            error = (process.stderr.read() or b"").decode("utf-8", "replace")
            raise cdg.CdgError(t("cdg_render_ffmpeg_failed").format(
                error=error[-300:]))
