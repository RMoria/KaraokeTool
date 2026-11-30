"""v1.0.168: the KaraFun lines found by their colours (the colour reader).

The owner, 24 November (golden set 31, the lines "door elkaar"): "Ik denk
dat het moet 'heen en weren' om de 'actieve' regel te herkennen. Bekijk
en identificeer de juiste kleuren die worden gebruikt. Bekijk wat
verkleurd om de volgorde en positie van regels te bepalen. Dan
uitlezen." The reading of the pictures gave some lines a time they
appeared too early (31: a line at 93.1 s that came at 94.75 s, where the
line before still stood) and missed lines.

* **The colours** (:func:`sung_colours`). Letters not sung yet are white;
  the colour they turn into when sung differs per video (pink, green,
  blue, orange, red) and a duet has one per singer: the colours white
  letters turn into, each holding at least a tenth of the changes.
* **The letters** (:func:`masks`): white or a sung colour next to the
  dark outline every KaraFun letter has - a white background (a flag)
  has none.
* **The lines** (:class:`Tracker`): per picture the rows holding letters
  (:func:`bands`); per row over time when a line appears, when its colour
  begins (counted only on letters that were white before: countdown
  blocks are coloured from the start), when the colour is through and
  when it goes. The order of the lines is when their colour begins, their
  place the row.
* **The reading** (:func:`read_lines`): each line read in its own strip,
  at twice the size with a border, at the moment it is whitest before it
  is sung.
* **Together** (:func:`combine`): the colour gives the lines and their
  order; per line the text of the colour reader or of K.1's line at that
  time, whichever fits the lyrics best; K.1's lines the colour did not
  find stay.

Measured (twenty KaraFun videos with lyrics, the share of the lyrics'
letters found in order): K.1 alone mean 85.5 %, together 87.4 %, ten
videos better and four worse. Golden set 31: three lines found that the
reading missed, ten lines with their right time of appearing.
"""
from __future__ import annotations

import collections
import difflib
import re
from typing import Iterable, Sequence

import numpy as np

#: The size the pictures are looked at (the strips are read at twice).
SIZE = (640, 360)
#: Pictures a second to follow the lines; to learn the colours.
FPS = 5.0
COLOUR_FPS = 2.5
#: Letters not sung yet: the smallest of the three colours above this.
WHITE = 200
#: Was white, and is now another colour (to learn the sung colours).
WAS_WHITE, CHANGED, NOT_WHITE = 190, 120, 150
#: A pixel is of a sung colour this close to it (three colours summed).
NEAR_COLOUR = 90
#: Dark outline: the largest of the three colours below this, this far.
DARK, OUTLINE_PX = 80, 3
#: A sung colour holds at least this share of the changes.
LEAST_SHARE = 0.1
#: A row of text: this many letter pixels on a line of pixels, this high.
ROW_PIXELS, ROW_HEIGHT = 6, 8
#: The colour begins when this many letter pixels that were white have
#: it; it is through when less than this share is still white.
BEGINS, THROUGH = 12, 0.03
#: A line holds this many letter pixels at least; a bar (the progress
#: of an instrumental part) is filled more than this.
LEAST_PIXELS, MOST_FILLED = 300, 0.6
#: K.1's line is the colour line's when its first word starts this close.
NEAR_S = 0.6


def _words(text: str) -> list[str]:
    return [w for w in re.sub(r"[^\w ]", " ", str(text or "").lower()
                              .replace("'", "").replace("’", ""))
            .split() if w]


def letters(text: str) -> str:
    return "".join(_words(text))


def sung_colours(frames: Iterable[tuple[float, np.ndarray]]
                 ) -> list[np.ndarray]:
    """The colours white letters turn into (one per singer)."""
    got, before = [], None
    for _moment, picture in frames:
        picture = picture.astype(np.int16)
        if before is not None:
            changed = (before.min(2) > WAS_WHITE) & \
                (np.abs(picture - before).sum(2) > CHANGED) & \
                (picture.min(2) < NOT_WHITE)
            if changed.sum() > 30:
                got.append(picture[changed])
        before = picture
    if not got:
        return []
    found = np.concatenate(got)
    boxes = found // 32
    counts = collections.Counter(map(tuple, boxes)).most_common(12)
    total = sum(count for _box, count in counts)
    out: list[np.ndarray] = []
    for box, count in counts:
        if count < LEAST_SHARE * total:
            break
        colour = found[(boxes == np.array(box)).all(1)].mean(0)
        if all(np.abs(colour - other).sum() > NEAR_COLOUR for other in out):
            out.append(colour)
    return out


