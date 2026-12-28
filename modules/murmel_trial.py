"""E.10 (v1.0.99): murmel-flash, an open Dutch speech recogniser, against
Whisper large-v3 on sung voices.

The owner (30 October) asked for a test of murmel-flash
(``theaifactorybv/murmel-flash-m-v5``): 128M parameters, trained for
Dutch with English second, on Dutch speech fewer word errors than Whisper
large-v3 (8.7 against 10.7 percent) at five times the speed, with word
times. It was not trained on singing and drops music, so it hears the
Demucs vocals here, and Whisper large-v3 hears the same vocals without
the lyrics as a hint - the same chance for both.

Every round is one song with one recogniser, on MainPC and Pav only
(like E.9). The truth: the owner's timing of the original words of his
songs (``hand_original.json``) and the word timing of 20 karaoke CDs with
vocals (the set of C.8). Measured: the word error rate against the words
sung, the share of the sung words heard (matched in order), the share of
those whose start lies within 0.3 s, the median start error, the seconds
and the peak memory.

murmel-flash is installed on the helper itself, beside the program
(``%LOCALAPPDATA%/KaraokeToolMurmel``), with ``pip --target`` and without
the packages the program already has (PyTorch above all - a newer one
would take the program's aligners away), and runs in a process of its own.
Its weights are gated on Hugging Face: access is asked on the model page
and given by hand, and the computer has to be logged in once
(``hf auth login`` in the program's environment, or ``HF_TOKEN``); until
then the round answers "no access" and nothing else happens.

v1.0.113 added up to six own songs with a Dutch original, by their lyrics
(no word times); v1.0.114 the Dutch songs among the originals of E.7
(``karaokevideo\\originelen``), by the lyrics found online. v1.0.122: only
those Dutch songs (up to ten own ones); only murmel's rounds are bound to
the computers with access to its model.
"""
from __future__ import annotations

import difflib
import json
import os
import shutil
import statistics
import sys
import time
from pathlib import Path
from typing import Sequence

from .translations import t
from . import temp_tidy

CODE = "E.10"
JOB_KIND = "murmel_round"
#: v1.0.113 (the owner: it is for Dutch, so surely try it with a Dutch
#: song too): own songs with a Dutch original, measured
#: by their lyrics (no word times), at most this many (a small sample).
DUTCH_SONGS = 10
RESULTS_FILE = "e10.json"
#: v1.0.320 (24 December: the package chose its newest model itself, v7,
#: with an access of its own): from 7.0.0 on, beside the package of
#: before, and the model always by name.
PACKAGE = "murmel-flash>=7.0.0"
PACKAGE_FOLDER = "pkg7"
MODEL = "theaifactorybv/murmel-flash-m-v5"
#: The newer model, measured against it in E.25.
MODEL_7 = "theaifactorybv/murmel-flash-m-v7"
SYSTEMS = ("murmel", "whisper")
WITHIN_S = 0.3
ROUND_TIMEOUT_S = 2 * 3600
#: Packages murmel-flash may ask for that are never installed beside the
#: program: the program's own decide.
KEEP = frozenset({"torch", "torchaudio", "torchvision", "numpy",
                  "huggingface-hub", "huggingface_hub", "soundfile"})
NO_ACCESS = "no_access"


# ------------------------------------------------------------ measuring

def heard_words(words: Sequence[dict]) -> list[dict]:
    """``{"word", "start"}`` of a recogniser's words, cleaned like the
    truth (a word that cleans to nothing left out)."""
    from .aligners import clean_word

    out = []
    for word in words or ():
        for piece in str(word.get("word", word.get("text", ""))).split():
            cleaned = clean_word(piece)
            if cleaned and "start" in word:
                out.append({"word": cleaned, "start": float(word["start"])})
    return out


def word_error_rate(truth: Sequence[str], heard: Sequence[str]) -> float:
    """Substitutions, deletions and insertions over the words sung."""
    if not truth:
        return 0.0
    previous = list(range(len(heard) + 1))
    for i, word in enumerate(truth, 1):
        current = [i] + [0] * len(heard)
        for j, other in enumerate(heard, 1):
            current[j] = min(previous[j] + 1, current[j - 1] + 1,
                             previous[j - 1] + (word != other))
        previous = current
    return round(100.0 * previous[-1] / len(truth), 1)


