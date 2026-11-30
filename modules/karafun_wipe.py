"""v1.0.167 (D): the colour running through a KaraFun line, measured.

The owner, 24 November ("Bedenk manieren om de karafun video's beter en
betrouwbaarder uit te lezen"; letter D): a line the readers saw without a
colour front has only the time of the line. Its words get their own time
when the colour that runs through it can be measured in the strip of the
line itself, frame by frame:

* the pixels that change between the first frame (not sung yet) and the
  last (sung) are the letters; those that were white at first, when there
  are enough, the letters only (a background that moves is no letter);
* per frame the share of the letters' columns that changed gives how far
  the colour ran (:func:`curve`), never back;
* a word starts where the colour reaches its first letters
  (:func:`word_times`): its place in the line by its share of the letters.

Only a curve that starts near nothing, reaches the end and gives words in
order counts; otherwise the line keeps the time of the line. A prototype
on a video with word timing: median 0.1 s from the timing, 20 of 31 words
within 0.2 s.
"""
from __future__ import annotations

import re
from typing import Sequence

import numpy as np

#: A pixel changed when its three colours together moved this much.
CHANGED = 80
#: The white of the letters not sung yet.
WHITE = 140
#: v1.0.167 (four videos, 30 lines): a measure only holds where the
#: letters were white and are at most this share of the strip - lines on
#: a moving background ran up to 4 s early, those on white letters
#: within 0.25 s. And the sung columns must fill what lies left of the
#: colour's edge (a background changing here and there does not).
MOST_CHANGING = 0.45
LEAST_FILL = 0.7
#: At least this many columns must change for a measure.
LEAST_COLUMNS = 5
#: A column counts as sung when this share of its letters changed.
COLUMN_SUNG = 0.5
#: The curve must start below this and reach this.
START_BELOW, END_ABOVE = 0.12, 0.9
#: A word is reached a little into its letters.
INTO_WORD = 0.15
#: Frames a second.
FPS = 20
#: Before the first and after the last word.
BEFORE_S, AFTER_S = 0.5, 0.3


def _letters(text: str) -> str:
    return re.sub(r"[^\w]", "", str(text or "").lower())


def window(line: dict) -> tuple[float, float] | None:
    """The time to look at a line: from just before its first word to just
    after its last, within the time it is shown."""
    words = [w for w in line.get("words") or [] if w.get("start") is not None]
    if not words:
        return None
    appear = float(line.get("appear") or words[0]["start"])
    vanish = float(line.get("vanish") or words[-1].get("end")
                   or words[-1]["start"] + 2)
    first = float(words[0]["start"])
    last = float(words[-1].get("end") or words[-1]["start"])
    begin = max(appear + 0.05, first - BEFORE_S)
    end = min(vanish - 0.05, last + AFTER_S)
    return (round(begin, 2), round(end, 2)) if end - begin > 0.4 else None


def curve(frames: Sequence[tuple[float, np.ndarray]]
          ) -> list[tuple[float, float]] | None:
    """``[(time, share sung 0..1)]`` of a strip of frames, or ``None``."""
    if len(frames) < 4:
        return None
    first = frames[0][1].astype(np.int16)
    last = frames[-1][1].astype(np.int16)
    changing = np.abs(last - first).sum(2) > CHANGED
    white = changing & (first.min(2) > WHITE)
    if white.sum() < 0.5 * changing.sum() or \
            changing.mean() > MOST_CHANGING:
        return None
    changing = white
    columns = np.where(changing.sum(0) > 1)[0]
    if len(columns) < LEAST_COLUMNS:
        return None
    left, right = int(columns.min()), int(columns.max())
    per_column = np.maximum(1, changing.sum(0))
    out, highest, fills = [], 0.0, []
    for moment, picture in frames:
        moved = np.abs(picture.astype(np.int16) - first).sum(2) > CHANGED
        done = (moved & changing).sum(0) / per_column
        sung = columns[done[columns] > COLUMN_SUNG]
        share = (int(sung.max()) - left) / max(1, right - left) \
            if len(sung) else 0.0
        if 0.1 < share < 0.9:
            fills.append(len(sung) / max(1, int((columns <= sung.max())
                                                .sum())))
        highest = max(highest, share)
        out.append((float(moment), highest))
    if fills and float(np.median(fills)) < LEAST_FILL:
        return None
    return out


def word_times(found: Sequence[tuple[float, float]] | None,
               words: Sequence[str]) -> dict | None:
    """``{"starts": [...], "end": t}`` for the words of a line from its
    curve, or ``None`` when the curve does not hold."""
    if not found or not words:
        return None
    if found[0][1] > START_BELOW or found[-1][1] < END_ABOVE:
        return None
    shares = [max(1, len(_letters(w))) for w in words]
    total, at, starts = sum(shares), 0, []
    for share in shares:
        place = (at + INTO_WORD * share) / total
        at += share
        reached = next((t for t, s in found if s >= place and s > 0), None)
        if reached is None:
            return None
        starts.append(round(reached, 2))
    if any(b < a for a, b in zip(starts, starts[1:])):
        return None
    if starts[0] <= found[0][0] + 1e-6:
        return None
    end = next((t for t, s in found if s >= 0.97), found[-1][0])
    return {"starts": starts, "end": round(max(end, starts[-1] + 0.1), 2)}


def close(measured: Sequence[float], timed: Sequence[float],
          within: float = 0.25) -> int:
    """How many words the measure puts within ``within`` of the timing."""
    return sum(1 for a, b in zip(measured, timed)
               if b is not None and abs(float(a) - float(b)) <= within)
