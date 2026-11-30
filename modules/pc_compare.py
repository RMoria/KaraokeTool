"""1.5.23 - why computers give other results (v1.0.55, B767).

The same song on the same code gives the same score on one computer,
and on another 2.4 points apart (median; 1.5.16 on v1.0.52/53). Not
chance, so something of the computer. This test sends one round to
every computer taking part (each lane: the card lane of Pav is another
way of computing than its processor lane), all on the same 45 seconds
of the same song, and keeps after every step a fingerprint of what came
out:

1. the sound, decoded and cut (ffmpeg);
2. the voice separated from it (Demucs);
3. what Whisper heard, its words and their times - as the program sets
   it up on that computer (``auto``: the card in float16, or the
   processor in int8);
4. the words laid on the voice (WhisperX);
5. Whisper once more on the processor in float32 - the plain way of
   computing, to see whether the int8 or float16 of step 3 is what makes
   computers differ.

Beside it what the computer is: processor and its instruction sets,
cores, memory, card, the compute type and threads Whisper takes, and
the versions of everything that computes. The report puts the computers
side by side per step - the same letter is the same result - so the
first step where they part, and what the ones that agree have in
common, can be read off.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import platform
import tempfile
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "1.5.23"
JOB_KIND = "pc_compare_round"
#: The piece of the song every computer works on.
CLIP_START_S = 30.0
CLIP_S = 45.0
#: The steps, in order (their names in the report).
STEPS = ("sound", "voice", "voice_again", "heard", "aligned",
         "heard_f32", "voice_seed1", "heard_seed1")
#: The packages whose versions are compared.
PACKAGES = ("ctranslate2", "faster-whisper", "torch", "torchaudio",
            "numpy", "librosa", "soundfile", "whisperx", "demucs",
            "scipy", "onnxruntime")


# -- on the computer ---------------------------------------------------------

def _versions() -> dict[str, str]:
    from importlib.metadata import PackageNotFoundError, version

    out = {}
    for name in PACKAGES:
        try:
            out[name] = version(name)
        except PackageNotFoundError:
            out[name] = "-"
    return out


def _cpu_flags() -> str:
    """The instruction sets that decide which kernels compute (AVX2,
    AVX-512, VNNI): from ctranslate2's own view where it has one."""
    found = []
    try:
        import ctranslate2

        found.append("ct2:" + ",".join(sorted(
            ctranslate2.get_supported_compute_types("cpu"))))
    except Exception:  # noqa: BLE001 - not there
        pass
    try:
        import numpy

        config = numpy.show_config(mode="dicts")
        simd = (config or {}).get("SIMD Extensions") or {}
        found.append("numpy:" + ",".join(simd.get("found") or []))
    except Exception:  # noqa: BLE001 - an older numpy
        pass
    return "; ".join(found) or "-"


def environment() -> dict:
    from . import diagnose, measure_pool
    from . import whisper as whisper_module
    from .config import WhisperSettings

    card = "-"
    try:
        import torch

        if torch.cuda.is_available():
            card = torch.cuda.get_device_name(0)
    except Exception:  # noqa: BLE001 - no card, no torch
        pass
    try:
        device, compute = whisper_module._resolve_device(WhisperSettings())
    except Exception:  # noqa: BLE001 - said as unknown
        device, compute = "-", "-"
    return {"processor": os.environ.get("PROCESSOR_IDENTIFIER")
            or platform.processor() or "-",
            "flags": _cpu_flags(), "cores": os.cpu_count() or 0,
            "memory": diagnose._memory(), "card": card,
            "whisper": f"{device}/{compute}",
            "threads": measure_pool.threads_per_lane(),
            "lane": os.environ.get("KT_WHISPER_DEVICE", "-"),
            "os": platform.platform(),
            "python": platform.python_version(),
            "versions": _versions()}


def _audio_print(path: Path) -> dict:
    import numpy as np
    import soundfile

    data, rate = soundfile.read(str(path), dtype="float32", always_2d=True)
    rounded = np.round(data * 32767.0).astype(np.int32)
    return {"hash": hashlib.sha1(rounded.tobytes()).hexdigest()[:12],
            "rate": int(rate), "frames": int(len(data)),
            "rms": round(float(np.sqrt(np.mean(data.astype(np.float64)
                                               ** 2))), 6)}


def _words_print(segments) -> dict:
    words = [(str(w.text).strip().lower(), round(float(w.start), 2),
              round(float(w.end), 2))
             for segment in segments for w in segment.words]
    text = "|".join(f"{w}@{a:.2f}-{b:.2f}" for w, a, b in words)
    return {"hash": hashlib.sha1(text.encode("utf-8")).hexdigest()[:12],
            "text_hash": hashlib.sha1("|".join(
                w for w, _a, _b in words).encode("utf-8")).hexdigest()[:12],
            "count": len(words),
            # the words themselves stay on the computer; their times and
            # a hash of each word are enough to compare
            "times": [[hashlib.sha1(w.encode("utf-8")).hexdigest()[:6], a]
                      for w, a, _b in words]}


