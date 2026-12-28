"""v1.0.337: the times of a heard song - per line, per word, per syllable.

The owner, 26 December: "Werk ook verbeteringen uit voor timing bij
mp3/luisteraars ... Nu zouden we al veel meer data moeten hebben" and
"Timing op zin, woord en lettergreep niveau".

Four things were learned from what the register holds:

* **every listener has a lag of its own.** Whisper puts a word almost a
  quarter of a second early, and the first word of a line more than half a
  second (in the pause before it); Parakeet is on time, murmel a tenth
  late. Three witnesses agree on that: the forced aligners MMS and
  WhisperX, on the voice itself, and the word times of LRCLIB. Before, a
  word got the time of the first listener that heard it as it was
  (:data:`LAGS`, :func:`by_listeners`);
* **the forced aligners fill in what nobody heard.** Each alone errs on
  one word in ten by more than a second; where two of all these lie
  together they are right (:data:`ALIGNERS`);
* **others timed the song already** (:func:`fit`): LRCLIB has times per
  word for 11,656 of our songs and per line for 27,019, USDB per syllable.
  Such times belong to one recording; what the listeners heard says
  whether it is ours, how far it is shifted, whether it runs faster, and
  where a part was cut out or put in;
* **a word is not divided evenly.** The syllables of USDB say how
  (:data:`SHARES`, :func:`syllables`).

Nothing here listens or reads a file: times go in, times come out.
"""
from __future__ import annotations

import bisect
import re
import statistics
import unicodedata
from typing import Mapping, Sequence

import numpy as np

#: How late (+) or early (-) a listener is, in seconds: within a line and
#: for the first word of a line. E.33 measures them anew.
LAGS = {"whisper": (-0.22, -0.56), "murmel": (0.10, 0.09),
        "parakeet": (0.04, 0.01)}
#: What a listener's time counts, within a line and for its first word.
WEIGHTS = {"whisper": (2.0, 0.7), "murmel": (1.0, 1.0),
           "parakeet": (2.0, 2.0)}
#: The forced aligners: what their time counts (less when the aligner
#: itself gives the word :data:`WEAK` or less), and how much must lie
#: together before a word only they placed is believed.
ALIGNERS = {"mms": 1.5, "whisperx": 1.0}
WEAK, WEAK_PART = 0.3, 0.4
TOGETHER = 1.5
#: Times of one word further apart than this: not the middle, the group
#: with the most weight.
APART_S = 0.4
VOWELS = "aeiouy"


def plain(word) -> str:
    text = unicodedata.normalize("NFKD", str(word).lower())
    return re.sub(r"[^a-z0-9]", "", "".join(
        ch for ch in text if not unicodedata.combining(ch)))


def agreed(times: Sequence[tuple[float, float]]) -> float | None:
    """The time of ``[(time, weight)]``: the heaviest group within
    :data:`APART_S`, its weighted middle."""
    if not times:
        return None
    best: tuple = (-1.0, 0.0)
    for centre, _weight in times:
        near = [(x, w) for x, w in times if abs(x - centre) <= APART_S]
        total = sum(w for _x, w in near)
        if total > best[0]:
            best = (total, sum(x * w for x, w in near) / total)
    return best[1]


def by_listeners(starts: Mapping[str, Sequence], firsts: Sequence[bool],
                 lags: Mapping | None = None,
                 aligned: Mapping[str, Sequence] | None = None
                 ) -> list[float | None]:
    """Per word its start by all listeners together. ``starts``: per
    listener the start it gave each word (or ``None``); ``firsts``: is the
    word the first of its line; ``aligned``: per forced aligner
    ``[start, its score]`` of each word (or ``None``)."""
    lags = lags or LAGS
    out: list[float | None] = []
    for at, first in enumerate(firsts):
        found = []
        for name, row in starts.items():
            if row[at] is not None:
                lag = lags.get(name, (0.0, 0.0))[int(first)]
                found.append((float(row[at]) - lag,
                              WEIGHTS.get(name, (1.0, 1.0))[int(first)]))
        value = agreed(found)
        more = [(float(row[at][0]), ALIGNERS.get(name, 1.0) *
                 (1.0 if float(row[at][1]) > WEAK else WEAK_PART))
                for name, row in (aligned or {}).items() if row[at]]
        if more:
            whole = agreed(found + more)
            if sum(weight for x, weight in found + more
                   if abs(x - whole) <= APART_S) >= TOGETHER:
                value = whole
        out.append(value)
    return in_order(out)


