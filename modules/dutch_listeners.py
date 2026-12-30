"""v1.0.295: E.25 - new Dutch listeners against Whisper and murmel.

The owner, 17 December, after the update check ("Maak tests voor alle
nieuwe dingen"): open models that came out since the listeners were
chosen, each on the same Demucs voices:

* ``whisper`` - Whisper large-v3 (faster-whisper), the program's own;
* ``murmel`` - murmel-flash (E.10, C.19), on the computers with access;
* ``buzz`` - ``BuzzASR/dutch``, Whisper large-v3 trained further on Dutch
  (MIT);
* ``mixednl`` - ``yuriyvnv/whisper-large-v3-high-mixed-nl``, the same idea
  (Apache 2.0);
* ``parakeet`` - NVIDIA Parakeet TDT 0.6B v3 (25 European languages,
  Dutch among them; much faster), through onnx-asr;
* ``canary`` - NVIDIA Canary 1B v2, the same languages, through onnx-asr.

* ``qwen3``, ``qwen3s`` - Alibaba's Qwen3-ASR of 1.7B and 0.6B (v1.0.361,
  Apache 2.0): made for songs with music as well, Dutch among its
  languages. No times per word (its aligner knows no Dutch): the voice goes
  in by its pauses.

The two fine-tunes run with Transformers, Parakeet and Canary with
onnx-asr (ONNX, no PyTorch): both beside the program
(:mod:`modules.side_install`), in a process of their own, on the
processor.

The songs: E.10's (own Dutch songs with the starts of their lines, the
Dutch originals of E.7 by their lyrics) and :data:`CARNIVAL` carnival
songs whose lyrics two sites agree on (v1.0.327: before those C.19 heard
well, which leaned to its own two listeners). Measured as E.10: word error rate, the share of the
sung words heard, starts within 0.3 s where the truth has times, seconds
and peak memory.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import shutil
import time
from pathlib import Path
from typing import Sequence

from . import proc
from .translations import t
from . import temp_tidy

CODE = "E.25"
JOB_KIND = "dutch_listen"
PART = "e25"
RESULTS_FILE = "e25.json"
#: v1.0.320: murmel (v5, as C.19 uses it) and its newer model v7.
MURMELS = ("murmel", "murmel7")
SYSTEMS = ("whisper", "murmel", "murmel7", "buzz", "mixednl", "parakeet",
           "canary", "qwen3", "qwen3s")
#: The Transformers models by system.
HF_MODELS = {"buzz": "BuzzASR/dutch",
             "mixednl": "yuriyvnv/whisper-large-v3-high-mixed-nl"}
#: The onnx-asr models by system.
ONNX_MODELS = {"parakeet": "nemo-parakeet-tdt-0.6b-v3",
               "canary": "nemo-canary-1b-v2"}
#: What each listener's model takes on the disk (GB), by a part of its
#: name at Hugging Face.
MODEL_ROOM = {"whisper": ("faster-whisper-large-v3", 3.1),
              "murmel": ("murmel-flash-m-v5", 2.0),
              "murmel7": ("murmel-flash-m-v7", 2.0),
              "buzz": ("BuzzASR/dutch", 6.5),
              "mixednl": ("whisper-large-v3-high-mixed-nl", 6.5),
              "parakeet": ("parakeet-tdt-0.6b-v3", 2.6),
              "canary": ("canary-1b-v2", 4.2),
              "qwen3": ("Qwen3-ASR-1.7B", 4.9),
              "qwen3s": ("Qwen3-ASR-0.6B", 2.0)}
QWEN_MODELS = {"qwen3": "Qwen/Qwen3-ASR-1.7B",
               "qwen3s": "Qwen/Qwen3-ASR-0.6B"}
QWEN_FOLDER = "KaraokeToolQwenAsr"
#: What Qwen3-ASR's package asks for its transcribing (without the page to
#: try it on and what only its aligner for Asian languages uses).
QWEN_PACKAGES = ("qwen-asr==0.0.6", "transformers==4.57.6")
QWEN_WITH = ("accelerate==1.12.0", "librosa", "soundfile")
QWEN_NOT = frozenset({"gradio", "flask", "sox", "soynlp", "nagisa", "pytz",
                      "qwen-omni-utils"})
HF_FOLDER = "KaraokeToolHF"
TRANSFORMERS = "4.55.4"
ONNX_FOLDER = "KaraokeToolOnnxAsr"
#: Carnival songs with lyrics at least this many sites agree on.
CARNIVAL = 25
CARNIVAL_SITES = 2
SONGS_FILE = "e25_songs.json"
#: The lyrics of another song, beside a song's own (v1.0.327).
OTHER_FILE = "other.txt"
CARNIVAL_PREFIX = "CV: "
ROUND_TIMEOUT_S = 3 * 3600
#: The fine-tunes are Whisper large (1.55B parameters) at full precision
#: on the processor.
BIG = {"buzz", "mixednl", "canary", "qwen3"}
#: v1.0.332 (the owner, 25 December: a computer that hangs, prevent it at
#: all times): these two filled computers of 16 GB to the last megabyte -
#: E.25 asks no more songs of them, what they heard stays in the report.
FULL = {"buzz", "mixednl"}
#: From this much memory two of them fit side by side.
BIG_TWO_GB = 28


# ---------------------------------------------------------------- runners

HF_RUNNER = r'''
def main():
    model_id, audio, out = sys.argv[2:5]
    # v1.0.329 (25 December: mixed-nl died with an access violation after
    # half an hour, 4 of 6 times, on every computer): the times per word
    # only where they are used - they hold every attention of the model
    model_id, _, wanted = model_id.partition("|")
    began = time.monotonic()
    try:
        import numpy as np
        import soundfile as sf
        from transformers import pipeline
        from transformers.utils import logging as said
        said.set_verbosity_error()          # v1.0.321: errors alone
        # v1.0.317 (24 December: BuzzASR and mixed-nl failed on Pav,
        # Probook and EDE-JS6X0J4 with "libtorchcodec loading traceback" -
        # torchcodec without its FFmpeg libraries): the sound goes in as
        # numbers, torchcodec is not needed and not loaded
        try:
            import transformers.utils.import_utils as found_utils
            if hasattr(found_utils, "_torchcodec_available"):
                found_utils._torchcodec_available = False
        except Exception:
            pass
        wave, rate = sf.read(audio, dtype="float32", always_2d=True)
        wave = wave.mean(axis=1)
        if rate != 16000:
            import librosa
            wave = librosa.resample(wave, orig_sr=rate, target_sr=16000)
        listen = pipeline("automatic-speech-recognition", model=model_id,
                          device="cpu", chunk_length_s=30)
        kwargs = {"language": "nl", "task": "transcribe"}
        try:
            if wanted == "segment":
                raise ValueError("no times per word asked")
            found = listen({"raw": wave, "sampling_rate": 16000},
                           return_timestamps="word", generate_kwargs=kwargs)
            timed = "word"
        except Exception:
            found = listen({"raw": wave, "sampling_rate": 16000},
                           return_timestamps=True, generate_kwargs=kwargs)
            timed = "segment"
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}"[-300:], file=sys.stderr)
        return 2
    words = []
    for chunk in found.get("chunks") or []:
        start = (chunk.get("timestamp") or (None,))[0]
        for piece in str(chunk.get("text", "")).split():
            words.append({"word": piece, "start": float(start or 0.0)})
    with open(out, "w", encoding="utf-8") as handle:
        json.dump({"words": words, "timed": timed,
                   "seconds": round(time.monotonic() - began, 1),
                   "peak_mb": peak_mb()}, handle)
    return 0

sys.exit(main())
'''

ONNX_RUNNER = r'''
def main():
    model_id, audio, out = sys.argv[2:5]
    began = time.monotonic()
    import math
    try:
        import onnx_asr
        model = onnx_asr.load_model(model_id).with_timestamps()
        vad = onnx_asr.load_vad("silero")
        kwargs = {"language": "nl"} if "canary" in model_id else {}
        words = []
        for part in model.with_vad(vad).recognize(audio, **kwargs):
            current = None
            # v1.0.335: how sure the model was of each piece of a word
            # (onnx-asr from 0.10); a word is as sure as its pieces are
            # together (the mean of their logarithms)
            chances = list(getattr(part, "logprobs", None) or [])
            chances += [None] * len(part.tokens or [])
            for token, at, chance in zip(part.tokens or [],
                                         part.timestamps or [], chances):
                if token.startswith(" ") or current is None:
                    current = {"word": token.strip(), "chances": [],
                               "start": round(part.start + float(at), 3)}
                    words.append(current)
                else:
                    current["word"] += token
                if chance is not None:
                    current["chances"].append(min(0.0, float(chance)))
            # v1.0.327 (25 December: Canary listened for 22 minutes and
            # gave 0 words): Canary gives its words without their times -
            # spread over the stretch they were said in
            if not part.tokens or not part.timestamps:
                pieces = str(part.text or "").split()
                step = (part.end - part.start) / max(1, len(pieces))
                for at, piece in enumerate(pieces):
                    words.append({"word": piece,
                                  "start": round(part.start + at * step, 3)})
        for word in words:
            chances = word.pop("chances", None)
            if chances:
                word["sure"] = round(math.exp(sum(chances) /
                                              len(chances)), 3)
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}"[-300:], file=sys.stderr)
        return 2
    with open(out, "w", encoding="utf-8") as handle:
        json.dump({"words": [w for w in words if w["word"]],
                   "seconds": round(time.monotonic() - began, 1),
                   "peak_mb": peak_mb()}, handle)
    return 0

sys.exit(main())
'''


#: v1.0.364: how Qwen3-ASR hears one voice (E.25 one song, C.23 many).
QWEN_LISTENS = r'''
def load(model_id, kind, device):
    import types
    # (cuts Japanese into words, for its aligner alone)
    sys.modules.setdefault("nagisa", types.ModuleType("nagisa"))
    from qwen_asr import Qwen3ASRModel
    return Qwen3ASRModel.from_pretrained(
        model_id, dtype=kind, device_map=device,
        max_inference_batch_size=6 if device != "cpu" else 3,
        max_new_tokens=300)


def words_of(model, audio, language):
    import numpy as np
    import soundfile as sf
    wave, rate = sf.read(audio, dtype="float32", always_2d=True)
    wave = wave.mean(axis=1)
    # the voice in stretches of 8 to 28 s, cut where it is quietest
    step = rate // 50
    loud = np.sqrt((wave[:len(wave) // step * step].reshape(-1, step)
                    ** 2).mean(1)) if len(wave) >= step else np.zeros(1)
    loud = np.convolve(loud, np.ones(15) / 15, "same")
    cuts = [0]
    while len(loud) - cuts[-1] > 28 * 50:
        low = cuts[-1] + 8 * 50
        cuts.append(low + int(loud[low:cuts[-1] + 28 * 50].argmin()))
    cuts.append(len(loud))
    floor = float(np.percentile(loud, 99)) * 0.05
    # (v1.0.366: the stretches together - one at a time a card of 4 GB took
    # 87 s for a song)
    parts = [(a, b) for a, b in zip(cuts, cuts[1:])
             if b - a >= 25 and loud[a:b].max() >= floor]
    if not parts:
        return []
    heard = model.transcribe(
        audio=[(wave[a * step:b * step], rate) for a, b in parts],
        language=language)
    words = []
    for (a, b), found in zip(parts, heard):
        pieces = str(found.text or "").split()
        each = (b - a) / 50 / max(1, len(pieces))
        words += [{"word": piece, "start": round(a / 50 + n * each, 3)}
                  for n, piece in enumerate(pieces)]
    return words

'''

QWEN_RUNNER = QWEN_LISTENS + r'''
def main():
    model_id, audio, out = sys.argv[2:5]
    began = time.monotonic()
    try:
        import torch
        model = load(model_id, torch.float32 if "0.6B" in model_id
                     else torch.bfloat16, "cpu")
        words = words_of(model, audio, "Dutch")
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}"[-300:], file=sys.stderr)
        return 2
    with open(out, "w", encoding="utf-8") as handle:
        json.dump({"words": words, "timed": "none",
                   "seconds": round(time.monotonic() - began, 1),
                   "peak_mb": peak_mb()}, handle)
    return 0

sys.exit(main())
'''


def qwen_installed() -> dict:
    from . import side_install

    return side_install.ensure(QWEN_FOLDER, QWEN_PACKAGES,
                               keep=side_install.KEEP | QWEN_NOT,
                               with_deps=QWEN_WITH)


def hf_installed() -> dict:
    """Transformers beside the program (E.25, E.27)."""
    from . import side_install

    # v1.0.298 (E.27: Mini-BS-RoFormer's own code broke on the newest
    # Transformers - "no attribute all_tied_weights_keys"): the version
    # its maker used
    return side_install.ensure(HF_FOLDER, [f"transformers=={TRANSFORMERS}"],
                               with_deps=["einops"])


def onnx_installed() -> dict:
    from . import side_install

    extra = []
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        extra.append("onnxruntime")
    return side_install.ensure(ONNX_FOLDER, ["onnx-asr"],
                               with_deps=["huggingface-hub"] + extra)


def listen(system: str, voice: Path, work: Path, language: str,
           words=(), word_times: bool = True) -> dict:
    """One listener on one voice (v1.0.321: ``words`` known to be sung,
    for murmel; never in a measurement)."""
    if system in BIG:
        with one_big_here():
            return _listen(system, voice, work, language, words, word_times)
    return _listen(system, voice, work, language, words, word_times)


@contextlib.contextmanager
def one_big_here(pause=time.sleep):
    """v1.0.329 (24 December: BuzzASR and mixed-nl at once on the Probook,
    16 GB - it fell silent, and mixed-nl died twice): one large listener at
    a time on a computer with less than :data:`BIG_TWO_GB`."""
    import tempfile

    from . import work_queue

    if (proc.total_ram_gb() or 0) >= BIG_TWO_GB:
        yield
        return
    lock = work_queue.OwnRoundLock()
    lock.use(Path(tempfile.gettempdir()) / "kt_big_listener.lock")
    waited = 0
    while not lock.acquire(blocking=False):
        if waited % 60 == 0:             # a sign of life
            print("waits for the other large listener", flush=True)
        pause(10)
        waited += 10
    try:
        yield
    finally:
        lock.release()


def _listen(system: str, voice: Path, work: Path, language: str,
            words=(), word_times: bool = True) -> dict:
    from . import disk, ffmpeg, side_install
    from .murmel_trial import MODEL_7, run_murmel, run_whisper

    disk.check_model(*MODEL_ROOM[system])
    if system == "whisper":
        return run_whisper(voice, work, language)
    if system == "murmel":
        return run_murmel(voice, work, words=words)
    if system == "murmel7":
        return run_murmel(voice, work, MODEL_7, words)
    mono = ffmpeg.convert_to_wav(voice, Path(work) / "voice16.wav",
                                 sample_rate=16000, channels=1)
    if system in HF_MODELS:
        installed = hf_installed()
        found = side_install.run_runner(
            HF_FOLDER, HF_RUNNER, installed["deps"],
            [HF_MODELS[system] + ("" if word_times else "|segment"), mono],
            Path(work) / f"{system}.json",
            ROUND_TIMEOUT_S)
    elif system in QWEN_MODELS:
        installed = qwen_installed()
        found = side_install.run_runner(
            QWEN_FOLDER, QWEN_RUNNER, installed["deps"],
            [QWEN_MODELS[system], mono], Path(work) / f"{system}.json",
            ROUND_TIMEOUT_S)
    else:
        installed = onnx_installed()
        found = side_install.run_runner(
            ONNX_FOLDER, ONNX_RUNNER, installed["deps"],
            [ONNX_MODELS[system], mono], Path(work) / f"{system}.json",
            ROUND_TIMEOUT_S)
    found["size_mb"] = installed.get("size_mb")
    return found


def run_round(job: dict, queue, stop) -> dict:
    """One song with one listener, held against its sung words."""

    from . import disk, ffmpeg, separation
    from .local_copy import fetched
    from .murmel_trial import heard_words, measure, truth_of

    payload = job["payload"]
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            temp_tidy.work_dir("kt_e25_") as work:
        folder, work = Path(folder), Path(work)
        original = next(iter(sorted(folder.glob("original.*"))), None)
        if original is None:
            return {"failed": t("e9_no_original")}
        # v1.0.315 (K.16, the owner: every listener's text beside the
        # song): a song without its words, only heard (``truth`` "none")
        alone = payload.get("truth") == "none"
        truth = None if alone else truth_of(folder, payload)
        if not alone and not truth:
            return {"failed": t("e9_no_words")}
        folder_other = other_words(folder)
        try:
            audio = ffmpeg.convert_to_wav(original, work / "original.wav")
            stems = separation.separate_way(audio, work / "demucs",
                                            separation.Way())
            if stop is not None and stop():
                return {"cancelled": True}
            found = listen(payload["system"], Path(stems["vocals"]), work,
                           str(payload.get("language") or "nl"),
                           **({} if alone else {"word_times": False}),
                           **({"words": payload["words"]} if alone and
                              payload.get("words") else {}))
        except disk.NotEnoughRoom as exc:
            return {"failed": str(exc), "release": True, "no_room": True}
        except Exception as exc:  # noqa: BLE001 - one round, the answer says
            return {"failed": f"{type(exc).__name__}: {exc}"[:200]}
    if "failed" in found:
        return found
    words = found.pop("words", [])
    if truth is None:
        found["heard"] = heard_as_said(words)
        return found
    from . import listener_mix

    # v1.0.327: what was heard, and on which words of the lyrics - so any
    # listeners together can be measured without listening again
    cleaned = heard_words(words)
    found["heard"] = heard_as_said(words)
    found["on"] = listener_mix.marks([w["word"] for w in truth], cleaned)
    if folder_other:
        found["on_other"] = listener_mix.marks(folder_other, cleaned)
    found.update(measure(truth, cleaned))
    return found


def other_words(folder: Path) -> list[str]:
    """The words of another song's lyrics beside the song."""
    from .murmel_trial import lyric_words

    try:
        return lyric_words((Path(folder) / OTHER_FILE).read_text(
            encoding="utf-8"))
    except OSError:
        return []


