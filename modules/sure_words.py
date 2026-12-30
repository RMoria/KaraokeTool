"""v1.0.335: what a listener's own certainty per word is good for.

The owner, 26 December: "Met die betrouwbaarheid cijfers moeten toch goede
dingen mee te verzinnen zijn". Whisper gives a chance per word, Parakeet
one per piece of a word; both were thrown away. Words are
``[word, start, sure]`` here (``sure`` ``None``: the listener does not
say). Everything in this module works on what was heard, nothing listens:

* :func:`titled`: words that sound like the title are the title;
* :func:`slots`: the words of the other listeners on each word of the
  first;
* :func:`vote`, :func:`doubt_only`: listeners together, with or without
  their certainty;
* :func:`guarded`: of what a language model wrote, only the changes where
  the listener was in doubt;
* :func:`counted`: words right, missed and too many against the lyrics.
"""
from __future__ import annotations

import difflib
import functools
import json
import math
import re
from pathlib import Path
from typing import Callable, Mapping, Sequence

#: v1.0.335 (the owner, 26 December: the lines of K.16's text were not
#: good): where a line begins, learned from 177 carnival songs C.19 heard
#: whose lyrics two sites agree on, and measured on 177 others: 0.79
#: against 0.38 for a pause of 0.9 s or ten words (1: every line as in the
#: lyrics). Whisper writes a capital where a line begins. In this order: at
#: all; a capital; a full stop, a comma before it; the pause; the pause
#: against that of the song; a capital this word always has; a capital with
#: a full stop, with a comma before it.
#: v1.0.361 (the owner: "we have not had much about that structure of the
#: sentences yet. Take it over"): subtitles never break after an article or
#: between a name and its surname, and rather before a conjunction. Learned
#: anew from 536 songs (0.79 -> 0.82 on songs it had not seen, without
#: capitals 0.55 -> 0.76; lines that end on "de", "mijn", "the" or "met"
#: 1.8 % -> 0.5 %), with after those nine: how the word before ends a line
#: and how this one begins one (:data:`WORDS`); per other listener
#: (:data:`BESIDE`) that he heard this word, wrote it with a capital, a
#: stop or comma before it; the word before rhymes with one near it; what
#: the same two words do elsewhere in the song.
LINE_WEIGHTS = (-3.19, 4.63, 1.58, 1.75, 0.52, 0.27, -1.61, -0.43, -3.5,
                0.52, 0.48, -0.78, 0.72, 1.06, -0.04, 0.11, 0.6, 0.76, 0.97)
#: ... of a listener that writes no capitals.
LINE_WEIGHTS_PLAIN = (-1.98, 0.0, 2.53, -0.06, 0.52, 0.63, 0.0, 0.0, 0.0,
                      0.66, 0.69, -1.24, 1.41, 1.64, -0.54, 0.83, 1.12, 0.83,
                      0.47)
#: Per word how much oftener than others it ends and begins a line (the
#: logarithm of the odds; of words in five songs or more).
WORDS = "line_words.json"
BESIDE = ("parakeet", "murmel")
#: A rhyme is looked for among this many words around it, not the nearest.
RHYME_NEAR, RHYME_FAR = 3, 14
CAPITALS_LEAST = 0.03
#: How often a line has 1, 2, 3 ... words, and how much that weighs.
LINE_LENGTHS = (0.004, 0.02, 0.06, 0.15, 0.19, 0.17, 0.11, 0.11, 0.08, 0.05,
                0.03, 0.01)
LENGTH_WEIGHT = 0.5
#: Titles of fewer words are said by chance.
TITLE_LEAST = 3
#: This share of the title must have been heard to the letter, the rest
#: must sound like it (26 December, 599 carnival songs with lyrics: 738
#: places, 392 words more right; 0.8 with 0.6: 74, 0.5 with 0.45: 123).
TITLE_EXACT, TITLE_CLOSE = 0.5, 0.6
#: Two listeners' words may lie this far apart in time to be one word.
SAME_S = 0.6
#: The weight of a word whose listener does not say how sure it is.
NOT_SAID = 0.6


def plain(word) -> str:
    from .carnaval_listen import plain as said

    return said(str(word))


def certainty(item: Sequence) -> float | None:
    """The third of ``[word, start, sure]``, where it is there."""
    return float(item[2]) if len(item) > 2 and item[2] is not None else None


