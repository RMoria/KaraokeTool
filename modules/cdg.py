"""Read a karaoke CD+G file (v1.0.66).

A CD+G disc holds the backing track and, beside it, a stream of
graphics: 24-byte packets, 300 per second, that draw 6x12 tiles on a
300x216 screen with a 16-colour palette. The lyrics are drawn as tiles
and "sung" by an XOR wipe over them, column by column - so the moment a
pixel column of a line changes colour is the moment that part of the
line is sung. That makes a CD+G a word timing that a person made, on
the backing track of the same disc.

What this module gets out of it:

* the sung lines, each with the moment every pixel column lit up;
* the words on them (OCR with tesseract, when it is installed), each
  with a start and an end;
* for a duet, who sings each line: the colour a line WAITS in is the
  singer's (the sung colour is one and the same for everybody), and the
  intro shows a legend that names the colours.

Two things look like a wipe and are not: titles drawn with XOR from an
empty screen, and effects. An XOR counts as singing only when every
pixel it touches was text and still is text afterwards.
"""
from __future__ import annotations

import difflib
import hashlib
import itertools
import logging
import re
import shutil
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import proc
from .translations import t

logger = logging.getLogger(__name__)

WIDTH, HEIGHT = 300, 216
#: Packets per second.
RATE = 300
PACKET = 24
#: A line that lit up fewer pixel columns than this is no line (a dot,
#: a bracket, the tail of an effect).
MIN_COLUMNS = 30
#: The screens of the first this many seconds are kept for the legend
#: (those before the first sung line).
INTRO_MAX_S = 90.0
#: Words that name the colour of lines sung together in a legend.
TOGETHER_WORDS = ("together", "both", "all", "duet", "samen", "beide",
                  "allen", "allemaal")
_SHIFTS = np.array([0x20, 0x10, 0x08, 0x04, 0x02, 0x01],
                   np.uint8)[None, :]
_TESSERACT_WINDOWS = (
    Path("C:/Program Files/Tesseract-OCR/tesseract.exe"),
    Path("C:/Program Files (x86)/Tesseract-OCR/tesseract.exe"))


class CdgError(Exception):
    """The file cannot be read, or a tool it needs is missing."""


@dataclass
class Line:
    """One sung line as it stood on the screen."""

    top: int
    bottom: int
    #: Pixel column -> the moment (s) it lit up.
    columns: dict[int, float] = field(default_factory=dict)
    #: The colour indexes of the band when its wipe began / at its end.
    first_index: np.ndarray | None = None
    last_index: np.ndarray | None = None
    #: The palette (16x3, 0-15 per channel) when its wipe began.
    palette: np.ndarray | None = None
    background: int = 0

    @property
    def start(self) -> float:
        return min(self.columns.values())

    @property
    def end(self) -> float:
        return max(self.columns.values())


@dataclass
class Reading:
    """Everything one pass over the packets gives."""

    lines: list[Line]
    #: Screens before the first sung line, every second and at every
    #: clear: ``(moment, indexes, palette, bg)``.
    intro: list[tuple[float, np.ndarray, np.ndarray, int]]
    duration: float
    #: v1.0.75: the moments the whole screen was wiped (memory preset).
    clears: list[float] = field(default_factory=list)


def _palette_load(data: list[int], palette: np.ndarray, base: int) -> None:
    for k in range(8):
        a, b = data[2 * k], data[2 * k + 1]
        palette[base + k] = ((a >> 2) & 15, ((a & 3) << 2) | ((b >> 4) & 3),
                             b & 15)


#: v1.0.353: no line of letters is this high; it is more than one.
TALL = 48


def _band(shown: np.ndarray, background: int, row: int) -> tuple[int, int]:
    """The first and last row of the text that ``row`` lies in."""
    text_rows = (shown != background).any(axis=1)
    top = bottom = row
    while top > 0 and text_rows[top - 1]:
        top -= 1
    while bottom < HEIGHT - 1 and text_rows[bottom + 1]:
        bottom += 1
    return top, bottom


def _as_seen(palette: np.ndarray, background: int) -> np.ndarray | None:
    """v1.0.353: the colours with every one that looks like the background
    as the background (``None``: there is none) - discs of KB lay their
    lines on black tiles upon a black screen, and four lines were taken for
    one. Only for a band too high for one line (:data:`TALL`): on other
    discs the edge of the letters looks like the background until they are
    sung."""
    same = (palette == palette[background]).all(axis=1)
    if same.sum() < 2:
        return None
    table = np.arange(16, dtype=np.uint8)
    table[same] = background
    return table


