"""Read the lyrics and their timing out of a karaoke video (v1.0.30).

The trial material is a set of karaoke videos of songs the owner also
has as projects. What the picture shows is read back as text and times,
so the program can be measured against a reference without the owner
typing the lyrics in again.

How a video is read
-------------------
1. A text reader (OCR) looks at the frame once a second. Everything it
   reads is a *sighting*: a text, a box, a time.
2. Sightings of the same text at the same place become one *occurrence*
   - a line that stays in the picture for a while. A logo that never
   goes away, and text that is read once with little confidence, are
   dropped.
3. Per occurrence the picture is followed ten times a second, inside the
   box of the line. The frames where the line is really there give its
   *appearing* and *vanishing*. A karaoke line that fills with colour
   while it is sung leaves a front that moves from left to right; the
   position of that front over time is the *progress*. Where the front
   stands when it passes the left and right edge of a word is the start
   and end of that word.
4. A line without a front (a lyrics video that only shows the lines)
   keeps its appearing and vanishing, and says it has no word times.

Three kinds of video therefore give three kinds of timing: per
syllable/word (a front), per line (lines only) - and none when the
picture holds no text.

The text reader is handed over (:class:`Ocr`), so everything after it is
tested on pictures the tests draw themselves. :func:`default_ocr` gives
RapidOCR; it is an optional package (``rapidocr-onnxruntime``).
"""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterator, Protocol, Sequence

import numpy as np

from . import ffmpeg, proc
from .translations import t

logger = logging.getLogger(__name__)

#: Frames per second the text reader looks at.
OCR_FPS = 1.0
#: Frames per second a line is followed while it is in the picture.
TRACK_FPS = 10.0
#: Every frame is shrunk to this width first (the boxes are in these pixels).
FRAME_WIDTH = 640
#: How much of the video one ffmpeg call reads at a time.
CHUNK_S = 20.0
#: Below this the text reader's reading is not believed.
MIN_CONFIDENCE = 0.5
#: Texts that are the same enough to be one line (0-100).
SAME_TEXT = 80.0
#: A line that stays this long in the picture without a front is a logo.
LOGO_S = 45.0
#: A front needs to run for this many frames to be a front and not a fade.
MIN_FRONT_FRAMES = 4
#: A column is passed by the front when this share of its letters changes
#: in one picture; when that goes for this share of all columns at once the
#: whole line changed and there is no front.
EVENT_SHARE = 0.3
GLOBAL_SHARE = 0.6
#: What a front pays for every picture it waits between two columns, and
#: what it earns for being later (so the colour wins from the typing).
JUMP_PRICE = 0.05
LATE_REWARD = 0.001
#: Columns that are looked at together to get rid of a column that was
#: passed by something that is not the front.
MEDIAN_COLUMNS = 21
#: How well the arrival times of the columns have to follow the columns
#: (rank correlation) for them to be a front.
MIN_ORDER = 0.8
#: A pixel counts as changed above this difference (0-255, per channel).
CHANGED = 40
#: The edge strength a pixel needs to be part of the letters.
EDGE = 30
#: A frame shows the line when this share of the letter pixels is still there.
PRESENT_SHARE = 0.6
#: A gap of this many box heights between letters separates two words.
WORD_GAP = 0.22
#: v1.0.40 (B708): a line stands still in its place in a picture whose
#: letters are at least this much there and changed at most this much from
#: the picture before - a line that slides into its place or away from it
#: does not; a colour that runs through it changes them only a little.
STEADY_PRESENT = 0.35
STEADY_JUMP = 0.2
#: ... and starts to stand still once this much of its letters is there.
STEADY_WHOLE = 0.85
#: A line that fades in stands still once its letters grow less than this
#: from one picture to the next, looked at for at most this many pictures.
PLATEAU_RISE = 0.01
PLATEAU_FRAMES = 15
#: See :attr:`ReaderSettings.settle_share`.
SETTLE_SHARE = 0.3
#: How far (share of the line) the front is followed back before the line
#: stood still, or on after.
EXTEND_SHARE = 0.4
#: A line slides into its place in about this long.
SLIDE_S = 0.5
#: Two lines whose heights overlap this much stand on one row (B724).
ROW_OVERLAP = 0.6
#: What is measured, and how; tracks measured otherwise are measured again.
MEASURE_VERSION = 3
#: Where on a word the front is said to start and end it.
WORD_START = 0.1
WORD_END = 0.85


@dataclass(frozen=True)
class ReaderSettings:
    """What the reader can be told to do differently (v1.0.36): the
    numbers above, which :mod:`modules.video_learning` learns from videos
    whose true timing is known, and what it learned besides - texts that
    are no lyrics, and words the text reader keeps getting wrong. The
    numbers that decide how the pictures are measured (``CHANGED``,
    ``EDGE``) and how the readings are grouped stay as they are: what was
    measured once is judged again and again with other settings."""

    min_front_frames: int = MIN_FRONT_FRAMES
    event_share: float = EVENT_SHARE
    global_share: float = GLOBAL_SHARE
    jump_price: float = JUMP_PRICE
    late_reward: float = LATE_REWARD
    median_columns: int = MEDIAN_COLUMNS
    min_order: float = MIN_ORDER
    present_share: float = PRESENT_SHARE
    word_gap: float = WORD_GAP
    word_start: float = WORD_START
    word_end: float = WORD_END
    logo_s: float = LOGO_S
    #: v1.0.40 (B708): the share of a column's letters that must differ
    #: from how the line stood still (thin letters change few pixels).
    settle_share: float = SETTLE_SHARE
    #: Texts (letters only, lower case) that are known to be no lyrics.
    ignore: tuple = ()
    #: ``(wrong, right)`` words the text reader is known to misread.

    def as_dict(self) -> dict:
        from dataclasses import asdict

        out = asdict(self)
        out["ignore"] = list(self.ignore)
        return out

    @classmethod
    def from_dict(cls, data: dict | None) -> "ReaderSettings":
        from dataclasses import fields

        data = dict(data or {})
        known = {f.name: f for f in fields(cls)}
        values = {}
        for name, value in data.items():
            if name not in known:
                continue
            if name == "ignore":
                values[name] = tuple(str(v) for v in value)
            elif name in ("min_front_frames", "median_columns"):
                values[name] = int(value)
            else:
                values[name] = float(value)
        return cls(**values)


#: The settings the reader has without anything learned.
DEFAULT = ReaderSettings()


class VideoLyricsError(Exception):
    """The video could not be read."""


class OcrUnavailable(VideoLyricsError):
    """No text reader is installed."""


@dataclass(frozen=True)
class Reading:
    """What the text reader found in one picture."""

    text: str
    box: tuple[int, int, int, int]      # x0, y0, x1, y1
    confidence: float


class Ocr(Protocol):
    """A text reader: a picture (rows x columns x RGB) in, readings out."""

    def __call__(self, image: np.ndarray) -> Sequence[Reading]:
        ...


@dataclass
class Sighting:
    """One reading at one moment."""

    time: float
    text: str
    box: tuple[int, int, int, int]
    confidence: float


@dataclass
class Occurrence:
    """The same line, seen in a row of pictures."""

    text: str
    box: tuple[int, int, int, int]
    first: float
    last: float
    sightings: list[Sighting] = field(default_factory=list)


@dataclass
class WordTime:
    text: str
    start: float
    end: float


@dataclass
class LyricLine:
    """One line of lyrics as the picture shows it."""

    text: str
    appear: float
    vanish: float
    #: "front" (a colour front tells when it is sung) or "line" (only the
    #: moment it comes and goes).
    kind: str
    words: list[WordTime] = field(default_factory=list)
    #: (time, share of the line's width that is filled) while it is sung.
    progress: list[tuple[float, float]] = field(default_factory=list)
    box: tuple[int, int, int, int] = (0, 0, 0, 0)

    @property
    def sung_start(self) -> float | None:
        return self.words[0].start if self.words else None

    @property
    def sung_end(self) -> float | None:
        return self.words[-1].end if self.words else None

    @classmethod
    def from_dict(cls, data: dict) -> "LyricLine":
        return cls(str(data["text"]), float(data["appear"]),
                   float(data["vanish"]), str(data.get("kind", "line")),
                   [WordTime(str(w["text"]), float(w["start"]),
                             float(w["end"])) for w in data.get("words", [])],
                   box=tuple(int(v) for v in data.get(  # type: ignore
                       "box", (0, 0, 0, 0))))

    def as_dict(self) -> dict:
        return {"text": self.text, "appear": round(self.appear, 3),
                "vanish": round(self.vanish, 3), "kind": self.kind,
                "box": list(self.box),
                "words": [{"text": w.text, "start": round(w.start, 3),
                           "end": round(w.end, 3)} for w in self.words]}