def _near(mask: np.ndarray, reach: int = OUTLINE_PX) -> np.ndarray:
    out = mask.copy()
    for step in range(1, reach + 1):
        out[step:] |= mask[:-step]
        out[:-step] |= mask[step:]
        out[:, step:] |= mask[:, :-step]
        out[:, :-step] |= mask[:, step:]
    return out


def masks(picture: np.ndarray, colours: Sequence[np.ndarray]
          ) -> tuple[np.ndarray, np.ndarray]:
    """The white letters and the sung letters of a picture."""
    picture = picture.astype(np.int16)
    outline = _near(picture.max(2) < DARK)
    white = (picture.min(2) > WHITE) & outline
    sung = np.zeros(picture.shape[:2], bool)
    for colour in colours:
        sung |= np.abs(picture - colour).sum(2) < NEAR_COLOUR
    return white, sung & outline


def bands(letters_mask: np.ndarray) -> list[tuple[int, int]]:
    """Rows of text: a core where many pixels are letters, grown up and
    down while any are (tall letters are not cut)."""
    profile = letters_mask.sum(1)
    on = profile > ROW_PIXELS
    out: list[tuple[int, int]] = []
    y, last = 0, len(on) - 1
    while y < len(on):
        if on[y]:
            top = y
            while y < len(on) and (on[y] or on[min(last, y + 1)]
                                   or on[min(last, y + 2)]):
                y += 1
            if y - top >= ROW_HEIGHT:
                a, b = top, y
                while a > 0 and profile[a - 1] > 0 and \
                        (not out or a - 1 > out[-1][1]):
                    a -= 1
                while b < len(profile) and profile[b] > 0:
                    b += 1
                out.append((a, b))
        y += 1
    return out


class Tracker:
    """The lines of a video, picture by picture (:meth:`feed`)."""

    def __init__(self, colours: Sequence[np.ndarray]) -> None:
        self.colours = list(colours)
        self._all: list[dict] = []
        self._open: list[dict] = []

    def feed(self, moment: float, picture: np.ndarray) -> None:
        white, sung = masks(picture, self.colours)
        both = white | sung
        seen = []
        for y0, y1 in bands(both):
            w = int(white[y0:y1].sum())
            s = int(sung[y0:y1].sum())
            columns = np.where(both[y0:y1].any(0))[0]
            filled = (w + s) / max(1, (int(columns.max()) -
                                        int(columns.min()) + 1) * (y1 - y0)) \
                if len(columns) else 0.0
            row = next((r for r in self._open if min(r["y1"], y1) -
                        max(r["y0"], y0) > (y1 - y0) / 2), None)
            # a row fully sung that is white again: the next line
            if row is not None and row["s_max"] > 0 and \
                    s < 0.05 * (w + s) and \
                    row["last_s"] > 0.5 * (row["last_w"] + row["last_s"]):
                row["vanish"] = moment
                self._open.remove(row)
                row = None
            if row is None:
                row = {"y0": y0, "y1": y1, "appear": moment, "start": None,
                       "end": None, "vanish": None, "s_max": 0, "w_max": 0,
                       "filled": 0.0, "best_w": -1,
                       "seen": np.zeros(white.shape, bool)}
                self._all.append(row)
                self._open.append(row)
            row["seen"][y0:y1] |= white[y0:y1]
            s = int((sung[y0:y1] & row["seen"][y0:y1]).sum())
            if row["start"] is None and w >= row["best_w"]:
                row.update(best_w=w, best_t=moment, by0=y0, by1=y1,
                           x0=int(columns.min()) if len(columns) else 0,
                           x1=int(columns.max()) if len(columns) else 0)
            row["w_max"] = max(row["w_max"], w)
            row["s_max"] = max(row["s_max"], s)
            row["filled"] = max(row["filled"], filled)
            if row["start"] is None and s > BEGINS:
                row["start"] = moment
            if row["start"] is not None and row["end"] is None and \
                    w < THROUGH * (w + s):
                row["end"] = moment
            row["last_w"], row["last_s"] = w, s
            seen.append(row)
        for row in list(self._open):
            if row not in seen:
                row["vanish"] = moment
                self._open.remove(row)

    def lines(self) -> list[dict]:
        """The lines that were sung, in the order their colour began:
        ``{"appear", "start", "end", "vanish", "box", "best_t"}`` (box in
        the :data:`SIZE` picture)."""
        out = []
        for row in self._all:
            if row["w_max"] + row["s_max"] <= LEAST_PIXELS or \
                    row["filled"] >= MOST_FILLED or row["start"] is None:
                continue
            out.append({"appear": round(row["appear"], 2),
                        "start": round(row["start"], 2),
                        "end": None if row["end"] is None else
                        round(row["end"], 2),
                        "vanish": None if row["vanish"] is None else
                        round(row["vanish"], 2),
                        "best_t": round(row["best_t"], 2),
                        "box": [row["x0"], row["by0"], row["x1"],
                                row["by1"]]})
        out.sort(key=lambda line: line["start"])
        return out