def read(data: bytes, redraw: bool = False) -> Reading:
    """One pass over the packets of a ``.cdg`` file. v1.0.96: ``redraw``
    takes the same letters drawn again in another colour as singing too
    (for the discs that read no line the usual way)."""
    screen = np.zeros((HEIGHT, WIDTH), np.uint8)
    palette = np.zeros((16, 3), np.int32)
    background = 0
    #: Raised per pixel row whenever what is drawn there changes, so the
    #: same text drawn again later is a new line.
    epoch = np.zeros(HEIGHT, np.int64)
    found: dict[tuple, Line] = {}
    order: list[Line] = []
    intro: list = []
    clears: list[float] = []
    seen: np.ndarray | None = None
    count = len(data) // PACKET
    for number in range(count):
        packet = data[number * PACKET:(number + 1) * PACKET]
        if packet[0] & 0x3F != 9:
            continue
        instruction = packet[1] & 0x3F
        values = [byte & 0x3F for byte in packet[4:20]]
        moment = number / RATE
        # A legend can be drawn and wiped tile by tile, without a preset
        # in between: before the first line the screen is kept every
        # second as well.
        if moment < INTRO_MAX_S and number % RATE == 0 \
                and (screen != background).any():
            intro.append((moment, screen.copy(), palette.copy(),
                          background))
        if instruction == 1:                       # memory preset
            if moment < INTRO_MAX_S and (screen != background).any():
                intro.append((moment, screen.copy(), palette.copy(),
                              background))
            screen[:] = values[0] & 15
            background = values[0] & 15
            seen = _as_seen(palette, background)
            epoch += 1
            if not clears or moment - clears[-1] > 0.5:
                clears.append(moment)
        elif instruction in (30, 31):              # colour table
            _palette_load(values, palette, 0 if instruction == 30 else 8)
            seen = _as_seen(palette, background)
        elif instruction in (6, 38):               # tile, tile XOR
            colour0, colour1 = values[0] & 15, values[1] & 15
            y, x = (values[2] & 31) * 12, (values[3] & 63) * 6
            if y + 12 > HEIGHT or x + 6 > WIDTH:
                continue
            bits = np.array(values[4:16], np.uint8)[:, None]
            block = np.where((bits & _SHIFTS) > 0, colour1,
                             colour0).astype(np.uint8)
            region = screen[y:y + 12, x:x + 6]
            if instruction == 6:
                was = region != background
                if not redraw or \
                        not np.array_equal(was, block != background) or \
                        not was.any():
                    if not np.array_equal(was, block != background):
                        epoch[y:y + 12] += 1
                    region[:] = block
                    continue
                # v1.0.96: the same letters drawn again in another colour
                # - discs that sing by redrawing instead of XOR (Escape
                # (The Pina Colada Song) and 69 more read no line at all)
                touched = (region != block) & was
                before = region.copy()
                region[:] = block
                if not touched.any():
                    continue
            else:
                touched = block != 0
                was_text = region != background
                before = region.copy()
                region ^= block
                if not touched.any():
                    continue
                if not was_text[touched].all() \
                        or (region[touched] == background).any():
                    epoch[y:y + 12] += 1          # drawing, not singing
                    continue
            shown = screen
            row = y + int(np.nonzero(touched.any(axis=1))[0][0])
            top, bottom = _band(shown, background, row)
            if seen is not None and bottom - top >= TALL:
                shown = seen[screen]
                top, bottom = _band(shown, background, row)
            mask = shown[top:bottom + 1] != background
            key = (hashlib.md5(mask.tobytes()).hexdigest(), top,
                   int(epoch[top]))
            line = found.get(key)
            if line is None:
                first = shown[top:bottom + 1].copy()
                low, high = max(y, top), min(y + 12, bottom + 1)
                first[low - top:high - top, x:x + 6] = \
                    before[low - y:high - y]
                line = found[key] = Line(top=top, bottom=bottom,
                                         first_index=first,
                                         palette=palette.copy(),
                                         background=int(background))
                order.append(line)
            for column in np.nonzero(touched.any(axis=0))[0]:
                line.columns.setdefault(int(x + column), moment)
            line.last_index = shown[top:bottom + 1].copy()
    lines = [line for line in order if len(line.columns) >= MIN_COLUMNS]
    if lines:
        first = min(line.start for line in lines)
        intro = [screen for screen in intro if screen[0] < first]
    return Reading(lines=lines, intro=intro, duration=count / RATE,
                   clears=clears)


