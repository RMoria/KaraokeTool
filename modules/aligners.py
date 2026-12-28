"""E.9 (v1.0.96): other singing aligners tried on the owner's songs.

The owner asked to try every lyrics aligner whose licence allows it, only
on the two strongest helpers (MainPC and Pav), and to measure how much
each one takes of the computer. Every round is one song with one aligner:

* LyricsAlignment-MTL (MIT): three ways - Baseline, MTL and MTL with the
  boundary model (BDR) - on the original as it is.
* lyrics-aligner by Schulze-Forster (MIT): on the original as it is; the
  word pronunciations come from g2p_en instead of the CMU web service.
* LyricsAlignment-Multilingual (MIT): on the Demucs vocals; needs the
  phonemizer package and eSpeak NG on the helper.
* SOFA (MIT) and AutoLyrixAlign (GPL-3) are reported only: SOFA has no
  model for English or Dutch, AutoLyrixAlign needs Linux and Kaldi.

The truth is the owner's hand timing (the same songs as 1.5.22). Every
aligner gets the words of the hand timing as its text, cleaned the way
all of them clean (letters and apostrophes), so word n of the answer is
word n of the hand timing. Reported: words and line starts within 0.3 s,
the median error, the seconds, the peak memory, the GPU memory and the
size of the installation.

The aligners are installed on the helper itself, next to the program
(``%LOCALAPPDATA%/KaraokeToolAligners``): the code from GitHub, the
packages the program lacks with ``pip --target`` into a folder of their
own that comes AFTER the program's packages, so nothing the program uses
is replaced. They run in a process of their own (a small runner script
that this module writes), which reports its own peak memory.
"""
from __future__ import annotations

import json
import os
import shutil
import statistics
import sys
import time
import unicodedata
import zipfile
from pathlib import Path
from typing import Sequence

from .translations import t
from . import temp_tidy

CODE = "E.9"
JOB_KIND = "aligner_round"
#: Only these helpers take the rounds (the owner's choice).
HOSTS = "MainPC,Pav"
RESULTS_FILE = "e9.json"
WITHIN_S = 0.3
#: A round that takes longer than this has failed.
ROUND_TIMEOUT_S = 3 * 3600

#: name -> (repository, branch, extra packages, works on)
REPOSITORIES = {
    "mtl": ("jhuang448/LyricsAlignment-MTL", "main",
            ["g2p_en", "resampy"], "mix"),
    "schufo": ("schufo/lyrics-aligner", "main", ["g2p_en"], "mix"),
    "multilingual": ("jhuang448/LyricsAlignment-Multilingual", "main",
                     ["phonemizer", "sortedcontainers"], "vocals"),
}
#: The variants measured: variant -> (repository name, way)
VARIANTS = {
    "mtl_baseline": ("mtl", "Baseline"),
    "mtl_mtl": ("mtl", "MTL"),
    "mtl_bdr": ("mtl", "MTL_BDR"),
    "schufo": ("schufo", ""),
    "multilingual": ("multilingual", "baseline"),
}
#: The aligners that are only reported, with the reason (a text key).
NOT_RUN = {
    "SOFA": "e9_sofa_reason",
    "AutoLyrixAlign": "e9_autolyrix_reason",
}


# --------------------------------------------------------------- the text

def clean_word(word: str) -> str:
    """A word the way every aligner reads it: letters without accents,
    lower case, apostrophes kept, everything else gone."""
    folded = unicodedata.normalize(
        "NFKD", str(word).replace("\u2019", "'").replace("`", "'")).encode(
        "ascii", "ignore").decode("ascii").lower()
    return "".join(c for c in folded if "a" <= c <= "z" or c == "'") \
        .strip("'")


def truth_words(hand: Sequence[dict]) -> list[dict]:
    """The words of a hand timing with their starts: ``{"word", "start",
    "line"}``, a word that cleans to nothing left out."""
    out = []
    for number, line in enumerate(hand or ()):
        if line.get("disabled"):
            continue
        current = None
        for index, piece in enumerate(line.get("syllables") or ()):
            text = str(piece.get("text", ""))
            if index == 0 or text.startswith(" ") or current is None:
                if current is not None:
                    out.append(current)
                current = {"word": text, "start": float(piece["start"]),
                           "line": number}
            else:
                current["word"] += text
        if current is not None:
            out.append(current)
    words = []
    for word in out:
        cleaned = clean_word(word["word"])
        if cleaned:
            words.append(dict(word, word=cleaned))
    return words


