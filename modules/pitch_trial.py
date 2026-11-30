"""E.12 - the voice's notes found faster, and words that run over a
silence (v1.0.107, I5).

The owner (3 November) had UltraSinger looked through, which makes
UltraStar files from a song. Two of its tricks are measured here on a
few of the owner's songs with a hand timing of the original (the owner:
a small sample, not the whole set):

* the pitch of the voice with SwiftF0 (a small model, numpy and
  onnxruntime only) against ``librosa.pyin`` (what
  :mod:`modules.note_onsets` uses): the seconds it takes, and how many of
  the hand's syllable starts lie on a note start it finds (and the other
  way round);
* a word that runs over a silence of the voice: how often the hand's
  word ends lie where the voice falls silent, and how often a syllable
  of the hand holds a silence inside (where cutting it there would be
  wrong).

UltraSinger's third trick - long syllables cut into sixteenth notes of
the tempo - makes notes for a singing game; a hand timing has no notes
inside a syllable to hold it against, so it is not measured.

SwiftF0 is installed on the helper beside the program
(``%LOCALAPPDATA%/KaraokeToolSwiftF0``, ``pip --target``, without its
optional packages), once.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import statistics
import sys
import time
from pathlib import Path
from typing import Sequence

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.12"
JOB_KIND = "pitch_round"
PACKAGE = "swift-f0"
#: Songs in the sample.
SAMPLE = 5
#: A note start this near a hand syllable start counts (seconds).
NEAR_S = 0.05
#: The voice is silent below this, against its loudest (dB) ...
SILENT_DB = -40.0
#: ... for at least this long (seconds).
SILENCE_S = 0.15
#: A word end this near a silence start lies on it (seconds).
END_NEAR_S = 0.10
#: Only syllables at least this long are looked into for a silence.
LONG_S = 0.30
DETECTORS = ("pyin", "swiftf0")
#: As in :mod:`modules.note_onsets`.
FMIN, FMAX = 65.0, 1050.0
RESULTS_FILE = "e12.json"


def install_root() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    return Path(base) / "KaraokeToolSwiftF0"


def ensure_swift(root: Path | None = None):
    """The SwiftF0 detector class; installed once beside the program."""
    from . import proc

    root = Path(root or install_root())
    deps = root / "deps"
    if not (deps / "swift_f0").is_dir():
        shutil.rmtree(deps, ignore_errors=True)
        deps.mkdir(parents=True, exist_ok=True)
        proc.run([sys.executable, "-m", "pip", "install", "--quiet",
                  "--disable-pip-version-check", "--target", str(deps),
                  "--no-deps", PACKAGE], timeout=900)
    if str(deps) not in sys.path:
        sys.path.insert(0, str(deps))
    from swift_f0 import SwiftF0  # noqa: PLC0415 - installed just now

    return SwiftF0


def hand_syllables(hand: Sequence[dict]) -> tuple[list, list]:
    """``(syllables, word ends)`` of a hand timing of the original:
    syllables as ``(start, end)``; word ends that are followed by a gap
    of at least :data:`SILENCE_S` (or end a line)."""
    pieces, ends = [], []
    for line in hand or ():
        if line.get("disabled"):
            continue
        syllables = list(line.get("syllables") or ())
        for index, piece in enumerate(syllables):
            try:
                start, end = float(piece["start"]), float(piece["end"])
            except (KeyError, TypeError, ValueError):
                continue
            pieces.append((start, end))
            following = syllables[index + 1] if index + 1 < len(syllables) \
                else None
            last_of_word = following is None or str(
                following.get("text", "")).startswith(" ")
            if last_of_word and (following is None or
                                 float(following["start"]) - end
                                 >= SILENCE_S):
                ends.append(end)
    return pieces, ends


def near_share(points: Sequence[float], targets: Sequence[float],
               within: float) -> float | None:
    """The share of ``points`` with a target within ``within``."""
    import bisect

    if not points:
        return None
    targets = sorted(targets)
    hit = 0
    for point in points:
        at = bisect.bisect_left(targets, point)
        if any(abs(targets[k] - point) <= within
               for k in (at - 1, at) if 0 <= k < len(targets)):
            hit += 1
    return hit / len(points)


def silences(audio, rate: int, hop: int = 512) -> list[tuple[float, float]]:
    """The stretches where the voice is silent (:data:`SILENT_DB` under
    its loudest for :data:`SILENCE_S` or longer)."""
    import numpy as np
    import librosa

    level = librosa.feature.rms(y=audio, frame_length=2048, hop_length=hop)[0]
    db = 20 * np.log10(np.maximum(level, 1e-9) / max(float(level.max()),
                                                    1e-9))
    quiet = db < SILENT_DB
    out, start = [], None
    step = hop / rate
    for n, still in enumerate(list(quiet) + [False]):
        if still and start is None:
            start = n
        elif not still and start is not None:
            if (n - start) * step >= SILENCE_S:
                out.append((round(start * step, 3), round(n * step, 3)))
            start = None
    return out


def silence_figures(pieces: Sequence[tuple[float, float]],
                    ends: Sequence[float],
                    quiet: Sequence[tuple[float, float]]) -> dict:
    """How the hand's word ends and long syllables sit against the
    silences of the voice."""
    starts = [a for a, _b in quiet]
    long_ones = [(a, b) for a, b in pieces if b - a >= LONG_S]
    inside = sum(1 for a, b in long_ones
                 if any(a + 0.1 < s and e < b - 0.05 for s, e in quiet))
    return {"word_ends": len(ends),
            "ends_on_silence": near_share(ends, starts, END_NEAR_S),
            "long_syllables": len(long_ones),
            "silence_inside": inside / len(long_ones) if long_ones else None}


def note_figures(found: Sequence[float], pieces: Sequence[tuple[float, float]]
                 ) -> dict:
    starts = [a for a, _b in pieces]
    return {"notes": len(found),
            "hand_on_note": near_share(starts, found, NEAR_S),
            "note_on_hand": near_share(found, starts, NEAR_S)}


def run_round(job: dict, queue, stop) -> dict:
    """One song: its voice separated, its notes found both ways, its
    silences held against the hand."""
    import tempfile

    import numpy as np
    import librosa

    from . import ffmpeg, note_onsets, separation
    from .local_copy import fetched

    payload = job["payload"]
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            tempfile.TemporaryDirectory(prefix="kt_e12_",
                                        ignore_cleanup_errors=True) as work:
        folder, work = Path(folder), Path(work)
        original = next(iter(sorted(folder.glob("original.*"))), None)
        hand_file = folder / "hand_original.json"
        if original is None or not hand_file.exists():
            return {"failed": t("e9_no_original")}
        pieces, ends = hand_syllables(json.loads(hand_file.read_text(
            encoding="utf-8")))
        if not pieces:
            return {"failed": t("e9_no_words")}
        try:
            audio = ffmpeg.convert_to_wav(original, work / "original.wav")
            stems = separation.separate_way(audio, work / "demucs",
                                            separation.Way())
            vocals = Path(stems["vocals"])
            if stop is not None and stop():
                return {"cancelled": True}
            out: dict = {}
            voice, rate = librosa.load(str(vocals), sr=note_onsets.RATE,
                                       mono=True)
            began = time.monotonic()
            f0, voiced, _prob = librosa.pyin(
                voice, fmin=FMIN, fmax=FMAX, sr=rate,
                frame_length=note_onsets.FRAME, hop_length=note_onsets.HOP)
            found = note_onsets.note_starts_of(f0, voiced,
                                               note_onsets.HOP / rate)
            out["pyin"] = dict(note_figures(found, pieces), seconds=round(
                time.monotonic() - began, 1))
            if stop is not None and stop():
                return {"cancelled": True}
            try:
                swift = ensure_swift()()
                low, _rate = librosa.load(str(vocals), sr=16000, mono=True)
                began = time.monotonic()
                result = swift.detect(low.astype(np.float32), 16000,
                                      fmin=FMIN, fmax=FMAX)
                found = note_onsets.note_starts_of(
                    result.pitch_hz, result.confidence >= 0.5,
                    float(result.timestamps[1] - result.timestamps[0])
                    if len(result.timestamps) > 1 else 0.016)
                out["swiftf0"] = dict(note_figures(found, pieces),
                                      seconds=round(time.monotonic()
                                                    - began, 1))
            except Exception as exc:  # noqa: BLE001 - one detector
                out["swiftf0"] = {"failed": f"{type(exc).__name__}: "
                                            f"{exc}"[:200]}
            out["silence"] = silence_figures(pieces, ends,
                                             silences(voice, rate))
        except Exception as exc:  # noqa: BLE001 - one round, the answer says
            return {"failed": f"{type(exc).__name__}: {exc}"[:200]}
    out["syllables"] = len(pieces)
    return out


def run(context, report, cancelled) -> str:
    from . import __version__, test_panel, work_queue
    from .front_to_back import songs_with_hand_timing
    from .jamendo_trial import own_folder
    from .separation_trial import _clear_files, local_capabilities

    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    store = work_queue.data_root(queue) / "pitch_trial"
    try:
        results = json.loads((store / RESULTS_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        results = {}
    songs = sorted(songs_with_hand_timing(context),
                   key=lambda s: hashlib.sha1(s.encode()).hexdigest())
    jobs, listed = [], []
    for song in songs:
        if len(listed) >= SAMPLE:
            break
        source = own_folder(context, queue, song)
        if source is None or not (source / "hand_original.json").exists():
            continue
        key = f"{song}|{version}"
        listed.append((song, key))
        if key in results and "failed" not in results[key]:
            continue
        folder = queue.files / "pitch" / work_queue.job_id(song)
        folder.mkdir(parents=True, exist_ok=True)
        for path in source.iterdir():
            if path.is_file():
                shutil.copy2(path, folder / path.name)
        jobs.append({"id": work_queue.job_id("e12|" + key),
                     "kind": JOB_KIND, "class": "e12:song",
                     "needs": ["ffmpeg", "demucs",
                               queue.ram_need("e12:song")],
                     "label": song[:60],
                     "payload": {"key": key, "folder": folder.relative_to(
                         queue.root).as_posix()}})
    if not listed:
        return t("front_to_back_nothing")
    steps = test_panel.Steps(report, CODE, len(jobs),
                             plan=[job["class"] for job in jobs],
                             forecast=work_queue.forecaster(queue, version))

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        result = dict(answer.get("result") or {})
        result["worker"] = answer.get("worker", "")
        results[job["payload"]["key"]] = result
        try:
            store.mkdir(parents=True, exist_ok=True)
            (store / RESULTS_FILE).write_text(json.dumps(results),
                                              encoding="utf-8")
        except OSError:
            pass
        steps.tick(kind=job.get("class"))
        report(0, f"{job.get('label', '')}  ({result['worker']})")

    handlers = {JOB_KIND: run_round}
    if jobs:
        work_queue.run_jobs(queue, jobs, version, handlers, on_answer,
                            cancelled,
                            local_accept=work_queue.accept_for(
                                local_capabilities(), handlers),
                            can=sorted(local_capabilities()), test=CODE,
                            useful=lambda answer: "pyin" in (
                                answer.get("result") or {}))
    _clear_files(queue, "pitch")
    return report_text([(song, results.get(key) or {})
                        for song, key in listed])


def _mean(rows, key) -> str:
    values = [r[key] for r in rows if r.get(key) is not None]
    return f"{100 * statistics.mean(values):.0f}%" if values else "-"


def report_text(rows: Sequence[tuple[str, dict]]) -> str:
    done = [found for _song, found in rows if "pyin" in found]
    lines = ["## " + t("pitch_trial_title"), "", t("pitch_trial_intro"), "",
             t("pitch_trial_cols"), "| --- | ---: | ---: | ---: | ---: |"]
    for detector in DETECTORS:
        figures = [found[detector] for found in done
                   if "failed" not in (found.get(detector) or {"failed": 1})]
        seconds = [f["seconds"] for f in figures if f.get("seconds")]
        took = f"{statistics.mean(seconds):.1f}" if seconds else "-"
        lines.append(f"| {detector} | {len(figures)} | {took} | "
                     f"{_mean(figures, 'hand_on_note')} | "
                     f"{_mean(figures, 'note_on_hand')} |")
    quiet = [found["silence"] for found in done if found.get("silence")]
    lines += ["", t("pitch_trial_silence").format(
        songs=len(quiet), ends=_mean(quiet, "ends_on_silence"),
        inside=_mean(quiet, "silence_inside"))]
    failed = [song for song, found in rows if "failed" in found]
    if failed:
        lines += ["", t("pitch_trial_failed").format(
            count=len(failed), songs=", ".join(failed[:5]))]
    lines += ["", t("pitch_trial_legend")]
    return "\n".join(lines)