# -- colours --------------------------------------------------------------

def _touching(one: np.ndarray, other: np.ndarray) -> np.ndarray:
    """Where ``one`` lies against ``other``."""
    near = np.zeros_like(other)
    near[1:] |= other[:-1]
    near[:-1] |= other[1:]
    near[:, 1:] |= other[:, :-1]
    near[:, :-1] |= other[:, 1:]
    return one & near


def _outline(index: np.ndarray, background: int) -> int | None:
    """The colour that edges the letters: the one that touches the
    background most. ``None`` for letters of one colour. v1.0.353: it lies
    against another colour too - on 1,162 discs, most of THM's, the white
    line of a frame beside the words was taken for it, so the letters kept
    their black edge and nobody could read them."""
    text = index != background
    values = [value for value in np.unique(index[text])
              if _touching(index == value, text & (index != value)).any()]
    if len(values) < 2:
        return None
    return int(max(values, key=lambda value: (
        _touching(index == value, ~text).sum() /
        max(1, (index == value).sum()))))


#: v1.0.353: letters within an edge: no more of them than this share lies
#: against the background (where the wipe stands: the second), and at
#: least this share of the edge does (DK's thick one: 0.22).
WITHIN, AROUND = (0.03, 0.06), 0.15


def _enclosed(index: np.ndarray, background: int) -> np.ndarray | None:
    """The letters of one word, when one colour lies all around them, or
    two in a word half sung (else ``None``)."""
    text = index != background
    values = np.unique(index[text])
    if len(values) < 2:
        return None
    edges = [value for value in values
             if _touching(index == value, ~text).sum() >=
             AROUND * (index == value).sum()]
    for number, most in enumerate(WITHIN, 1):
        for some in itertools.combinations(edges, number):
            inner = text & ~np.isin(index, some)
            if inner.any() and \
                    _touching(inner, ~text).sum() <= most * inner.sum():
                return inner
    return None


#: v1.0.353: a figure beside a line of a duet (a man, a woman): this wide,
#: and this many times as high as the letters.
FIGURE_WIDE, FIGURE_HIGH = (7, 24), 1.25
#: ... and the stripe of a frame lies this far from the words.
STRIPE_GAP = 12


def _beside(index: np.ndarray, background: int, parts: list) -> set[int]:
    """Which parts of a line are no letters (the owner, of twenty discs:
    the figure before the line of a duet spoilt it): the figures in front,
    in colours the text has not, and the stripe of a frame at an end."""
    if len(parts) < 3:
        return set()
    text = index != background
    heights = [int(np.flatnonzero(text[:, part].any(axis=1)).size)
               for part in parts]
    out: set[int] = set()
    outlined = _outline(index, background) is not None
    for number in (0, len(parts) - 1):
        part = parts[number]
        gap = parts[1][0] - part[-1] if number == 0 else \
            part[0] - parts[-2][-1]
        if len(part) <= 2 and gap >= STRIPE_GAP and outlined:
            out.add(number)
    left = [number for number in range(len(parts)) if number not in out]
    for step, number in enumerate(left[:2]):
        part, rest = parts[number], left[step + 1:]
        if len(rest) < 2 or \
                not FIGURE_WIDE[0] <= len(part) <= FIGURE_WIDE[1] or \
                heights[number] < FIGURE_HIGH * np.percentile(
                    [heights[other] for other in rest], 35):
            break
        mine = set(np.unique(index[:, part]).tolist()) - {background}
        after = index[:, np.concatenate([parts[other] for other in rest])]
        if len(mine) < 2:
            break
        # (two figures: the second is one itself)
        shared = np.isin(after, list(mine)).sum()
        if shared > 0.25 * (after != background).sum():
            break
        out.add(number)
    return out


def fill(index: np.ndarray, background: int) -> np.ndarray:
    """The letters without their outline, as a mask, word by word: on discs
    of DK the edge of what waits is the letter of what is sung."""
    out = _fill_line(index, background)
    used = np.flatnonzero((index != background).any(axis=0))
    parts = np.split(used, np.flatnonzero(np.diff(used) > 1) + 1)
    beside = _beside(index, background, parts)
    for number, part in enumerate(parts):
        if number in beside:
            out[:, part] = False
        elif len(part) > 2:
            where = slice(int(part[0]), int(part[-1]) + 1)
            word = np.pad(index[:, where], 1, constant_values=background)
            inner = _enclosed(word, background)
            if inner is not None:
                out[:, where] = inner[1:-1, 1:-1]
    return out