@functools.lru_cache(maxsize=1)
def _habits() -> dict:
    try:
        return json.loads((Path(__file__).resolve().parents[1] / "assets" /
                           WORDS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _sound(word: str) -> str:
    """What a word rhymes by: from its last vowels on."""
    text = re.sub(r"e$", "", word) if len(word) > 4 else word
    found = re.search(r"([aeiouyàáèéëïöü]+[^aeiouy]*)$", text)
    return found.group(1) if found and len(word) > 2 else ""


def _rhymes(plains: Sequence[str]) -> list[bool]:
    """Per word whether the one before it rhymes with another nearby."""
    sounds = [_sound(word) for word in plains]
    out = [False] * len(plains)
    for at in range(1, len(plains)):
        here = at - 1
        out[at] = bool(sounds[here]) and any(
            sounds[to] == sounds[here] and plains[to] != plains[here]
            for to in range(max(0, here - RHYME_FAR),
                            min(len(plains), here + RHYME_FAR))
            if abs(to - here) >= RHYME_NEAR)
    return out


def _written(plains: Sequence[str], rows) -> list[tuple]:
    """Per word ``(heard, with a capital, a stop before it)`` by another
    listener."""
    out = [(0, 0, 0)] * len(plains)
    rows = [row for row in rows or () if str(row[0]).strip()]
    if not rows:
        return out
    for a, b, size in difflib.SequenceMatcher(
            None, plains, [plain(row[0]) for row in rows], autojunk=False
            ).get_matching_blocks():
        for step in range(size):
            text = str(rows[b + step][0]).strip()
            before = str(rows[b + step - 1][0]).strip()[-1:] \
                if b + step else ""
            out[a + step] = (1, text[:1].isupper(), before != "" and
                             before in ".!?,;")
    return out


def _begins(items: Sequence[Sequence], others: Mapping | None = None
            ) -> list[float]:
    """Per word how much says that a line begins there (log odds);
    ``others``: the same song by the other listeners."""
    said = [str(item[0]).strip() for item in items]
    starts = [float(item[1] or 0.0) for item in items]
    plains = [plain(word) for word in said]
    capital = [word[:1].isupper() for word in said]
    gaps = [0.0] + [max(0.0, min(8.0, b - a))
                    for a, b in zip(starts, starts[1:])]
    usual = max(0.15, sorted(gaps[1:])[len(gaps[1:]) // 2]) \
        if len(gaps) > 1 else 0.15
    often: dict = {}
    for word, big in zip(plains, capital):
        pair = often.setdefault(word, [0, 0])
        pair[0] += big
        pair[1] += 1
    weights = LINE_WEIGHTS if sum(capital) >= CAPITALS_LEAST * len(said) \
        else LINE_WEIGHTS_PLAIN
    habits, rhymes = _habits(), _rhymes(plains)
    beside = [_written(plains, (others or {}).get(name)) for name in BESIDE]
    marks = [2 * big + ((said[at - 1][-1:] if at else "") in
                        tuple(".!?,;:") and at > 0) +
             0.5 * math.log(0.05 + gaps[at])
             for at, big in enumerate(capital)]
    pairs: dict = {}
    for at in range(1, len(plains)):
        pairs.setdefault((plains[at - 1], plains[at]), []).append(marks[at])
    out = []
    for at, big in enumerate(capital):
        same = pairs.get((plains[at - 1], plains[at]), ()) if at else ()
        before = said[at - 1][-1:] if at else ""
        stop, comma = before in tuple(".!?"), before in tuple(",;:")
        facts = (1, big, stop, comma, math.log(0.05 + gaps[at]),
                 math.log((0.05 + gaps[at]) / usual),
                 big * often[plains[at]][0] / often[plains[at]][1],
                 big and stop, big and comma,
                 habits.get(plains[at - 1], (0, 0))[0] if at else 0,
                 habits.get(plains[at], (0, 0))[1],
                 *beside[0][at], *beside[1][at], rhymes[at],
                 (sum(same) - marks[at]) / (len(same) - 1) - marks[at]
                 if len(same) > 1 else 0)
        out.append(sum(weight * fact
                       for weight, fact in zip(weights, facts)))
    return out


def lines_of(words: Sequence[Sequence], others: Mapping | None = None
             ) -> list[list[Sequence]]:
    """Heard words in lines, as a lyrics sheet would have them: the best
    division over the whole song (:data:`LINE_WEIGHTS`); ``others``: what
    the other listeners wrote (:data:`BESIDE`)."""
    items = [item for item in words if str(item[0]).strip()]
    if not items:
        return []

    def log_share(value: float) -> float:       # of a yes, without overflow
        return -math.log1p(math.exp(-value)) if value > -30 else value

    begins = _begins(items, others)
    yes = [log_share(value) for value in begins]
    no = [log_share(-value) for value in begins]
    sums = [0.0]
    for value in no:
        sums.append(sums[-1] + value)
    count = len(items)
    best, back = [0.0] + [-math.inf] * count, [0] * (count + 1)
    for end in range(1, count + 1):
        for size in range(1, min(len(LINE_LENGTHS), end) + 1):
            first = end - size
            value = best[first] + (yes[first] if first else 0.0) + \
                sums[end] - sums[first + 1] + \
                LENGTH_WEIGHT * math.log(LINE_LENGTHS[size - 1])
            if value > best[end]:
                best[end], back[end] = value, first
    out, end = [], count
    while end:
        out.append(list(items[back[end]:end]))
        end = back[end]
    return out[::-1]


def title_of(name: str) -> str:
    """``Title`` of ``Artist - Title (extra)``."""
    title = str(name).partition(" - ")[2] or str(name)
    return re.sub(r"\s*[(\[].*?[)\]]", "", title).strip()


def titled(words: Sequence[Sequence], title: str) -> list[list]:
    """The words, with the title where most of it was heard and the rest
    sounds like it (word for word: starts and certainty stay)."""
    from . import lyric_align

    out = [list(item) for item in words]
    wanted = [(word, plain(word)) for word in str(title).split()]
    wanted = [pair for pair in wanted if pair[1]]
    length = len(wanted)
    if length < TITLE_LEAST:
        return out
    heard = [plain(item[0]) for item in out]
    at = 0
    while at + length <= len(out):
        here = heard[at:at + length]
        alike = [a == b for a, (_word, b) in zip(here, wanted)]
        if all(alike) or sum(alike) / length < TITLE_EXACT or not all(
                same or (a and lyric_align.word_cost(
                    b, a, lyric_align.HEARD) <= TITLE_CLOSE)
                for same, a, (_word, b) in zip(alike, here, wanted)):
            at += 1
            continue
        for step, same in enumerate(alike):
            if not same:
                word = wanted[step][0]
                # a capital inside a line would say a line begins there
                if not str(out[at + step][0]).strip()[:1].isupper():
                    word = word[:1].lower() + word[1:]
                out[at + step][0] = word
                heard[at + step] = wanted[step][1]
        at += length
    return out


def slots(first: Sequence[Sequence], other: Sequence[Sequence]
          ) -> tuple[list, list]:
    """``(per word of the first the other's word there or None, the other's
    words that lie on none: [(place before which, word)])``: laid on each
    other by their letters, and between those by their time."""
    from . import lyric_align
    from .carnaval_listen import WORD_CLOSE

    mine = [plain(item[0]) for item in first]
    theirs = [plain(item[0]) for item in other]
    on: list = [None] * len(first)
    for i, j in enumerate(lyric_align.align(mine, theirs)):
        if j is not None and mine[i] and lyric_align.word_cost(
                mine[i], theirs[j]) <= WORD_CLOSE:
            on[i] = j
    used = {j for j in on if j is not None}
    low = -1
    for i in range(len(first)):
        if on[i] is not None:
            low = on[i]
            continue
        high = next((j for j in on[i + 1:] if j is not None), len(other))
        near = [(abs(float(other[j][1] or 0) - float(first[i][1] or 0)), j)
                for j in range(low + 1, high) if j not in used]
        if near and min(near)[0] <= SAME_S:
            low = on[i] = min(near)[1]
            used.add(low)
    left, place = [], 0
    before = {j: i for i, j in enumerate(on) if j is not None}
    for j, item in enumerate(other):
        if j in before:
            place = before[j] + 1
        else:
            left.append((place, item))
    return [None if j is None else other[j] for j in on], left


def vote(first: Sequence[Sequence], others: Mapping[str, Sequence],
         weigh: Callable | None = None, own: str = "whisper"
         ) -> list[list]:
    """On every place the word with the most votes (``weigh(listener,
    certainty)``: what a word of that listener counts; one each without
    it); a word the first missed comes in where two others heard the
    same."""
    weigh = weigh or (lambda _name, _sure: 1.0)
    laid = {name: slots(first, words) for name, words in others.items()
            if words}
    out: list[list] = []
    extra: dict = {}
    for name, (_on, left) in laid.items():
        for place, item in left:
            extra.setdefault(place, {}).setdefault(name, []).append(item)
    for at in range(len(first) + 1):
        out += _missed(extra.get(at) or {})
        if at == len(first):
            break
        item = list(first[at])
        votes = {plain(item[0]): weigh(own, certainty(item))}
        said = {plain(item[0]): item}
        for name, (on, _left) in laid.items():
            if on[at] is None:
                continue
            word = plain(on[at][0])
            if not word:
                continue
            votes[word] = votes.get(word, 0.0) + weigh(
                name, certainty(on[at]))
            said.setdefault(word, list(on[at]))
        best = max(votes, key=lambda word: votes[word])   # alike: the first
        out.append([said[best][0], item[1], certainty(said[best])])
    return out


def agreed(first: Sequence[Sequence], others: Mapping[str, Sequence]
           ) -> list[list[bool]]:
    """Per word of the first: which of the others heard that word there."""
    laid = [slots(first, words)[0] for words in others.values() if words]
    return [[on[at] is not None and plain(on[at][0]) == plain(item[0])
             for on in laid] for at, item in enumerate(first)]


def _missed(heard: Mapping[str, list]) -> list[list]:
    """The words two listeners heard alike where the first heard none."""
    from itertools import combinations

    best: list = []
    for pair in combinations(heard, 2):     # v1.0.364: any two of them
        rows = [[plain(item[0]) for item in heard[name]] for name in pair]
        same = [list(heard[pair[0]][i]) for block in
                difflib.SequenceMatcher(
                    None, *rows, autojunk=False).get_matching_blocks()
                for i in range(block.a, block.a + block.size) if rows[0][i]]
        best = max(best, same, key=len)
    return best


def doubt_only(first: Sequence[Sequence], others: Mapping[str, Sequence],
               limit: float, better: float) -> list[list]:
    """The first listener's words; only where it was less sure than
    ``limit`` another word: the one two others heard, or of one that was
    surer than ``better``."""
    laid = [slots(first, words)[0] for words in others.values() if words]
    out = []
    for at, item in enumerate(first):
        item, sure = list(item), certainty(item)
        if sure is not None and sure < limit:
            there = [on[at] for on in laid if on[at] is not None and
                     plain(on[at][0])]
            words = [plain(found[0]) for found in there]
            chosen = next((found for found, word in zip(there, words)
                           if words.count(word) > 1), None) or next(
                (found for found in sorted(
                    there, key=lambda found: -(certainty(found) or 0.0))
                 if (certainty(found) or 0.0) >= better), None)
            if chosen is not None and plain(chosen[0]) != plain(item[0]):
                item = [chosen[0], item[1], certainty(chosen)]
        out.append(item)
    return out


def paired(mine: Sequence[str], theirs: Sequence[str]
           ) -> list[tuple[int, int]]:
    """v1.0.337: the most words both have in the same order, as ``[(place
    in mine, place in theirs)]``. (difflib takes the longest piece first
    and then what is left on both sides: with a repeated chorus it lost
    131 of 164 right words of one song.)"""
    rows = [[0] * (len(theirs) + 1)]
    for word in mine:
        above, row = rows[-1], [0]
        for at, other in enumerate(theirs):
            row.append(above[at] + 1 if word == other
                       else max(above[at + 1], row[at]))
        rows.append(row)
    out = []
    i, j = len(mine), len(theirs)
    while i and j:
        if rows[i][j] == rows[i - 1][j]:
            i -= 1
        elif rows[i][j] == rows[i][j - 1]:
            j -= 1
        else:
            i, j = i - 1, j - 1
            out.append((i, j))
    return out[::-1]


def counted(truth: Sequence[str], words: Sequence[str]) -> dict:
    """``{"words", "right", "heard", "score"}``: words of the lyrics found
    in their order, and right over both texts together (2 x right / both:
    missed words and words too many weigh alike)."""
    mine, theirs = [[word for word in map(plain, part) if word]
                    for part in (truth, words)]
    right = len(paired(mine, theirs))
    return {"words": len(mine), "right": right, "heard": len(theirs),
            "score": 2 * right / max(1, len(mine) + len(theirs))}


def right_marks(truth: Sequence[str], words: Sequence[Sequence]
                ) -> list[bool]:
    """Per heard word: does it stand in the lyrics on its place?"""
    mine = [word for word in map(plain, truth) if word]
    theirs = [plain(item[0]) for item in words]
    out = [False] * len(theirs)
    for _mine, at in paired(mine, theirs):
        out[at] = True
    return out


def heard_marks(truth: Sequence[str], words: Sequence[Sequence]
                ) -> list[bool]:
    """Per word of the lyrics: was it heard on its place?"""
    mine = [word for word in map(plain, truth) if word]
    out = [False] * len(mine)
    for at, _theirs in paired(mine, [plain(item[0]) for item in words]):
        out[at] = True
    return out


def guarded(line: Sequence[Sequence], new: str, limit: float) -> list[str]:
    """``new`` (what the language model made of the line), with only the
    changes where a word less sure than ``limit`` stood."""
    said = str(new).split()
    old = [plain(item[0]) for item in line]
    doubt = [certainty(item) is not None and certainty(item) < limit
             for item in line]
    out: list[str] = []
    for what, a, b, c, d in difflib.SequenceMatcher(
            None, old, [plain(word) for word in said],
            autojunk=False).get_opcodes():
        if what != "equal" and any(doubt[a:b]):
            out += said[c:d]
        else:
            out += [str(item[0]) for item in line[a:b]]
    return out