def strip_crop(box: Sequence[int], twice: tuple[int, int]
               ) -> tuple[int, int, int, int]:
    """Where a line's strip is in the picture at twice the size."""
    x0, y0, x1, y1 = (int(v) for v in box)
    margin = int(0.15 * (y1 - y0)) + 4
    x0, x1 = max(0, x0 - 6), min(SIZE[0], x1 + 6)
    y0, y1 = max(0, y0 - margin), min(SIZE[1], y1 + margin)
    scale = twice[0] / SIZE[0]
    return (int(x0 * scale), int(y0 * scale), int(x1 * scale),
            min(twice[1], int(y1 * scale)))


def fit(text: str, lyric_lines: Sequence[str]) -> float:
    """How much of ``text`` one lyric line holds (or two that follow
    each other: KaraFun may put a line of the lyrics on two rows, or two
    on one), 0..1. Line by line: held against the whole lyrics a reading
    finds its letters somewhere whatever it is."""
    own = letters(text)
    if not own:
        return 0.0
    parts = [letters(line) for line in lyric_lines if letters(line)]
    pieces = parts + [a + b for a, b in zip(parts, parts[1:])]
    best = 0.0
    for piece in pieces:
        if abs(len(piece) - len(own)) > max(len(piece), len(own)):
            continue
        matcher = difflib.SequenceMatcher(None, own, piece, autojunk=False)
        best = max(best, sum(block.size for block in
                             matcher.get_matching_blocks()) / len(own))
    return best


def found_share(read: Sequence[str], lyric_lines: Sequence[str]) -> float:
    """The share of the lyrics' letters found in what was read (the
    measure of K.10, in percent): per line of the lyrics the most of its
    letters one read line holds, or two that follow each other (KaraFun
    may put a line of the lyrics on two rows). Line by line: one long
    comparison of the whole text loses its way in the choruses."""
    wanted = [letters(line) for line in lyric_lines if letters(line)]
    got = [letters(line) for line in read if letters(line)]
    pieces = got + [a + b for a, b in zip(got, got[1:])]
    total = sum(len(line) for line in wanted)
    if not total:
        return 0.0
    found = 0
    for line in wanted:
        best = 0
        for piece in pieces:
            if len(piece) < len(line) / 3 or len(piece) > 3 * len(line):
                continue
            matcher = difflib.SequenceMatcher(None, line, piece,
                                              autojunk=False)
            best = max(best, sum(block.size for block in
                                 matcher.get_matching_blocks()))
            if best == len(line):
                break
        found += best
    return round(100 * found / total, 1)