def _fill_line(index: np.ndarray, background: int) -> np.ndarray:
    """The letters without their outline, as a mask; what has no outline
    beside letters that have one is no letter (a frame). What is sung may
    have an outline of its own."""
    text = index != background
    edge = _outline(index, background)
    if edge is None:
        return text
    out = text & (index != edge)
    apart = np.zeros_like(out)
    for value in np.unique(index[out]):
        if not _touching(index == value, index == edge).any():
            apart |= index == value
    if apart.any():
        out &= ~apart
        rest = np.where(apart, index, background)
        if _outline(rest, background) is not None:
            out |= _fill_line(rest, background)
    return out


def waiting_colour(line: Line) -> tuple[int, int, int] | None:
    """The colour the line stood in before it was sung (0-255 RGB).

    The colours it has once sung are left out, and so is the outline:
    what remains of the letters at the start of the wipe is the waiting
    colour."""
    last = line.last_index
    first = line.first_index
    if last is None or first is None:
        return None
    edge = _outline(last, line.background)
    sung = set(np.unique(last[last != line.background]).tolist()) - {edge}
    values, counts = np.unique(first[first != line.background],
                               return_counts=True)
    best = [(int(n), int(v)) for v, n in zip(values, counts)
            if int(v) not in sung and int(v) != edge]
    if not best:
        return None
    index = max(best)[1]
    return tuple(int(c) * 17 for c in line.palette[index])


# -- OCR ------------------------------------------------------------------

def tesseract() -> str | None:
    """Where tesseract is, or ``None``."""
    found = shutil.which("tesseract")
    if found:
        return found
    for path in _TESSERACT_WINDOWS:
        if path.exists():
            return str(path)
    return None


def word_boxes(mask: np.ndarray, gap: int = 4) -> list[tuple[int, int]]:
    """Where the words of a band are: ``(x0, x1)`` per run of columns
    with text, split where ``gap`` or more empty columns lie between. A
    CD+G font puts one or two empty columns between letters and four or
    more between words."""
    used = np.nonzero(mask.any(axis=0))[0]
    if not len(used):
        return []
    boxes = []
    begin = previous = int(used[0])
    for column in used[1:]:
        column = int(column)
        if column - previous > gap:
            boxes.append((begin, previous + 1))
            begin = column
        previous = column
    boxes.append((begin, previous + 1))
    return boxes


#: v1.0.68: the letters are made smooth before they are read - the
#: pixel steps of a CD+G font read as other letters. Blur radius at the
#: enlarged size; measured on four discs with their lyrics: Tesseract
#: 86.5 -> 91.8 % of the words in found lines, words in doubt -38 %;
#: RapidOCR 86.3 -> 87.0 %.
SMOOTH_RADIUS = 1.6


def _picture(mask: np.ndarray, scale: int = 4):
    from PIL import Image, ImageFilter

    picture = Image.fromarray(np.where(mask, 0, 255).astype(np.uint8))
    picture = picture.resize((mask.shape[1] * scale, mask.shape[0] * scale),
                             Image.NEAREST)
    picture = picture.filter(ImageFilter.GaussianBlur(SMOOTH_RADIUS))
    return picture.point(lambda value: 0 if value < 128 else 255)


#: v1.0.75: the languages Tesseract reads with, those installed of them -
#: with English alone "é", "ñ", "ü" were read as other letters.
LANGUAGES = ("eng", "nld", "spa", "fra", "deu", "ita", "por", "swe",
             "dan", "nor", "pol")
_LANGS: dict[str, str] = {}


def languages(program: str) -> str:
    """The ``-l`` value for Tesseract: the installed ones of
    :data:`LANGUAGES` ("eng" when it cannot be asked)."""
    if program not in _LANGS:
        found = []
        try:
            result = proc.run([program, "--list-langs"], check=False,
                              timeout=30)
            have = set((result.stdout or "").split())
            found = [name for name in LANGUAGES if name in have]
        except Exception:  # noqa: BLE001 - English is always there
            found = []
        _LANGS[program] = "+".join(found) or "eng"
    return _LANGS[program]