@dataclass
class VideoLyrics:
    """Everything read from one video."""

    path: str
    duration: float
    lines: list[LyricLine] = field(default_factory=list)

    @property
    def kind(self) -> str:
        """The finest timing in the video: "front", "line" or "none"."""
        if any(line.kind == "front" for line in self.lines):
            return "front"
        return "line" if self.lines else "none"

    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    @classmethod
    def from_dict(cls, data: dict) -> "VideoLyrics":
        return cls(str(data["path"]), float(data["duration"]),
                   [LyricLine.from_dict(d) for d in data.get("lines", [])])

    def as_dict(self) -> dict:
        return {"path": self.path, "duration": round(self.duration, 3),
                "kind": self.kind,
                "lines": [line.as_dict() for line in self.lines]}


# ---------------------------------------------------------------------------
# The text reader
# ---------------------------------------------------------------------------

class RapidOcr:
    """RapidOCR (ONNX) as an :class:`Ocr`; loaded on first use."""

    def __init__(self) -> None:
        try:
            from rapidocr_onnxruntime import RapidOCR  # type: ignore
        except ImportError as exc:
            raise OcrUnavailable(t("err_video_ocr_missing")) from exc
        self._engine = RapidOCR()

    def __call__(self, image: np.ndarray) -> list[Reading]:
        found, _ = self._engine(np.ascontiguousarray(image[..., ::-1]))
        readings = []
        for corners, text, confidence in found or []:
            xs = [float(p[0]) for p in corners]
            ys = [float(p[1]) for p in corners]
            readings.append(Reading(
                str(text).strip(),
                (int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))),
                float(confidence)))
        return readings


class Rapid3Ocr:
    """v1.0.45 (E.3): the newest RapidOCR (3.x, PP-OCR v5/v6 models), to
    compare with the one the program uses. ``params`` choose the models
    (downloaded at first use)."""

    def __init__(self, params: dict | None = None) -> None:
        try:
            from rapidocr import RapidOCR  # type: ignore
        except ImportError as exc:
            raise OcrUnavailable(t("err_video_ocr_missing")) from exc
        self._engine = RapidOCR(params=params or None)
        # v1.0.344: "the text detection result is empty", hundreds of lines
        # a day per helper: a picture without text is no warning
        logging.getLogger("RapidOCR").setLevel(logging.ERROR)

    def __call__(self, image: np.ndarray) -> list[Reading]:
        found = self._engine(np.ascontiguousarray(image[..., ::-1]))
        readings = []
        texts = getattr(found, "txts", None) or ()
        boxes = getattr(found, "boxes", None)
        scores = getattr(found, "scores", None) or ()
        for number, text in enumerate(texts):
            corners = boxes[number]
            xs = [float(p[0]) for p in corners]
            ys = [float(p[1]) for p in corners]
            readings.append(Reading(
                str(text).strip(),
                (int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))),
                float(scores[number]) if number < len(scores) else 0.0))
        return readings


def _rapid3(kind: str) -> Ocr:
    from rapidocr import LangRec, ModelType, OCRVersion  # type: ignore

    if kind == "rapid3_latin":
        return Rapid3Ocr({"Det.ocr_version": OCRVersion.PPOCRV5,
                          "Det.model_type": ModelType.MOBILE,
                          "Rec.ocr_version": OCRVersion.PPOCRV5,
                          "Rec.model_type": ModelType.MOBILE,
                          "Rec.lang_type": LangRec.LATIN})
    if kind == "rapid3_medium":
        # v1.0.295 (the owner: tests for everything new): PP-OCRv6 medium,
        # the larger of RapidOCR 3.10's models (rapid3 is the small one)
        return Rapid3Ocr({"Det.ocr_version": OCRVersion.PPOCRV6,
                          "Det.model_type": ModelType.MEDIUM,
                          "Rec.ocr_version": OCRVersion.PPOCRV6,
                          "Rec.model_type": ModelType.MEDIUM})
    return Rapid3Ocr()


#: v1.0.153: a line PARSeq and rapid read otherwise is this sure at most
#: (below :data:`SURE`: the line is looked at again on more pictures).
UNSURE = 0.5


def cut_words(image: np.ndarray, box: tuple[int, int, int, int],
              words: int) -> list[tuple[int, int]] | None:
    """v1.0.153: where the ``words`` words of a line lie in ``box``: the
    ``words - 1`` widest runs of columns without letters (:func:`letter_mask`)
    cut it; ``None`` when that is not clear (fewer runs, or one left out
    nearly as wide as the narrowest taken)."""
    x0, y0, x1, y1 = box
    crop = image[max(0, y0):max(y0 + 1, y1), max(0, x0):max(x0 + 1, x1)]
    if crop.size == 0 or words < 1:
        return None
    used = letter_mask(crop).any(axis=0)
    columns = np.nonzero(used)[0]
    if not len(columns):
        return None
    left, right = int(columns[0]), int(columns[-1]) + 1
    gaps = []
    start = None
    for column in range(left, right):
        if not used[column] and start is None:
            start = column
        elif used[column] and start is not None:
            gaps.append((column - start, start, column))
            start = None
    gaps.sort(reverse=True)
    if len(gaps) < words - 1:
        return None
    taken = gaps[:words - 1]
    if words > 1 and len(gaps) >= words and \
            gaps[words - 1][0] * 5 >= taken[-1][0] * 4:
        return None
    cuts = sorted((begin, end) for _width, begin, end in taken)
    spans = []
    begin = left
    for cut_begin, cut_end in cuts:
        spans.append((x0 + begin, x0 + cut_begin))
        begin = cut_end
    spans.append((x0 + begin, x0 + right))
    return spans


class ParseqVideoOcr:
    """v1.0.153 (the owner: PARSeq "ook de karafun en overige video's"):
    rapid finds the lines and reads them as the second meter; each line is
    cut in its words (:func:`cut_words`) and PARSeq reads every word. A
    line PARSeq and rapid read otherwise is unsure (:data:`UNSURE`); a line
    that cannot be cut in rapid's words stays rapid's."""

    def __init__(self, lines: Ocr) -> None:
        from onnxtr.models import recognition_predictor

        self._lines = lines
        self._read = recognition_predictor("parseq")

    def __call__(self, image: np.ndarray) -> list[Reading]:
        return self.refine(image, self._lines(image))

    def refine(self, image: np.ndarray, readings: Sequence[Reading]
               ) -> list[Reading]:
        """PARSeq's words for the lines another reader found."""
        out = []
        for reading in readings:
            words = reading.text.split()
            spans = cut_words(image, reading.box, len(words)) \
                if words else None
            if not spans:
                out.append(reading)
                continue
            y0, y1 = max(0, reading.box[1] - 2), reading.box[3] + 2
            crops = [np.ascontiguousarray(image[y0:y1, max(0, a - 2):b + 2])
                     for a, b in spans]
            found = self._read(crops)
            texts = [str(item[0]) for item in found]
            if len(texts) != len(words) or not all(texts):
                out.append(reading)
                continue
            same = all(_letters(a) == _letters(b)
                       for a, b in zip(texts, words))
            out.append(Reading(" ".join(texts), reading.box,
                               reading.confidence if same else
                               min(reading.confidence, UNSURE)))
        return out


def parseq_available() -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec("onnxtr") is not None
    except (ImportError, ValueError):
        return False


def _overlap(a: tuple, b: tuple) -> float:
    """How much two boxes cover each other (of the smaller one)."""
    width = min(a[2], b[2]) - max(a[0], b[0])
    height = min(a[3], b[3]) - max(a[1], b[1])
    if width <= 0 or height <= 0:
        return 0.0
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return width * height / max(1, smaller)