def in_order(times: Sequence[float | None]) -> list[float | None]:
    """Only the times of the longest run that goes forward; a time that
    jumps back or ahead is no time."""
    rows = [(i, x) for i, x in enumerate(times) if x is not None]
    tails: list[float] = []
    ends: list[int] = []
    back: list[int] = []
    for n, (_i, x) in enumerate(rows):
        at = bisect.bisect_right(tails, x)
        back.append(ends[at - 1] if at else -1)
        if at == len(tails):
            tails.append(x)
            ends.append(n)
        else:
            tails[at] = x
            ends[at] = n
    keep = set()
    n = ends[-1] if ends else -1
    while n >= 0:
        keep.add(rows[n][0])
        n = back[n]
    return [x if i in keep else None for i, x in enumerate(times)]


# -- the times of others -------------------------------------------------

#: How much faster or slower another recording may run.
SPEEDS = np.arange(0.95, 1.0501, 0.0025)
#: The shifts looked at lie this far apart; as many of them are kept.
BIN_S = 0.1
SHIFTS = 12
#: A word lies on the other's time within this many seconds.
HIT_S = 0.45
#: What it costs to go to another shift (a part cut out or put in), and
#: the most a word can cost.
JUMP = 4.0
#: The other's times are believed when this share of the words the
#: listeners placed lies on them, and at least so many words.
FITS = 0.7
FITS_WORDS = 20
FITS_LINES = 10
#: Around a word, its shift is the middle of this many neighbours.
NEAR_WORDS = 12
NEAR_LINES = 25


def fit(pairs: Sequence[tuple[float, float]], least: int = FITS_WORDS,
        around: int = NEAR_WORDS) -> dict | None:
    """Lay another's times on ours. ``pairs``: ``(theirs, ours)`` of the
    words both have, in order. ``{"speed", "share", "steps": [(theirs
    from, shift)]}`` or ``None`` when it is another recording."""
    if len(pairs) < least:
        return None
    x = np.array([p[0] for p in pairs], dtype=float)
    y = np.array([p[1] for p in pairs], dtype=float)
    best = (-1.0, 1.0)
    for speed in SPEEDS:
        rest = y - speed * x
        counts = np.bincount(np.round((rest - rest.min()) / BIN_S)
                             .astype(int))
        wide = np.convolve(counts, (1, 1, 1), "same")
        score = float(wide.max()) - abs(speed - 1.0) * 40
        if score > best[0]:
            best = (score, float(speed))
    speed = best[1]
    rest = y - speed * x
    low = rest.min()
    counts = np.convolve(np.bincount(np.round((rest - low) / BIN_S)
                                     .astype(int)), (1, 1, 1), "same")
    shifts: list[float] = []
    for at in np.argsort(-counts):
        value = low + at * BIN_S
        if counts[at] < 3 or len(shifts) == SHIFTS:
            break
        if all(abs(value - other) > 2.5 * BIN_S for other in shifts):
            shifts.append(float(value))
    if not shifts:
        return None
    # which shift where: few changes, most words on it
    cost = np.minimum(np.abs(rest[:, None] - np.array(shifts)[None, :])
                      / HIT_S, 1.0)
    total = cost[0].copy()
    came = np.zeros((len(x), len(shifts)), dtype=int)
    for n in range(1, len(x)):
        other = int(np.argmin(total))
        stay = total <= total[other] + JUMP
        came[n] = np.where(stay, np.arange(len(shifts)), other)
        total = np.where(stay, total, total[other] + JUMP) + cost[n]
    at = int(np.argmin(total))
    way = [at]
    for n in range(len(x) - 1, 0, -1):
        at = int(came[n][at])
        way.append(at)
    way.reverse()
    near = np.array([shifts[at] for at in way])
    on = np.abs(rest - near) <= HIT_S
    # the shift in its place, by the words around it
    steps = []
    for n in range(len(x)):
        a, b = max(0, n - around), n + around + 1
        same = on[a:b] & (np.abs(near[a:b] - near[n]) < 1e-6)
        value = float(np.median(rest[a:b][same])) if same.sum() >= 5 \
            else float(near[n])
        steps.append((float(x[n]), value))
    return {"speed": speed, "share": float(on.mean()), "steps": steps,
            "on": on.tolist()}


def moved(fitted: dict, moment: float) -> float:
    """A time of the other, on our recording."""
    steps = fitted["steps"]
    at = bisect.bisect_right(steps, (moment, float("inf"))) - 1
    here = steps[max(at, 0)]
    if 0 <= at < len(steps) - 1:
        after = steps[at + 1]
        # between two words with (nearly) one shift: the slope of both
        if abs(after[1] - here[1]) < HIT_S and after[0] > here[0]:
            part = (moment - here[0]) / (after[0] - here[0])
            return fitted["speed"] * moment + here[1] + \
                part * (after[1] - here[1])
        if after[0] - moment < moment - here[0]:
            here = after
    return fitted["speed"] * moment + here[1]