def tesseract_options(program: str) -> list[str]:
    """v1.0.75: the program's own language folder when it has one (the
    languages fetched when the discs turned out to have them,
    :mod:`modules.language_packs`), else the installed languages."""
    from . import language_packs

    folder = language_packs.tessdata_folder()
    if (folder / "eng.traineddata").exists():
        have = {path.stem for path in folder.glob("*.traineddata")}
        chosen = [name for name in LANGUAGES if name in have] or ["eng"]
        return ["--tessdata-dir", str(folder), "-l", "+".join(chosen)]
    return ["-l", languages(program)]


def _tesseract_words(mask: np.ndarray, program: str
                     ) -> list[tuple[str, int, int, float]]:
    scale = 4
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "band.png"
        _picture(mask, scale).save(path)
        result = proc.run([program, str(path), "-"] + tesseract_options(
            program) + ["--psm", "7", "tsv"], check=False, timeout=60)
    words = []
    for row in (result.stdout or "").splitlines()[1:]:
        cells = row.split("\t")
        if len(cells) == 12 and cells[11].strip() and cells[10] != "-1":
            x0 = int(cells[6]) // scale
            words.append((cells[11].strip(), x0,
                          x0 + int(cells[8]) // scale, float(cells[10])))
    return words


def spread_words(text: str, boxes: list[tuple[int, int]],
                 confidence: float) -> list[tuple[str, int, int, float]]:
    """Words of a line that was read as a whole, put on the screen: one
    word per box when the counts agree, else spread by their letters
    over the width the text takes."""
    words = text.split()
    if not words or not boxes:
        return []
    if len(words) == len(boxes):
        return [(word, x0, x1, confidence)
                for word, (x0, x1) in zip(words, boxes)]
    left, right = boxes[0][0], boxes[-1][1]
    letters = sum(len(word) + 1 for word in words) - 1
    result = []
    at = 0
    for word in words:
        x0 = left + (right - left) * at / letters
        at += len(word)
        x1 = left + (right - left) * at / letters
        at += 1
        result.append((word, int(x0), max(int(x0) + 1, int(x1)),
                       confidence * 0.5))
    return result


class _Rapid:
    """The program's own text reader (RapidOCR) for a band: it reads the
    line as a whole, the words get their place from :func:`word_boxes`."""

    def __init__(self) -> None:
        from . import video_lyrics

        self._read = video_lyrics.default_ocr()

    def __call__(self, mask: np.ndarray) -> list[tuple[str, int, int, float]]:
        picture = np.asarray(_picture(mask).convert("RGB"))
        found = sorted(self._read(picture), key=lambda r: r.box[0])
        if not found:
            return []
        text = " ".join(reading.text for reading in found)
        confidence = 100.0 * min(reading.confidence for reading in found)
        return spread_words(text, word_boxes(mask), confidence)


class _Parseq:
    """v1.0.150: PARSeq (``onnxtr``) for a band, one word box at a time
    (:func:`word_boxes`) - E.13 of 17 November: 121 of 173 doubtful words
    right, against 111 for the newest rapid and 103 for the program's."""

    def __init__(self) -> None:
        from onnxtr.models import recognition_predictor

        from . import ocr_card

        ocr_card.use_card_if_asked()            # v1.0.216
        self._read = recognition_predictor("parseq")

    def __call__(self, mask: np.ndarray) -> list[tuple[str, int, int, float]]:
        out = []
        for x0, x1 in word_boxes(mask):
            piece = mask[:, max(0, x0 - 2):x1 + 3]
            rows = np.nonzero(piece.any(axis=1))[0]
            if not len(rows):
                continue
            piece = piece[max(0, rows[0] - 2):rows[-1] + 3]
            found = self._read([np.asarray(_picture(piece).convert("RGB"))])
            if found and found[0][0]:
                out.append((str(found[0][0]), x0, x1,
                            100.0 * float(found[0][1])))
        return out


#: v1.0.152: below this the reading of a word is no vote for its glyphs
#: (as :data:`modules.cdg_glyphs.VOTE_CONF`): two readers that do not agree
DISAGREE_CONF = 50.0


class _Both:
    """v1.0.152 (the owner: "PARSeq als standaard ... rapidocr als tweede
    meter, ze gaan snel dus we kunnen gewoon beide doen"): PARSeq's words;
    where rapid read the same box otherwise, the word is unsure."""

    def __init__(self, first, second) -> None:
        self._first, self._second = first, second

    def __call__(self, mask: np.ndarray) -> list[tuple[str, int, int, float]]:
        words = self._first(mask)
        try:
            others = self._second(mask)
        except Exception:  # noqa: BLE001 - the second meter, not the reading
            return words
        out = []
        for text, x0, x1, conf in words:
            theirs = " ".join(other for other, a, b, _c in others
                              if min(x1, b) - max(x0, a) > 0)
            if _same_word(theirs, text):
                conf = min(conf, max((c for _o, a, b, c in others
                                      if min(x1, b) - max(x0, a) > 0),
                                     default=conf))
            else:
                conf = min(conf, DISAGREE_CONF)
            out.append((text, x0, x1, conf))
        return out


def _same_word(one: str, other: str) -> bool:
    def plain(text: str) -> str:
        return re.sub(r"[^\w']", "", _cleaned(str(text)).lower())
    return bool(plain(one)) and plain(one) == plain(other)


def has_parseq() -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec("onnxtr") is not None
    except (ImportError, ValueError):
        return False


#: Raised when the reading changes, so what was kept is read again.
READER_VERSION = "5"   # v1.0.353: a frame is no outline (_outline, _as_seen)
#: v1.0.353: a reading of these is as good, but for the discs of
#: :func:`modules.cdg_text.read_again`.
STILL_GOOD = ("4",)


def reader():
    """A text reader for a band - ``mask in, [(text, x0, x1, confidence)]
    out`` - or ``None`` when none is here. Its ``name`` says which one.
    v1.0.152: PARSeq with rapid as the second meter, else PARSeq, else
    rapid, else tesseract (it read none of E.13's words)."""
    rapid = parseq = None
    try:
        rapid = _Rapid()
    except Exception:  # noqa: BLE001 - any failure: not this one
        pass
    if has_parseq():
        try:
            parseq = _Parseq()
        except Exception:  # noqa: BLE001 - any failure: not this one
            parseq = None
    if parseq is not None and rapid is not None:
        found = _Both(parseq, rapid)
        found.name = "parseq+rapidocr"
        return found
    if parseq is not None or rapid is not None:
        found = parseq or rapid
        found.name = "parseq" if parseq is not None else "rapidocr"
        return found
    program = tesseract()
    if program:
        def read_band(mask):
            return _tesseract_words(mask, program)
        read_band.name = "tesseract"
        return read_band
    return None


def version_of(read_band) -> str:
    """The reader version a reading is kept under."""
    return f"{READER_VERSION}:{getattr(read_band, 'name', '?')}"


def _cleaned(text: str) -> str:
    """What a text reader commonly makes of a CD+G letter: a lone bar
    is the capital I."""
    return "I" if text in ("|", "l", "1") else text.replace("|", "I")


def ocr(mask: np.ndarray, read_band=None
        ) -> list[tuple[str, int, int, float]]:
    """The words on one band: ``(text, x0, x1, confidence)``, x in
    screen pixels.

    Raises:
        CdgError: Without a text reader.
    """
    read_band = read_band or reader()
    if read_band is None:
        raise CdgError(t("err_cdg_no_ocr"))
    return [(_cleaned(text), x0, x1, conf)
            for text, x0, x1, conf in read_band(mask)]


# -- the legend -----------------------------------------------------------

def _bands(mask: np.ndarray) -> list[tuple[int, int]]:
    """The runs of rows with something in them: ``(top, bottom)``."""
    rows = mask.any(axis=1)
    out = []
    top = None
    for number, used in enumerate(rows):
        if used and top is None:
            top = number
        elif not used and top is not None:
            out.append((top, number - 1))
            top = None
    if top is not None:
        out.append((top, len(rows) - 1))
    return out


def legend(reading: Reading, colours: set[tuple[int, int, int]],
           read_band=None, bands: dict | None = None
           ) -> list[tuple[tuple[int, int, int], str]]:
    """The names an intro screen gives the singers' colours.

    Among the intro screens that show the most of ``colours`` (at least
    two), each colour is read where it covers most - a legend is often
    drawn bit by bit - and of that, the band of rows it fills most (a
    title in the same colour stays out). ``[(colour, name), ...]`` top to
    bottom; empty when no intro screen shows two of them."""
    screens = []
    for _moment, index, palette, background in reading.intro:
        values = np.unique(index[index != background])
        rgb = {int(v): tuple(int(c) * 17 for c in palette[v]) for v in values}
        shown = {v for v, colour in rgb.items() if colour in colours}
        screens.append((len(shown), index, rgb, shown))
    most = max((count for count, *_rest in screens), default=0)
    if most < 2:
        return []
    best: dict = {}
    for count, index, rgb, shown in screens:
        if count != most:
            continue
        for value in shown:
            pixels = int((index == value).sum())
            colour = rgb[value]
            if colour not in best or pixels > best[colour][0]:
                best[colour] = (pixels, index == value)
    entries = []
    for colour, (_pixels, mask) in best.items():
        top, bottom = max(_bands(mask), key=lambda band: int(
            mask[band[0]:band[1] + 1].sum()))
        band = mask[max(0, top - 2):bottom + 3]
        if bands is not None:
            bands[colour] = band           # v1.0.75: read by its glyphs
        words = ocr(band, read_band)
        name = " ".join(word for word, *_rest in words)
        name = re.sub(r"[^\w '&+-]", "", name).strip()
        entries.append((top, colour, name))
    return [(colour, name) for _top, colour, name in sorted(entries)]


def is_together(name: str) -> bool:
    words = re.findall(r"[a-z]+", name.lower())
    return any(word in TOGETHER_WORDS for word in words)


def singer_codes(line_colours: list, named: list
                 ) -> tuple[dict, dict[str, str]]:
    """Colour -> singer code (``"A"``, ``"B"``, ``"AB"``), and the names.

    One colour for every line is no duet: both come back empty. The
    legend decides the order (and which colour is "together"); a colour
    it does not name gets the next letter, in the order of the song."""
    seen = [colour for colour, _n in Counter(
        c for c in line_colours if c is not None).most_common()]
    if len(seen) < 2:
        return {}, {}
    first_at = {}
    for colour in line_colours:
        if colour is not None and colour not in first_at:
            first_at[colour] = len(first_at)
    letters = "ABCDEF"
    codes: dict = {}
    names: dict[str, str] = {}
    together = [colour for colour, name in named if is_together(name)]
    for colour, name in named:
        if colour in together or colour not in seen or len(codes) >= 6:
            continue
        codes[colour] = letters[len(codes)]
        if name:
            names[codes[colour]] = name.title()
    for colour in sorted(seen, key=lambda c: first_at[c]):
        if colour not in codes and colour not in together \
                and len(codes) < 6:
            codes[colour] = letters[len(codes)]
    everyone = "".join(sorted(codes.values()))
    for colour in together:
        if colour in seen and len(everyone) > 1:
            codes[colour] = everyone
            name = dict(named).get(colour, "")
            if name:
                names[everyone] = name.title()
    return codes, names


# -- the whole song -------------------------------------------------------

def read_song(path: Path, ocr_words: bool = True) -> dict:
    """A ``.cdg`` file as lines with words, times and singers.

    ``{"lines": [{"start", "end", "singer", "words": [{"text", "start",
    "end", "conf"}]}], "singers": {"A": "Bryn", ...}, "duration"}``.
    Without ``ocr_words`` (or without tesseract) the lines come without
    words and the legend without names.

    Raises:
        CdgError: If the file cannot be read.
    """
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise CdgError(t("err_cdg_unreadable").format(path=path)) from exc
    reading = read(data)
    if not reading.lines:
        # v1.0.96: a disc that sings by drawing its letters again
        reading = read(data, redraw=True)
    read_band = reader() if ocr_words else None
    colours = [waiting_colour(line) for line in reading.lines]
    legend_bands: dict = {}
    named = (legend(reading, {c for c in colours if c}, read_band,
                    legend_bands) if read_band else [])
    codes, names = singer_codes(colours, named)
    from . import cdg_glyphs

    lines = []
    shapes: dict[str, str] = {}
    for line, colour in sorted(zip(reading.lines, colours),
                               key=lambda pair: pair[0].start):
        words = []
        mask = fill(line.last_index, line.background)
        if read_band:
            for text, x0, x1, conf in ocr(mask, read_band):
                times = [moment for x, moment in line.columns.items()
                         if x0 <= x < x1]
                if times:
                    words.append({"text": text, "start": round(min(times), 3),
                                  "end": round(max(times), 3),
                                  "conf": conf, "x0": int(x0),
                                  "x1": int(x1)})
        # v1.0.73: the glyphs, for reading by shape (cdg_glyphs);
        # v1.0.75 with the mark of each letter with its outline
        glyphs, found = cdg_glyphs.cut_line(
            mask, line.columns, line.last_index != line.background)
        shapes.update(found)
        lines.append({"start": round(line.start, 3),
                      "end": round(line.end, 3),
                      "singer": codes.get(colour, ""),
                      "top": line.top, "words": words, "glyphs": glyphs})
    intro, found = intro_glyphs(reading)
    shapes.update(found)
    legend_glyphs = {}
    for colour, band in legend_bands.items():
        code = codes.get(colour)
        if code:
            glyphs, found = cdg_glyphs.cut_line(band, {})
            legend_glyphs[code] = glyphs
            shapes.update(found)
    logger.info(t("log_cdg_read"), Path(path).name, len(lines),
                sum(len(line["words"]) for line in lines),
                ",".join(sorted(set(codes.values()))) or "-")
    return {"lines": lines, "singers": names, "shapes": shapes,
            "intro": intro, "legend_glyphs": legend_glyphs,
            "duration": round(reading.duration, 3),
            "reader": version_of(read_band) if read_band else ""}


#: v1.0.75: the bands of the title screens kept for their glyphs, at most.
INTRO_BANDS = 24


def intro_glyphs(reading: Reading) -> tuple[list[list], dict[str, str]]:
    """The glyphs of every band of text on the screens before the first
    sung line (the title screen: artist and title, in the disc's font),
    each band once."""
    from . import cdg_glyphs

    out, shapes, seen = [], {}, set()
    for _moment, index, _palette, background in reading.intro:
        text = index != background
        for top, bottom in _bands(text):
            if not 6 <= bottom - top + 1 <= 40:
                continue
            band = index[top:bottom + 1]
            mask = fill(band, background)
            mark = hashlib.md5(mask.tobytes()).hexdigest()
            if mark in seen or not mask.any():
                continue
            seen.add(mark)
            glyphs, found = cdg_glyphs.cut_line(mask, {}, band != background)
            if glyphs:
                out.append(glyphs)
                shapes.update(found)
            if len(out) >= INTRO_BANDS:
                return out, shapes
    return out, shapes


def _plain(word: str) -> str:
    return re.sub(r"[^\w']", "", word.lower())


def correct(song: dict, reference: str) -> int:
    """Put the words of ``reference`` (the lyrics) in the place of what
    the OCR read, where the two line up; returns how many changed.

    The times stay the CD's: only the spelling comes from the lyrics."""
    read_words = [word for line in song["lines"] for word in line["words"]]
    wanted = reference.split()
    matcher = difflib.SequenceMatcher(
        a=[_plain(w["text"]) for w in read_words],
        b=[_plain(w) for w in wanted], autojunk=False)
    changed = 0
    for kind, a0, a1, b0, b1 in matcher.get_opcodes():
        if kind == "equal" or (kind == "replace" and a1 - a0 == b1 - b0):
            for offset in range(a1 - a0):
                word = read_words[a0 + offset]
                if word["text"] != wanted[b0 + offset]:
                    word["text"] = wanted[b0 + offset]
                    changed += 1
    return changed


def timed_lines(song: dict):
    """The song as timed lines for the render (one piece per word)."""
    from .timing import Syllable, TimedLine

    result = []
    for number, line in enumerate(line for line in song["lines"]
                                  if line["words"]):
        words = line["words"]
        pieces = []
        for k, word in enumerate(words):
            nxt = words[k + 1]["start"] if k + 1 < len(words) else None
            end = word["end"] + 0.15
            if nxt is not None:
                end = min(end, nxt)
            end = max(end, word["start"] + 0.05)
            # A piece that begins a word starts with a space (the
            # render groups words that way); the first of a line not.
            pieces.append(Syllable(text=(" " if k else "") + word["text"],
                                   start=word["start"], end=round(end, 3)))
        result.append(TimedLine(
            index=number, text=" ".join(w["text"] for w in words),
            crowd=False, syllables=tuple(pieces), quality="word",
            singer=line.get("singer", "")))
    return result


def singers_option(song: dict, lines) -> dict | None:
    """The ``singers`` of :func:`modules.video.render_video`."""
    sung = [[line.index, line.singer] for line in lines if line.singer]
    if not sung:
        return None
    return {"names": dict(song.get("singers") or {}), "lines": sung}