class TogetherOcr:
    """v1.0.154 (the owner, after E.3: "alle 3 klinkt eigenlijk nog
    beter"): rapid1, rapid3 and PARSeq (on rapid3's lines) read every
    picture; a line is what two of them read alike, on rapid1's place (its
    times were best). No two alike: rapid1's reading, unsure (:data:`UNSURE`).
    A line only rapid3 found counts when PARSeq reads it alike."""

    def __init__(self, first: Ocr, newest: Ocr, parseq: "ParseqVideoOcr"
                 ) -> None:
        self._first, self._newest, self._parseq = first, newest, parseq

    def __call__(self, image: np.ndarray) -> list[Reading]:
        first = list(self._first(image))
        newest = list(self._newest(image))
        refined = self._parseq.refine(image, newest)
        out, used = [], set()
        for reading in first:
            texts = [reading.text]
            for number, other in enumerate(newest):
                if _overlap(reading.box, other.box) >= 0.5:
                    texts += [other.text, refined[number].text]
                    used.add(number)
                    break
            votes: dict[str, list[str]] = {}
            for text in texts:
                votes.setdefault(_letters(text), []).append(text)
            best = max(votes.values(), key=len)
            if len(best) >= 2:
                out.append(Reading(best[0], reading.box,
                                   reading.confidence))
            else:
                out.append(Reading(reading.text, reading.box,
                                   min(reading.confidence, UNSURE)))
        for number, other in enumerate(newest):
            if number not in used and \
                    _letters(other.text) == _letters(refined[number].text):
                out.append(other)
        return out


#: The text readers E.3 compares (v1.0.45); "rapid1" is the program's own.
#: v1.0.153: "parseq" - PARSeq on the lines of rapid3, rapid3 as the meter.
#: v1.0.154: "together" - the three, two alike decide.
OCR_ENGINES = ("rapid1", "rapid3", "rapid3_latin", "rapid3_medium", "parseq",
               "together")


def make_ocr(kind: str = "rapid1") -> Ocr:
    """A text reader by name (v1.0.216: on the card in a round there)."""
    from . import ocr_card

    ocr_card.use_card_if_asked()
    if kind == "rapid1":
        return RapidOcr()
    if kind in ("rapid3", "rapid3_latin", "rapid3_medium"):
        try:
            return _rapid3(kind)
        except (ImportError, AttributeError) as exc:
            raise OcrUnavailable(t("err_video_ocr_missing")) from exc
    if kind == "together":
        if not (parseq_available() and newest_ocr_available()):
            raise OcrUnavailable(t("err_video_ocr_missing"))
        newest = make_ocr("rapid3")
        try:
            return TogetherOcr(RapidOcr(), newest, ParseqVideoOcr(newest))
        except Exception as exc:  # noqa: BLE001 - not working here
            raise OcrUnavailable(t("err_video_ocr_missing")) from exc
    if kind == "parseq":
        if not parseq_available():
            raise OcrUnavailable(t("err_video_ocr_missing"))
        lines = make_ocr("rapid3") if newest_ocr_available() \
            else RapidOcr()
        try:
            return ParseqVideoOcr(lines)
        except Exception as exc:  # noqa: BLE001 - not working here
            raise OcrUnavailable(t("err_video_ocr_missing")) from exc
    raise OcrUnavailable(t("err_video_ocr_missing"))


def newest_ocr_available() -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec("rapidocr") is not None
    except (ImportError, ValueError):
        return False


def ocr_available() -> bool:
    """Is the text reader installed here?"""
    import importlib.util

    try:
        return importlib.util.find_spec("rapidocr_onnxruntime") is not None
    except (ImportError, ValueError):
        return False


def default_ocr() -> Ocr:
    """The text reader the program uses; raises :class:`OcrUnavailable`."""
    return RapidOcr()


def video_ocr() -> Ocr:
    """v1.0.145 (E.3 of 15 November: 11 % faster, spaces right 94 against
    90 %, as many words and starts on time): videos are read with the
    newest reader where it is there, else with :func:`default_ocr`."""
    if newest_ocr_available():
        try:
            return make_ocr("rapid3")
        except OcrUnavailable:
            pass
    return default_ocr()


# ---------------------------------------------------------------------------
# Frames out of a video
# ---------------------------------------------------------------------------

def video_info(path: Path) -> tuple[float, int, int]:
    """(duration in seconds, width, height) of the first video stream."""
    result = proc.run([ffmpeg._tool("ffprobe"), "-v", "error",
                       "-select_streams", "v:0",
                       "-show_entries", "stream=width,height:format=duration",
                       "-of", "csv=p=0:s=,", str(path)], check=False)
    numbers = re.findall(r"\d+(?:\.\d+)?", result.stdout or "")
    if result.returncode != 0 or len(numbers) < 3:
        raise VideoLyricsError(t("err_video_no_picture").format(
            name=Path(path).name))
    width, height, duration = (float(n) for n in numbers[:3])
    return duration, int(width), int(height)


def frame_height(width: int, height: int, out_width: int = FRAME_WIDTH) -> int:
    """The height ffmpeg gives a picture shrunk to ``out_width`` (even)."""
    return max(2, 2 * round(height * out_width / width / 2))


#: ffmpeg gets this long for one piece of a video before it is stopped
#: (v1.0.44, B723: a round never hangs on it).
FFMPEG_TIMEOUT_S = 900.0


