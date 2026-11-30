"""E.8: the voice as the original minus the karaoke version (v1.0.92).

Where a song has its original and its karaoke version made from the same
recording (the owner's own songs: ``original`` and ``karaoke`` in the
project), what the original has more than the karaoke is the voice. That
is a separation of another kind than Demucs or a Roformer: no model
guesses which sound is a voice; the two recordings say it.

The karaoke is laid on the original (the lag of their onset envelopes,
then refined on the samples), its level per frequency is fitted on the
quiet share of the frames (where the voice adds least), and the
karaoke's spectrum is taken off the original's with a soft mask, the
original's phase kept. The experiment holds Whisper on this voice
against Whisper on the Demucs voice: how many of the lyrics' words it
heard, in order - the measure C.8 uses.
"""
from __future__ import annotations

import difflib
import json
import logging
import re
import shutil
import time
from pathlib import Path
from typing import Sequence

import numpy as np

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.8"
JOB_KIND = "difference_round"
N_FFT = 2048
HOP = 512
#: The lag between the two recordings is looked for within this reach.
MAX_LAG_S = 30.0
#: The share of the frames (quietest ratio first) the level is fitted on.
FIT_PERCENTILE = 25.0
RESULTS_FILE = "e8.json"


# ---------------------------------------------------------------------------
# The voice by difference
# ---------------------------------------------------------------------------

def _mono(data: np.ndarray) -> np.ndarray:
    return data.mean(axis=1) if data.ndim == 2 else data