def lyric_words(text: str) -> list[str]:
    """v1.0.113: the words of lyrics, cleaned like the truth (section
    marks such as ``[refrein]`` left out)."""
    import re

    from .aligners import clean_word

    out = []
    for line in str(text).splitlines():
        line = re.sub(r"\[[^\]]*\]", " ", line)
        out += [w for w in (clean_word(x) for x in line.split()) if w]
    return out


def measure(truth: Sequence[dict], heard: Sequence[dict]) -> dict:
    """What a recogniser heard against the words sung: the error rate,
    and the times of the words it heard in order (matched by text); a
    truth without times (v1.0.113: lyrics) gives no times."""
    sung = [w["word"] for w in truth]
    said = [w["word"] for w in heard]
    matcher = difflib.SequenceMatcher(a=sung, b=said, autojunk=False)
    errors = []
    matched = 0
    for block in matcher.get_matching_blocks():
        for k in range(block.size):
            matched += 1
            if truth[block.a + k]["start"] is not None:
                errors.append(abs(heard[block.b + k]["start"]
                                  - truth[block.a + k]["start"]))
    return {"words": len(sung), "heard_words": len(said),
            "wer": word_error_rate(sung, said),
            "matched": round(100.0 * matched / len(sung), 1)
            if sung else 0.0,
            "within": round(100.0 * sum(1 for e in errors if e <= WITHIN_S)
                            / len(errors), 1) if errors else None,
            "median": round(statistics.median(errors), 3)
            if errors else None}


# ------------------------------------------------------------ installation

def install_root() -> Path:
    """v1.0.317: on a helper inside its own folder
    (:func:`modules.side_install.root_of`)."""
    from . import side_install

    return side_install.root_of("KaraokeToolMurmel")


def requirements_of(deps: Path) -> list[str]:
    """The packages murmel-flash names (no extras), from its metadata."""
    out = []
    for meta in Path(deps).glob("murmel_flash-*.dist-info/METADATA"):
        for line in meta.read_text(encoding="utf-8",
                                   errors="replace").splitlines():
            if not line.startswith("Requires-Dist:") or "extra ==" in line:
                continue
            spec = line.split(":", 1)[1].split(";")[0].strip()
            if spec:
                out.append(spec)
    return out


def _name(spec: str) -> str:
    import re

    return re.split(r"[\s<>=!~\[(]", spec, maxsplit=1)[0].strip()


def missing(specs: Sequence[str]) -> list[str]:
    """The packages the program's environment does not have yet."""
    from importlib import metadata

    out = []
    for spec in specs:
        name = _name(spec)
        if not name or name.lower() in KEEP:
            continue
        try:
            metadata.distribution(name)
        except metadata.PackageNotFoundError:
            out.append(spec)
    return out


def ensure_installed(root: Path | None = None) -> dict:
    """murmel-flash beside the program: ``{"deps", "size_mb",
    "seconds"}``; once, a marker says it is complete."""
    from . import side_install

    root = Path(root or install_root()) / PACKAGE_FOLDER
    root.mkdir(parents=True, exist_ok=True)
    with side_install._alone(root / "installing.lock"):
        return side_install._ensure(root, [PACKAGE], KEEP, "", ())


