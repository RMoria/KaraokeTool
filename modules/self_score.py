"""The program's own score of a timing, without a hand timing (v1.0.54,
B760).

Ideas that help some songs and hurt others never come through on the
average. If the program could tell for itself, per song, which of two
timings is better, it could make both and keep the better one. That
needs a score that does not use the hand timing - what the program has
of its own:

* ``heard``: the line starts that lie within 0.3 s of a word Whisper
  heard that is one of the line's first two words (only lines with such
  a word nearby count);
* ``onset``: the line starts within 0.25 s of an onset of the voice stem
  (a rise of the singing, :func:`modules.rhythm.onsets`);
* ``rise``: the line starts where the voice gets louder - its energy in
  the quarter second after the start above that in the quarter second
  before.

``total`` is their mean. Whether this score knows better from worse is
measured in the rounds of 1.5.16 and 1.5.22 first: per variant, how often
the sign of its change in this score is the sign of its change against
the hand, and what a choice by this score would have given.
"""
from __future__ import annotations

import bisect
from typing import Sequence

#: A heard word this close to a line start counts.
HEARD_S = 0.30
#: A heard word is looked for this far around a line start.
HEARD_REACH_S = 2.0
#: An onset this close to a line start counts.
ONSET_S = 0.25
#: The windows before and after a start for the rise.
RISE_S = 0.25


def _words(text: str) -> list[str]:
    from .lyrics_fetch import normal_words

    return normal_words(text)


def heard_part(lines: Sequence, heard: Sequence[tuple[str, float]]
               ) -> tuple[float | None, int]:
    """(share, lines counted) - see the module's text."""
    by_word: dict[str, list[float]] = {}
    for word, at in heard:
        by_word.setdefault(word, []).append(float(at))
    for times in by_word.values():
        times.sort()
    hits = counted = 0
    for line in lines:
        first = _words(getattr(line, "text", ""))[:2]
        best = None
        for word in first:
            times = by_word.get(word) or []
            at = bisect.bisect_left(times, line.start)
            for t in times[max(0, at - 1):at + 1]:
                if abs(t - line.start) <= HEARD_REACH_S and \
                        (best is None or abs(t - line.start) < best):
                    best = abs(t - line.start)
        if best is None:
            continue
        counted += 1
        hits += best <= HEARD_S
    return (hits / counted if counted else None), counted


def onset_part(lines: Sequence, onsets: Sequence[float]) -> float | None:
    onsets = sorted(onsets)
    if not onsets or not lines:
        return None
    hits = 0
    for line in lines:
        at = bisect.bisect_left(onsets, line.start)
        near = [abs(o - line.start) for o in onsets[max(0, at - 1):at + 1]]
        hits += bool(near) and min(near) <= ONSET_S
    return hits / len(lines)


def rise_part(lines: Sequence, times, rms) -> float | None:
    import numpy as np

    if times is None or len(times) < 3 or not lines:
        return None
    times = np.asarray(times, dtype=float)
    rms = np.asarray(rms, dtype=float)
    up = 0
    for line in lines:
        before = rms[(times >= line.start - RISE_S) & (times < line.start)]
        after = rms[(times >= line.start) & (times < line.start + RISE_S)]
        up += bool(len(before) and len(after)) and \
            float(after.mean()) > float(before.mean())
    return up / len(lines)


def score(lines: Sequence, heard: Sequence[tuple[str, float]] = (),
          onsets: Sequence[float] = (), envelope=None) -> dict:
    """The self-score of a timing (see the module's text)."""
    lines = [line for line in lines
             if not getattr(line, "bg", False)
             and not getattr(line, "disabled", False)
             and line.end > line.start]
    out: dict = {}
    share, counted = heard_part(lines, heard)
    if share is not None:
        out["heard"] = round(share, 4)
        out["heard_lines"] = counted
    share = onset_part(lines, onsets)
    if share is not None:
        out["onset"] = round(share, 4)
    if envelope is not None:
        share = rise_part(lines, *envelope)
        if share is not None:
            out["rise"] = round(share, 4)
    parts = [out[k] for k in ("heard", "onset", "rise") if k in out]
    if parts:
        out["total"] = round(sum(parts) / len(parts), 4)
    return out


#: v1.0.55 (B762): the part of the own score a choice is made on. In
#: 1.5.16 and 1.5.22 on v1.0.54 the rise alone chose best (+1.2 and +0.9
#: points against the program, of a ceiling of +2.1 and +2.6); the
#: heard words told least (Spearman 0.04 on the own songs).
CHOOSE_BY = "rise"
#: A variant must beat the program by more than this to be chosen.
CHOOSE_MARGIN = 0.0


def choose(made, variants: dict, selfs: dict):
    """B762: ``(name, lines)`` of the timing with the highest own score
    (:data:`CHOOSE_BY`); the program's own (``"baseline"``) on a tie or
    when nothing can be compared. ``None`` without a score."""
    base = (selfs.get("baseline") or {}).get(CHOOSE_BY)
    if base is None:
        return None
    best = ("baseline", made, base)
    for name in sorted(variants):
        value = (selfs.get(name) or {}).get(CHOOSE_BY)
        if value is not None and value > best[2] + CHOOSE_MARGIN:
            best = (name, variants[name], value)
    return best[0], best[1]


def signals(context) -> tuple[list, list, object]:
    """What a project has for the self-score: the heard words, the
    onsets of the voice stem and its energy envelope, on the karaoke's
    timeline. Empty where something is missing."""
    from . import align, pipeline, rhythm

    step = context.store.get_step("align")
    regions = (align.regions_from_dicts(step["regions"])
               if step is not None else ())
    project = lambda s: align.project_time(s, regions)  # noqa: E731
    heard = pipeline._heard_words(context)
    onsets: list = []
    envelope = None
    try:
        vocals = pipeline.ensure_original_vocals(context)
        if vocals is not None:
            onsets = [project(o) for o in rhythm.onsets(vocals)]
            found = rhythm._rms_envelope(vocals)
            if found is not None:
                times, rms = found
                envelope = ([project(float(x)) for x in times], rms)
    except Exception:  # noqa: BLE001 - a measure, never a stop
        pass
    return heard, onsets, envelope