def trusted(fitted: dict | None) -> bool:
    return bool(fitted) and fitted["share"] >= FITS


# -- what nobody placed, where a word ends, and its syllables ------------

#: A word without a neighbour that was placed lasts this per syllable.
SYLLABLE_S = 0.24
#: Which part of the time to the next word a word is sung, by that time
#: (within the line, and to the next line).
SUNG = ((0.25, 0.5, 0.5), (0.5, 0.67, 0.62), (0.75, 0.77, 0.58),
        (1.25, 0.83, 0.54), (2.0, 0.85, 0.48), (3.0, 0.89, 0.4),
        (9e9, 0.91, 0.3))
#: Where in a word its second, third and fourth syllable begin, for a
#: word shorter than :data:`SHORT` [0], [1], [2] seconds, and a longer
#: one. USDB: within 0.05 s 55 % against 42 % when divided evenly.
SHORT = (0.35, 0.6, 1.0)
SHARES = {2: ((0.67,), (0.62,), (0.57,), (0.44,)),
          3: ((0.40, 0.80), (0.37, 0.77), (0.36, 0.73), (0.29, 0.64)),
          4: ((0.29, 0.57, 0.86), (0.29, 0.57, 0.86), (0.27, 0.53, 0.83),
              (0.22, 0.46, 0.77))}


def pieces_of(word: str) -> list[str]:
    from .timing import split_syllables

    return split_syllables(str(word)) or [str(word)]


def weight(word: str) -> int:
    """How long a word lasts against the words around it: its syllables
    (on USDB nearer than learned lengths, letters or evenly)."""
    return len(pieces_of(word))


def filled(words: Sequence[str], starts: Sequence[float | None]
           ) -> list[float]:
    """A start for every word: those nobody placed lie between their
    neighbours, by their syllables; before the first and after the last
    at the pace of a sung syllable."""
    out = list(starts)
    known = [i for i, x in enumerate(out) if x is not None]
    if not known:
        return []
    weights = [weight(word) for word in words]
    for a, b in zip(known, known[1:]):
        if b - a > 1:
            total = sum(weights[a:b])
            room = out[b] - out[a]
            # nothing is sung slower than this: the pause goes to the end
            room = min(room, total * SYLLABLE_S * 3)
            at = out[a]
            for i in range(a + 1, b):
                at += room * weights[i - 1] / total
                out[i] = at
    for i in range(known[0] - 1, -1, -1):
        out[i] = max(0.0, out[i + 1] - weights[i] * SYLLABLE_S)
    for i in range(known[-1] + 1, len(out)):
        out[i] = out[i - 1] + weights[i - 1] * SYLLABLE_S
    return [float(x) for x in out]


def end_of(start: float, after: float | None, last: bool,
           word: str = "") -> float:
    """Where a word that starts at ``start`` ends, the next one starting
    at ``after`` (``last``: the last of its line)."""
    if after is None:
        return start + weight(word) * SYLLABLE_S * 1.5
    gap = max(0.0, after - start)
    share = next(row[1 + int(last)] for row in SUNG if gap < row[0])
    return start + max(min(gap, 0.08), gap * share)


def syllables(word: str, start: float, end: float) -> list[dict]:
    """``[{"text", "start", "end"}, ...]`` of a word."""
    from .timing import syllable_marks

    pieces = pieces_of(word)
    marks = syllable_marks(len(pieces), start, max(start, end))
    return [{"text": piece, "start": round(a, 3), "end": round(b, 3)}
            for piece, a, b in zip(pieces, marks, marks[1:])]


def sung(parts, word: str, start: float, end: float) -> list[dict]:
    """The syllables as another timed them, when they make this word and
    lie within it."""
    if not parts or plain("".join(text for text, _x in parts)) != \
            plain(word) or len("".join(text for text, _x in parts)
                               ) != len(word):
        return []
    marks = [start] + [x for _text, x in parts[1:]] + [end]
    if any(b - a < 0.02 for a, b in zip(marks, marks[1:])):
        return []
    out, at = [], 0
    for (text, _x), a, b in zip(parts, marks, marks[1:]):
        out.append({"text": word[at:at + len(text)], "start": round(a, 3),
                    "end": round(b, 3)})
        at += len(text)
    return out


#: The words a line's beginning is judged by.
LINE_WORDS = 4


