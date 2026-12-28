"""v1.0.335: the statistics of E.32 - how far a listener's certainty can be
trusted, and what several listeners together make of it.

The owner, 26 December: "Als er meerdere luisteraars betrouwbaarheid
cijfers geven, vergeet niet er ook statistiek en onbetrouwbaarheid
berekeningen op te doen".

* :func:`fitted`, :func:`chance`: the figure of a listener turned into how
  often such a word really was right (never falling as the figure rises);
* :func:`quality`: how good the figures are (Brier, the mean gap, and how
  well they part right words from wrong);
* :func:`beliefs`, :func:`belief`: the chance that a word of the first
  listener is right, from its own figure and which others heard it too;
* :func:`together`: whether two listeners err in the same places;
* :func:`margin`: the 95 % interval of a gain, by drawing the songs again.
"""
from __future__ import annotations

import bisect
import math
import random
from typing import Sequence

#: A chance is never quite 0 or 1.
LEAST, MOST = 0.02, 0.98
#: So many words of "as often as on average" weigh in every group: a small
#: group says little by itself.
SMOOTH = 5.0
#: The songs drawn again so many times (always the same draws).
DRAWS, SEED = 1000, 32
#: Fewer songs than this give no margin worth writing down.
MARGIN_SONGS = 5
#: From this figure a word is counted as "sure" in :func:`beliefs`.
STEPS = (0.4, 0.7, 0.9)


def _held(value: float) -> float:
    return min(MOST, max(LEAST, value))


def fitted(pairs: Sequence[tuple[float, bool]]) -> list[tuple[float, float]]:
    """``[(figure, chance), ...]``, rising: tenths of the figure, smoothed
    to the mean, neighbours that fall taken together."""
    if not pairs:
        return []
    mean = sum(right for _sure, right in pairs) / len(pairs)
    blocks = []
    for step in range(10):
        here = [(sure, right) for sure, right in pairs
                if min(9, int(sure * 10)) == step]
        if here:
            blocks.append([sum(sure for sure, _ in here), len(here),
                           sum(right for _, right in here) + SMOOTH * mean,
                           len(here) + SMOOTH])
    out: list[list[float]] = []
    for block in blocks:
        out.append(block)
        while len(out) > 1 and out[-2][2] / out[-2][3] >= \
                out[-1][2] / out[-1][3]:
            last = out.pop()
            out[-1] = [a + b for a, b in zip(out[-1], last)]
    return [(total / count, _held(right / weight))
            for total, count, right, weight in out]


def chance(curve: Sequence[tuple[float, float]], sure: float | None,
           otherwise: float) -> float:
    """How often a word with this figure is right (between two points in
    proportion); ``otherwise`` for a listener that gives no figure."""
    if sure is None or not curve:
        return _held(otherwise)
    at = bisect.bisect_left([x for x, _ in curve], sure)
    if at == 0:
        return curve[0][1]
    if at == len(curve):
        return curve[-1][1]
    (x0, y0), (x1, y1) = curve[at - 1], curve[at]
    return y0 + (y1 - y0) * (sure - x0) / max(1e-9, x1 - x0)


def quality(pairs: Sequence[tuple[float, bool]]) -> dict:
    """``brier`` (0 is perfect), ``gap`` (the mean distance between the
    figure and how often it was right) and ``parts`` (the chance that a
    right word has a higher figure than a wrong one; 0.5 says nothing)."""
    if not pairs:
        return {}
    count = len(pairs)
    brier = sum((sure - right) ** 2 for sure, right in pairs) / count
    gap = 0.0
    for step in range(10):
        here = [pair for pair in pairs if min(9, int(pair[0] * 10)) == step]
        if here:
            gap += abs(sum(sure - right for sure, right in here)) / count
    ordered = sorted(sure for sure, right in pairs if not right)
    rights = [sure for sure, right in pairs if right]
    parts = None
    if ordered and rights:
        parts = sum((bisect.bisect_left(ordered, sure) +
                     bisect.bisect_right(ordered, sure)) / 2
                    for sure in rights) / (len(rights) * len(ordered))
    return {"words": count, "brier": brier, "gap": gap, "parts": parts}


def weight(right: float) -> float:
    """What a word of a listener with this chance counts in a vote (log
    odds; two unsure listeners do not simply beat a sure one). A wrong word
    can be any of many, so even a doubtful one says something."""
    return max(0.05, math.log(_held(right) / (1 - _held(right))) +
               math.log(10))


def _group(sure: float | None, also: Sequence[bool]) -> tuple:
    step = -1 if sure is None else sum(sure >= x for x in STEPS)
    return (step, sum(also))


def beliefs(rows: Sequence[tuple[float | None, Sequence[bool], bool]]
            ) -> dict:
    """``(own figure, which others heard it too, right)`` per word:
    ``{group: (chance, words)}``, ``"mean"`` with it."""
    if not rows:
        return {"mean": 0.5}
    mean = sum(row[2] for row in rows) / len(rows)
    found: dict = {}
    for sure, also, right in rows:
        pair = found.setdefault(_group(sure, also), [0, 0])
        pair[0] += right
        pair[1] += 1
    out: dict = {group: (_held((right + SMOOTH * mean) / (count + SMOOTH)),
                         count) for group, (right, count) in found.items()}
    out["mean"] = mean
    return out


def belief(table: dict, sure: float | None, also: Sequence[bool]) -> float:
    """The chance that this word is right."""
    return table.get(_group(sure, also), (_held(table["mean"]), 0))[0]


def together(rows: Sequence[tuple[bool, bool]]) -> dict:
    """``(first right, second right)`` per word of the lyrics: how often
    both missed it, and how often that would be by chance alone - listeners
    that err in the same places add little to each other."""
    count = len(rows)
    if not count:
        return {}
    first = sum(not a for a, _ in rows) / count
    second = sum(not b for _, b in rows) / count
    both = sum(not a and not b for a, b in rows) / count
    spread = math.sqrt(first * (1 - first) * second * (1 - second))
    return {"words": count, "both": both, "chance": first * second,
            "link": (both - first * second) / spread if spread else 0.0}


def margin(pairs: Sequence[tuple[dict, dict]], draws: int = DRAWS
           ) -> tuple[float, float] | None:
    """The 95 % interval of the gain in score, over whole songs (the words
    of one song are no separate proof): ``(new, base)`` counts per song."""
    if len(pairs) < MARGIN_SONGS:
        return None

    def score(rows) -> float:
        return 2 * sum(row["right"] for row in rows) / max(
            1, sum(row["words"] + row["heard"] for row in rows))

    draw = random.Random(SEED)
    found = []
    for _ in range(draws):
        drawn = [pairs[draw.randrange(len(pairs))] for _ in pairs]
        found.append(score([new for new, _ in drawn]) -
                     score([base for _, base in drawn]))
    found.sort()
    return found[int(draws * 0.025)], found[int(draws * 0.975)]