RUNNER = r'''
import json, os, sys, time

def peak_mb():
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD),
                            ("PageFaultCount", wintypes.DWORD),
                            ("PeakWorkingSetSize", ctypes.c_size_t),
                            ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                            ("PagefileUsage", ctypes.c_size_t),
                            ("PeakPagefileUsage", ctypes.c_size_t)]
            counters = Counters()
            counters.cb = ctypes.sizeof(counters)
            process = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.psapi.GetProcessMemoryInfo(
                ctypes.c_void_p(process), ctypes.byref(counters), counters.cb)
            return round(counters.PeakWorkingSetSize / 2 ** 20)
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    except Exception:
        return None

def main():
    deps, audio, out, device, model_id, known = sys.argv[1:7]
    sys.path.append(deps)
    began = time.monotonic()
    try:
        from murmel_flash import Transcriber, load_audio
        kwargs = {} if device == "-" else {"device": device}
        model = Transcriber.from_pretrained(model_id, **kwargs)
        known = json.loads(known)
        found = model.transcribe(load_audio(audio),
                                 **({"hotwords": known} if known else {}))
    except Exception as exc:
        import re
        text = f"{type(exc).__name__}: {exc}"
        # v1.0.317: the real reason in one line, never a token
        text = re.sub(r"hf_[A-Za-z0-9]{8,}", "hf_***",
                      " ".join(text.split()))
        if any(code in text for code in ("401", "403", "gated",
                                         "GatedRepo")):
            text = "no_access: " + text[-260:]
        print(text[-300:], file=sys.stderr)
        return 2
    words = [{"word": str(w.get("word", "")), "start": float(w["start"]),
              "end": float(w.get("end", w["start"]))}
             for w in found.get("words") or [] if "start" in w]
    with open(out, "w", encoding="utf-8") as handle:
        json.dump({"words": words, "seconds": round(time.monotonic() - began,
                                                    1),
                   "peak_mb": peak_mb()}, handle)
    return 0

if __name__ == "__main__":
    sys.exit(main())
'''


def write_runner(root: Path | None = None) -> Path:
    root = Path(root or install_root())
    root.mkdir(parents=True, exist_ok=True)
    path = root / "kt_murmel_runner.py"
    if not path.exists() or path.read_text(encoding="utf-8") != RUNNER:
        path.write_text(RUNNER, encoding="utf-8")
    return path


def run_murmel(audio: Path, work: Path, model: str = MODEL,
               words: Sequence[str] = ()) -> dict:
    """murmel-flash on one voice, in a process of its own (v1.0.320:
    ``model`` by name; v1.0.321: ``words`` known to be sung)."""
    from . import proc

    installed = ensure_installed()
    out = Path(work) / "murmel.json"
    # the card only where Whisper may use it too (Pav's small card stays
    # cool, an extra lane has none)
    try:
        from . import whisper
        from .config import WhisperSettings

        device = whisper._resolve_device(WhisperSettings())[0]
    except Exception:  # noqa: BLE001 - then the processor
        device = "cpu"
    if os.environ.get("CUDA_VISIBLE_DEVICES") == "-1":
        device = "cpu"
    result = proc.run([sys.executable, str(write_runner()),
                       installed["deps"], str(audio), str(out), device,
                       model, json.dumps(list(words))],
                      timeout=ROUND_TIMEOUT_S, check=False)
    if result.returncode != 0 or not out.exists():
        tail = (result.stderr or result.stdout or "").strip().splitlines()
        why = tail[-1] if tail else f"exit {result.returncode}"
        if why.startswith(NO_ACCESS):
            # v1.0.317 (24 December: helpers that once got the key went
            # on taking murmel's rounds, 3500 times in vain): no access
            # here - the computer no longer says it has murmel; the
            # reason itself is kept
            if model == MODEL:      # (another model has its own access)
                lose_access()
            detail = why[len(NO_ACCESS):].lstrip(": ")
            return {"failed": t("e10_no_access") + (f" ({detail[:200]})"
                                                    if detail else ""),
                    "no_access": True, "size_mb": installed.get("size_mb")}
        return {"failed": why[:200], "size_mb": installed.get("size_mb")}
    found = json.loads(out.read_text(encoding="utf-8"))
    found["size_mb"] = installed.get("size_mb")
    # v1.0.280: this computer has access - the helper says "murmel"
    try:
        (install_root() / ACCESS_FLAG).write_text("1", encoding="utf-8")
    except OSError:
        pass
    return found


#: v1.0.280: written once murmel ran here (its model is gated).
ACCESS_FLAG = "access_ok.txt"


#: v1.0.317: when murmel last said "no access" here.
#: (v1.0.320: a name of its own - the refusals of before were v7's)
REFUSED_FLAG = "no_access_v5_at.txt"
#: v1.0.317: a computer without access tries murmel again after this long
#: (or at once when a new key comes).
TRY_AGAIN_S = 6 * 3600.0


def lose_access() -> None:
    """v1.0.317: the mark that murmel ran here, gone (it no longer may);
    when it said so, kept."""
    try:
        (install_root() / ACCESS_FLAG).unlink(missing_ok=True)
        install_root().mkdir(parents=True, exist_ok=True)
        (install_root() / REFUSED_FLAG).write_text(str(time.time()),
                                                   encoding="utf-8")
    except OSError:
        pass


