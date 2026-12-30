"""v1.0.363: E.36 - Qwen3's aligner beside MMS and WhisperX.

The owner, 30 December: "take the languages we have already and it
supports; try some Dutch ones as well to see what it does".

Songs somebody timed per word: JamendoLyrics (English, German, French,
Spanish) and our own with the times of USDB or LRCLIB. Every aligner gets
the same voice, and looks for a line in the same stretch: where it is, up
to :data:`WRONG_S` beside it, as the listeners would have said. Qwen3's
also gets the whole song at once (``qwen_whole``), what it was made for.

What came of it is only measured; nothing here times a song.
"""
from __future__ import annotations

import hashlib
import json
import random
import shutil
import statistics
import time
from pathlib import Path
from typing import Sequence

from . import song_timing
from .translations import t

CODE = "E.36"
JOB_KIND = "aligner_trial"
#: (another name than in 1.0.363: helpers leave a kind that filled their
#: memory alone for hours, and this one no longer does)
JOB_CLASS = "e36:short"
PART = "e36"
MODEL = "Qwen/Qwen3-ForcedAligner-0.6B"
MODEL_ROOM = ("Qwen3-ForcedAligner-0.6B", 2.0)
#: The languages of the aligner a song of ours can be in; Dutch it does
#: not know.
LANGUAGES = ("en", "de", "fr", "es", "it", "pt")
UNKNOWN = "nl"
#: So many songs per language, of JamendoLyrics and of our own.
JAMENDO, OWN = 10, 8
WRONG_S = 0.6
#: At most so much of a song at once. The model was made for 300 s, but
#: 240 s of a song held 11 GB (30 December).
WHOLE_S = 100.0
#: A song whose times no aligner comes near is another recording.
FITS, FITS_S = 0.5, 0.3
ROUND_TIMEOUT_S = 2 * 3600
#: What is measured: which aligners' times, the middle one of each word.
WAYS = {"mms": ("mms",), "whisperx": ("whisperx",), "qwen": ("qwen",),
        "qwen_whole": ("qwen_whole",), "now": ("mms", "whisperx"),
        "with_qwen": ("mms", "whisperx", "qwen"),
        "with_whole": ("mms", "whisperx", "qwen_whole")}

RUNNER = r'''
def main():
    model_id, audio, asked, out = sys.argv[2:6]
    began = time.monotonic()
    try:
        import types
        import soundfile as sf
        import torch
        # (cuts Japanese into words, nothing else)
        sys.modules.setdefault("nagisa", types.ModuleType("nagisa"))
        from qwen_asr import Qwen3ForcedAligner
        wave, rate = sf.read(audio, dtype="float32", always_2d=True)
        wave = wave.mean(axis=1)
        model = Qwen3ForcedAligner.from_pretrained(
            model_id, dtype=torch.float32, device_map="cpu")
        clean = model.aligner_processor.clean_token
        found = {}
        for way, pieces in json.load(open(asked, encoding="utf-8")).items():
            rows = found[way] = []
            for low, high, words in pieces:
                given = [(n, clean(word)) for n, word in enumerate(words)]
                given = [(n, word) for n, word in given if word]
                part = wave[int(max(0, low) * rate):int(high * rate)]
                row = [None] * len(words)
                if given and len(part) > rate // 4:
                    items = model.align(
                        audio=(part, rate), language="English",
                        text=" ".join(word for _n, word in given))[0]
                    if len(items) == len(given):
                        for (n, _word), item in zip(given, items):
                            row[n] = round(max(0, low) + item.start_time, 3)
                rows += row
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}"[-300:], file=sys.stderr)
        return 2
    with open(out, "w", encoding="utf-8") as handle:
        json.dump({"found": found, "peak_mb": peak_mb(),
                   "seconds": round(time.monotonic() - began, 1)}, handle)
    return 0

sys.exit(main())
'''


# ------------------------------------------------------------------ songs