def run_round(job: dict, queue, stop) -> dict:
    """Every step on this computer, with its fingerprint."""
    from dataclasses import replace

    from . import ffmpeg, proc, separation, whisper, word_alignment
    from .config import WhisperSettings
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    out: dict = {"environment": environment(), "steps": {}}
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            tempfile.TemporaryDirectory(prefix="kt_pc_",
                                        ignore_cleanup_errors=True) as work:
        work = Path(work)
        source = next(iter(sorted(Path(folder).glob("original.*"))), None)
        if source is None:
            return {"failed": t("pc_compare_no_song")}
        clip = work / "clip.wav"
        proc.run([ffmpeg._tool("ffmpeg"), "-y", "-v", "error",
                  "-ss", str(CLIP_START_S), "-t", str(CLIP_S),
                  "-i", str(source), "-ar", "44100", "-ac", "2",
                  str(clip)], check=True, timeout=300)
        out["steps"]["sound"] = _audio_print(clip)
        if stop():
            return {"cancelled": True}
        stems = separation.separate(clip, work / "demucs")
        voice = stems["vocals"]
        out["steps"]["voice"] = _audio_print(voice)
        # v1.0.56: once more with the same chance - the same on one
        # computer? - and with another chance, to see how much of what
        # Whisper hears hangs on Demucs' chance alone
        again = separation.separate(clip, work / "demucs2")
        out["steps"]["voice_again"] = _audio_print(again["vocals"])
        other = separation.separate(clip, work / "demucs3", seed=1)
        out["steps"]["voice_seed1"] = _audio_print(other["vocals"])
        language = payload.get("language") or "en"
        settings = replace(WhisperSettings(), language=language)
        heard = whisper.transcribe(voice, settings, work / "w1",
                                   language_override=language)
        out["steps"]["heard"] = _words_print(heard)
        if word_alignment.is_available():
            laid = word_alignment.refine(voice, heard, language)
            out["steps"]["aligned"] = _words_print(laid)
        if stop():
            return {"cancelled": True}
        plain = replace(settings, device="cpu", compute_type="float32")
        whisper._MODEL_CACHE.clear()        # the first model's memory back
        heard32 = whisper.transcribe(voice, plain, work / "w2",
                                     language_override=language)
        out["steps"]["heard_f32"] = _words_print(heard32)
        heard1 = whisper.transcribe(other["vocals"], settings, work / "w3",
                                    language_override=language)
        out["steps"]["heard_seed1"] = _words_print(heard1)
    out["seconds"] = round(time.monotonic() - began, 1)
    return out


# -- on the laptop -------------------------------------------------------------

def _song(context) -> dict | None:
    """The song every computer gets: the first Jamendo song of 1.5.16."""
    from . import jamendo_trial, work_queue

    queue = work_queue.queue_for(context)
    try:
        songs = jamendo_trial.prepare(queue)
    except Exception:  # noqa: BLE001 - said in the report
        logger.exception(t("pc_compare_no_song"))
        return None
    if not songs:
        return None
    song = sorted(songs, key=lambda s: s["name"])[0]
    folder = jamendo_trial.data_dir(queue) / song["folder"]
    return {"name": song["name"], "language": song.get("language") or "en",
            "folder": Path("..").joinpath(folder.relative_to(
                queue.root.parent)).as_posix()}


def run(context, report, cancelled) -> str:
    from . import __version__, work_queue
    from .separation_trial import local_capabilities

    queue = work_queue.queue_for(context)
    song = _song(context)
    if song is None:
        return t("pc_compare_no_song")
    me = work_queue.own_worker()
    # v1.0.113 (4 November: rounds for BarWin10-extra1/2 and Pav-extra1-4
    # waited for good) - an extra lane takes light rounds only
    from . import extra_lanes

    lanes = sorted({str(status.get("worker")) for status in
                    queue.active_workers() if status.get("worker")
                    and not extra_lanes.is_extra(
                        str(status["worker"]).rsplit("-", 1)[-1])} | {me})
    stamp = time.strftime("%Y%m%d%H%M%S")
    jobs = [{"id": work_queue.job_id(f"pc|{lane}|{stamp}"),
             "kind": JOB_KIND, "class": JOB_KIND, "for": lane,
             "needs": ["ffmpeg", "demucs", "whisper"],
             "label": t("pc_compare_label").format(lane=lane),
             "payload": {"folder": song["folder"],
                         "language": song["language"]}}
            for lane in lanes]
    answers: dict[str, dict] = {}
    total = len(jobs)

    def on_answer(answer: dict) -> None:
        job = answer.get("job") or {}
        answers[str(job.get("for") or answer.get("worker"))] = dict(
            answer.get("result") or {}, worker=answer.get("worker", ""))
        report(0, t("pc_compare_progress").format(done=len(answers),
                                                  total=total))

    handlers = {JOB_KIND: run_round}
    work_queue.run_jobs(queue, jobs, __version__, handlers, on_answer,
                        cancelled,
                        local_accept=work_queue.accept_for(
                            local_capabilities(), handlers),
                        can=sorted(local_capabilities()), test=CODE)
    try:
        folder = work_queue.data_root(queue) / "pc_compare"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{stamp}.json").write_text(json.dumps(answers, indent=1),
                                              encoding="utf-8")
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)
    return report_text(answers, song["name"])