def fresh_key() -> None:
    """v1.0.317: a new key came - murmel is tried again at once."""
    try:
        (install_root() / REFUSED_FLAG).unlink(missing_ok=True)
    except OSError:
        pass


def may_try(now: float | None = None) -> bool:
    """v1.0.317 (24 December: 8289 of 10,620 rounds of C.19 tried murmel
    where it had no access): murmel in a round only where it ran, or
    where it was not refused in the last :data:`TRY_AGAIN_S`."""
    if has_access():
        return True
    try:
        since = (install_root() / REFUSED_FLAG).stat().st_mtime
    except OSError:
        return True
    return (time.time() if now is None else now) - since >= TRY_AGAIN_S


def has_access() -> bool:
    try:
        return (install_root() / ACCESS_FLAG).exists()
    except OSError:
        return False


def run_whisper(audio: Path, work: Path, language: str) -> dict:
    """Whisper large-v3 on the same voice, without the lyrics as a hint."""
    from . import whisper
    from .config import WhisperSettings

    began = time.monotonic()
    settings = WhisperSettings(model="large-v3",
                               language=language or "auto")
    segments = whisper.transcribe(Path(audio), settings,
                                  Path(work) / "whisper")
    # v1.0.335: how sure Whisper was of each word goes along
    words = [{"word": w.text, "start": w.start, "end": w.end,
              "sure": round(float(w.confidence), 3)}
             for segment in segments for w in segment.words]
    return {"words": words, "seconds": round(time.monotonic() - began, 1)}


# ------------------------------------------------------------------ rounds

def truth_of(folder: Path, payload: dict) -> list[dict]:
    """The words sung in a song's folder: the hand timing, else the lines
    with their starts, else (``payload["truth"] == "lyrics"``) the lyrics
    without times. v1.0.295: E.25 holds its listeners against the same."""
    from .aligners import TRUTH_FILE, truth_words

    folder = Path(folder)
    hand = None
    for name in (TRUTH_FILE, "hand_original.json"):
        if (folder / name).exists():
            hand = json.loads((folder / name).read_text(encoding="utf-8"))
            break
    truth = truth_words(hand or [])
    lyrics = folder / "lyrics.txt"
    timed_lines = folder / LINE_TRUTH
    if not truth and timed_lines.exists():
        # v1.0.124: the lines with their starts (own Dutch songs)
        truth = truth_of_lines(json.loads(timed_lines.read_text(
            encoding="utf-8")))
    if not truth and payload.get("truth") == "lyrics" and lyrics.exists():
        # v1.0.113: a Dutch song by its lyrics, without word times
        truth = [{"word": word, "start": None}
                 for word in lyric_words(lyrics.read_text(encoding="utf-8"))]
    return truth


def run_round(job: dict, queue, stop) -> dict:
    """One song with one recogniser, held against its sung words."""

    from . import ffmpeg, separation
    from .local_copy import fetched

    payload = job["payload"]
    system = payload["system"]
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            temp_tidy.work_dir("kt_e10_") as work:
        folder, work = Path(folder), Path(work)
        original = next(iter(sorted(folder.glob("original.*"))), None)
        if original is None:
            return {"failed": t("e9_no_original")}
        truth = truth_of(folder, payload)
        if not truth:
            return {"failed": t("e9_no_words")}
        try:
            audio = ffmpeg.convert_to_wav(original, work / "original.wav")
            stems = separation.separate_way(audio, work / "demucs",
                                            separation.Way())
            vocals = Path(stems["vocals"])
            if stop is not None and stop():
                return {"cancelled": True}
            if system == "murmel":
                found = run_murmel(vocals, work)
            else:
                found = run_whisper(vocals, work,
                                    str(payload.get("language") or ""))
        except Exception as exc:  # noqa: BLE001 - one round, the answer says
            return {"failed": f"{type(exc).__name__}: {exc}"[:200]}
    if "failed" in found:
        return found
    words = found.pop("words", [])
    found.update(measure(truth, heard_words(words)))
    return found


#: v1.0.124: the truth of an own Dutch song with the starts of its lines.
LINE_TRUTH = "line_truth.json"