def line_starts(words: Sequence[str], firsts: Sequence[bool],
                heard: Sequence[float | None]) -> list[float | None]:
    """Where every line begins by its first words together (Whisper alone
    is unsure of the very first): the middle of what each says, less the
    syllables before it."""
    out: list[float | None] = [None] * len(words)
    for at, first in enumerate(firsts):
        if not first:
            continue
        found, before = [], 0.0
        for i in range(at, min(at + LINE_WORDS, len(words))):
            if i > at and firsts[i]:
                break
            if heard[i] is not None:
                found.append(heard[i] - before)
            before += weight(words[i]) * SYLLABLE_S
        if found:
            out[at] = statistics.median(found)
    return out


# -- a whole song --------------------------------------------------------

def timed(lines: Sequence[Sequence[str]], starts: Mapping[str, Sequence],
          others: Sequence[Mapping] = (), lags: Mapping | None = None,
          aligned: Mapping[str, Sequence] | None = None) -> dict:
    """The song's lines with their times.

    ``lines``: the words per line; ``starts``: per listener the start it
    gave each word (all lines in one row), ``aligned`` the same of the
    forced aligners; ``others``: who timed the song
    already, the best first: ``{"name", "words": [(at, start)], "lines":
    [(at, start)], "pieces": {at: [(syllable, start)]}}`` - ``at`` the
    number of our word, ``start`` in their recording. Gives ``{"lines": [...], "from": {name: share},
    "placed": share}``, the lines as in every ``.timing.json`` (with
    their words and the syllables of those), or ``{}`` when no word could
    be placed."""
    words = [str(word) for line in lines for word in line]
    firsts = [n == 0 for line in lines for n in range(len(line))]
    if not words:
        return {}
    heard = by_listeners(starts, firsts, lags, aligned)
    began = line_starts(words, firsts, heard)
    out = list(heard)
    used = {}
    taken: set[int] = set()
    pieces: dict[int, list] = {}
    for other in others:
        whole = list(other.get("words") or [])
        rows = whole or list(other.get("lines") or [])
        told = heard if whole else began
        pairs = [(theirs, told[at]) for at, theirs in rows
                 if told[at] is not None]
        fitted = fit(pairs) if whole else fit(pairs, FITS_LINES, NEAR_LINES)
        if not trusted(fitted):
            continue
        used[other["name"]] = round(fitted["share"], 3)
        for at, theirs in rows:
            if at not in taken:
                out[at] = moved(fitted, theirs)
                taken.add(at)
                pieces[at] = [(text, moved(fitted, x)) for text, x in
                              (other.get("pieces") or {}).get(at) or []]
        if whole:
            break                       # every word it has is timed
    # a time of a listener that does not fit between those of the other
    if taken:
        for i, x in enumerate(out):
            if x is None or i in taken:
                continue
            before = next((out[j] for j in range(i - 1, -1, -1)
                           if j in taken), None)
            after = next((out[j] for j in range(i + 1, len(out))
                          if j in taken), None)
            if (before is not None and x <= before) or \
                    (after is not None and x >= after):
                out[i] = None
    out = in_order(out)
    placed = sum(x is not None for x in out) / len(out)
    full = filled(words, out)
    if not full:
        return {}
    made, at = [], 0
    for line in lines:
        rows = []
        for n, word in enumerate(line):
            start = full[at]
            after = full[at + 1] if at + 1 < len(full) else None
            end = end_of(start, after, n == len(line) - 1, str(word))
            rows.append({"text": str(word), "start": round(start, 3),
                         "end": round(end, 3),
                         "syllables": sung(pieces.get(at), str(word), start,
                                           end) or
                         syllables(str(word), start, end)})
            at += 1
        if rows:
            made.append({"text": " ".join(row["text"] for row in rows),
                         "start": rows[0]["start"], "end": rows[-1]["end"],
                         "words": rows})
    return {"lines": made, "from": used, "placed": round(placed, 3)}


def compare(ours: Sequence[float], theirs: Sequence[float]) -> dict:
    """How far two rows of times lie apart: ``{"n", "median", "off",
    "0.1", "0.2", "0.3", "far"}`` (``off``: the middle of the sizes)."""
    rest = [a - b for a, b in zip(ours, theirs)]
    if not rest:
        return {"n": 0}
    size = [abs(x) for x in rest]
    share = lambda most: sum(x <= most for x in size) / len(size)  # noqa: E731
    return {"n": len(rest), "median": statistics.median(rest),
            "off": statistics.median(size), "0.1": share(0.1),
            "0.2": share(0.2), "0.3": share(0.3), "far": 1 - share(1.0)}