def lyrics_lines(words: Sequence[dict]) -> str:
    """The text the aligners get: the cleaned words, one line of the hand
    timing per line."""
    rows: list[list[str]] = []
    last = None
    for word in words:
        if word["line"] != last:
            rows.append([])
            last = word["line"]
        rows[-1].append(word["word"])
    return "\n".join(" ".join(row) for row in rows) + "\n"


def compare(truth: Sequence[dict], found: Sequence[float]) -> dict:
    """The aligner's word starts against the hand timing's, word for word
    (the texts are the same, so the counts are too; when they are not the
    shorter decides and the answer says so)."""
    pairs = list(zip(truth, found))
    if not pairs:
        return {"words": 0}
    errors = [abs(float(start) - word["start"]) for word, start in pairs]
    lines: dict[int, float] = {}
    for (word, _start), error in zip(pairs, errors):
        lines.setdefault(word["line"], error)
    within = sum(1 for e in errors if e <= WITHIN_S)
    line_within = sum(1 for e in lines.values() if e <= WITHIN_S)
    # v1.0.99: a truth that colours ahead (a karaoke CD): the median
    # signed difference taken off as well
    signed = [float(start) - word["start"] for word, start in pairs]
    shift = statistics.median(signed)
    shifted = [abs(e - shift) for e in signed]
    return {"words": len(pairs),
            "shift": round(shift, 3),
            "within_shifted": round(100.0 * sum(
                1 for e in shifted if e <= WITHIN_S) / len(pairs), 1),
            "count_differs": len(truth) != len(found),
            "within": round(100.0 * within / len(pairs), 1),
            "lines": len(lines),
            "line_within": round(100.0 * line_within / len(lines), 1)
            if lines else None,
            "median": round(statistics.median(errors), 3)}


# ------------------------------------------------------------ installation

def install_root() -> Path:
    """v1.0.317: on a helper inside its own folder
    (:func:`modules.side_install.root_of`)."""
    from . import side_install

    return side_install.root_of("KaraokeToolAligners")


def folder_size_mb(folder: Path) -> float:
    total = 0
    for path in Path(folder).rglob("*"):
        try:
            if path.is_file():
                total += path.stat().st_size
        except OSError:
            pass
    return round(total / 2 ** 20, 1)


def _download(url: str, target: Path) -> None:
    import urllib.request

    request = urllib.request.Request(url, headers={
        "User-Agent": "KaraokeTool"})
    with urllib.request.urlopen(request, timeout=600) as answer, \
            open(target, "wb") as out:
        shutil.copyfileobj(answer, out)


def ensure_installed(name: str, root: Path | None = None) -> dict:
    """The repository and its extra packages on this computer; returns
    ``{"repo", "deps", "size_mb", "seconds"}``. Done once; a marker says
    it is complete."""
    from . import proc

    repository, branch, packages, _works_on = REPOSITORIES[name]
    root = Path(root or install_root())
    repo, deps = root / name / "repo", root / name / "deps"
    marker = root / name / "installed.json"
    if marker.exists():
        try:
            # v1.0.318: the place it is now, not where it was installed
            return dict(json.loads(marker.read_text(encoding="utf-8")),
                        repo=str(repo), deps=str(deps))
        except (OSError, ValueError, TypeError):
            pass
    began = time.monotonic()
    shutil.rmtree(root / name, ignore_errors=True)
    (root / name).mkdir(parents=True, exist_ok=True)
    archive = root / name / "code.zip"
    _download(f"https://codeload.github.com/{repository}/zip/refs/heads/"
              f"{branch}", archive)
    unpacked = root / name / "unpacked"
    with zipfile.ZipFile(archive) as pack:
        pack.extractall(unpacked)
    archive.unlink(missing_ok=True)
    inner = next(p for p in unpacked.iterdir() if p.is_dir())
    shutil.move(str(inner), str(repo))
    shutil.rmtree(unpacked, ignore_errors=True)
    deps.mkdir(parents=True, exist_ok=True)
    if packages:
        proc.run([sys.executable, "-m", "pip", "install", "--quiet",
                  "--disable-pip-version-check", "--target", str(deps)]
                 + list(packages), timeout=3600)
    found = {"repo": str(repo), "deps": str(deps),
             "size_mb": folder_size_mb(root / name),
             "seconds": round(time.monotonic() - began, 1)}
    marker.write_text(json.dumps(found), encoding="utf-8")
    return found