def put_others(places, truths) -> None:
    """Beside every song the lyrics of the next one (once: what was
    measured against them stays comparable)."""
    for at, (_name, folder, _language) in enumerate(places):
        if (Path(folder) / OTHER_FILE).is_file():
            continue
        words = truths[(at + 1) % len(truths)] if len(truths) > 1 else []
        (Path(folder) / OTHER_FILE).write_text(" ".join(words),
                                               encoding="utf-8")


def heard_as_said(words) -> list[list]:
    """v1.0.315: ``[word, start]`` of what a listener heard, as it wrote it
    (for reading, not measuring); v1.0.335: ``[word, start, sure]`` where
    the listener says how sure it was."""
    out = []
    for word in words or ():
        text = str(word.get("word", word.get("text", ""))).strip()
        if text:
            out.append([text, round(float(word.get("start") or 0.0), 2)])
            if word.get("sure") is not None:
                out[-1].append(round(float(word["sure"]), 3))
    return out


# ---------------------------------------------------------------- songs

def _where(media: Path, name: str) -> Path:
    from . import carnaval_mp3
    from .library import READ_MP3

    places = [media / folder / f"{name}{suffix}"
              for folder in (carnaval_mp3.FOLDER, READ_MP3)
              for suffix in carnaval_mp3.SUFFIXES]
    return next((path for path in places if path.is_file()), places[0])


