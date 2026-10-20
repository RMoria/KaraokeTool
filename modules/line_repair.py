"""Lines Whisper did not hear, placed by other evidence (v1.0.48).

1.5.22 (the owner's 22 songs) showed where the timing goes wrong: of the
1,111 lines, the 745 Whisper heard lie on time (99%), and almost all the
rest are lines it did not hear (331, 30%) - placed between the heard ones
by estimate, a median 1.2 s off. Half of them are a line heard well
elsewhere in the song (a chorus), and half lie in runs of four or more.
Two kinds of evidence can place them:

* **B740 - LRCLIB's line times.** The open lyrics database has times per
  line for 16 of the 20 songs with a hand timing; for 10 they agree with
  it (a median 74% of their lines within 0.3 s of a hand line). Laid on
  the lines that WERE heard (a shift, and a tempo within 2%), and believed
  only when they fit those clearly (:func:`synced_lyrics.fit`), every line
  not heard moves to the LRCLIB start nearest it, within 2 s. Simulated on
  1.5.22: 40% of those lines on time instead of none, all lines of those
  ten songs from 63% to 77%.
* **B741 - a chorus heard elsewhere.** A run of lines not heard whose
  text is a run that was heard (the same lines, all heard) takes that
  run's timing, laid between the heard lines on either side of it.

Which lines were heard is the program's own judgement: the share of a
line's words Whisper heard within two seconds of it (as the cause
"not heard" of B711 counts it, but from the program's placing, not the
hand's).
"""
from __future__ import annotations

import difflib
import re
from typing import Sequence

#: Heard: at least this share of a line's words heard near it.
HEARD_OK = 0.5
#: Not heard: less than this share.
NOT_HEARD = 0.3
#: Words heard this far around a line count for it.
NEAR_S = 2.0
#: A line moves to an LRCLIB start at most this far.
REACH_S = 2.0
#: Lines are alike from this text likeness on.
ALIKE = 0.8
#: The shortest line after a move.
MIN_LINE_S = 0.3
#: Room left between two lines.
GAP_S = 0.02
#: LRCLIB is laid on this many heard lines at least.
MIN_HEARD = 8


def _words(text: str) -> list[str]:
    from .lyrics_fetch import normal_words

    return normal_words(text)