def read_frames(path: Path, start: float, length: float, fps: float,
                size: tuple[int, int],
                crop: tuple[int, int, int, int] | None = None
                ) -> list[tuple[float, np.ndarray]]:
    """Frames of ``path`` from ``start`` for ``length`` seconds, ``fps`` a
    second, each shrunk to ``size`` = (width, height). Time and picture.
    With ``crop`` (x0, y0, x1, y1 in the shrunk picture) only that part
    (v1.0.44, B723: a line is followed in its own strip, not in whole
    pictures - a few megabytes instead of gigabytes for a line that stays
    a whole song)."""
    width, height = size
    filters = f"fps={fps},scale={width}:{height}"
    if crop is not None:
        x0, y0, x1, y1 = crop
        filters += f",crop={x1 - x0}:{y1 - y0}:{x0}:{y0}"
        width, height = x1 - x0, y1 - y0
    try:
        result = proc.run(
            [ffmpeg._tool("ffmpeg"), "-v", "error", "-ss", f"{start:.3f}",
             "-t", f"{length:.3f}", "-i", str(path), "-an", "-sn",
             "-vf", filters, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            text=False, check=False, timeout=FFMPEG_TIMEOUT_S)
    except Exception as exc:  # noqa: BLE001 - a piece, not the video
        logger.warning(t("log_video_frames_failed"), path.name, exc)
        return []
    data = result.stdout or b""
    each = width * height * 3
    frames = []
    for number in range(len(data) // each):
        picture = np.frombuffer(data, np.uint8, each, number * each)
        frames.append((start + number / fps,
                       picture.reshape(height, width, 3)))
    return frames


def iter_frames(path: Path, duration: float, fps: float,
                size: tuple[int, int]) -> Iterator[tuple[float, np.ndarray]]:
    """Every frame of the video at ``fps``, read in chunks."""
    start = 0.0
    while start < duration:
        length = min(CHUNK_S, duration - start)
        yield from read_frames(path, start, length, fps, size)
        start += length


# ---------------------------------------------------------------------------
# Sightings -> occurrences
# ---------------------------------------------------------------------------

def _letters(text: str) -> str:
    return re.sub(r"[^\w]+", "", text.lower())


def _similar(a: str, b: str) -> bool:
    from rapidfuzz import fuzz

    return fuzz.ratio(_letters(a), _letters(b)) >= SAME_TEXT


def _near(a: tuple, b: tuple) -> bool:
    """The two boxes lie at the same place (a line that moved a little,
    or that the reader cut off differently, still does)."""
    height = max(a[3] - a[1], b[3] - b[1], 1)
    return (abs((a[0] + a[2]) - (b[0] + b[2])) / 2 <= 2 * height
            and abs((a[1] + a[3]) - (b[1] + b[3])) / 2 <= height)


def sight(frames: Iterator[tuple[float, np.ndarray]], ocr: Ocr,
          stop: Callable[[], bool] | None = None) -> list[Sighting]:
    """Everything the text reader finds in the frames."""
    found: list[Sighting] = []
    for moment, picture in frames:
        if stop is not None and stop():
            break
        for reading in ocr(picture):
            if (reading.confidence >= MIN_CONFIDENCE
                    and len(_letters(reading.text)) >= 2):
                found.append(Sighting(moment, reading.text, reading.box,
                                      reading.confidence))
    return found


# -- v1.0.107 (I1, after VideOCR): reading fewer pictures ----------------------

#: v1.0.134 (E.11 of 11 November: the same lines as reading every picture,
#: 17 % fewer looks, 15 % faster): only a picture that changed is read.
#: A picture changed when this share of its pixels differs (``CHANGED``).
CHANGE_SHARE = 0.004


def changed(a: np.ndarray, b: np.ndarray, share: float = CHANGE_SHARE
            ) -> bool:
    """The picture ``b`` differs from ``a`` in more than ``share`` of its
    pixels (a channel more than ``CHANGED`` apart)."""
    if a is None or a.shape != b.shape:
        return True
    differs = (np.abs(a.astype(np.int16) - b.astype(np.int16)).max(axis=2)
               > CHANGED)
    return float(differs.mean()) > share


def sight_changed(frames: Iterator[tuple[float, np.ndarray]], ocr: Ocr,
                  stop: Callable[[], bool] | None = None,
                  stats: dict | None = None) -> list[Sighting]:
    """:func:`sight`, the text reader looking only at the pictures that
    changed; ``stats`` counts its looks (``looks``) and the pictures
    (``pictures``). A picture that did not change since the one last read
    gets that one's readings at its own moment, so what follows (grouping,
    the fronts) sees the same as when every picture is read."""
    stats = stats if stats is not None else {}
    stats.setdefault("looks", 0)
    stats.setdefault("pictures", 0)
    found: list[Sighting] = []
    last_picture = None
    last_read: list = []
    for moment, picture in frames:
        if stop is not None and stop():
            break
        stats["pictures"] += 1
        if changed(last_picture, picture):
            last_picture = picture
            stats["looks"] += 1
            last_read = [r for r in ocr(picture)
                         if r.confidence >= MIN_CONFIDENCE
                         and len(_letters(r.text)) >= 2]
        for reading in last_read:
            found.append(Sighting(moment, reading.text, reading.box,
                                  reading.confidence))
    return found


#: v1.0.92: a reading below this is looked at again by a newer reader.
SURE = 0.9
#: Unsure moments this near are looked at again in one stretch.
AGAIN_GAP_S = 1.0


def unsure_windows(sightings: Sequence[Sighting], sure: float = SURE,
                   gap: float = AGAIN_GAP_S) -> list[tuple[float, float]]:
    """The stretches of a video with readings below ``sure``, merged
    when nearer than ``gap``."""
    moments = sorted(s.time for s in sightings if s.confidence < sure)
    out: list[list[float]] = []
    for moment in moments:
        if out and moment - out[-1][1] <= gap:
            out[-1][1] = moment
        else:
            out.append([moment, moment])
    pad = 1.0 / OCR_FPS
    return [(max(0.0, a - pad), b + pad) for a, b in out]


def sight_again(path: Path, sightings: Sequence[Sighting], ocr: Ocr,
                size: tuple[int, int], sure: float = SURE,
                stop: Callable[[], bool] | None = None) -> list[Sighting]:
    """v1.0.92 (the owner: where letters were not recognised, look again
    only there, not at the whole file): the readings below ``sure`` read
    again by ``ocr`` in their stretches only; the sure ones stay."""
    windows = unsure_windows(sightings, sure)
    if not windows:
        return list(sightings)

    def inside(moment: float) -> bool:
        return any(a <= moment <= b for a, b in windows)

    kept = [s for s in sightings if not inside(s.time)]
    again: list[Sighting] = []
    for start, end in windows:
        if stop is not None and stop():
            return list(sightings)
        again += sight(read_frames(path, start, max(end - start, 1.0 / OCR_FPS),
                                   OCR_FPS, size), ocr, stop)
    return sorted(kept + [s for s in again if inside(s.time)],
                  key=lambda s: s.time)


def group(sightings: Sequence[Sighting],
          step: float = 1.0 / OCR_FPS) -> list[Occurrence]:
    """Sightings of one line in consecutive pictures are one occurrence."""
    open_ones: list[Occurrence] = []
    done: list[Occurrence] = []
    for sighting in sorted(sightings, key=lambda s: s.time):
        match = None
        for occurrence in open_ones:
            if (sighting.time - occurrence.last <= 1.5 * step
                    and _similar(sighting.text, occurrence.text)
                    and _near(sighting.box, occurrence.box)):
                match = occurrence
                break
        if match is None:
            match = Occurrence(sighting.text, sighting.box, sighting.time,
                               sighting.time)
            open_ones.append(match)
        match.sightings.append(sighting)
        match.last = sighting.time
        for occurrence in list(open_ones):
            if sighting.time - occurrence.last > 1.5 * step:
                open_ones.remove(occurrence)
                done.append(occurrence)
    done.extend(open_ones)
    for occurrence in done:
        _settle(occurrence)
    return sorted(done, key=lambda o: o.first)


def voted_text(texts: Sequence[str]) -> str:
    """The reading of a line seen in several pictures. The reading that
    came most often; v1.0.130: when no reading has more than half of the
    pictures, the readings with as many words as most have vote per word
    - a line read ten times with another slip each time had no majority,
    while each of its words was read right nine times."""
    counts: dict[str, int] = {}
    for text in texts:
        counts[text] = counts.get(text, 0) + 1
    best = max(counts, key=lambda k: (counts[k], len(k)))
    if 2 * counts[best] > len(texts) or len(counts) < 3:
        return best
    sizes: dict[int, int] = {}
    for text, count in counts.items():
        sizes[len(text.split())] = sizes.get(len(text.split()), 0) + count
    size = max(sizes, key=lambda k: (sizes[k], k))
    if not size or 2 * sizes[size] <= len(texts):
        return best
    words = []
    for place in range(size):
        votes: dict[str, int] = {}
        for text, count in counts.items():
            parts = text.split()
            if len(parts) == size:
                votes[parts[place]] = votes.get(parts[place], 0) + count
        words.append(max(votes, key=lambda k: (votes[k], len(k))))
    return " ".join(words)


def _settle(occurrence: Occurrence) -> None:
    """Text and box of an occurrence: the reading that came most often, and
    the box that holds every reading."""
    occurrence.text = voted_text([s.text for s in occurrence.sightings])
    boxes = [s.box for s in occurrence.sightings]
    occurrence.box = (min(b[0] for b in boxes), min(b[1] for b in boxes),
                      max(b[2] for b in boxes), max(b[3] for b in boxes))


# ---------------------------------------------------------------------------
# Following one line
# ---------------------------------------------------------------------------

def _gray(crop: np.ndarray) -> np.ndarray:
    return crop.astype(np.float32).mean(axis=2)


def letter_mask(crop: np.ndarray) -> np.ndarray:
    """The pixels of a picture that belong to letters: where the picture has
    an edge, thickened by two pixels. True where there is a letter."""
    gray = _gray(crop)
    gy, gx = np.gradient(gray)
    edges = np.hypot(gx, gy) > EDGE
    thick = edges.copy()
    for shift in (1, 2):
        thick[shift:, :] |= edges[:-shift, :]
        thick[:-shift, :] |= edges[shift:, :]
        thick[:, shift:] |= edges[:, :-shift]
        thick[:, :-shift] |= edges[:, shift:]
    return thick


def presence(crops: Sequence[np.ndarray], mask: np.ndarray) -> np.ndarray:
    """Per picture: how much of the letters' edges is there (0..1+), against
    the picture the mask came from."""
    if not mask.any():
        return np.zeros(len(crops))
    strengths = []
    for crop in crops:
        gy, gx = np.gradient(_gray(crop))
        strengths.append(float((np.hypot(gx, gy)[mask] > EDGE).mean()))
    strengths_arr = np.array(strengths)
    top = float(np.percentile(strengths_arr, 90)) or 1.0
    return strengths_arr / top


def _isotonic(values: np.ndarray) -> np.ndarray:
    """The non-decreasing curve nearest to ``values`` (pool adjacent
    violators): the front never goes back."""
    blocks: list[list[float]] = []      # [mean, weight]
    for value in values:
        blocks.append([float(value), 1.0])
        while len(blocks) > 1 and blocks[-2][0] > blocks[-1][0]:
            mean, weight = blocks.pop()
            before = blocks[-1]
            total = before[1] + weight
            before[0] = (before[0] * before[1] + mean * weight) / total
            before[1] = total
    return np.concatenate([np.full(int(w), m) for m, w in blocks])


def change_shares(crops: Sequence[np.ndarray],
                  mask: np.ndarray) -> np.ndarray:
    """Per picture and column: the share of the column's letters that
    changes from the picture before (0-255; the first picture 0). What a
    line is judged on - measured once, judged with any settings."""
    letters = mask.sum(axis=0)
    shares = np.zeros((len(crops), mask.shape[1]), np.uint8)
    pictures = [crop.astype(np.int16) for crop in crops]
    for number in range(1, len(pictures)):
        event = ((np.abs(pictures[number] - pictures[number - 1]).max(axis=2)
                  > CHANGED) & mask)
        share = event.sum(axis=0) / np.maximum(letters, 1)
        shares[number] = np.clip(np.round(share * 255), 0, 255)
    return shares


def passes_from(shares: np.ndarray, letters: np.ndarray,
                settings: ReaderSettings = DEFAULT) -> np.ndarray:
    """:func:`passes` from measured shares."""
    text = letters >= 2
    found = np.zeros(shares.shape, bool)
    if shares.shape[0] < 3 or text.sum() < 8:
        return found
    level = settings.event_share * 255
    limit = settings.global_share * text.sum()
    for number in range(1, shares.shape[0]):
        passing = (shares[number] >= level) & text
        if passing.sum() < limit:
            found[number] = passing
    return found


def passes(crops: Sequence[np.ndarray], mask: np.ndarray,
           settings: ReaderSettings = DEFAULT) -> np.ndarray:
    """Per picture and column: a good part of the letters of the column
    changes in this picture (True). The pictures in which that goes for
    nearly all columns at once - the line comes, goes or is put away - are
    left out; those are not a front."""
    return passes_from(change_shares(crops, mask), mask.sum(axis=0),
                       settings)


def arrival_from(found: np.ndarray,
                 settings: ReaderSettings = DEFAULT) -> np.ndarray:
    """:func:`arrival` from the pictures in which each column changed
    (v1.0.36: worked out per column with numpy, so the learning can judge
    a video many times over)."""
    count, width = found.shape
    columns = np.full(width, np.nan)
    if not found.any():
        return columns
    frames = np.arange(count, dtype=float)
    index = np.arange(count)
    best = np.zeros(count)                  # best chain ending at a picture
    choice = np.full((width, count), -1, dtype=np.int32)
    jump, late = settings.jump_price, settings.late_reward
    for column in range(width):
        pictures = np.nonzero(found[:, column])[0]
        if pictures.size == 0:
            continue
        # the best chain that ends at or before each picture, less a price
        # for every picture the front waited to get here
        carried = best + jump * frames
        prefix = np.maximum.accumulate(carried)
        origin = np.maximum.accumulate(np.where(carried >= prefix, index, 0))
        score = 1.0 + prefix[pictures] - jump * pictures + late * pictures
        better = score > best[pictures]
        if better.any():
            chosen = pictures[better]
            best = best.copy()
            best[chosen] = score[better]
            choice[column, chosen] = origin[chosen]
    end = int(np.argmax(best))
    column = width - 1
    # walk the chain back from its end
    while column >= 0 and end >= 0:
        if choice[column, end] >= 0 and found[end, column]:
            columns[column] = end
            end = int(choice[column, end])
        column -= 1
    return columns


def arrival(crops: Sequence[np.ndarray], mask: np.ndarray,
            settings: ReaderSettings = DEFAULT) -> np.ndarray:
    """Per column of the box: the picture number in which the front of the
    colour passed it (NaN where nothing did).

    A front is a chain: column after column, the picture in which it was
    passed never goes back and does not jump far ahead. Of all the
    pictures in which a column had a change, the chain that takes the most
    columns is the front. A background that moves has changes everywhere,
    but they do not follow each other from the left to the right; a line
    that is typed in first has a front of its own, and the later one - the
    colour - is the one that is taken when both are as long.
    """
    return arrival_from(passes(crops, mask, settings), settings)


def _median(values: np.ndarray, window: int) -> np.ndarray:
    """Each value replaced by the median of its neighbourhood: a column
    that was passed by something else than the front stands alone."""
    half = window // 2
    padded = np.concatenate([np.full(half, values[0]), values,
                             np.full(half, values[-1])])
    return np.array([np.median(padded[i:i + window])
                     for i in range(values.size)])


def front_curve(columns: np.ndarray,
                settings: ReaderSettings = DEFAULT) -> np.ndarray | None:
    """The arrival times of the columns as a front: the columns that have
    one, turned into a curve that does not go back, or None when the
    columns do not look like a front (all at once, or all over the place)."""
    known = np.nonzero(~np.isnan(columns))[0]
    if known.size < 8:
        return None
    times = _median(columns[known], max(1, int(settings.median_columns)))
    if times.max() - times.min() < settings.min_front_frames:
        return None
    ranks_x = np.arange(known.size)
    ranks_t = np.argsort(np.argsort(times, kind="stable"), kind="stable")
    spread = float(np.corrcoef(ranks_x, ranks_t)[0, 1])
    if not spread >= settings.min_order:
        return None
    smooth = _isotonic(times)
    if smooth.max() - smooth.min() < settings.min_front_frames:
        return None
    curve = np.full(columns.size, np.nan)
    curve[known] = smooth
    return curve


def word_spans(mask: np.ndarray, text: str,
               settings: ReaderSettings = DEFAULT
               ) -> list[tuple[str, int, int]]:
    """Where each word of ``text`` stands (first and last column) in the
    letters of the picture. Gaps between the letters tell the words apart;
    when they do not give as many words as the text has, the width of the
    letters is divided over the words by their length."""
    rows = np.nonzero(mask.any(axis=1))[0]
    height = max(1, int(np.ptp(rows)) + 1) if rows.size else 1
    return word_spans_from(mask.sum(axis=0), height, text, settings)


def word_spans_from(letters: np.ndarray, height: int, text: str,
                    settings: ReaderSettings = DEFAULT
                    ) -> list[tuple[str, int, int]]:
    """:func:`word_spans` from the letters per column and their height."""
    words = text.split()
    if not words:
        return []
    columns = np.nonzero(letters >= 2)[0]
    if columns.size == 0:
        return []
    limit = max(2, int(settings.word_gap * max(1, height)))
    spans: list[list[int]] = [[int(columns[0]), int(columns[0])]]
    for column in columns[1:]:
        if column - spans[-1][1] > limit:
            spans.append([int(column), int(column)])
        else:
            spans[-1][1] = int(column)
    if len(spans) == len(words):
        return [(w, s[0], s[1]) for w, s in zip(words, spans)]
    first, last = int(columns[0]), int(columns[-1]) + 1
    weights = [len(w) + 0.5 for w in words]
    total = sum(weights)
    out, at = [], float(first)
    for word, weight in zip(words, weights):
        share = (last - first) * weight / total
        out.append((word, int(at), int(at + share)))
        at += share
    return out


def _when(curve: np.ndarray, column: float,
          reach: float = 0.0) -> float | None:
    """The picture number at which the front stands at ``column``
    (interpolated between the columns that have a time), or None. With
    ``reach`` also up to that many columns before the first or after the
    last that have one, at the front's own speed there (v1.0.40)."""
    known = np.nonzero(~np.isnan(curve))[0]
    if known.size == 0:
        return None
    if known[0] - 3 <= column <= known[-1] + 3:
        return float(np.interp(column, known, curve[known]))
    if reach <= 0 or known.size < 8 or column < known[0] - reach or \
            column > known[-1] + reach:
        return None
    part = known[:max(8, known.size // 4)] if column < known[0] \
        else known[-max(8, known.size // 4):]
    if np.ptp(part) == 0:
        return None
    slope, offset = np.polyfit(part, curve[part], 1)
    if slope <= 0:
        return None
    return float(slope * column + offset)


@dataclass
class Track:
    """What was measured of one line (v1.0.36): enough to judge it again
    with other settings without reading the video again."""

    text: str
    box: tuple
    times: np.ndarray                   # the moment of every picture
    strengths: np.ndarray               # how much of the letters is there
    shares: np.ndarray                  # per picture and column, 0-255
    letters: np.ndarray                 # letter pixels per column
    height: int                         # height of the letters in pixels
    sightings: int = 1
    confidence: float = 1.0
    #: v1.0.40 (B708): per picture and column, the share of the column's
    #: letters that differs from how the line looked when it came to stand
    #: still (0-255); a colour that runs through slowly shows here, where
    #: the change from one picture to the next is too small to see.
    drift: np.ndarray | None = None
    #: The first and last picture in which the line stands still.
    steady: tuple = ()


def measure(occurrence: Occurrence,
            frames: Sequence[tuple[float, np.ndarray]]) -> Track | None:
    """Measure one occurrence in its frames, once."""
    if len(frames) < 3:
        return None
    x0, y0, x1, y1 = occurrence.box
    height, width = frames[0][1].shape[:2]
    pad = 6
    x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
    x1, y1 = min(width, x1 + pad), min(height, y1 + pad)
    if x1 - x0 < 4 or y1 - y0 < 4:
        return None
    crops = [picture[y0:y1, x0:x1] for _, picture in frames]
    mask = letter_mask(crops[len(crops) // 2])
    if not mask.any():
        return None
    strengths = _strengths(crops, mask)
    first, last = steady_span(strengths)
    middle = (first + last) // 2
    if last >= first and middle != len(crops) // 2:
        # the letters as they stand still, not as they slide past
        better = letter_mask(crops[middle])
        if better.any():
            mask = better
            strengths = _strengths(crops, mask)
            first, last = steady_span(strengths)
    rows = np.nonzero(mask.any(axis=1))[0]
    return Track(occurrence.text, (x0, y0, x1, y1),
                 np.array([moment for moment, _ in frames], np.float64),
                 np.array(strengths, np.float32), change_shares(crops, mask),
                 mask.sum(axis=0).astype(np.int16),
                 int(np.ptp(rows)) + 1 if rows.size else 1,
                 len(occurrence.sightings),
                 max((s.confidence for s in occurrence.sightings),
                     default=1.0),
                 drift_shares(crops, mask, first, last), (first, last))


def _strengths(crops: Sequence[np.ndarray], mask: np.ndarray) -> np.ndarray:
    values = []
    for crop in crops:
        gy, gx = np.gradient(_gray(crop))
        values.append(float((np.hypot(gx, gy)[mask] > EDGE).mean()))
    return np.array(values, np.float32)


def steady_span(strengths: np.ndarray) -> tuple[int, int]:
    """The longest stretch of pictures in which the line stands still in
    its place (B708); ``(0, -1)`` when there is none."""
    if strengths.size == 0:
        return 0, -1
    top = float(np.percentile(strengths, 90)) or 1.0
    level = strengths / top
    jump = np.abs(np.diff(level, prepend=level[0]))
    still = (level >= STEADY_PRESENT) & (jump <= STEADY_JUMP)
    best, best_len, start = (0, -1), 0, None
    for number, ok in enumerate(list(still) + [False]):
        if ok and start is None:
            start = number
        elif not ok and start is not None:
            if number - start > best_len:
                best, best_len = (start, number - 1), number - start
            start = None
    # it stands still once it is all there: a line typed in letter by
    # letter is still coming while its letters grow
    first, last = best
    if last >= first:
        whole = np.nonzero(level[first:last + 1] >= STEADY_WHOLE)[0]
        if whole.size:
            first += int(whole[0])
        # v1.0.44 (B726): a line that fades in is still coming until its
        # letters stop growing; how it looks then is what a colour is
        # held against
        for _step in range(PLATEAU_FRAMES):
            if first >= last or level[first + 1] - level[first] < \
                    PLATEAU_RISE:
                break
            first += 1
    return first, last


def drift_shares(crops: Sequence[np.ndarray], mask: np.ndarray,
                 first: int, last: int) -> np.ndarray:
    """Per picture and column: the share of the column's letters that
    differs from the first still picture (0-255), for the still pictures;
    0 elsewhere."""
    letters = mask.sum(axis=0)
    out = np.zeros((len(crops), mask.shape[1]), np.uint8)
    if last < first:
        return out
    base = crops[first].astype(np.int16)
    for number in range(first, last + 1):
        changed = ((np.abs(crops[number].astype(np.int16) - base).max(axis=2)
                    > CHANGED) & mask)
        share = changed.sum(axis=0) / np.maximum(letters, 1)
        out[number] = np.clip(np.round(share * 255), 0, 255)
    return out


def _longest_rising(values: np.ndarray) -> np.ndarray:
    """The positions of the longest run of values that never goes down
    (not necessarily next to each other)."""
    import bisect

    tails: list[float] = []
    tail_at: list[int] = []
    before = np.full(values.size, -1)
    for number, value in enumerate(values):
        place = bisect.bisect_right(tails, value)
        if place == len(tails):
            tails.append(value)
            tail_at.append(number)
        else:
            tails[place] = value
            tail_at[place] = number
        before[number] = tail_at[place - 1] if place else -1
    out = []
    at = tail_at[-1] if tail_at else -1
    while at >= 0:
        out.append(at)
        at = before[at]
    return np.array(out[::-1], dtype=int)


def settled_curve(columns: np.ndarray,
                  settings: ReaderSettings = DEFAULT) -> np.ndarray | None:
    """The front from the settled arrivals (B708): the longest set of
    columns whose arrival never goes back from left to right; columns
    that changed for another reason (the first words, sung while the line
    was still sliding into place, take the colour of a sung line later)
    fall outside it. None when that set is not most of the columns that
    changed - then the changes were no front."""
    known = np.nonzero(~np.isnan(columns))[0]
    if known.size < 8:
        return None
    rising = _longest_rising(columns[known])
    if rising.size < settings.min_order * known.size or rising.size < 8:
        return None
    keep = known[rising]
    times = columns[keep]
    if times.max() - times.min() < settings.min_front_frames:
        return None
    curve = np.full(columns.size, np.nan)
    curve[keep] = times
    return curve


def _before_whole_change(track: Track, first: int, last: int,
                         settings: ReaderSettings = DEFAULT) -> int:
    """The last still picture before most of the line changes at once
    (it takes the colour of a line that was sung, or goes): what comes
    after that is no front (B708)."""
    text = track.letters >= 2
    limit = settings.global_share * max(1, int(text.sum()))
    level = settings.event_share * 255
    for number in range(first + 1, last + 1):
        if ((track.shares[number] >= level) & text).sum() >= limit:
            return number - 1
    return last


def settled_arrival(drift: np.ndarray, letters: np.ndarray, first: int,
                    last: int, settings: ReaderSettings = DEFAULT
                    ) -> np.ndarray:
    """Per column: the picture (counted from ``first``) from which its
    letters differ from how the line stood still and stay so - the colour
    that went through it, slowly or at once (B708). NaN where that never
    happened."""
    width = drift.shape[1]
    columns = np.full(width, np.nan)
    if last - first < 2:
        return columns
    part = drift[first:last + 1].astype(np.float32) / 255.0
    level = settings.settle_share
    changed = part >= level
    held = part >= level / 2
    # stays changed: from this picture to the last still one
    stays = np.flip(np.minimum.accumulate(np.flip(held, 0), axis=0), 0)
    arrived = changed & stays
    text = letters >= 2
    has = arrived.any(axis=0) & text
    columns[has] = np.argmax(arrived[:, has], axis=0)
    # a picture in which most of the line changes at once is the whole
    # line taking another colour (or going), not the front passing
    known = ~np.isnan(columns)
    if known.any():
        frames, counts = np.unique(columns[known], return_counts=True)
        limit = settings.global_share * max(1, int(text.sum()))
        for frame, count in zip(frames, counts):
            if count >= limit:
                columns[columns == frame] = np.nan
    return columns


#: v1.0.121: a picture's arrivals belong to the front when they lie
#: together: at least this share of the arrivals between its leftmost and
#: rightmost column are its own.
TOGETHER_SHARE = 0.5


#: v1.0.121: a front found only after the scattered arrivals went out
#: must have gone through at least this share of the line's letter
#: columns - a real colour runs through the whole line; a moving
#: background changes a few columns here and there (tried on 8 videos:
#: the KaraFun lines it found back 0.48-0.59, the false ones of a line-
#: timed video at most 0.20).
RESCUE_COVER = 0.35


def rescued_curve(columns: np.ndarray, letters: np.ndarray,
                  settings: ReaderSettings = DEFAULT) -> np.ndarray | None:
    """v1.0.121: the front of a line whose arrivals did not rise enough,
    once the scattered ones (:func:`scattered_out`) are out - only when
    the colour really went through most of the line."""
    curve = settled_curve(scattered_out(columns), settings)
    if curve is None:
        return None
    text = max(1, int((letters >= 2).sum()))
    return curve if (~np.isnan(curve)).sum() >= RESCUE_COVER * text \
        else None


def scattered_out(columns: np.ndarray) -> np.ndarray:
    """v1.0.121 (the owner: look whether the colour really changes; KaraFun
    videos with a moving background lost the front of whole lines - the
    colour ran through, but a flash behind the letters made a few columns
    here and there "arrive" at once, and the rest was then no longer
    rising enough): the arrivals of a picture that lie scattered over the
    line - a change of the picture, not a front, which only moves on from
    where it was - count as never arrived."""
    columns = columns.copy()
    known = np.nonzero(~np.isnan(columns))[0]
    for frame in np.unique(columns[known]):
        mine = known[columns[known] == frame]
        if mine.size < 3:
            continue
        inside = known[(known >= mine.min()) & (known <= mine.max())]
        if mine.size < TOGETHER_SHARE * inside.size:
            columns[mine] = np.nan
    return columns


def judge(track: Track, settings: ReaderSettings = DEFAULT
          ) -> LyricLine | None:
    """A measured line judged: when it is in the picture and, if a colour
    front runs through it, when each word is sung."""
    if track.times.size < 3:
        return None
    top = float(np.percentile(track.strengths, 90)) or 1.0
    shown = (track.strengths / top) >= settings.present_share
    if not shown.any():
        return None
    indices = np.nonzero(shown)[0]
    first, last = int(indices[0]), int(indices[-1])
    step = 1.0 / TRACK_FPS
    times = track.times
    text = track.text
    # A line that was already in the picture when the window began, or is
    # still there when it ends, has no moment of its own on that side.
    kept = LyricLine(text, float(times[first]), float(times[last]) + step,
                     "line", box=tuple(track.box))
    if track.drift is not None and len(track.steady) == 2:
        # B708: only while the line stands still, and against how it
        # looked then - its sliding into place is no colour running.
        still_first, still_last = (int(v) for v in track.steady)
        still_last = _before_whole_change(track, still_first, still_last,
                                          settings)
        columns = settled_arrival(track.drift, track.letters, still_first,
                                  still_last, settings)
        curve = settled_curve(columns, settings)
        if curve is None:
            curve = rescued_curve(columns, track.letters, settings)
        first = still_first
    else:
        shares = track.shares[first:last + 1].copy()
        if shares.shape[0]:
            shares[0] = 0
        curve = front_curve(arrival_from(passes_from(shares, track.letters,
                                                     settings), settings),
                            settings)
    if curve is None:
        return kept
    start = float(times[first])

    reach = 0.0
    if track.drift is not None and len(track.steady) == 2:
        # B708: a line that slid into its place while its first words were
        # already being sung: the front before it stood still, followed
        # back at the speed it had, for at most this share of the line
        reach = EXTEND_SHARE * track.letters.size

    def at(column: float) -> float | None:
        number = _when(curve, column, reach)
        if number is not None and reach:
            # followed back no further than the line was sliding in
            number = max(number, -SLIDE_S / step)
        return None if number is None else start + number * step

    words = []
    for word, left, right in word_spans_from(track.letters, track.height,
                                             text, settings):
        size = max(1, right - left + 1)
        begin = at(left + settings.word_start * size)
        end = at(left + settings.word_end * size)
        if begin is None or end is None:
            continue
        words.append(WordTime(word, begin, max(begin, end)))
    if len(words) < 1:
        return kept
    kept.kind = "front"
    kept.words = words
    known = np.nonzero(~np.isnan(curve))[0]
    width = max(1, track.letters.size)
    kept.progress = [(start + float(curve[c]) * step,
                      round(float(c) / width, 4)) for c in known[::4]]
    return kept


def follow(occurrence: Occurrence, frames: Sequence[tuple[float, np.ndarray]],
           duration: float | None = None,
           settings: ReaderSettings = DEFAULT) -> LyricLine | None:
    """Follow one occurrence through its frames: when it is in the picture
    and, if a colour front runs through it, when each word is sung."""
    track = measure(occurrence, frames)
    return None if track is None else judge(track, settings)


# ---------------------------------------------------------------------------
# A whole video
# ---------------------------------------------------------------------------

def _same_line(a: LyricLine, b: LyricLine) -> bool:
    return (_similar(a.text, b.text)
            and abs(b.appear - a.vanish) <= 1.5 / OCR_FPS + 0.1)


def _merge(lines: list[LyricLine]) -> list[LyricLine]:
    """A line that moved up while it was waiting is two occurrences (or
    more: in some videos a line moves up through four places); they are
    one line again, with the timing of the one that was sung. v1.0.40
    (B708): also when another line was read in between, and with the
    reading that has the most words (the text reader sometimes misses the
    spaces in one of the places)."""
    lines = sorted(lines, key=lambda line: line.appear)
    out: list[LyricLine] = []
    for line in lines:
        partner = None
        for before in reversed(out[-12:]):
            if before.words and line.words and abs(
                    before.words[0].start - line.words[0].start) > 1.0:
                continue                # the same words, sung twice
            if _same_line(before, line) or (
                    _similar(before.text, line.text)
                    and line.appear <= before.vanish + 0.1):
                partner = before
                break
        if partner is None:
            out.append(line)
            continue
        keep = line if line.kind == "front" and partner.kind != "front" \
            else partner
        other = line if keep is partner else partner
        if len(other.text.split()) > len(keep.text.split()) and \
                not keep.words:
            keep.text = other.text
        keep.appear = min(partner.appear, line.appear)
        keep.vanish = max(partner.vanish, line.vanish)
        out[out.index(partner)] = keep
    return out


def _same_row(a: LyricLine, b: LyricLine) -> bool:
    """The two lines stand on one row of the picture."""
    top, bottom = max(a.box[1], b.box[1]), min(a.box[3], b.box[3])
    shortest = max(1, min(a.box[3] - a.box[1], b.box[3] - b.box[1]))
    return bottom - top >= ROW_OVERLAP * shortest


def _together(a: LyricLine, b: LyricLine) -> float:
    """How long the two were in the picture at the same time, as a share
    of the shorter."""
    both = min(a.vanish, b.vanish) - max(a.appear, b.appear)
    shortest = max(0.1, min(a.vanish - a.appear, b.vanish - b.appear))
    return max(0.0, both) / shortest


def _part_of(piece: LyricLine, whole: LyricLine) -> bool:
    """``piece`` is a part of ``whole`` as the text reader read it
    separately - while the colour ran through the line it saw the sung
    and the unsung part as two texts (v1.0.44, B724)."""
    from rapidfuzz import fuzz

    if piece is whole or len(_letters(piece.text)) >= len(_letters(
            whole.text)):
        return False
    height = max(1, whole.box[3] - whole.box[1])
    inside = piece.box[0] >= whole.box[0] - height and \
        piece.box[2] <= whole.box[2] + height
    return (inside and _same_row(piece, whole) and
            _together(piece, whole) >= 0.5 and
            fuzz.partial_ratio(_letters(piece.text),
                               _letters(whole.text)) >= SAME_TEXT)


def _pieces_together(lines: list[LyricLine]) -> list[LyricLine]:
    """B724: the parts of a line that the text reader read separately.
    A part that lies within a line read whole at the same time goes (its
    word times go to the whole line when that has none); parts next to
    each other on one row, at the same time, become one line."""
    lines = sorted(lines, key=lambda line: (line.appear, line.box[0]))
    gone: set[int] = set()
    for i, piece in enumerate(lines):
        for j, whole in enumerate(lines):
            if j in gone or not _part_of(piece, whole):
                continue
            if piece.words and not whole.words:
                whole.words = list(piece.words)
                whole.kind = "front"
            gone.add(i)
            break
    kept = [line for i, line in enumerate(lines) if i not in gone]
    out: list[LyricLine] = []
    for line in sorted(kept, key=lambda line: (line.box[1], line.box[0])):
        partner = None
        for other in out:
            height = max(1, other.box[3] - other.box[1])
            gap = line.box[0] - other.box[2]
            if _same_row(line, other) and -height <= gap <= 2 * height \
                    and _together(line, other) >= 0.6 and not \
                    _similar(line.text, other.text):
                partner = other
                break
        if partner is None:
            out.append(line)
            continue
        partner.text = f"{partner.text} {line.text}"
        partner.words = sorted(partner.words + line.words,
                               key=lambda word: word.start)
        partner.kind = "front" if partner.words else partner.kind
        partner.appear = min(partner.appear, line.appear)
        partner.vanish = max(partner.vanish, line.vanish)
        partner.box = (min(partner.box[0], line.box[0]),
                       min(partner.box[1], line.box[1]),
                       max(partner.box[2], line.box[2]),
                       max(partner.box[3], line.box[3]))
    return sorted(out, key=lambda line: line.appear)


def _cache_file(cache: Path, path: Path, name: str | None = None) -> Path:
    if name:
        return cache / (re.sub(r"[^\w.-]+", "_", name)[:120]
                        + ".sightings.json")
    info = path.stat()
    key = re.sub(r"[^\w.-]+", "_", path.name)[:80]
    return cache / f"{key}.{info.st_size}.{int(info.st_mtime)}.sightings.json"


def _load_sightings(file: Path) -> list[Sighting] | None:
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        return [Sighting(float(d["time"]), str(d["text"]),
                         tuple(int(v) for v in d["box"]),    # type: ignore
                         float(d["confidence"])) for d in data]
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _save_sightings(file: Path, sightings: Sequence[Sighting]) -> None:
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps([
            {"time": s.time, "text": s.text, "box": list(s.box),
             "confidence": s.confidence} for s in sightings]),
            encoding="utf-8")
    except OSError as exc:
        logger.warning(t("log_video_cache_failed"), exc)


def _letters_only(text: str) -> str:
    return re.sub(r"[^\w]+", "", text.lower())


def ignored(text: str, settings: ReaderSettings = DEFAULT) -> bool:
    """Is this a text the reader learned is no lyrics?"""
    if not settings.ignore:
        return False
    from rapidfuzz import fuzz

    letters = _letters_only(text)
    return any(fuzz.ratio(letters, known) >= SAME_TEXT
               for known in settings.ignore)


def judge_tracks(tracks: Sequence[Track], duration: float, path: str = "",
                 settings: ReaderSettings = DEFAULT) -> VideoLyrics:
    """A whole video from its measured lines (v1.0.36)."""
    lines: list[LyricLine] = []
    for track in tracks:
        if ignored(track.text, settings):
            continue
        line = judge(track, settings)
        if line is None:
            continue
        if line.kind == "line" and line.vanish - line.appear >= \
                settings.logo_s:
            continue
        lines.append(line)
    return VideoLyrics(str(path), duration,
                       _merge(_pieces_together(lines)))


def save_tracks(file: Path, tracks: Sequence[Track], duration: float) -> None:
    """The measured lines of a video, kept (compressed numpy)."""
    arrays = {}
    meta = []
    for number, track in enumerate(tracks):
        meta.append({"text": track.text, "box": list(track.box),
                     "height": track.height, "sightings": track.sightings,
                     "confidence": track.confidence,
                     "steady": list(track.steady)})
        if track.drift is not None:
            arrays[f"d{number}"] = track.drift
        arrays[f"t{number}"] = track.times
        arrays[f"s{number}"] = track.strengths
        arrays[f"c{number}"] = track.shares
        arrays[f"l{number}"] = track.letters
    try:
        file = Path(file)
        file.parent.mkdir(parents=True, exist_ok=True)
        spare = file.with_name(file.name + ".part.npz")
        np.savez_compressed(spare, meta=np.array(json.dumps(
            {"duration": duration, "measure": MEASURE_VERSION,
             "tracks": meta})), **arrays)
        spare.replace(file)
    except OSError as exc:
        logger.warning(t("log_video_cache_failed"), exc)


def load_tracks(file: Path, old_too: bool = False
                ) -> tuple[list[Track], float] | None:
    """The kept measured lines of a video and its length, or ``None``."""
    try:
        with np.load(Path(file), allow_pickle=False) as data:
            meta = json.loads(str(data["meta"]))
            if int(meta.get("measure", 1)) < MEASURE_VERSION and \
                    not old_too:
                # measured the old way: measured again (B708)
                return None
            tracks = []
            for number, item in enumerate(meta["tracks"]):
                tracks.append(Track(
                    str(item["text"]), tuple(int(v) for v in item["box"]),
                    data[f"t{number}"], data[f"s{number}"],
                    data[f"c{number}"], data[f"l{number}"],
                    int(item["height"]), int(item.get("sightings", 1)),
                    float(item.get("confidence", 1.0)),
                    data[f"d{number}"] if f"d{number}" in data.files
                    else None, tuple(item.get("steady") or ())))
        return tracks, float(meta["duration"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def read_video(path: Path, ocr: Ocr | None = None, *,
               stop: Callable[[], bool] | None = None,
               progress: Callable[[str], None] | None = None,
               cache: Path | None = None,
               cache_name: str | None = None,
               settings: ReaderSettings | None = None,
               tracks: Path | None = None,
               measured_into: list | None = None,
               width: int = FRAME_WIDTH,
               again: Ocr | None = None,
               stats: dict | None = None) -> VideoLyrics:
    """Read the lyrics and their timing out of one karaoke video.

    With ``cache`` (a folder) what the text reader found is kept per video,
    so a second reading - after a change in what is done with it - does
    not read the pictures again. ``cache_name`` names the video there when
    the file it is read from is a copy that has another name (a round on a
    helper).

    v1.0.36: ``settings`` - what the reader learned - and ``tracks``, a
    file where the measured lines are kept: with it, a video that was
    measured before is not read at all, only judged again."""
    path = Path(path)
    settings = settings or DEFAULT
    say = progress or (lambda message: None)
    if tracks is not None and again is None:
        kept = load_tracks(tracks)
        if kept is not None:
            return judge_tracks(kept[0], kept[1], str(path), settings)
    seconds, video_width, height = video_info(path)
    # v1.0.42 (B718): wider than 640 on request, never wider than it is
    width = min(int(width), video_width) if width > FRAME_WIDTH \
        else FRAME_WIDTH
    size = (width, frame_height(video_width, height, width))
    say(t("log_video_reading").format(name=path.name))
    sightings = None
    if cache is not None:
        sightings = _load_sightings(_cache_file(cache, path, cache_name))
    if sightings is None:
        # v1.0.134: only the pictures that changed (E.11)
        sightings = sight_changed(iter_frames(path, seconds, OCR_FPS, size),
                                  ocr or video_ocr(), stop, stats)
        if cache is not None and not (stop is not None and stop()):
            _save_sightings(_cache_file(cache, path, cache_name), sightings)
    elif again is not None:
        # v1.0.92: a newer reader looks again at the unsure stretches only
        sightings = sight_again(path, sightings, again, size, stop=stop)
        if cache is not None and not (stop is not None and stop()):
            _save_sightings(_cache_file(cache, path, cache_name), sightings)
    occurrences = group(sightings)
    measured: list[Track] = []
    for number, occurrence in enumerate(occurrences, 1):
        if stop is not None and stop():
            break
        if (len(occurrence.sightings) < 2
                and occurrence.sightings[0].confidence < 0.7):
            continue
        say(t("log_video_following").format(
            number=number, total=len(occurrences)))
        begin = max(0.0, occurrence.first - 1.0 / OCR_FPS)
        end = min(seconds, occurrence.last + 1.0 / OCR_FPS)
        # B723: only the strip of the line, as measure() would cut it
        pad = 6
        x0, y0, x1, y1 = occurrence.box
        strip = (max(0, x0 - pad), max(0, y0 - pad),
                 min(size[0], x1 + pad), min(size[1], y1 + pad))
        if strip[2] - strip[0] < 4 or strip[3] - strip[1] < 4:
            continue
        strip = (strip[0], strip[1], strip[0] + (strip[2] - strip[0]) // 2 * 2,
                 strip[1] + (strip[3] - strip[1]) // 2 * 2)
        frames = read_frames(path, begin, end - begin, TRACK_FPS, size,
                             crop=strip)
        local = Occurrence(occurrence.text,
                           (x0 - strip[0], y0 - strip[1], x1 - strip[0],
                            y1 - strip[1]), occurrence.first,
                           occurrence.last, occurrence.sightings)
        track = measure(local, frames)
        if track is not None:
            bx0, by0, bx1, by1 = track.box
            track.box = (bx0 + strip[0], by0 + strip[1], bx1 + strip[0],
                         by1 + strip[1])
            measured.append(track)
    if tracks is not None and not (stop is not None and stop()):
        save_tracks(tracks, measured, seconds)
    if measured_into is not None:
        # v1.0.40 (B710): what was measured, also when it could not be
        # kept (the laptop away a moment)
        measured_into[:] = [measured, seconds]
    return judge_tracks(measured, seconds, str(path), settings)