def combine(colour: Sequence[dict], k1: Sequence[dict],
            lyric_lines: Sequence[str]) -> list[dict]:
    """The colour's lines with, per line, the text of the colour reader
    or of K.1's line at that time, whichever the lyrics hold best (K.1's
    when they hold both as well); K.1's other lines stay. Each line
    ``{"start", "text", "from"}``, in order."""
    theirs = [line for line in k1 if line.get("start") is not None
              and line.get("text")]
    used: set[int] = set()
    out = []
    for line in colour:
        near = [(abs(float(other["start"]) - line["start"]), index)
                for index, other in enumerate(theirs)
                if index not in used and
                abs(float(other["start"]) - line["start"]) <= NEAR_S]
        text = str(line.get("text") or "")
        if not near:
            if text:
                out.append({"start": line["start"], "text": text,
                            "from": "colour"})
            continue
        index = min(near)[1]
        used.add(index)
        other = str(theirs[index]["text"])
        # the reading of the colour only when the lyrics hold it better
        # and it is not a part of K.1's line
        mine = fit(text, lyric_lines) * min(1.0, len(letters(text)) /
                                            max(1, len(letters(other))))
        take = text if mine > fit(other, lyric_lines) else other
        out.append({"start": line["start"], "text": take,
                    "from": "colour" if take is text and take != other
                    else "k1"})
    for index, other in enumerate(theirs):
        if index not in used:
            out.append({"start": float(other["start"]),
                        "text": str(other["text"]), "from": "k1"})
    out.sort(key=lambda line: line["start"])
    return out


#: A line the colour found and K.1 did not is taken when the lyrics hold
#: this much of it (else it is listed to check).
TAKE_FIT = 0.8


#: v1.0.180: how much less of the lyrics the colour may hold than K.1
#: (percent) and still add its lines (measured by K.10).
TRUST_GAP = 2.0


def apply(lines: list[dict], colour: Sequence[dict],
          lyric_lines: Sequence[str]) -> dict:
    """K.1's lines put right by the colour (in place): a line whose first
    word starts within :data:`NEAR_S` of a colour line gets the time the
    colour saw it come and go (``read_appear`` keeps the reading's); a
    colour line without such a line is added when the lyrics hold it
    (``kind`` "colour", its words timed over its colour). The lines are
    put in the order their singing begins. Returns the counts.

    v1.0.180 (K.10 over 6954 videos, 28 November: the colour's lines and
    K.1's together found more of the lyrics in 790 videos and less in
    150; less nearly only where the colour read worse than K.1): lines are
    added only when the colour's reading of the video holds at least as
    much of the lyrics as K.1's, less :data:`TRUST_GAP` - that kept 758 of
    the 790 and left 39 of the 150. The times are taken either way."""
    counts = {"colour_timed": 0, "colour_added": 0, "colour_open": 0,
              "colour_untrusted": 0}
    trusted = found_share([str(found.get("text") or "") for found in colour],
                          lyric_lines) >= found_share(
        [str(line.get("text") or "") for line in lines],
        lyric_lines) - TRUST_GAP
    counts["colour_untrusted"] = int(not trusted)
    used: set[int] = set()
    starts = [(index, line["words"][0].get("start"))
              for index, line in enumerate(lines) if line.get("words")]
    added = []
    for found in colour:
        begin = found.get("start")
        if begin is None:
            continue
        near = [(abs(float(start) - begin), index) for index, start in starts
                if start is not None and index not in used and
                abs(float(start) - begin) <= NEAR_S]
        if near:
            index = min(near)[1]
            used.add(index)
            line = lines[index]
            line.setdefault("read_appear", line.get("appear"))
            line.setdefault("read_vanish", line.get("vanish"))
            line["appear"] = found["appear"]
            if found.get("vanish") is not None:
                line["vanish"] = found["vanish"]
            counts["colour_timed"] += 1
            continue
        text = str(found.get("text") or "")
        if not trusted or not _words(text) or \
                fit(text, lyric_lines) < TAKE_FIT:
            counts["colour_open"] += int(bool(_words(text)))
            continue
        added.append(found)
    for found in added:
        words = str(found["text"]).split()
        end = float(found.get("end") or found["start"] + 0.5 * len(words))
        span = max(0.2, end - float(found["start"]))
        shares = [max(1, len(letters(word))) for word in words]
        at, out = float(found["start"]), []
        for word, share in zip(words, shares):
            step = span * share / sum(shares)
            out.append({"text": word, "start": round(at, 3),
                        "end": round(at + step, 3), "timing": "colour"})
            at += step
        lines.append({"text": " ".join(words), "appear": found["appear"],
                      "vanish": found.get("vanish") or round(end + 1, 2),
                      "kind": "colour", "box": list(found.get("box") or []),
                      "words": out})
        counts["colour_added"] += 1
    lines.sort(key=lambda line: (line["words"][0].get("start")
                                 if line.get("words") and
                                 line["words"][0].get("start") is not None
                                 else float(line.get("appear") or 0)))
    return counts