def carnival_songs(context, count: int = CARNIVAL) -> list[tuple[Path, list]]:
    """Carnival songs C.19 heard whose lyrics :data:`CARNIVAL_SITES` sites
    agree on and that are not another song's, each with its lyrics (words):
    the same every time (by a hash of the name)."""
    from . import carnaval_mp3, heard_store, lyrics_fetch

    root = Path(context.paths.root)
    # v1.0.328: the songs chosen once stay the songs of this measurement
    # (other lyrics meanwhile made it begin anew)
    fixed = Path(context.paths.root) / "config" / SONGS_FILE
    timing = root / "nakijken" / "carnaval" / "timing"
    media = carnaval_mp3.media_root(context)
    try:
        # v1.0.333 (E.25 fell over on 25 December): a song C.19 heard well
        # is in the other folder by now
        return [(_where(media, song["name"]), list(song["lyric"]))
                for song in json.loads(fixed.read_text(encoding="utf-8"))]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    found = []
    for path in sorted(
            heard_store.paths(timing),
            key=lambda item: hashlib.sha1(
                item.stem.encode("utf-8")).hexdigest()):
        if len(found) >= count:
            break
        data = heard_store.read(path)
        if not data or not data.get("lyrics") or data.get("lyrics_wrong"):
            continue
        artist, _, title = path.stem.partition(" - ")
        cached = lyrics_fetch.load_cached(artist, title)
        if cached is None or len(cached.sources or []) < CARNIVAL_SITES:
            continue
        lyric = [word for line in cached.lines for word in str(line).split()]
        mp3 = _where(media, path.stem)
        if lyric and mp3.is_file():
            found.append((mp3, lyric))
    if len(found) >= count:
        try:
            fixed.write_text(json.dumps(
                [{"name": mp3.stem, "lyric": lyric} for mp3, lyric in found],
                ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return found


def carnival_places(context, queue) -> list[tuple[str, Path, str]]:
    from . import work_queue

    out = []
    for mp3, lyric in carnival_songs(context):
        place = queue.files / PART / work_queue.job_id("cv|" + mp3.name)
        place.mkdir(parents=True, exist_ok=True)
        target = place / f"original{mp3.suffix.lower()}"
        if not target.exists() and mp3.is_file():
            shutil.copy2(mp3, target)
        (place / "lyrics.txt").write_text(" ".join(lyric), encoding="utf-8")
        out.append((CARNIVAL_PREFIX + mp3.stem, place, "nl"))
    return out


# ---------------------------------------------------------------- the test

def carried(results: dict, places: list, version: str) -> list:
    """v1.0.362 (29 December: two new listeners had the five others hear
    everything again, and 48 songs more): an answer a listener gave stays
    its answer in a newer version, and the songs measured by stay the same;
    puts the answers in ``results`` and gives the songs."""
    heard: dict = {}
    for key, found in results.items():
        name, _, rest = str(key).rpartition("|")[0].rpartition("|")
        if isinstance(found, dict) and found.get("on"):
            heard[(name, rest)] = found
    for (name, system), found in heard.items():
        results.setdefault(f"{name}|{system}|{version}", found)
    names = {name for name, _system in heard}
    same = [place for place in places if place[0] in names]
    return same or places


def run(context, report, cancelled) -> str:
    from . import __version__, test_panel, work_queue
    from .murmel_trial import LYRICS_PARTS, own_places, truth_of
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
    places = own_places(context, queue, part=PART) + \
        carnival_places(context, queue)
    places = carried(results, places, version)
    put_others(places, [[word["word"] for word in truth_of(
        folder, {"truth": "lyrics"}) or []] for _n, folder, _l in places])
    jobs, listed = [], []
    for name, folder, language in places:
        lyrics_only = str(name).startswith(LYRICS_PARTS + (CARNIVAL_PREFIX,))
        for system in SYSTEMS:
            key = f"{name}|{system}|{version}"
            listed.append((name, system, key))
            # v1.0.327: an answer without the words on their place is of
            # before - heard again
            if results.get(key, {}).get("on") or system in FULL:
                continue
            cls = f"e25:{system}"
            job = {"id": work_queue.job_id("e25on|" + key),
                   "kind": JOB_KIND, "class": cls,
                   "needs": ["ffmpeg", "demucs",
                             "ram16" if system in BIG
                             else proc.at_least(queue.ram_need(cls))],
                   "label": f"{name} ({system})"[:70],
                   "payload": {"key": key, "system": system,
                               "language": language,
                               "truth": "lyrics" if lyrics_only else "words",
                               "folder": folder.relative_to(
                                   queue.root).as_posix()}}
            if system in MURMELS:
                job["needs"].append("murmel")
            jobs.append(job)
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
                            useful=lambda answer: "words" in (
                                answer.get("result") or {}))
    _clear_files(queue, PART)
    return report_text([(name, system, results.get(key) or {})
                        for name, system, key in listed])


# ---------------------------------------------------------------- report

def part_of(name: str) -> str:
    from .murmel_trial import TOP2000

    if str(name).startswith(CARNIVAL_PREFIX):
        return "carnival"
    return "top2000" if str(name).startswith(TOP2000) else "nl"


def totals(rows: Sequence[tuple[str, str, dict]]) -> list[dict]:
    from .aligners import _mean

    out: dict[str, dict] = {}
    for name, system, found in rows:
        part = part_of(name)
        entry = out.setdefault(f"{part}|{system}", {
            "system": system, "part": part, "songs": 0, "failed": 0,
            "_rows": []})
        if "words" in found:
            entry["songs"] += 1
            entry["_rows"].append(found)
        elif found:
            entry["failed"] += 1
            entry.setdefault("why", str(found.get("failed", "")))
    for entry in out.values():
        rows_of = entry.pop("_rows")
        entry.update({key: _mean(r.get(key) for r in rows_of)
                      for key in ("wer", "matched", "within", "median",
                                  "seconds")})
        entry["peak_mb"] = max((r.get("peak_mb") or 0 for r in rows_of),
                               default=0) or None
    order = {part: n for n, part in enumerate(("carnival", "nl", "top2000"))}
    return sorted(out.values(), key=lambda e: (
        order.get(e["part"], 9), e["wer"] if e["wer"] is not None else 999))


def report_text(rows: Sequence[tuple[str, str, dict]]) -> str:
    from .aligners import _cell

    parts = {"carnival": t("e25_part_carnival"), "nl": t("e10_part_nl"),
             "top2000": t("e10_part_top2000")}
    out = ["## " + t("e25_title"), "", t("e25_intro"), "", t("e10_cols"),
           "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: "
           "| --- |"]
    for entry in totals(rows):
        why = entry.get("why", "")[:80] if entry["failed"] else ""
        out.append(f"| {entry['system']} | {parts[entry['part']]} "
                   f"| {entry['songs']} "
                   f"| {_cell(entry['wer'])} | {_cell(entry['matched'])} "
                   f"| {_cell(entry['within'])} | {_cell(entry['median'])} "
                   f"| {_cell(entry['seconds'])} "
                   f"| {_cell(entry['peak_mb'])} | {why} |")
    out += ["", t("e10_legend")]
    out += together_text(rows)
    return "\n".join(out)


def together_text(rows: Sequence[tuple[str, str, dict]]) -> list[str]:
    """v1.0.327: every combination of listeners against the lyrics."""
    from . import listener_mix

    songs: dict[str, dict] = {}
    for name, system, found in rows:
        if found.get("on"):
            songs.setdefault(name, {})[system] = found
    # v1.0.329: the carnival songs and the Dutch hits apart from the
    # owner's own songs, whose lyrics are not always those sung
    out = []
    for title, chosen in (
            (t("e25_mix_title"), songs),
            (t("e25_mix_others"), {name: found for name, found in
                                   songs.items() if part_of(name) != "nl"})):
        if title != t("e25_mix_title") and len(chosen) == len(songs):
            continue
        out += _mix_table(title, listener_mix.combinations(chosen))
    return out


def _mix_table(title: str, best: list[dict]) -> list[str]:
    if not best:
        return []
    out = ["", "### " + title, "", t("e25_mix_cols"),
           "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for row in best:
        out.append(f"| {' + '.join(row['systems'])} | {row['songs']} "
                   f"| {row['heard']:.0%} | {row['both']:.0%} "
                   f"| {row['other']:.0%} | {row['limit']:.0%} "
                   f"| {row['right']:.0%} | {row['full']} |")
    return out + ["", t("e25_mix_legend")]