def line_truth(project) -> list[dict]:
    """v1.0.124 (the owner: first measure the word times, then choose the
    listener for Dutch): the lines of the original lyrics of an own song,
    each with its start on the original's clock - the owner's hand timing
    of the karaoke line it belongs to (the coupling), brought back over
    the alignment of karaoke and original. Empty when that is not known."""
    from . import align
    from .video_on_original import _coupling, _hand_starts

    items, mapping = _coupling(project)
    hand = _hand_starts(project)
    if not items or not mapping or not hand:
        return []
    step = project.store.get_step("align")
    regions = (align.regions_from_dicts(step["regions"])
               if step is not None else ())
    starts: dict[int, float] = {}
    for line, item in mapping.items():
        if line in hand and item not in starts:
            starts[item] = align.project_time_reverse(float(hand[line]),
                                                      regions)
    return [{"text": str(item.get("text", "")), "start": starts.get(n)}
            for n, item in enumerate(items)]


def truth_of_lines(lines: Sequence[dict]) -> list[dict]:
    """The words of the lines; the first word of a line with a start
    carries it (the line starts are what is measured)."""
    out = []
    for line in lines:
        words = lyric_words(str(line.get("text", "")))
        for k, word in enumerate(words):
            out.append({"word": word,
                        "start": line.get("start") if k == 0 else None})
    return out


#: v1.0.114: the names of the parts held against lyrics (no word times).
TOP2000 = "NL2000: "
LYRICS_PARTS = ("NL: ", TOP2000)


def dutch(lines: Sequence[str]) -> bool:
    """Are these lyrics Dutch (the program's own language guess)?"""
    from . import pipeline

    found = pipeline._detect_language_probs(
        pipeline._strip_filler_for_language("\n".join(lines)))
    return bool(found) and found[0][0] == "nl" and \
        found[0][1] >= pipeline.LANGUAGE_MIN_PROB


def top2000_folders(context, queue, fetch=None, part: str = "murmel"
                    ) -> list[tuple[str, Path]]:
    """The originals of E.7 (``karaokevideo\\originelen``) whose lyrics,
    found online, are Dutch: a folder each with ``original.<ext>`` and
    ``lyrics.txt``."""
    from . import lyrics_fetch, video_trial, work_queue
    from .video_on_original import names_of, originals

    fetch = fetch or lyrics_fetch.fetch_reference
    folder = video_trial.videos_folder(context)
    out = []
    for original in originals(folder):
        artist, title = names_of(original)
        try:
            found = fetch(artist, title)
        except Exception:  # noqa: BLE001 - one song
            found = None
        lines = list(found.lines) if found is not None and found.lines \
            else []
        if not lines or not dutch(lines):
            continue
        place = queue.files / part / work_queue.job_id(
            "top2000|" + original.name)
        place.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, place / f"original{original.suffix.lower()}")
        (place / "lyrics.txt").write_text("\n".join(lines),
                                          encoding="utf-8")
        out.append((f"{TOP2000}{artist} - {title}", place))
    return out


def own_places(context, queue, part: str = "murmel"
               ) -> list[tuple[str, Path, str]]:
    """The songs E.10 measures, each ``(name, folder, language)``: the own
    Dutch songs and the Dutch originals of E.7. v1.0.295: E.25 too
    (``part``: its folder in the queue's files)."""
    from . import pipeline, work_queue
    from .front_to_back import songs_with_hand_timing
    from .jamendo_trial import lyrics_language, own_folder

    # v1.0.122 (the owner: improve E.10, only on Dutch songs): murmel is
    # a Dutch model - only Dutch songs are measured
    # (the English karaoke CDs and the own songs in another language went)
    places: list[tuple[str, Path, str]] = []
    # v1.0.113: own songs with a Dutch original (no timing of its words),
    # by their lyrics
    dutch = 0
    for song in songs_with_hand_timing(context):
        if dutch >= DUTCH_SONGS:
            break
        project = pipeline.context_for_project(pipeline.read_only(context),
                                               song)
        language = str(project.store.get_meta("language_choice") or "") \
            or lyrics_language(project)
        if language != "nl":
            continue
        source = own_folder(context, queue, song)
        if source is None:
            continue
        folder = queue.files / part / work_queue.job_id(song)
        folder.mkdir(parents=True, exist_ok=True)
        for path in source.iterdir():
            if path.is_file() and path.name != "hand_original.json":
                shutil.copy2(path, folder / path.name)
        try:
            lines = line_truth(project)
        except Exception:  # noqa: BLE001 - then by the lyrics only
            lines = []
        if any(line.get("start") is not None for line in lines):
            (folder / LINE_TRUTH).write_text(json.dumps(
                lines, ensure_ascii=False), encoding="utf-8")
        else:
            (folder / LINE_TRUTH).unlink(missing_ok=True)
        places.append((f"NL: {song}", folder, language))
        dutch += 1
    # v1.0.114 (the owner): the Dutch songs of the originals of E.7 (the
    # top 2000 mp3s), by the lyrics found online
    for name, folder in top2000_folders(context, queue, part=part):
        places.append((name, folder, "nl"))
    return places