def _letters(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", "".join(_words(text)))


def heard_shares(lines: Sequence, heard: Sequence[tuple[str, float]],
                 texts: Sequence[str] | None = None) -> list[float]:
    """Per line, the share of its words Whisper heard near it.

    v1.0.48 (B746): ``texts`` - per line the text that is SUNG in the
    original there (the lyrics line it is coupled to). The karaoke text of
    the owner's songs is mostly another text than the original's: what
    Whisper hears is held against the original's words, not the line's
    own."""
    out = []
    for number, line in enumerate(lines):
        text = texts[number] if texts is not None and texts[number] \
            else line.text
        words = _words(text)
        if not words:
            out.append(1.0)
            continue
        near = {w for w, at in heard
                if line.start - NEAR_S <= at <= line.end + NEAR_S}
        out.append(sum(1 for w in words if w in near) / len(words))
    return out


def _move(lines: list, index: int, start: float) -> bool:
    """Line ``index`` to ``start``, keeping its length where there is
    room; its neighbours bound it. Returns whether it moved."""
    from .timing import _reflow_line

    line = lines[index]
    before = lines[index - 1] if index else None
    after = lines[index + 1] if index + 1 < len(lines) else None
    if before is not None and start < before.start + MIN_LINE_S:
        return False
    if after is not None and start > after.start - MIN_LINE_S:
        return False
    end = start + (line.end - line.start)
    if after is not None:
        end = min(end, after.start - GAP_S)
    if end - start < MIN_LINE_S:
        return False
    if before is not None and before.end > start - GAP_S:
        lines[index - 1] = _reflow_line(before, before.start,
                                        max(before.start + MIN_LINE_S,
                                            start - GAP_S))
    lines[index] = _reflow_line(line, start, end)
    return True


def place_on_lrclib(lines: Sequence, shares: Sequence[float],
                    lrc_starts: Sequence[float],
                    skip: frozenset = frozenset()) -> tuple[list, dict]:
    """B740: the lines not heard on LRCLIB's starts, when those fit the
    heard lines. Returns the lines and what was done."""
    from . import synced_lyrics

    lines = list(lines)
    heard = [line.start for line, share in zip(lines, shares)
             if share >= HEARD_OK]
    info: dict = {"heard": len(heard), "lrclib": len(lrc_starts),
                  "moved": 0}
    if len(heard) < MIN_HEARD or len(lrc_starts) < MIN_HEARD:
        info["why"] = "too_few"
        return lines, info
    import numpy as np

    # the heard lines laid on LRCLIB: lrclib = a * heard + b
    fitted = synced_lyrics.fit(heard, list(lrc_starts), within=0.3,
                               speeds=np.arange(0.98, 1.0201, 0.0025))
    info.update({k: fitted.get(k) for k in ("ok", "a", "b", "hit",
                                            "chance")})
    if not fitted.get("ok"):
        return lines, info
    a, b = fitted["a"], fitted["b"]
    targets = sorted((s - b) / a for s in lrc_starts)
    for index, share in enumerate(shares):
        if share >= NOT_HEARD or index in skip:
            continue
        here = lines[index].start
        near = [s for s in targets if abs(s - here) <= REACH_S]
        for start in sorted(near, key=lambda s: abs(s - here)):
            if abs(start - here) < 0.05:
                break
            if _move(lines, index, start):
                info["moved"] += 1
                break
    return lines, info


def _alike(a: str, b: str) -> bool:
    if not a or not b:
        return False
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= \
        ALIKE


def copy_heard_runs(lines: Sequence, shares: Sequence[float]
                    ) -> tuple[list, dict]:
    """B741: a run of lines not heard that is, line by line, a run heard
    elsewhere, takes that run's timing between its heard neighbours."""
    lines = list(lines)
    texts = [_letters(line.text) for line in lines]
    heard = [share >= HEARD_OK for share in shares]
    gone = [share < NOT_HEARD for share in shares]
    info = {"runs": 0, "moved": 0, "lines": set()}
    index = 0
    while index < len(lines):
        if not gone[index]:
            index += 1
            continue
        end = index
        while end + 1 < len(lines) and gone[end + 1]:
            end += 1
        size = end - index + 1
        placed = _copy_one(lines, texts, heard, index, size)
        if placed:
            info["runs"] += 1
            info["moved"] += len(placed)
            info["lines"] |= set(placed)
        index = end + 1
    info["lines"] = sorted(info["lines"])
    return lines, info


def _copy_one(lines: list, texts: list[str], heard: list[bool],
              first: int, size: int) -> list[int]:
    before, after = first - 1, first + size
    for source in range(len(lines) - size + 1):
        if source <= first < source + size or \
                first <= source < first + size:
            continue
        if not all(heard[source + m] and _alike(texts[source + m],
                                                texts[first + m])
                   for m in range(size)):
            continue
        # anchors: the heard lines around the run, alike to those around
        # the heard run
        old = [lines[source + m].start for m in range(size)]
        low = high = None
        if before >= 0 and heard[before] and source - 1 >= 0 and \
                _alike(texts[before], texts[source - 1]):
            low = (lines[source - 1].start, lines[before].start)
        if after < len(lines) and heard[after] and \
                source + size < len(lines) and \
                _alike(texts[after], texts[source + size]):
            high = (lines[source + size].start, lines[after].start)
        if low is None and high is None:
            continue
        if low and high and high[0] > low[0]:
            scale = (high[1] - low[1]) / (high[0] - low[0])
            if not 0.9 <= scale <= 1.1:
                continue
            new = [low[1] + (t - low[0]) * scale for t in old]
        elif low:
            new = [low[1] + (t - low[0]) for t in old]
        else:
            new = [high[1] + (t - high[0]) for t in old]
        # stays between the lines around it
        floor = lines[before].start if before >= 0 else 0.0
        ceiling = lines[after].start if after < len(lines) else float("inf")
        if not all(floor + MIN_LINE_S <= t <= ceiling - MIN_LINE_S
                   for t in new):
            continue
        return _place_run(lines, first, new, ceiling)
    return []


def _place_run(lines: list, first: int, starts: list[float],
               ceiling: float) -> list[int]:
    """A run of lines put on new starts at once (each keeps its length
    where the next leaves room)."""
    from .timing import _reflow_line

    moved = []
    for m, start in enumerate(starts):
        index = first + m
        line = lines[index]
        following = starts[m + 1] if m + 1 < len(starts) else ceiling
        end = min(start + (line.end - line.start), following - GAP_S)
        if end - start < MIN_LINE_S / 2:
            continue
        if abs(start - line.start) >= 0.05 or abs(end - line.end) >= 0.05:
            lines[index] = _reflow_line(line, start, end)
            moved.append(index)
    if first and moved and lines[first - 1].end > starts[0] - GAP_S:
        previous = lines[first - 1]
        lines[first - 1] = _reflow_line(
            previous, previous.start,
            max(previous.start + MIN_LINE_S, starts[0] - GAP_S))
    return moved


# -- B740, second form: LRCLIB as a safety net through the original's lines -----------

#: LRCLIB moves a line only when the program is this far off it ...
SAFETY_MIN_S = 3.0
#: ... and no further (beyond is another place in the song).
SAFETY_MAX_S = 12.0
#: An LRCLIB line and a line of the original alike from this on.
PAIR_ALIKE = 0.7
#: Inliers of the fit: within this of the line of the original.
FIT_S = 1.5


def pair_with_original(lrc: Sequence[tuple[str, float]],
                       originals: Sequence[str]) -> dict[int, float]:
    """LRCLIB's lines to the lines of the original by their text, in
    order: ``original index -> LRCLIB time``."""
    out: dict[int, float] = {}
    keys = [_letters(text) for text in originals]
    start = 0
    for text, at in lrc:
        mine = _letters(text)
        best = None
        for index in range(start, min(len(keys), start + 6)):
            if not mine or not keys[index]:
                continue
            ratio = difflib.SequenceMatcher(None, mine, keys[index],
                                            autojunk=False).ratio()
            if ratio >= PAIR_ALIKE and (best is None or ratio > best[0]):
                best = (ratio, index)
        if best is not None:
            out[best[1]] = at
            start = best[1] + 1
    return out


def fit_to_original(original_starts: Sequence[float],
                    paired: dict[int, float]) -> dict:
    """A source's line times laid on the original's lines they pair with:
    a shift and a tempo, fitted on the pairs that agree. ``{"ok", "a",
    "b", "inliers", "within"}`` - ``within``: the share of the pairs
    within 0.3 s once laid on (how exact the source is)."""
    import numpy as np

    keys = [k for k in paired if k < len(original_starts)]
    if len(keys) < MIN_HEARD:
        return {"ok": False, "why": "too_few"}
    xs = np.array([paired[k] for k in keys])
    ys = np.array([original_starts[k] for k in keys])
    shift = float(np.median(ys - xs))
    inliers = np.abs(ys - (xs + shift)) <= FIT_S
    if inliers.sum() < MIN_HEARD or inliers.mean() < 0.5:
        return {"ok": False, "why": "no_fit",
                "inliers": round(float(inliers.mean()), 2)}
    a, b = np.polyfit(xs[inliers], ys[inliers], 1)
    if not 0.95 <= a <= 1.05:
        a, b = 1.0, shift
    within = float(np.mean(np.abs(ys - (a * xs + b)) <= 0.3))
    return {"ok": True, "a": round(float(a), 4), "b": round(float(b), 3),
            "inliers": round(float(inliers.mean()), 2),
            "within": round(within, 3)}


def lrclib_safety_net(lines: Sequence, items: Sequence[int | None],
                      original_starts: Sequence[float],
                      paired: dict[int, float]) -> tuple[list, dict]:
    """B740: LRCLIB's times laid on the lines of the original they belong
    to (a shift and a tempo, fitted on the pairs that agree); a line the
    program put 3-12 s from its LRCLIB time goes there. LRCLIB itself is
    too rough for more: of its lines only half lie within 0.3 s of the
    line as it sounds in the original (12 of the owner's songs) - as a
    replacement it made the timing worse, as a safety net better."""
    lines = list(lines)
    info: dict = {"pairs": len(paired), "moved": 0}
    fitted = fit_to_original(original_starts, paired)
    info.update(fitted)
    if not fitted.get("ok"):
        return lines, info
    a, b = fitted["a"], fitted["b"]
    for index, item in enumerate(items):
        if item is None or item not in paired:
            continue
        target = float(a * paired[item] + b)
        off = abs(target - lines[index].start)
        if SAFETY_MIN_S < off <= SAFETY_MAX_S and _move(lines, index,
                                                         target):
            info["moved"] += 1
    return lines, info


# -- B750: a chorus found by its music ------------------------------------------------------------

#: The music of a part is looked for this far around where the run sits.
MUSIC_REACH_S = 20.0
#: Believed when the best place is this alike (cosine, 0-1) ...
MUSIC_MIN = 0.80
#: ... and this much better than the best place a second away and more.
MUSIC_MARGIN = 0.04


def _segment(chroma, rate: float, start: float, end: float):
    first, last = int(start * rate), int(end * rate)
    if first < 0 or last > chroma.shape[1] or last - first < 4:
        return None
    return chroma[:, first:last]


def best_place(chroma, rate: float, source: tuple[float, float],
               low: float, high: float) -> tuple[float, float, float] | None:
    """Where between ``low`` and ``high`` the music of ``source`` (start,
    end) comes back: ``(start, likeness, runner-up likeness)``."""
    import numpy as np

    piece = _segment(chroma, rate, *source)
    if piece is None:
        return None
    width = piece.shape[1]
    scores = []
    for first in range(max(0, int(low * rate)),
                       min(chroma.shape[1] - width, int(high * rate)) + 1):
        window = chroma[:, first:first + width]
        scores.append((float(np.mean(np.sum(window * piece, axis=0))),
                       first / rate))
    if not scores:
        return None
    best = max(scores)
    others = [score for score, at in scores if abs(at - best[1]) >= 1.0]
    return best[1], best[0], max(others) if others else 0.0


def place_by_music(lines, shares, texts, chroma, rate: float
                   ) -> tuple[list, dict]:
    """B750: a run of lines Whisper did not hear whose original lines are
    those of a run it did hear elsewhere: the music of that heard run is
    looked for around where the run now sits, and the run takes the heard
    run's timing there. On the karaoke's music, the time line of the
    timing."""
    lines = list(lines)
    keys = [_letters(text) for text in texts]
    heard = [share >= HEARD_OK for share in shares]
    gone = [share < NOT_HEARD for share in shares]
    info = {"runs": 0, "moved": 0}
    index = 0
    while index < len(lines):
        if not gone[index]:
            index += 1
            continue
        end = index
        while end + 1 < len(lines) and gone[end + 1]:
            end += 1
        size = end - index + 1
        moved = _place_one_by_music(lines, keys, heard, index, size, chroma,
                                    rate)
        if moved:
            info["runs"] += 1
            info["moved"] += moved
        index = end + 1
    return lines, info


def _place_one_by_music(lines, keys, heard, first, size, chroma, rate):
    for source in range(len(lines) - size + 1):
        if source <= first < source + size or first <= source < first + size:
            continue
        if not all(heard[source + m] and _alike(keys[source + m],
                                                keys[first + m])
                   for m in range(size)):
            continue
        begin = lines[source].start
        finish = lines[source + size - 1].end
        floor = lines[first - 1].end if first else 0.0
        ceiling = lines[first + size].start if first + size < len(lines) \
            else lines[first + size - 1].end + MUSIC_REACH_S
        here = lines[first].start
        found = best_place(chroma, rate, (begin, finish),
                           max(floor - 1.0, here - MUSIC_REACH_S),
                           min(ceiling, here + MUSIC_REACH_S))
        if found is None:
            continue
        at, likeness, runner_up = found
        if likeness < MUSIC_MIN or likeness - runner_up < MUSIC_MARGIN:
            continue
        shift = at - begin
        starts = [lines[source + m].start + shift for m in range(size)]
        if starts[0] < floor - 0.5 or starts[-1] > ceiling - MIN_LINE_S:
            continue
        return len(_place_run(lines, first, starts, ceiling))
    return 0