def by_chance(name: str) -> str:
    return hashlib.sha1(name.encode("utf-8")).hexdigest()


def jamendo_songs(queue, report) -> list[dict]:
    """Of every language :data:`JAMENDO`, always the same ones."""
    from . import jamendo_trial

    folder = jamendo_trial.data_dir(queue)
    out: list[dict] = []
    counts: dict = {}
    for song in sorted(jamendo_trial.prepare(queue, report),
                       key=lambda song: by_chance(song["name"])):
        language = song.get("language", "")
        if language not in LANGUAGES or counts.get(language, 0) >= JAMENDO:
            continue
        place = folder / song["folder"]
        try:
            hand = json.loads((place / "hand.json").read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            continue
        lines = [[[str(piece["text"]).strip(), float(piece["start"])]
                  for piece in line.get("syllables") or []
                  if str(piece["text"]).strip()] for line in hand]
        counts[language] = counts.get(language, 0) + 1
        out.append({"name": f"Jamendo: {song['name']}", "language": language,
                    "source": place / "original.mp3", "voice": False,
                    "lines": [line for line in lines if line]})
    return out


def own_songs(context, cancelled) -> list[dict]:
    """Of every language :data:`OWN` whose voice was kept and that USDB or
    LRCLIB has per word."""
    from . import carnaval_listen, cdg_vocals, heard_timing

    out: list[dict] = []
    counts: dict = {}
    for _path, mp3 in sorted(heard_timing.songs_of(context),
                             key=lambda item: by_chance(item[1].stem)):
        if cancelled():
            break
        if all(counts.get(language, 0) >= OWN
               for language in (*LANGUAGES, UNKNOWN)):
            break
        item = next((x for x in heard_timing.timed_before(mp3)
                     if x["whole"]), None)
        if item is None:
            continue
        lines = [[[word[0], word[1]] for word in line["words"]
                  if word[1] is not None] for line in item["lines"]]
        lines = [line for line in lines if line]
        language = cdg_vocals.lyrics_language(
            [" ".join(word for word, _start in line) for line in lines])
        voice = carnaval_listen.voice_place(mp3)
        if language not in (*LANGUAGES, UNKNOWN) or \
                counts.get(language, 0) >= OWN or not voice.is_file():
            continue
        counts[language] = counts.get(language, 0) + 1
        out.append({"name": mp3.stem, "language": language,
                    "source": voice, "voice": True, "lines": lines})
    return out


def windows(name: str, lines: Sequence[Sequence[Sequence]]) -> list[list]:
    """``[[low, high, words]]``: where each line is looked for - its place,
    as far beside it as a listener may be."""
    from .heard_timing import AFTER_S, BEFORE_S, in_pieces

    beside = random.Random(name)
    out = []
    for line in lines:
        for piece in in_pieces([{"text": word, "start": start}
                                for word, start in line]):
            wrong = beside.uniform(-WRONG_S, WRONG_S)
            out.append([
                round(max(0.0, piece[0]["start"] + wrong - BEFORE_S), 2),
                round(piece[-1]["start"] + wrong + AFTER_S, 2),
                [word["text"] for word in piece]])
    return out


def at_once(pieces: Sequence[Sequence]) -> list[list]:
    """The lines together, as much as goes in :data:`WHOLE_S`."""
    out: list[list] = []
    for low, high, words in pieces:
        if not out or high - out[-1][0] > WHOLE_S:
            out.append([low, high, []])
        out[-1][1] = max(high, out[-1][1])
        out[-1][2] = [*out[-1][2], *words]
    return out


# ------------------------------------------------------------------ rounds

def run_round(job: dict, queue, stop) -> dict:
    """On a helper: one song laid by the three aligners."""
    from . import disk, dutch_listeners, ffmpeg, heard_timing, separation
    from . import side_install, temp_tidy
    from .local_copy import fetched

    payload = job["payload"]
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            temp_tidy.work_dir("kt_e36_") as work:
        folder, work = Path(folder), Path(work)
        source = next(iter(sorted(folder.glob("sound.*"))), None)
        if source is None:
            return {"failed": t("e9_no_original")}
        try:
            disk.check_model(*MODEL_ROOM)
            voice = ffmpeg.convert_to_wav(source, work / "sound.wav")
            if not payload.get("voice"):
                voice = Path(separation.separate_way(
                    voice, work / "sep", separation.Way())["vocals"])
            if stop is not None and stop():
                return {"cancelled": True}
            mono = ffmpeg.convert_to_wav(voice, work / "voice16.wav",
                                         sample_rate=16000, channels=1)
            pieces = payload["pieces"]
            asked = work / "asked.json"
            asked.write_text(json.dumps(
                {"qwen": pieces, "qwen_whole": at_once(pieces)}),
                encoding="utf-8")
            # (a process of its own first: its memory is free again when
            # the other two begin)
            found = side_install.run_runner(
                dutch_listeners.QWEN_FOLDER, RUNNER,
                dutch_listeners.qwen_installed()["deps"],
                [MODEL, mono, asked], work / "qwen.json", ROUND_TIMEOUT_S)
            if "failed" in found:
                return {"failed": found["failed"]}
            if stop is not None and stop():
                return {"cancelled": True}
            began = time.monotonic()
            laid = heard_timing.lay(
                voice, [words for _low, _high, words in pieces],
                [[low, high] for low, high, _words in pieces],
                payload["language"])
        except disk.NotEnoughRoom as exc:
            return {"failed": str(exc), "release": True, "no_room": True}
        except Exception as exc:  # noqa: BLE001 - one round, the answer says
            return {"failed": f"{type(exc).__name__}: {exc}"[:200]}
    return {"starts": {**found["found"], **{
                name: [row[0] if row else None for row in rows]
                for name, rows in laid.items()}},
            "seconds": {"qwen": found["seconds"],
                        "others": round(time.monotonic() - began, 1)},
            "peak_mb": found.get("peak_mb")}


def run(context, report, cancelled) -> str:
    from . import __version__, proc, test_panel, work_queue
    from .separation_trial import _clear_files, local_capabilities

    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    store = work_queue.data_root(queue) / PART
    store.mkdir(parents=True, exist_ok=True)
    kept = store / "e36.json"
    results: dict = {}
    if not test_panel.REMEASURE:
        try:
            results = json.loads(kept.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    songs = jamendo_songs(queue, report) + own_songs(context, cancelled)
    if not songs:
        return t("e33_nothing")
    jobs = []
    for song in songs:
        if results.get(song["name"], {}).get("starts"):
            continue
        folder = queue.files / PART / work_queue.job_id(song["name"])
        target = folder / f"sound{song['source'].suffix.lower()}"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if not target.exists():
                shutil.copyfile(song["source"], target)
        except OSError:
            continue
        jobs.append({
            "id": work_queue.job_id(f"{CODE}|{version}|{song['name']}"),
            "kind": JOB_KIND, "class": JOB_CLASS,
            "needs": ["ffmpeg", "demucs", "whisperx",
                      proc.at_least(queue.ram_need(JOB_CLASS))],
            "label": song["name"][:60],
            "payload": {"name": song["name"], "voice": song["voice"],
                        "language": song["language"],
                        "folder": folder.relative_to(queue.root).as_posix(),
                        "pieces": windows(song["name"], song["lines"])}})
    steps = test_panel.Steps(report, CODE, len(jobs),
                             plan=[job["class"] for job in jobs],
                             forecast=work_queue.forecaster(queue, version))

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        result = dict(answer.get("result") or {},
                      worker=answer.get("worker", ""))
        if not result.get("cancelled"):
            results[job["payload"]["name"]] = result
            kept.write_text(json.dumps(results), encoding="utf-8")
        steps.tick(kind=job.get("class"))
        report(0, f"{job.get('label', '')}  ({result['worker']})")

    handlers = {JOB_KIND: run_round}
    if jobs:
        work_queue.run_jobs(queue, jobs, version, handlers, on_answer,
                            cancelled, local_accept=work_queue.accept_for(
                                local_capabilities(), handlers),
                            can=sorted(local_capabilities()), test=CODE,
                            try_first=False)
    _clear_files(queue, PART)
    text = report_text(songs, results)
    place = Path(context.paths.root) / "nakijken" / "timing"
    place.mkdir(parents=True, exist_ok=True)
    (place / "e36.md").write_text(text, encoding="utf-8")
    return text


# ------------------------------------------------------------------ report

def measured(song: dict, starts: dict) -> dict:
    """``{way: {level: ([ours], [his])}}`` over the words every aligner of
    now and Qwen's per line placed; empty when it is another recording."""
    his = [word[1] for line in song["lines"] for word in line]
    firsts = set()
    at = 0
    for line in song["lines"]:
        firsts.add(at)
        at += len(line)
    names = ("mms", "whisperx", "qwen", "qwen_whole")
    if any(len(starts.get(name) or ()) != len(his) for name in names):
        return {}
    near = [sum(x is not None and abs(x - y) <= FITS_S
                for x, y in zip(starts[name], his)) for name in names]
    if max(near) < FITS * len(his):
        return {}
    out: dict = {way: {"line": ([], []), "word": ([], [])} for way in WAYS}
    for at, moment in enumerate(his):
        if any(starts[name][at] is None for name in names):
            continue
        for way, used in WAYS.items():
            ours, theirs = out[way]["line" if at in firsts else "word"]
            ours.append(statistics.median(starts[name][at]
                                          for name in used))
            theirs.append(moment)
    return out


def report_text(songs: Sequence[dict], results: dict) -> str:
    lines = [f"# {t('e36_title')}", ""]
    failed = [song["name"] for song in songs
              if results.get(song["name"], {}).get("failed")]
    took: dict = {"qwen": [], "others": []}
    for language in (*LANGUAGES, UNKNOWN):
        totals: dict = {}
        count = other = 0
        for song in songs:
            starts = results.get(song["name"], {}).get("starts")
            if song["language"] != language or not starts:
                continue
            for name, seconds in results[song["name"]].get(
                    "seconds", {}).items():
                took[name].append(seconds)
            rows = measured(song, starts)
            count += bool(rows)
            other += not rows
            for way, levels in rows.items():
                for level, (ours, his) in levels.items():
                    both = totals.setdefault((level, way), ([], []))
                    both[0].extend(ours)
                    both[1].extend(his)
        if not count and not other:
            continue
        lines += [f"## {t('e36_language').format(language=language, songs=count, other=other)}",
                  "", t("e33_head"),
                  "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for level, name in (("line", t("e33_line")), ("word", t("e33_word"))):
            for way in WAYS:
                row = song_timing.compare(*totals.get((level, way),
                                                      ([], [])))
                if row["n"]:
                    lines.append(
                        f"| {name} | {way_name(way)} | {row['n']} | "
                        f"{row['median'] * 1000:+.0f} ms | "
                        f"{row['off'] * 1000:.0f} ms | {row['0.1']:.0%} | "
                        f"{row['0.2']:.0%} | {row['0.3']:.0%} |")
        lines.append("")
    if took["qwen"]:
        lines.append(t("e36_took").format(
            qwen=round(statistics.median(took["qwen"])),
            others=round(statistics.median(took["others"]))))
    if failed:
        lines += ["", t("e36_failed").format(songs=len(failed))]
        lines += [f"- {name}: {results[name]['failed']}" for name in failed]
    return "\n".join(lines) + "\n"


def way_name(way: str) -> str:
    return {"mms": "MMS", "whisperx": "WhisperX",
            "qwen": t("e36_qwen"), "qwen_whole": t("e36_whole"),
            "now": "MMS + WhisperX", "with_qwen": t("e36_with"),
            "with_whole": t("e36_with_whole")}[way]