def _letters(values: list) -> list[str]:
    seen: dict = {}
    out = []
    for value in values:
        if value is None:
            out.append("-")
            continue
        seen.setdefault(value, "ABCDEFGHIJKLMNOP"[len(seen) % 16])
        out.append(seen[value])
    return out


def word_shift(a: dict | None, b: dict | None) -> str:
    """How far the words of two runs lie apart: the share of the same
    words (by hash, in order) and their median time difference."""
    import difflib
    import statistics

    if not a or not b:
        return "-"
    left, right = a.get("times") or [], b.get("times") or []
    matcher = difflib.SequenceMatcher(None, [w for w, _t in left],
                                      [w for w, _t in right], autojunk=False)
    pairs = [(left[block.a + n][1], right[block.b + n][1])
             for block in matcher.get_matching_blocks()
             for n in range(block.size)]
    if not pairs:
        return "0%"
    same = 100.0 * len(pairs) / max(len(left), len(right), 1)
    shift = statistics.median(abs(x - y) for x, y in pairs)
    return f"{same:.0f}% / {shift:.2f} s"


def report_text(answers: dict, song: str) -> str:
    lanes = sorted(answers)
    lines = ["## " + t("pc_compare_title"), "",
             t("pc_compare_intro").format(song=song, lanes=len(lanes),
                                          seconds=int(CLIP_S)), ""]
    if not lanes:
        return "\n".join(lines + [t("pc_compare_none")])
    lines += ["| " + t("pc_compare_step") + " | " + " | ".join(lanes) + " |",
              "| --- |" + " :---: |" * len(lanes)]
    for step in STEPS:
        values = [((answers[lane].get("steps") or {}).get(step) or {})
                  .get("hash") for lane in lanes]
        label = t(f"pc_compare_step_{step}")
        lines.append(f"| {label} | "
                     + " | ".join(_letters(values)) + " |")
    lines += ["", "### " + t("pc_compare_words"), "",
              t("pc_compare_words_intro"), ""]
    reference = lanes[0]
    for step in ("heard", "aligned", "heard_f32"):
        row = [word_shift((answers[reference].get("steps") or {}).get(step),
                          (answers[lane].get("steps") or {}).get(step))
               for lane in lanes]
        label = t(f"pc_compare_step_{step}")
        lines.append(f"- {label}: "
                     + "; ".join(f"{lane} {value}"
                                 for lane, value in zip(lanes, row)))
    lines += ["", "### " + t("pc_compare_own"), "", t("pc_compare_own_intro"),
              "", "| | " + " | ".join(lanes) + " |",
              "| --- |" + " :---: |" * len(lanes)]

    def steps_of(lane):
        return answers[lane].get("steps") or {}

    same = ["=" if (steps_of(lane).get("voice") or {}).get("hash") and
            (steps_of(lane).get("voice") or {}).get("hash") ==
            (steps_of(lane).get("voice_again") or {}).get("hash") else "≠"
            for lane in lanes]
    lines.append(f"| {t('pc_compare_own_again')} | " + " | ".join(same)
                 + " |")
    for other, key in (("heard_seed1", "pc_compare_own_seed"),
                       ("heard_f32", "pc_compare_own_f32")):
        row = [word_shift(steps_of(lane).get("heard"),
                          steps_of(lane).get(other)) for lane in lanes]
        lines.append(f"| {t(key)} | " + " | ".join(row) + " |")
    lines += ["", "### " + t("pc_compare_machines"), "",
              "| | " + " | ".join(lanes) + " |",
              "| --- |" + " --- |" * len(lanes)]
    environments = [answers[lane].get("environment") or {} for lane in lanes]
    for key in ("processor", "flags", "cores", "memory", "card", "whisper",
                "threads", "lane", "os", "python"):
        lines.append(f"| {key} | " + " | ".join(
            str(env.get(key, "-")).replace("|", "/") for env in environments)
            + " |")
    for name in PACKAGES:
        values = [(env.get("versions") or {}).get(name, "-")
                  for env in environments]
        if len(set(values)) > 1:
            lines.append(f"| {name} | " + " | ".join(values) + " |")
    lines += ["", t("pc_compare_legend")]
    failed = [lane for lane in lanes if answers[lane].get("failed")]
    if failed:
        lines += ["", t("pc_compare_failed").format(lanes=", ".join(failed))]
    return "\n".join(lines)
