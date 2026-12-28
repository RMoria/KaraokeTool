"""v1.0.295: E.27 - newer ways to take the voice out, on the processor.

The owner, 17 December ("Maak tests voor alle nieuwe dingen"): Roformer
on the processor was too slow (E.17 on the Dell: no result in three
hours), so the listening uses Demucs. Two newer ways that may be fast
enough on a processor, against the program's Demucs, on carnival songs
C.19 heard well (:func:`modules.dutch_listeners.carnival_songs`):

* ``demucs`` - the program's own (``separation.Way()``, PyTorch);
* ``demucs_onnx`` - Demucs ``htdemucs_ft`` (vocals) as ONNX
  (``StemSplitio/htdemucs-ft-vocals-onnx``, MIT), with onnxruntime and
  without PyTorch: 7.8 s pieces laid over each other;
* ``mini_roformer`` - ``HiDolen/Mini-BS-RoFormer-V2-46.8M``, a small
  Roformer (four parts; the music is the other three together). It runs
  its own code through Transformers (``trust_remote_code``), beside the
  program (:mod:`modules.side_install`). Its licence is non-commercial.

Measured per way: the seconds, the words Whisper (small) still hears in
the music (fewer is cleaner, as C.19K), and how much of the lyrics
Whisper (small) hears in the voice (more is a better voice). Roformer's
clean music (C.19K) is shown beside it where C.19K did the same song.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Sequence

from . import proc
from .translations import t
from . import temp_tidy

CODE = "E.27"
JOB_KIND = "separation_new"
PART = "e27"
RESULTS_FILE = "e27.json"
WAYS = ("demucs", "demucs_onnx", "mini_roformer")
SONGS = 8
ONNX_REPO = "StemSplitio/htdemucs-ft-vocals-onnx"
ONNX_FILE = "htdemucs_ft_vocals.onnx"
#: The model's piece: 343980 samples (7.8 s at 44.1 kHz), stems in the
#: order drums, bass, other, vocals.
SEGMENT = 343980
RATE = 44100
VOCALS = 3
ROFORMER_REPO = "HiDolen/Mini-BS-RoFormer-V2-46.8M"
ROUND_TIMEOUT_S = 4 * 3600


# ---------------------------------------------------------------- ONNX

def weights(length: int):
    """A triangle over a piece: the pieces fade into each other."""
    import numpy as np

    half = np.arange(1, length // 2 + 1, dtype=np.float32)
    ramp = np.concatenate([half, half[::-1][: length - len(half)]])
    return ramp / ramp.max()


def onnx_vocals(mix, run_piece):
    """The voice of ``mix`` (2 x n, float32): ``run_piece`` (one piece of
    :data:`SEGMENT` in, the four stems out) over pieces a quarter apart
    laid over each other; normalised like Demucs."""
    import numpy as np

    mono = mix.mean(axis=0)
    mean, std = float(mono.mean()), float(mono.std()) or 1.0
    mix = (mix - mean) / std
    total = mix.shape[1]
    stride = SEGMENT * 3 // 4
    out = np.zeros_like(mix)
    weight = np.zeros(total, dtype=np.float32)
    ramp = weights(SEGMENT)
    start = 0
    while True:
        piece = mix[:, start:start + SEGMENT]
        size = piece.shape[1]
        if size < SEGMENT:
            piece = np.pad(piece, ((0, 0), (0, SEGMENT - size)))
        stems = run_piece(piece[None].astype(np.float32))
        out[:, start:start + size] += stems[0, VOCALS, :, :size] * \
            ramp[:size]
        weight[start:start + size] += ramp[:size]
        if start + SEGMENT >= total:
            break
        start += stride
    return out / np.maximum(weight, 1e-6) * std + mean


def separate_onnx(audio: Path, folder: Path) -> dict:
    """``{"vocals", "instrumental"}`` with the ONNX model."""
    import onnxruntime
    import soundfile as sf
    from huggingface_hub import hf_hub_download

    folder.mkdir(parents=True, exist_ok=True)
    model = hf_hub_download(ONNX_REPO, ONNX_FILE)
    session = onnxruntime.InferenceSession(
        model, providers=["CPUExecutionProvider"])
    wave, rate = sf.read(str(audio), dtype="float32", always_2d=True)
    if rate != RATE:
        import librosa

        wave = librosa.resample(wave.T, orig_sr=rate, target_sr=RATE).T
    mix = mix_raw(wave)
    vocals = onnx_vocals(mix, lambda piece: session.run(
        None, {"mix": piece})[0])
    paths = {"vocals": folder / "vocals.wav",
             "instrumental": folder / "instrumental.wav"}
    sf.write(str(paths["vocals"]), vocals.T, RATE)
    sf.write(str(paths["instrumental"]), (mix - vocals).T, RATE)
    return paths


def mix_raw(wave):
    import numpy as np

    return np.ascontiguousarray(wave.T[:2] if wave.shape[1] >= 2
                                else np.repeat(wave.T, 2, axis=0))


# ---------------------------------------------------------------- Roformer

ROFORMER_RUNNER = r'''
def main():
    repo, audio, folder, out = sys.argv[2:6]
    began = time.monotonic()
    try:
        import librosa
        import numpy as np
        import soundfile as sf
        import torch
        from transformers import AutoModel
        torch.set_num_threads(max(1, (os.cpu_count() or 2) - 1))
        model = AutoModel.from_pretrained(repo, trust_remote_code=True)
        model.eval()
        wave, _ = librosa.load(audio, sr=44100, mono=False)
        if wave.ndim == 1:
            wave = np.stack([wave, wave])
        with torch.no_grad():
            result = model.separate(wave, batch_size=1, verbose=False)
        stems = [np.asarray(result[i].cpu().numpy() if hasattr(
            result[i], "cpu") else result[i]) for i in range(4)]
        vocals = stems[3]
        music = stems[0] + stems[1] + stems[2]
        os.makedirs(folder, exist_ok=True)
        sf.write(os.path.join(folder, "vocals.wav"), vocals.T, 44100)
        sf.write(os.path.join(folder, "instrumental.wav"), music.T, 44100)
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}"[-300:], file=sys.stderr)
        return 2
    with open(out, "w", encoding="utf-8") as handle:
        json.dump({"seconds": round(time.monotonic() - began, 1),
                   "peak_mb": peak_mb()}, handle)
    return 0

sys.exit(main())
'''


def separate_roformer(audio: Path, folder: Path, work: Path) -> dict:
    from . import side_install
    from .dutch_listeners import HF_FOLDER, hf_installed

    installed = hf_installed()
    found = side_install.run_runner(
        HF_FOLDER, ROFORMER_RUNNER, installed["deps"],
        [ROFORMER_REPO, audio, folder], Path(work) / "roformer.json",
        ROUND_TIMEOUT_S)
    if "failed" in found:
        return found
    found.update({"vocals": folder / "vocals.wav",
                  "instrumental": folder / "instrumental.wav"})
    return found


# ---------------------------------------------------------------- rounds

def voice_heard(voice: Path, work: Path, lyric_file: Path) -> dict:
    """What Whisper (small) hears of the lyrics in a voice."""
    from . import whisper
    from .config import WhisperSettings
    from .murmel_trial import heard_words, lyric_words, measure

    segments = whisper.transcribe(Path(voice), WhisperSettings(
        model="small", language="nl"), Path(work))
    heard = [{"word": w.text, "start": w.start}
             for segment in segments for w in segment.words]
    truth = [{"word": word, "start": None} for word in lyric_words(
        lyric_file.read_text(encoding="utf-8"))]
    found = measure(truth, heard_words(heard))
    return {"voice_wer": found["wer"], "voice_matched": found["matched"]}


def run_round(job: dict, queue, stop) -> dict:

    from . import ffmpeg, separation
    from .karaoke_better import words_heard
    from .local_copy import fetched

    payload = job["payload"]
    way = payload["way"]
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            temp_tidy.work_dir("kt_e27_") as work:
        folder, work = Path(folder), Path(work)
        original = next(iter(sorted(folder.glob("original.*"))), None)
        if original is None:
            return {"failed": t("e9_no_original")}
        try:
            audio = ffmpeg.convert_to_wav(original, work / "original.wav")
            began = time.monotonic()
            found: dict = {}
            if way == "demucs":
                stems = separation.separate_way(audio, work / "out",
                                                separation.Way())
            elif way == "demucs_onnx":
                stems = separate_onnx(audio, work / "out")
            else:
                found = separate_roformer(audio, work / "out", work)
                if "failed" in found:
                    return found
                stems = found
            result = {"seconds": round(time.monotonic() - began, 1)}
            if found.get("peak_mb"):
                result["peak_mb"] = found["peak_mb"]
            if stop is not None and stop():
                return {"cancelled": True}
            result["music_words"] = words_heard(Path(stems["instrumental"]),
                                                work / "wm")
            result.update(voice_heard(Path(stems["vocals"]), work / "wv",
                                      folder / "lyrics.txt"))
        except Exception as exc:  # noqa: BLE001 - one round, the answer says
            return {"failed": f"{type(exc).__name__}: {exc}"[:200]}
    return result


# ---------------------------------------------------------------- the test

def run(context, report, cancelled) -> str:
    from . import __version__, karaoke_better, test_panel, work_queue
    from .dutch_listeners import carnival_songs
    from .separation_trial import _clear_files, local_capabilities

    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    store = work_queue.data_root(queue) / PART
    try:
        results = json.loads((store / RESULTS_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        results = {}
    jobs, listed = [], []
    for mp3, lyric in carnival_songs(context, SONGS):
        place = queue.files / PART / work_queue.job_id(mp3.name)
        place.mkdir(parents=True, exist_ok=True)
        target = place / f"original{mp3.suffix.lower()}"
        if not target.exists():
            import shutil

            shutil.copy2(mp3, target)
        (place / "lyrics.txt").write_text(" ".join(lyric), encoding="utf-8")
        for way in WAYS:
            key = f"{mp3.stem}|{way}|{version}"
            listed.append((mp3.stem, way, key))
            if key in results and "failed" not in results[key]:
                continue
            jobs.append({
                "id": work_queue.job_id("e27|" + key),
                "kind": JOB_KIND, "class": f"e27:{way}",
                "needs": ["ffmpeg", "whisper"] + (
                    ["demucs"] if way == "demucs" else []) + [
                    proc.at_least(queue.ram_need(f"e27:{way}"))],
                "label": f"{mp3.stem} ({way})"[:70],
                "payload": {"key": key, "way": way,
                            "folder": place.relative_to(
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
                            # v1.0.298: one way failing never stops the rest
                            try_first=False,
                            useful=lambda answer: "music_words" in (
                                answer.get("result") or {}))
    _clear_files(queue, PART)
    clean = karaoke_better.load_state(context)
    return report_text([(song, way, results.get(key) or {})
                        for song, way, key in listed], clean)


def roformer_clean(state: dict, song: str) -> int | None:
    """The words Whisper heard in Roformer's clean music for this song
    (C.19K), if it did the song."""
    for key, done in (state or {}).items():
        if Path(str(key)).stem == song and isinstance(done, dict):
            words = (done.get("words") or {}).get("roformer")
            if isinstance(words, int):
                return words
    return None


def totals(rows: Sequence[tuple[str, str, dict]]) -> list[dict]:
    from .aligners import _mean

    out: dict[str, dict] = {}
    for _song, way, found in rows:
        entry = out.setdefault(way, {"way": way, "songs": 0, "failed": 0,
                                     "_rows": []})
        if "music_words" in found:
            entry["songs"] += 1
            entry["_rows"].append(found)
        elif found:
            entry["failed"] += 1
            entry.setdefault("why", str(found.get("failed", "")))
    for entry in out.values():
        rows_of = entry.pop("_rows")
        entry.update({key: _mean(r.get(key) for r in rows_of)
                      for key in ("seconds", "music_words", "voice_wer",
                                  "voice_matched")})
        entry["peak_mb"] = max((r.get("peak_mb") or 0 for r in rows_of),
                               default=0) or None
    return [out[way] for way in WAYS if way in out]


def report_text(rows: Sequence[tuple[str, str, dict]], clean: dict) -> str:
    from .aligners import _cell, _mean

    out = ["## " + t("e27_title"), "", t("e27_intro"), "", t("e27_cols"),
           "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for entry in totals(rows):
        why = entry.get("why", "")[:80] if entry["failed"] else ""
        out.append(f"| {entry['way']} | {entry['songs']} "
                   f"| {_cell(entry['seconds'])} "
                   f"| {_cell(entry['music_words'])} "
                   f"| {_cell(entry['voice_wer'])} "
                   f"| {_cell(entry['voice_matched'])} "
                   f"| {_cell(entry['peak_mb'])} | {why} |")
    songs = sorted({song for song, _way, _found in rows})
    known = [roformer_clean(clean, song) for song in songs]
    known = [n for n in known if n is not None]
    if known:
        out += ["", t("e27_roformer").format(songs=len(known),
                                             words=_mean(known))]
    return "\n".join(out)