# ------------------------------------------------------------------ runner

#: The script that runs one aligner in a process of its own. It is this
#: program's code, written next to the aligners on the helper.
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
    variant, way, repo, deps, audio, lyrics, out, language = sys.argv[1:9]
    sys.path.insert(0, repo)
    sys.path.append(deps)
    os.chdir(repo)
    began = time.time()
    try:
        import nltk
        for pack in ("averaged_perceptron_tagger",
                     "averaged_perceptron_tagger_eng", "cmudict"):
            nltk.download(pack, quiet=True)
    except Exception:
        pass
    import numpy as np
    if not hasattr(np, "Inf"):
        np.Inf = np.inf
    import torch
    original_load = torch.load
    def load(*args, **kwargs):
        kwargs.setdefault("weights_only", False)
        return original_load(*args, **kwargs)
    torch.load = load
    gpu = torch.cuda.is_available()
    if gpu:
        torch.cuda.reset_peak_memory_stats()
    if variant.startswith("mtl"):
        import wrapper
        y, words, lyrics_p, idx_word_p, idx_line_p = \
            wrapper.preprocess_from_file(audio, lyrics)
        aligned, words = wrapper.align(y, words, lyrics_p, idx_word_p,
                                       idx_line_p, method=way, cuda=True)
        step = 256 / 22050 * 3
        starts = [float(pair[0]) * step for pair in aligned]
    elif variant == "schufo":
        import pickle
        from g2p_en import G2p
        g2p = G2p()
        text = open(lyrics, encoding="utf-8").read()
        sounds = {}
        for word in text.split():
            if word not in sounds:
                sounds[word] = " ".join(
                    p.rstrip("0123456789") for p in g2p(word)
                    if p.strip() and p.rstrip("0123456789").isalpha())
        name = "kt"
        os.makedirs("files", exist_ok=True)
        with open(os.path.join("files", name + "_word2phonemes.pickle"),
                  "wb") as handle:
            pickle.dump(sounds, handle)
        audio_dir = os.path.join(os.path.dirname(out), "schufo_audio")
        text_dir = os.path.join(os.path.dirname(out), "schufo_text")
        os.makedirs(audio_dir, exist_ok=True)
        os.makedirs(text_dir, exist_ok=True)
        stem = "song"
        import shutil
        shutil.copy(audio, os.path.join(audio_dir, stem + os.path.splitext(
            audio)[1]))
        shutil.copy(lyrics, os.path.join(text_dir, stem + ".txt"))
        result_file = os.path.join("outputs", name, "word_onsets",
                                   stem + ".txt")
        if os.path.exists(result_file):
            os.remove(result_file)
        import runpy
        # v1.0.99 (E.9: "stft requires the return_complex parameter"):
        # the old code of this aligner on a newer PyTorch
        original_stft = torch.stft
        def stft(*args, **kwargs):
            if "return_complex" not in kwargs:
                kwargs["return_complex"] = True
                return torch.view_as_real(original_stft(*args, **kwargs))
            return original_stft(*args, **kwargs)
        torch.stft = stft
        argv = sys.argv
        sys.argv = ["align.py", audio_dir, text_dir, "--lyrics-format", "w",
                    "--onsets", "w", "--dataset-name", name]
        try:
            runpy.run_path("align.py", run_name="__main__")
        finally:
            sys.argv = argv
        starts = []
        for row in open(result_file, encoding="utf-8"):
            parts = row.rstrip("\n").split("\t")
            if len(parts) == 2:
                starts.append(float(parts[1]))
    else:
        import librosa
        import torch.nn as nn
        import torch.nn.functional as F
        import utils
        from model import AcousticModel, train_audio_transforms
        from phonemizer.backend import EspeakBackend
        from phonemizer.separator import Separator
        backend = EspeakBackend({"nl": "nl", "de": "de", "fr": "fr-fr",
                                 "es": "es", "it": "it"}.get(language,
                                                             "en-us"))
        separator = Separator(phone=";", word=None)
        phones, idx, start = [], [], 0
        for word in open(lyrics, encoding="utf-8").read().split():
            said = backend.phonemize([word], separator=separator,
                                     strip=True)[0]
            pieces = [p for p in said.split(";") if p]
            if phones:
                phones.append(" ")
            phones += pieces
            idx.append([start, start + len(pieces)])
            start += len(pieces) + 1
        device = "cuda" if gpu else "cpu"
        model = AcousticModel(1, 256, 72, 32, 1, 0.1).to(device)
        utils.load_model(model, "./checkpoints/checkpoint_Baseline", gpu)
        model.eval()
        y, _sr = librosa.load(audio, sr=16000, mono=True)
        y = librosa.resample(y, orig_sr=16000, target_sr=22050)
        length = y.shape[-1]
        with torch.no_grad():
            x = torch.tensor(y, dtype=torch.float32).reshape(1, 1, -1)
            x = x.to(device).squeeze(0).squeeze(1)
            x = train_audio_transforms.to(device)(x)
            x = nn.utils.rnn.pad_sequence(x, batch_first=True).unsqueeze(1)
            outputs = F.log_softmax(model(x), dim=2)
        step = 256 / 22050 * 3
        prediction = outputs.data.cpu().numpy().reshape(-1, outputs.shape[2])
        prediction = prediction[:int(length / 22050 // step), :]
        noise = np.random.uniform(low=1e-11, high=1e-10,
                                  size=prediction.shape)
        prediction = np.log(np.exp(prediction) + noise)
        aligned, _score = utils.alignment(prediction, phones, idx)
        starts = [float(pair[0]) * step for pair in aligned]
    found = {"starts": starts, "seconds": round(time.time() - began, 1),
             "peak_mb": peak_mb(), "gpu": gpu,
             "gpu_mb": round(torch.cuda.max_memory_allocated() / 2 ** 20)
             if gpu else 0}
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(found, handle)

main()
'''


def write_runner(root: Path | None = None) -> Path:
    root = Path(root or install_root())
    root.mkdir(parents=True, exist_ok=True)
    path = root / "kt_runner.py"
    if not path.exists() or path.read_text(encoding="utf-8") != RUNNER:
        path.write_text(RUNNER, encoding="utf-8")
    return path


def run_variant(variant: str, audio: Path, lyrics: Path, work: Path,
                language: str = "") -> dict:
    """One aligner on one song in a process of its own."""
    from . import proc

    name, way = VARIANTS[variant]
    installed = ensure_installed(name)
    runner = write_runner()
    out = Path(work) / f"{variant}.json"
    began = time.monotonic()
    result = proc.run([sys.executable, str(runner), variant, way or "-",
                       installed["repo"], installed["deps"], str(audio),
                       str(lyrics), str(out), language or "-"],
                      timeout=ROUND_TIMEOUT_S, check=False)
    if result.returncode != 0 or not out.exists():
        tail = (result.stderr or result.stdout or "").strip().splitlines()
        return {"failed": (tail[-1] if tail else
                           f"exit {result.returncode}")[:200],
                "size_mb": installed.get("size_mb")}
    found = json.loads(out.read_text(encoding="utf-8"))
    found["wall_seconds"] = round(time.monotonic() - began, 1)
    found["size_mb"] = installed.get("size_mb")
    found["install_seconds"] = installed.get("seconds")
    return found


# ------------------------------------------------------------------ rounds

#: v1.0.99: the word timing a round of E.9 is held against.
TRUTH_FILE = "truth.json"
#: v1.0.99: this many karaoke CDs with vocals of the set of C.8.
DISCS = 20


def disc_truth(song: dict) -> list[dict]:
    """A disc's reading as hand lines: one line per line, one piece per
    word, on the disc's clock."""
    from .jamendo_trial import _line

    out = []
    for line in song.get("lines") or []:
        words = [{"text": str(w.get("text", "")), "start": float(w["start"]),
                  "end": float(w.get("end", w["start"]))}
                 for w in line.get("words") or [] if "start" in w]
        if words:
            out.append(_line(len(out), words))
    return out


def disc_folders(context, queue, version: str, area: str = "aligners"
                 ) -> list[tuple[str, Path]]:
    """``(name, folder)`` of the CDs with vocals of C.8's set, each with
    its music and its word timing (:data:`TRUTH_FILE`), in the queue's
    files under ``area`` (v1.0.99: E.10 uses them too)."""
    from . import cdg_done, cdg_truth, cdg_vocals, video_trial, work_queue
    from . import video_on_original as vo

    folder = video_trial.videos_folder(context)
    discs_folder = Path(folder) / cdg_truth.CD_FOLDER
    read = cdg_vocals.vocal_discs([cdg_done.read_folder(discs_folder)])
    discs = read + cdg_vocals.vocal_discs([discs_folder])
    try:
        chosen = cdg_vocals.the_set(vo.data_dir(queue), discs, read)
    except Exception:  # noqa: BLE001 - without discs then
        return []
    out = []
    for disc in chosen[:DISCS]:
        music = cdg_vocals.music_of(disc)
        if music is None:
            continue
        try:
            truth = disc_truth(cdg_truth.read_disc(queue, disc))
        except Exception:  # noqa: BLE001 - one disc
            continue
        if not truth:
            continue
        place = queue.files / area / work_queue.job_id(
            "disc|" + disc.name)
        place.mkdir(parents=True, exist_ok=True)
        target = place / ("original" + music.suffix.lower())
        if not target.exists():
            shutil.copy2(music, target)
        (place / TRUTH_FILE).write_text(json.dumps(truth),
                                        encoding="utf-8")
        out.append((f"CD: {disc.stem}", place))
    return out


def run_round(job: dict, queue, stop) -> dict:
    """One song with one aligner, held against the hand timing."""

    from . import ffmpeg, separation
    from .local_copy import fetched

    payload = job["payload"]
    variant = payload["variant"]
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            temp_tidy.work_dir("kt_e9_") as work:
        folder, work = Path(folder), Path(work)
        original = next(iter(sorted(folder.glob("original.*"))), None)
        if original is None:
            return {"failed": t("e9_no_original")}
        # v1.0.99 (E.9 of 29 October: 4-6 percent - the owner's hand
        # timing is of his own text, sung over the melody, while the
        # original sings the original words): the truth of the original
        # words - a CD's word timing, or the owner's timing of the original
        # lyrics
        for name in (TRUTH_FILE, "hand_original.json", "hand.json"):
            if (folder / name).exists():
                hand = json.loads((folder / name).read_text(
                    encoding="utf-8"))
                break
        truth = truth_words(hand)
        if not truth:
            return {"failed": t("e9_no_words")}
        lyrics = work / "lyrics.txt"
        lyrics.write_text(lyrics_lines(truth), encoding="utf-8")
        try:
            audio = ffmpeg.convert_to_wav(original, work / "original.wav")
            if REPOSITORIES[VARIANTS[variant][0]][3] == "vocals":
                stems = separation.separate_way(audio, work / "demucs",
                                                separation.Way())
                audio = Path(stems["vocals"])
            if stop is not None and stop():
                return {"cancelled": True}
            found = run_variant(variant, Path(audio), lyrics, work,
                                str(payload.get("language") or ""))
        except Exception as exc:  # noqa: BLE001 - one round, the answer says
            return {"failed": f"{type(exc).__name__}: {exc}"[:200]}
    if "failed" in found:
        return found
    starts = found.pop("starts", [])
    found.update(compare(truth, starts))
    return found


def run(context, report, cancelled) -> str:
    from . import __version__, pipeline, test_panel, work_queue
    from .front_to_back import songs_with_hand_timing
    from .jamendo_trial import lyrics_language, own_folder
    from .separation_trial import _clear_files, local_capabilities

    songs = songs_with_hand_timing(context)
    if not songs:
        return t("front_to_back_nothing")
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    store = work_queue.data_root(queue) / "aligners"
    try:
        results = json.loads((store / RESULTS_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        results = {}
    jobs, listed = [], []
    for song in songs:
        project = pipeline.context_for_project(pipeline.read_only(context),
                                               song)
        language = str(project.store.get_meta("language_choice") or "") \
            or lyrics_language(project)
        source = None
        for variant in VARIANTS:
            key = f"{song}|{variant}|{version}"
            listed.append((song, variant, key))
            if key in results and "failed" not in results[key]:
                continue
            if source is None:
                source = own_folder(context, queue, song)
                # v1.0.99: only with the owner's timing of the original
                # words (his own text does not fit the original's voice)
                if source is None or not (source /
                                          "hand_original.json").exists():
                    listed.pop()
                    break
                folder = queue.files / "aligners" / work_queue.job_id(song)
                folder.mkdir(parents=True, exist_ok=True)
                for path in source.iterdir():
                    if path.is_file():
                        shutil.copy2(path, folder / path.name)
            vocals = REPOSITORIES[VARIANTS[variant][0]][3] == "vocals"
            jobs.append({"id": work_queue.job_id("e9|" + key),
                         "kind": JOB_KIND, "class": f"e9:{variant}",
                         "for": HOSTS,
                         "needs": ["ffmpeg", queue.ram_need(f"e9:{variant}")]
                         + (["demucs"] if vocals else []),
                         "label": f"{song} ({variant})",
                         "payload": {"key": key, "variant": variant,
                                     "language": language,
                                     "folder": folder.relative_to(
                                         queue.root).as_posix()}})
    # v1.0.99: and karaoke CDs with vocals, their own word timing as truth
    for name, folder in disc_folders(context, queue, version):
        for variant in VARIANTS:
            key = f"{name}|{variant}|{version}"
            listed.append((name, variant, key))
            if key in results and "failed" not in results[key]:
                continue
            vocals = REPOSITORIES[VARIANTS[variant][0]][3] == "vocals"
            jobs.append({"id": work_queue.job_id("e9|" + key),
                         "kind": JOB_KIND, "class": f"e9:{variant}",
                         "for": HOSTS,
                         "needs": ["ffmpeg", queue.ram_need(f"e9:{variant}")]
                         + (["demucs"] if vocals else []),
                         "label": f"{name} ({variant})",
                         "payload": {"key": key, "variant": variant,
                                     "language": "en",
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
    _clear_files(queue, "aligners")
    _clear_files(queue, "ftb")
    return report_text([(song, variant, results.get(key) or {})
                        for song, variant, key in listed])


# ------------------------------------------------------------------ report

def _mean(values) -> float | None:
    values = [v for v in values if isinstance(v, (int, float))]
    return round(sum(values) / len(values), 1) if values else None


def totals(rows: Sequence[tuple[str, str, dict]]) -> dict[str, dict]:
    """Per variant: songs, mean of the shares, medians, resources."""
    out: dict[str, dict] = {}
    for _song, variant, found in rows:
        entry = out.setdefault(variant, {"songs": 0, "failed": 0,
                                         "_rows": []})
        if "words" in found:
            entry["songs"] += 1
            entry["_rows"].append(found)
        elif found:
            entry["failed"] += 1
            entry.setdefault("why", found.get("failed", ""))
    for entry in out.values():
        rows_of = entry.pop("_rows")
        entry.update({
            "within": _mean(r.get("within") for r in rows_of),
            "within_shifted": _mean(r.get("within_shifted")
                                    for r in rows_of),
            "line_within": _mean(r.get("line_within") for r in rows_of),
            "median": _mean(r.get("median") for r in rows_of),
            "seconds": _mean(r.get("seconds") for r in rows_of),
            "peak_mb": max((r.get("peak_mb") or 0 for r in rows_of),
                           default=0) or None,
            "gpu_mb": max((r.get("gpu_mb") or 0 for r in rows_of),
                          default=0) or None,
            "size_mb": next((r.get("size_mb") for r in rows_of
                             if r.get("size_mb")), None)})
    return out


def _cell(value) -> str:
    return "-" if value is None else str(value)


def report_text(rows: Sequence[tuple[str, str, dict]]) -> str:
    out = ["## " + t("e9_title"), "", t("e9_intro"), "", t("e9_cols"),
           "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: "
           "| ---: | --- |"]
    for variant, entry in totals(rows).items():
        out.append(f"| {variant} | {entry['songs']} "
                   f"| {_cell(entry['within'])} "
                   f"| {_cell(entry.get('within_shifted'))} "
                   f"| {_cell(entry['line_within'])} "
                   f"| {_cell(entry['median'])} "
                   f"| {_cell(entry['seconds'])} "
                   f"| {_cell(entry['peak_mb'])} "
                   f"| {_cell(entry['gpu_mb'])} "
                   f"| {_cell(entry['size_mb'])} "
                   f"{('| ' + entry.get('why', '')[:80]) if entry['failed'] else '|'} |")
    for name, reason in NOT_RUN.items():
        out.append(f"| {name} | - | - | - | - | - | - | - | - | - "
                   f"| {t(reason)} |")
    out += ["", t("e9_legend")]
    return "\n".join(out)

