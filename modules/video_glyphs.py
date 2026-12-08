"""The letters of karaoke videos learned, like the CDs (v1.0.167 C;
v1.0.200 a reader that can be trusted; generic since v1.0.255).

Karaoke videos of one maker write every song in the same few fonts: the
letters can be learned once and then read.

A line both readers read as it stands is cut in its letters (the white of
the letters not sung yet, column by column: :func:`segments`); when the
pieces are as many as the letters, each piece is a sample of its letter
(:func:`samples`). v1.0.200:

* **Size and case kept.** Besides its shape a piece keeps how tall it is
  and where it stands against the line's letters (:func:`places`: its
  height and its foot, measured in the usual height of the line's
  letters, from their usual foot): ``o`` and ``O``, ``p`` and ``P``, a
  ``g`` and a ``q`` going below the line stay apart; the letters keep
  their case.
* **A table per font.** The fonts differ above all in size: the samples
  go by the usual height of the line's letters (:func:`font_of`), every
  size its own letters (:data:`FILE` in the folder given,
  :func:`learn`).
* **Words.** A gap wider than :data:`GAP_SPACE` times the usual one
  between letters is a space (:func:`read`).
* **Sure or not.** A letter is read when its picture is close to the
  learned one (:data:`NEAR`) and clearly closer than to any other
  (:data:`MARGIN`); a word only when every letter is. Letters a font
  draws alike (``l`` and ``I``) are told apart by the letter before them
  in the word (after a small letter the small one), else not sure.
* **Measured before it counts.** The check reads every line it learns from
  with the table as well and adds up how often that was right
  (:func:`measure`); only a table right :data:`TRUSTED` of the time over
  :data:`TRUSTED_WORDS` words or more reads for the video reader (:func:`trusted`) -
  then it is a third reader beside PARSeq and RapidOCR.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

#: The white of letters not sung yet (smallest of the three colours).
WHITE = 170
#: A sample's size (width, height).
SIZE = (10, 16)
#: Samples kept per letter at most (the mean stays).
MOST = 500
#: A letter is read once it has this many samples.
ENOUGH = 20
#: A font is read once this many letters have ENOUGH samples.
LETTERS_LEAST = 20
#: v1.0.203: glyphs3 - sizes by the small letters and the measure by
#: alignment: what glyphs2 held does not fit (and measured wrong).
FILE = "glyphs3.json"
#: The table's own numbers (not a font).
MEASURE = "_measure"
#: Small-letter heights within this many pixels are one font (size).
HEIGHT_STEP = 3
#: A gap this many times the middle gap between letters is a space.
GAP_SPACE = 1.8
#: A letter is sure when its distance (share of the picture's pixels
#: that differ from the learned mean) is at most NEAR ...
NEAR = 0.12
#: ... and the next letter is at least MARGIN farther.
MARGIN = 0.05
#: The table reads for the video reader when it was right this share of the words
#: measured, over at least TRUSTED_WORDS words.
TRUSTED = 0.99
TRUSTED_WORDS = 500


def _letters(text: str) -> str:
    """The letters of a text as they are cut: case kept, the apostrophe a
    piece of its own."""
    return re.sub(r"[^\w']", "", str(text or ""))


def _ink(band: np.ndarray) -> np.ndarray:
    return band.min(axis=2) > WHITE if band.ndim == 3 else band > WHITE


def segments(band: np.ndarray) -> list[tuple[int, int]]:
    """The runs of columns holding white, left to right."""
    filled = _ink(band).sum(axis=0) > 0
    out, begin = [], None
    for x, on in enumerate(filled):
        if on and begin is None:
            begin = x
        elif not on and begin is not None:
            out.append((begin, x))
            begin = None
    if begin is not None:
        out.append((begin, len(filled)))
    return out


def _rows(ink: np.ndarray, x0: int, x1: int) -> tuple[int, int]:
    rows = np.where(ink[:, x0:x1].any(axis=1))[0]
    return int(rows.min()), int(rows.max()) + 1


#: v1.0.203: the small letters (x, o, n ...) are the lowest of those
#: standing on the foot and those up to this many times as tall (dots,
#: commas and dashes are left out: too low or not on the foot).
SMALL_NEAR = 1.12


def places(band: np.ndarray, pieces) -> tuple[float, float, list]:
    """The height of the line's small letters (``x``, ``o``, ``n``), their
    foot, and per piece ``[height, foot]`` measured in that height from
    that foot.

    v1.0.203: measured by the small letters, not the tallest (a line
    with a capital came out a size bigger than the same font without
    one: on 3 December one font stood in five sizes, h11 to h15)."""
    ink = _ink(band)
    spans = [_rows(ink, a, b) for a, b in pieces]
    foot = float(np.median([bottom for _top, bottom in spans]))
    tallest = max(bottom - top for top, bottom in spans)
    standing = sorted(bottom - top for top, bottom in spans
                      if abs(bottom - foot) <= 0.15 * tallest
                      and bottom - top >= 0.35 * tallest)
    if not standing or standing[0] > 0.85 * standing[-1]:
        # all letters of one height (OH YEAH, or only small ones): which
        # height the small letters have cannot be seen - not read, not
        # learned
        return 0.0, foot, []
    # the lowest of them, and those as low: the small letters
    usual = max(float(np.median([height for height in standing
                                 if height <= SMALL_NEAR * standing[0]])),
                1.0)
    return usual, foot, [[(bottom - top) / usual, (bottom - foot) / usual]
                         for top, bottom in spans]


def font_of(usual: float) -> str:
    """The font (size) of a line by the usual height of its letters."""
    return f"h{int(usual) // HEIGHT_STEP}"


def _vector(band: np.ndarray, x0: int, x1: int) -> np.ndarray:
    ink = _ink(band)
    top, bottom = _rows(ink, x0, x1)
    piece = ink[top:bottom, x0:x1]
    width, height = SIZE
    ys = (np.arange(height) * piece.shape[0] / height).astype(int)
    xs = (np.arange(width) * piece.shape[1] / width).astype(int)
    return piece[np.ix_(ys, xs)].astype(np.uint8).ravel()


def samples(band: np.ndarray, text: str) -> list[list] | None:
    """``[[font, letter, bits as hex, height, foot]]`` when the strip
    cuts in as many pieces as ``text`` has letters, else ``None``."""
    letters = _letters(text)
    pieces = segments(band)
    if not letters or not pieces or len(pieces) != len(letters):
        return None
    usual, _foot, where = places(band, pieces)
    if not usual:
        return None
    font = font_of(usual)
    return [[font, letter,
             np.packbits(_vector(band, a, b)).tobytes().hex(),
             round(height, 3), round(foot, 3)]
            for letter, (a, b), (height, foot) in zip(letters, pieces,
                                                      where)]


def load(place: Path) -> dict:
    try:
        found = json.loads((Path(place) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _save(place: Path, table: dict) -> None:
    Path(place).mkdir(parents=True, exist_ok=True)
    (Path(place) / FILE).write_text(json.dumps(table), encoding="utf-8")


def learn(place: Path, found: list) -> int:
    """Add samples ``[[font, letter, hex], ...]``; returns how many.
    (Samples of before v1.0.200 - without a font - are left out: drawn
    in their own height, they do not fit.)"""
    table = load(place)
    size = SIZE[0] * SIZE[1]
    added = 0
    for item in found or []:
        try:
            font, letter = str(item[0]), str(item[1])
            bits = bytes.fromhex(str(item[2]))
            height, foot = float(item[3]), float(item[4])
        except (TypeError, ValueError, IndexError):
            continue
        vector = np.unpackbits(np.frombuffer(bits, np.uint8))[:size]
        if len(vector) != size or len(letter) != 1 or font == MEASURE:
            continue
        entry = table.setdefault(font, {}).setdefault(
            letter, {"n": 0, "sum": [0] * size, "place": [0.0, 0.0]})
        if entry["n"] >= MOST:
            continue
        entry["n"] += 1
        entry["sum"] = [int(a) + int(b) for a, b in zip(entry["sum"],
                                                        vector)]
        entry["place"] = [entry["place"][0] + height,
                          entry["place"][1] + foot]
        added += 1
    if added:
        _save(place, table)
    return added


#: How much the place of a piece weighs beside its shape.
PLACE_WEIGHT = 0.5


def _means(letters: dict) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    return {letter: (np.array(entry["sum"], float) / entry["n"],
                     np.array(entry.get("place") or [0.0, 0.0], float)
                     / entry["n"])
            for letter, entry in letters.items()
            if int(entry.get("n") or 0) >= ENOUGH}


def _font_for(table: dict, usual: float) -> dict:
    """The learned letters of the font of this size (or the nearest
    size that has enough)."""
    want = int(usual) // HEIGHT_STEP
    best, gap = {}, None
    for name, letters in table.items():
        if name == MEASURE or not isinstance(letters, dict):
            continue
        means = _means(letters)
        if len(means) < LETTERS_LEAST:
            continue
        try:
            far = abs(int(name[1:]) - want)
        except ValueError:
            continue
        if far <= 1 and (gap is None or far < gap):
            best, gap = means, far
    return best


def read(table: dict, band: np.ndarray) -> list[tuple[str, bool]] | None:
    """The words of a strip read with the learned letters, each with
    whether every letter of it was sure; ``None`` when the table knows no
    font of this size well enough."""
    pieces = segments(band)
    if not pieces:
        return None
    usual, _foot, where = places(band, pieces)
    if not usual:
        return None
    means = _font_for(table, usual)
    if not means:
        return None
    names = list(means)
    stack = np.stack([means[name][0] for name in names])
    spots = np.stack([means[name][1] for name in names])
    size = float(stack.shape[1])
    # pairs of learned letters that look the same (shape and place)
    twin = (np.abs(stack[:, None] - stack[None]).sum(axis=2) / size +
            PLACE_WEIGHT * np.abs(spots[:, None] - spots[None]).sum(axis=2)
            ) < MARGIN
    gaps = [b0 - a1 for (_a0, a1), (b0, _b1) in zip(pieces, pieces[1:])]
    middle = float(np.median(gaps)) if gaps else 0.0
    words: list[tuple[str, bool]] = []
    text, sure = "", True
    for index, (a, b) in enumerate(pieces):
        vector = _vector(band, a, b).astype(float)
        distance = np.abs(stack - vector).sum(axis=1) / size + \
            PLACE_WEIGHT * np.abs(spots - np.array(where[index])).sum(axis=1)
        order = [int(i) for i in np.argsort(distance)]
        first = float(distance[order[0]])
        close = [i for i in order[1:] if distance[i] - first < MARGIN]
        best = order[0]
        if close and all(twin[best, i] for i in close):
            # letters drawn alike (l and I in many fonts): after a small
            # letter of the same word the small one, else not sure
            if text and text[-1].islower():
                small = [i for i in [best, *close] if names[i].islower()]
                best = small[0] if len(small) == 1 else best
                close = [] if len(small) == 1 else close
        text += names[best]
        sure = sure and first <= NEAR and not close
        last = index == len(pieces) - 1
        if last or (middle and gaps[index] > GAP_SPACE * middle):
            words.append((text, sure))
            text, sure = "", True
    return words


def check_line(table: dict, band: np.ndarray, text: str) -> list[int]:
    """A line whose text is known, read with the table: ``[words right,
    words read sure]`` (a sure word that is wrong counts against it)."""
    import difflib

    found = read(table, band)
    if not found:
        return [0, 0]
    truth = [_letters(word) for word in str(text).split() if _letters(word)]
    words = [word for word, _sure in found]
    # v1.0.203: the words lined up with the text (a space missed or one
    # too many shifted every word after it, and all counted wrong: 73 %
    # on 3 December)
    right = 0
    matcher = difflib.SequenceMatcher(None, words, truth, autojunk=False)
    for op, a0, a1, _b0, _b1 in matcher.get_opcodes():
        if op == "equal":
            right += sum(1 for _word, ok in found[a0:a1] if ok)
    return [right, sum(1 for _word, ok in found if ok)]


def measure(place: Path, checks: list) -> tuple[int, int]:
    """Add what the check found (``[[right, read], ...]``) to the table's
    numbers; returns the numbers now (right, read)."""
    table = load(place)
    numbers = table.setdefault(MEASURE, {"right": 0, "read": 0})
    for item in checks or []:
        try:
            right, read_ = int(item[0]), int(item[1])
        except (TypeError, ValueError, IndexError):
            continue
        if 0 <= right <= read_:
            numbers["right"] += right
            numbers["read"] += read_
    _save(place, table)
    return numbers["right"], numbers["read"]


def trusted(table: dict) -> bool:
    """Whether the table may read for the video reader (see :data:`TRUSTED`)."""
    numbers = table.get(MEASURE) or {}
    read_ = int(numbers.get("read") or 0)
    return read_ >= TRUSTED_WORDS and \
        int(numbers.get("right") or 0) >= TRUSTED * read_


def fonts(table: dict) -> int:
    """How many fonts can be read."""
    return sum(1 for name, letters in table.items() if name != MEASURE
               and isinstance(letters, dict)
               and len(_means(letters)) >= LETTERS_LEAST)
