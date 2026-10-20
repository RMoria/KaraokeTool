"""Where the voice starts a new note (v1.0.53, B756).

A syllable is mostly sung on a note of its own. Where the voice starts
sounding (after a breath or a consonant) or jumps to another pitch, a
new syllable most likely begins. The word timing inside a line comes
from the forced aligner and the energy of the voice (B234); it does not
look at pitch. Here the pitch of the voice stem is followed with
``librosa.pyin`` (already a dependency - nothing to install) and the
moments a note begins are found; a syllable start within reach of one
moves onto it.
"""
from __future__ import annotations

import json
import logging
from dataclasses import replace
from pathlib import Path
from typing import Sequence

from .translations import t

logger = logging.getLogger(__name__)

#: Analysis of the voice stem.
RATE = 22050
FRAME = 2048
HOP = 512
FMIN = 65.0
FMAX = 1050.0
#: A pitch step of at least this (semitones) begins a new note ...
STEP_SEMITONES = 0.8
#: ... when the new pitch holds this long (seconds).
HOLD_S = 0.06
#: How far a syllable start may move onto a note start (seconds).
REACH_S = 0.10
#: The least a syllable keeps (seconds).
LEAST_S = 0.04


def note_starts_of(f0, voiced, hop_s: float) -> list[float]:
    """The note starts in a pitch track: where voicing begins, and where
    the pitch steps and then holds."""
    import numpy as np

    f0 = np.asarray(f0, dtype=float)
    voiced = np.asarray(voiced, dtype=bool) & np.isfinite(f0)
    starts: list[float] = []
    hold = max(1, int(round(HOLD_S / hop_s)))
    semis = np.full(len(f0), np.nan)
    semis[voiced] = 12.0 * np.log2(f0[voiced] / 440.0)
    for n in range(len(f0)):
        if not voiced[n]:
            continue
        if n == 0 or not voiced[n - 1]:
            if voiced[n:n + hold].all():
                starts.append(n * hop_s)
            continue
        if n < hold:
            continue
        before = np.nanmedian(semis[max(0, n - hold):n])
        after = semis[n:n + hold]
        if len(after) < hold or not voiced[n:n + hold].all():
            continue
        now = np.median(after)
        if abs(now - before) >= STEP_SEMITONES and \
                abs(semis[n] - before) >= STEP_SEMITONES / 2:
            if not starts or n * hop_s - starts[-1] >= HOLD_S:
                starts.append(n * hop_s)
    return [round(s, 3) for s in starts]


def note_starts(path: Path, cache: Path | None = None) -> list[float]:
    """The note starts of a voice stem (kept beside it in ``cache``)."""
    path = Path(path)
    kept = None
    if cache is not None:
        stamp = int(path.stat().st_mtime) if path.exists() else 0
        kept = Path(cache) / f"note_starts_{path.stem}_{stamp}.json"
        if kept.exists():
            try:
                return [float(x) for x in json.loads(kept.read_text())]
            except (OSError, ValueError):
                pass
    import librosa

    audio, _rate = librosa.load(str(path), sr=RATE, mono=True)
    f0, voiced, _prob = librosa.pyin(audio, fmin=FMIN, fmax=FMAX, sr=RATE,
                                     frame_length=FRAME, hop_length=HOP)
    found = note_starts_of(f0, voiced, HOP / RATE)
    if kept is not None:
        try:
            kept.parent.mkdir(parents=True, exist_ok=True)
            kept.write_text(json.dumps(found))
        except OSError:
            pass
    return found


def snap_syllables(lines: Sequence, starts: Sequence[float],
                   reach: float = REACH_S) -> tuple[list, int]:
    """Every syllable start within ``reach`` of a note start moves onto
    it, between its neighbours; the syllable before ends there when it
    ran into it. Returns the lines and how many syllables moved."""
    import bisect

    starts = sorted(starts)
    out, moved = [], 0
    for line in lines:
        pieces = list(line.syllables)
        if getattr(line, "bg", False) or len(pieces) < 2:
            out.append(line)
            continue
        changed = False
        for k, piece in enumerate(pieces):
            if piece.bg:
                continue
            at = bisect.bisect_left(starts, piece.start)
            near = [s for s in starts[max(0, at - 1):at + 1]
                    if abs(s - piece.start) <= reach]
            if not near:
                continue
            target = min(near, key=lambda s: abs(s - piece.start))
            low = pieces[k - 1].start + LEAST_S if k else -1e9
            high = piece.end - LEAST_S
            if not low <= target <= high or abs(target - piece.start) < 0.01:
                continue
            if k:
                before = pieces[k - 1]
                if before.end > target or piece.start - before.end < 0.02:
                    pieces[k - 1] = replace(before, end=round(target, 3))
            pieces[k] = replace(piece, start=round(target, 3))
            changed = True
            moved += 1
        out.append(replace(line, syllables=tuple(pieces)) if changed
                   else line)
    return out, moved


def apply(lines: Sequence, voice: Path, project, cache: Path | None = None
          ) -> tuple:
    """B756 on a timing: the note starts of the voice stem (on the
    original's timeline, ``project`` to the karaoke's) laid under the
    syllables."""
    found = [project(s) for s in note_starts(voice, cache)]
    out, moved = snap_syllables(list(lines), found)
    if moved:
        logger.info(t("log_notes_snapped"), moved, len(found))
    return tuple(out)
