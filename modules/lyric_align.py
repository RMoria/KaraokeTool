"""v1.0.248: one module for laying a text on a sequence of words read or
heard.

The owner, 4 December: "Kijk bij het op elkaar leggen van de songtekst ook
naar wat we hebben geleerd bij de transcriptie en ook omgekeerd" - one
shared way of putting the lyrics on what was read from a screen (CD,
video) or heard (Whisper), instead of one in each corner of the program.

* :func:`char_cost` - letters apart, where letters a reader takes for one
  another (``I``/``l``, ``rn``/``m``, ``cl``/``d``, ``O``/``0``) or a
  listener hears alike cost less, and ``?`` (a letter not known) nothing;
* :func:`align` - two word sequences on each other (dynamic programming),
  the outer ends of the second free: a line inside a whole text;
* :func:`word_at` - the word of the text that lies on one word of a line.

What is alike for the eye (:data:`SEEN`) and for the ear (:data:`HEARD`)
differs; the rest is the same for both. E.21 measures it on the reading;
the transcription keeps its own aligners until 1.5.x has measured this
against them.
"""
from __future__ import annotations

import functools
import re

_WORD = re.compile(r"[^\W_]+")
#: Letters a reader takes for one another (as the CD readers do).
SEEN = (("rn", "m"), ("cl", "d"), ("vv", "w"), ("li", "h"), ("l", "i"),
        ("l", "1"), ("i", "1"), ("o", "0"), ("e", "c"), ("h", "b"),
        ("u", "v"), ("n", "h"), ("t", "f"), ("s", "5"), ("a", "o"))
#: Sounds a listener takes for one another.
HEARD = (("d", "t"), ("b", "p"), ("g", "k"), ("v", "f"), ("z", "s"),
         ("ij", "ei"), ("ou", "au"), ("c", "k"), ("ph", "f"), ("th", "t"),
         ("w", "v"), ("y", "i"), ("ck", "k"))
CHEAP = 0.3
GAP = 0.8


def plain(word: str) -> str:
    return "".join(_WORD.findall(str(word))).lower()


def _pairs(alike) -> dict:
    found: dict = {}
    for a, b in alike:
        found.setdefault(a, set()).add(b)
        found.setdefault(b, set()).add(a)
    return found


_SEEN, _HEARD = _pairs(SEEN), _pairs(HEARD)


def char_cost(a: str, b: str, alike=SEEN) -> float:
    """Letters apart, the alike ones cheaper; ``?`` fits any letter."""
    table = _SEEN if alike is SEEN else _HEARD if alike is HEARD \
        else _pairs(alike)
    a, b = a.lower(), b.lower()
    big = len(a) + len(b) + 1
    cost = [[big] * (len(b) + 1) for _ in range(len(a) + 1)]
    cost[0][0] = 0.0
    for i in range(len(a) + 1):
        for j in range(len(b) + 1):
            here = cost[i][j]
            if here >= big:
                continue
            if i < len(a):
                cost[i + 1][j] = min(cost[i + 1][j], here + 1)
            if j < len(b):
                cost[i][j + 1] = min(cost[i][j + 1], here + 1)
            if i < len(a) and j < len(b):
                x, y = a[i], b[j]
                step = 0.0 if x == y or "?" in (x, y) else \
                    CHEAP if y in table.get(x, ()) else 1.0
                cost[i + 1][j + 1] = min(cost[i + 1][j + 1], here + step)
            # one or two letters for two or one (rn / m)
            for size_a in (1, 2):
                for size_b in (1, 2):
                    if size_a == size_b == 1:
                        continue
                    x, y = a[i:i + size_a], b[j:j + size_b]
                    if len(x) == size_a and len(y) == size_b and \
                            y in table.get(x, ()):
                        cost[i + size_a][j + size_b] = min(
                            cost[i + size_a][j + size_b], here + CHEAP)
    return cost[len(a)][len(b)]


def word_cost(a: str, b: str, alike=SEEN) -> float:
    """0 (alike) .. 1 (nothing alike), by the longer word."""
    # v1.0.334 (26 December: C.21 laid own lyrics on what was heard for
    # hours): the same words come back in every song
    which = 0 if alike is SEEN else 1 if alike is HEARD else None
    return _word_cost(a, b, alike) if which is None else \
        _known_cost(a, b, which)


@functools.lru_cache(maxsize=1_000_000)
def _known_cost(a: str, b: str, which: int) -> float:
    return _word_cost(a, b, (SEEN, HEARD)[which])


def _word_cost(a: str, b: str, alike) -> float:
    a, b = plain(a) if "?" not in a else a.lower(), plain(b)
    if not a or not b:
        return 1.0
    return min(1.0, char_cost(a, b, alike) / max(len(a), len(b)))


#: The ways back of :func:`align`: a word of the line left out, laid on the
#: text, a word of the text passed over.
SKIPPED, MATCHED, PASSED = 1, 2, 3


def align(line: list[str], text: list[str], alike=SEEN,
          gap: float = GAP) -> list[int | None]:
    """For every word of ``line`` the index in ``text`` it lies on (or
    ``None``): the best path, skipping the start and end of ``text`` free
    (the line is somewhere inside it)."""
    n, m = len(line), len(text)
    if not n or not m:
        return [None] * n
    inf = float("inf")
    # v1.0.335 (26 December: C.21 held 12 GB): only the row before is
    # needed for the score, and one byte a place for the way back
    above = [0.0] * (m + 1)                     # free start in the text
    back = [bytearray(m + 1) for _ in range(n + 1)]
    # v1.0.331: per pair of words, not per place - a song says the same
    # words again and again (30 times as fast, the same outcome)
    costs: dict = {}
    for i in range(1, n + 1):
        row, steps = [inf] * (m + 1), back[i]
        for j in range(0, m + 1):
            best, step = above[j] + gap, SKIPPED
            if j:
                key = (line[i - 1], text[j - 1])
                if key not in costs:
                    costs[key] = word_cost(line[i - 1], text[j - 1], alike)
                value = above[j - 1] + costs[key]
                if value < best:
                    best, step = value, MATCHED
                value = row[j - 1] + gap
                if value < best:
                    best, step = value, PASSED
            row[j], steps[j] = best, step
        above = row
    end = min(range(m + 1), key=lambda j: above[j])     # free end too
    out: list[int | None] = [None] * n
    i, j = n, end
    while i > 0:
        step = back[i][j]
        if step == MATCHED:
            out[i - 1] = j - 1
        if step != PASSED:
            i -= 1
        if step != SKIPPED:
            j -= 1
    return out


def words(text: str) -> list[str]:
    return _WORD.findall(str(text))


def word_at(line: list[str], at: int, text: list[str], alike=SEEN,
            readings: list[str] | None = None) -> str:
    """The word of ``text`` on ``line[at]``; ``line[at]`` may be ``[?]``
    with ``readings`` - then each reading is tried in its place and the
    one that fits best counts."""
    best, best_cost = "", float("inf")
    for reading in readings or [line[at]]:
        tried = list(line)
        tried[at] = reading
        placed = align(tried, text, alike)
        j = placed[at]
        if j is None:
            continue
        value = word_cost(reading, text[j], alike)
        if value < best_cost:
            best, best_cost = text[j], value
    return best