def run(context, report, cancelled) -> str:
    from . import __version__, test_panel, work_queue
    from .separation_trial import _clear_files, local_capabilities

    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    store = work_queue.data_root(queue) / "murmel"
    try:
        results = json.loads((store / RESULTS_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        results = {}
    places = own_places(context, queue)
    jobs, listed = [], []
    for name, folder, language in places:
        for system in SYSTEMS:
            key = f"{name}|{system}|{version}"
            listed.append((name, system, key))
            if key in results and "failed" not in results[key]:
                continue
            job = {"id": work_queue.job_id("e10|" + key),
                   "kind": JOB_KIND, "class": f"e10:{system}",
                   "needs": ["ffmpeg", "demucs",
                             queue.ram_need(f"e10:{system}")],
                   "label": f"{name} ({system})",
                   "payload": {"key": key, "system": system,
                               "language": language,
                               "truth": "lyrics" if str(name)
                               .startswith(LYRICS_PARTS) else "words",
                               "folder": folder.relative_to(
                                   queue.root).as_posix()}}
            # v1.0.122 (the owner: make sure they are taken, it stopped
            # after a while): only murmel needs a computer that has
            # access to its model (v1.0.320: any that says so)
            if system == "murmel":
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
                            useful=lambda answer: "words" in (
                                answer.get("result") or {}))
    _clear_files(queue, "murmel")
    return report_text([(name, system, results.get(key) or {})
                        for name, system, key in listed])


# ------------------------------------------------------------------ report

def totals(rows: Sequence[tuple[str, str, dict]]) -> dict[str, dict]:
    from .aligners import _mean

    out: dict[str, dict] = {}
    for name, system, found in rows:
        part = "top2000" if str(name).startswith(TOP2000) else "nl"
        entry = out.setdefault(f"{system}|{part}", {
            "system": system, "part": part, "songs": 0, "failed": 0,
            "_rows": []})
        if "words" in found:
            entry["songs"] += 1
            entry["_rows"].append(found)
        elif found:
            entry["failed"] += 1
            entry.setdefault("why", found.get("failed", ""))
    for entry in out.values():
        rows_of = entry.pop("_rows")
        entry.update({key: _mean(r.get(key) for r in rows_of)
                      for key in ("wer", "matched", "within", "median",
                                  "seconds")})
        entry["peak_mb"] = max((r.get("peak_mb") or 0 for r in rows_of),
                               default=0) or None
    return out


def report_text(rows: Sequence[tuple[str, str, dict]]) -> str:
    from .aligners import _cell

    out = ["## " + t("e10_title"), "", t("e10_intro"), "", t("e10_cols"),
           "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: "
           "| --- |"]
    for entry in totals(rows).values():
        part = t("e10_part_top2000") if entry["part"] == "top2000" \
            else t("e10_part_nl")
        why = entry.get("why", "")[:80] if entry["failed"] else ""
        out.append(f"| {entry['system']} | {part} | {entry['songs']} "
                   f"| {_cell(entry['wer'])} | {_cell(entry['matched'])} "
                   f"| {_cell(entry['within'])} | {_cell(entry['median'])} "
                   f"| {_cell(entry['seconds'])} "
                   f"| {_cell(entry['peak_mb'])} | {why} |")
    out += ["", t("e10_legend")]
    return "\n".join(out)