def find_lag(original: np.ndarray, karaoke: np.ndarray, rate: int,
             max_lag_s: float = MAX_LAG_S) -> float:
    """Seconds the karaoke runs behind the original (positive: the same
    moment comes later in the karaoke)."""
    import librosa

    a = librosa.onset.onset_strength(y=original, sr=rate, hop_length=HOP)
    b = librosa.onset.onset_strength(y=karaoke, sr=rate, hop_length=HOP)
    a = (a - a.mean()) / (a.std() + 1e-9)
    b = (b - b.mean()) / (b.std() + 1e-9)
    size = 1 << int(np.ceil(np.log2(len(a) + len(b))))
    corr = np.fft.irfft(np.fft.rfft(b, size) * np.conj(np.fft.rfft(a, size)),
                        size)
    reach = int(max_lag_s * rate / HOP)
    lags = np.concatenate([np.arange(0, reach + 1), np.arange(-reach, 0)])
    values = np.concatenate([corr[:reach + 1], corr[-reach:]])
    coarse = int(lags[int(np.argmax(values))]) * HOP
    # refine on the samples, within one hop, on a stretch of the middle
    middle = len(original) // 2
    width = min(rate * 20, len(original) // 4)
    piece = original[middle - width // 2:middle + width // 2]
    best_lag = coarse
    for low, high, step in ((coarse - HOP, coarse + HOP, 8), (-8, 8, 1)):
        if step == 1:
            low, high = best_lag + low, best_lag + high
        best = -np.inf
        for lag in range(low, high + 1, step):
            start = middle - width // 2 + lag
            if start < 0 or start + len(piece) > len(karaoke):
                continue
            other = karaoke[start:start + len(piece)]
            score = float(np.dot(piece, other) / (
                np.linalg.norm(piece) * np.linalg.norm(other) + 1e-9))
            if score > best:
                best, best_lag = score, lag
    return best_lag / rate


def shifted(karaoke: np.ndarray, lag_s: float, rate: int,
            length: int) -> np.ndarray:
    """The karaoke on the original's clock, as long as the original."""
    lag = int(round(lag_s * rate))
    out = np.zeros(length, dtype=np.float32)
    if lag >= 0:
        part = karaoke[lag:lag + length]
        out[:len(part)] = part
    else:
        part = karaoke[:max(0, length + lag)]
        out[-lag:-lag + len(part)] = part
    return out


def voice_by_difference(original: np.ndarray, karaoke: np.ndarray
                        ) -> tuple[np.ndarray, dict]:
    """The voice: the original's spectrum less the karaoke's (fitted per
    frequency), as a soft mask on the original. Both on one clock and one
    rate already. Returns the voice and figures about it."""
    import librosa

    o = librosa.stft(original, n_fft=N_FFT, hop_length=HOP)
    k = librosa.stft(karaoke, n_fft=N_FFT, hop_length=HOP)
    frames = min(o.shape[1], k.shape[1])
    o, k = o[:, :frames], k[:, :frames]
    om, km = np.abs(o), np.abs(k)
    loud = km > (np.percentile(km, 50) + 1e-9)
    ratio = np.where(loud, om / (km + 1e-9), np.nan)
    # v1.0.110: a frequency where the karaoke is never loud has nothing
    # to fit - it gets 1.0 below; numpy's warning about it is no news
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        gain = np.nanpercentile(ratio, FIT_PERCENTILE, axis=1)
    gain = np.nan_to_num(gain, nan=1.0)[:, None]
    voice = np.maximum(om - gain * km, 0.0)
    mask = voice / (om + 1e-9)
    out = librosa.istft(mask * o, hop_length=HOP, length=len(original))
    kept = float(np.sum(out ** 2) / (np.sum(original ** 2) + 1e-12))
    return out.astype(np.float32), {
        "kept_db": round(float(10.0 * np.log10(kept + 1e-12)), 1),
        "gain": round(float(np.median(gain)), 3)}


def make_voice(original: Path, karaoke: Path, target: Path,
               work: Path) -> dict:
    """The voice of ``original`` by difference with ``karaoke``, written
    to ``target`` (wav); figures about it."""
    import librosa

    from . import audio, ffmpeg

    work.mkdir(parents=True, exist_ok=True)
    a, rate = audio.load_audio(ffmpeg.convert_to_wav(original,
                                                     work / "o.wav"))
    b, rate_b = audio.load_audio(ffmpeg.convert_to_wav(karaoke,
                                                       work / "k.wav"))
    a, b = _mono(a), _mono(b)
    if rate_b != rate:
        b = librosa.resample(b, orig_sr=rate_b, target_sr=rate)
    lag = find_lag(a, b, rate)
    voice, figures = voice_by_difference(a, shifted(b, lag, rate, len(a)))
    audio.save_wav(target, voice[:, None], rate)
    figures["lag_s"] = round(lag, 3)
    return figures


# ---------------------------------------------------------------------------
# What was heard
# ---------------------------------------------------------------------------

def _plain(text: str) -> list[str]:
    return [w for w in re.sub(r"[^\w' ]+", " ", str(text).lower()
                              .replace("’", "'")).split() if w]


def heard_share(lyrics: Sequence[str], heard: Sequence[str]) -> float | None:
    """The share (0-100) of the lyrics' words heard, in order."""
    words = [w for line in lyrics for w in _plain(line)]
    if not words:
        return None
    got = [w for word in heard for w in _plain(word)]
    matcher = difflib.SequenceMatcher(None, words, got, autojunk=False)
    same = sum(block.size for block in matcher.get_matching_blocks())
    return round(100.0 * same / len(words), 1)


def _heard(voice: Path, language: str, work: Path, stop) -> list[str]:
    from . import whisper
    from .config import WhisperSettings

    segments = whisper.transcribe(
        voice, WhisperSettings(), work, language_override=language or None,
        cancelled=stop)
    return [word.text for segment in segments for word in segment.words]


# ---------------------------------------------------------------------------
# The round and the experiment
# ---------------------------------------------------------------------------

def run_round(job: dict, queue, stop) -> dict:
    """One song: its voice by difference and by Demucs, each heard."""
    import tempfile

    from . import ffmpeg, separation, whisper
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            tempfile.TemporaryDirectory(prefix="kt_diff_",
                                        ignore_cleanup_errors=True) as work:
        folder, work = Path(folder), Path(work)
        original = next(iter(sorted(folder.glob("original.*"))), None)
        karaoke = next(iter(sorted(folder.glob("karaoke.*"))), None)
        if original is None or karaoke is None:
            return {"failed": t("e8_no_pair")}
        lyrics = (folder / "lyrics.txt").read_text(
            encoding="utf-8").splitlines()
        language = str(payload.get("language") or "")
        try:
            figures = make_voice(original, karaoke, work / "difference.wav",
                                 work / "convert")
            if stop is not None and stop():
                return {"cancelled": True}
            stems = separation.separate_way(
                ffmpeg.convert_to_wav(original, work / "original.wav"),
                work / "demucs", separation.Way())
            out = {}
            for name, voice in (("difference", work / "difference.wav"),
                                ("demucs", Path(stems["vocals"]))):
                heard = _heard(voice, language, work / name, stop)
                out[name] = {"heard": heard_share(lyrics, heard),
                             "words": len(heard)}
        except whisper.CancelledError:
            return {"cancelled": True}
        except Exception as exc:  # noqa: BLE001 - one song, the answer says
            return {"failed": f"{type(exc).__name__}: {exc}"[:200]}
    out.update(figures)
    out["seconds"] = round(time.monotonic() - began, 1)
    return out


def own_pairs(context) -> list[tuple[str, Path, Path, Path, str]]:
    """``(song, original, karaoke, lyrics, language)`` of every project
    that has all three."""
    from . import filesystem, pipeline, song_text
    from .test_panel import _projects

    out = []
    for song in _projects(context):
        project = pipeline.context_for_project(pipeline.read_only(context),
                                               song)
        folder = project.paths.input_dir
        original = filesystem.find_audio_file(folder, pipeline.TRACK_ORIGINAL)
        karaoke = filesystem.find_audio_file(folder, pipeline.TRACK_KARAOKE)
        lyrics = folder / song_text.LYRICS_FILENAME
        if original and karaoke and lyrics.exists():
            language = str(project.store.get_meta("language_choice") or "")
            out.append((song, original, karaoke, lyrics, language))
    return out


def run(context, report, cancelled) -> str:
    from . import __version__, test_panel, work_queue
    from .separation_trial import _clear_files, local_capabilities

    pairs = own_pairs(context)
    if not pairs:
        return t("e8_none")
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    store = work_queue.data_root(queue) / "difference"
    try:
        results = json.loads((store / RESULTS_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        results = {}
    jobs, listed = [], []
    for song, original, karaoke, lyrics, language in pairs:
        key = f"{song}|{version}"
        listed.append((song, key))
        if key in results and "failed" not in results[key]:
            continue
        folder = queue.files / "diff" / work_queue.job_id(song)
        folder.mkdir(parents=True, exist_ok=True)
        for source, name in ((original, "original"), (karaoke, "karaoke")):
            target = folder / (name + source.suffix.lower())
            if not target.exists() or \
                    target.stat().st_size != source.stat().st_size:
                shutil.copy2(source, target)
        shutil.copy2(lyrics, folder / "lyrics.txt")
        jobs.append({"id": work_queue.job_id("e8|" + key),
                     "kind": JOB_KIND, "class": "alone:diff",
                     "needs": ["ffmpeg", "demucs", "whisper",
                               queue.ram_need("alone:diff")],
                     "label": song,
                     "payload": {"key": key, "language": language,
                                 "folder": folder.relative_to(
                                     queue.root).as_posix()}})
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

    handlers = {JOB_KIND: run_round}
    if jobs:
        work_queue.run_jobs(queue, jobs, version, handlers, on_answer,
                            cancelled,
                            local_accept=work_queue.accept_for(
                                local_capabilities(), handlers),
                            can=sorted(local_capabilities()), test=CODE,
                            useful=lambda answer: "difference" in (
                                answer.get("result") or {}))
    _clear_files(queue, "diff")
    return report_text([(song, results.get(key) or {})
                        for song, key in listed])


def report_text(rows: Sequence[tuple[str, dict]]) -> str:
    out = ["## " + t("e8_title"), "", t("e8_intro"), "", t("e8_cols"),
           "| --- | ---: | ---: | ---: | ---: | --- |"]
    both = []
    for song, found in rows:
        if "difference" not in found:
            out.append(f"| {song[:50]} | - | - | - | - "
                       f"| {found.get('failed', t('vo_no_round'))} |")
            continue
        diff = found["difference"].get("heard")
        demucs = found["demucs"].get("heard")
        out.append(f"| {song[:50]} | {found.get('lag_s', '-')} "
                   f"| {found.get('kept_db', '-')} | {demucs} | {diff} | |")
        if isinstance(diff, (int, float)) and \
                isinstance(demucs, (int, float)):
            both.append((demucs, diff))
    if both:
        out += ["", t("e8_total").format(
            songs=len(both),
            demucs=round(sum(a for a, _b in both) / len(both), 1),
            difference=round(sum(b for _a, b in both) / len(both), 1),
            better=sum(1 for a, b in both if b > a))]
    out += ["", t("e8_legend")]
    return "\n".join(out)
