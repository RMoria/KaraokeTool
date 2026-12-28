"""E.3 - text readers compared (v1.0.45).

The video reader stands or falls with its text reader. On 632 pictures the
newest RapidOCR (3.x, PP-OCRv6) found as much text as the one the program
uses (1.2) and read the spaces between words far better (98% against 90%);
a word run together with the next gets no time of its own, and of the
words in the videos only 46% got one. This experiment reads the same
videos with each text reader, start to end, on the helpers that have
both, and holds what comes out against the truth:

* JamendoLyrics videos of E.1 (a time for every word): line starts and
  word times on time;
* the owner's karaoke videos of songs with a hand timing: line starts on
  time;
* the owner's other karaoke videos (the text of the sites): words found,
  and how often the spaces were read.

The videos and their truths are those of E.2.

The readers: ``rapid1`` (the program's), ``rapid3`` (PP-OCRv6 small, comes
with the package) and ``rapid3_latin`` (PP-OCRv5 with the model for Latin
letters with accents, fetched by the helper at its first use); v1.0.153
``parseq``: PARSeq on the lines rapid3 finds, word by word, rapid3 as the
second meter. v1.0.295: ``rapid3_medium``, PP-OCRv6 medium (the larger
model of RapidOCR 3.10).
"""
from __future__ import annotations

import hashlib
import json
import logging
import statistics
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.3"
JOB_KIND = "ocr_compare"
#: Videos of each kind in the experiment (chosen the same way every time).
#: v1.0.154 (the owner: "test over de hele set"): every video. v1.0.156
#: (32,000 rounds, about 25 days of computing; the owner: tests should end
#: soon): a large sample, the same every time.
PER_KIND = {"words": 40, "lines": 30, "text": 40}
#: The kinds of truth, in the order of the report.
KINDS = ("words", "lines", "text")


def data_dir(queue) -> Path:
    from . import work_queue

    return work_queue.data_root(queue) / "ocr_experiment"


def _pick(names: list[str], count: int | None) -> list[str]:
    return sorted(names, key=lambda n: hashlib.sha1(n.encode()).hexdigest()
                  )[:count]


def _names(name: str, engine: str) -> str:
    """A name for the reader's caches of one video and one text reader
    that stays apart from the others (names are cut at 120 letters)."""
    digest = hashlib.sha1(name.encode("utf-8")).hexdigest()[:12]
    return f"{engine}_{digest}_{name[:80]}"


def run_round(job: dict, queue, stop) -> dict:
    """One video read start to end with one text reader."""
    from . import video_lyrics
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    engine = payload["engine"]
    name = _names(payload["name"], engine)
    folder = data_dir(queue)
    try:
        ocr = video_lyrics.make_ocr(engine)
    except video_lyrics.OcrUnavailable as exc:
        return {"failed": str(exc), "release": True}
    with fetched(queue.root, job["id"], [payload["video"]],
                 mirror=payload.get("mirror")) as (path,):
        try:
            read = video_lyrics.read_video(
                path, ocr, stop=stop, cache=folder / "read", cache_name=name,
                tracks=folder / "tracks" / (video_lyrics._cache_file(
                    folder, path, name).name.replace(".sightings.json",
                                                     ".npz")))
        except video_lyrics.VideoLyricsError as exc:
            if stop is not None and stop():
                return {"cancelled": True}
            return {"failed": str(exc)}
    if stop is not None and stop():
        return {"cancelled": True}
    return {"read": read.as_dict(), "engine": engine,
            "seconds": round(time.monotonic() - began, 1)}


def choose(found: dict) -> list[dict]:
    """From the videos of E.2 with a truth: a few of every kind, the same
    ones every time."""
    by_kind: dict[str, list[str]] = {kind: [] for kind in KINDS}
    for name, item in found.items():
        truth = item.get("truth") or {}
        if item.get("skip") or truth.get("skip"):
            continue
        if truth.get("kind") in by_kind:
            by_kind[truth["kind"]].append(name)
    out = []
    for kind in KINDS:
        for name in _pick(by_kind[kind], PER_KIND[kind]):
            out.append({"name": name, "kind": kind,
                        "video": found[name]["video"],
                        "truth": found[name]["truth"]})
    return out


def run(context, report, cancelled) -> str:
    """E.3 itself, through the work queue."""
    from . import __version__, stem_trial, test_panel, video_learning
    from . import video_lyrics, work_queue
    from .separation_trial import local_capabilities

    queue = work_queue.queue_for(context).ensure()
    local = local_capabilities() & {"ffmpeg", "ocr", "ocr3"}
    if "ocr3" not in local and not stem_trial._somebody_can(queue, "ocr3"):
        return t("ocr_experiment_nobody")
    videos = choose(video_learning.gather(context, queue, report))
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    from .media_mirror import Mirror

    mirror = Mirror.for_context(context)
    jobs = []
    for item in videos:
        for engine in video_lyrics.OCR_ENGINES:
            jobs.append({
                "id": work_queue.job_id(f"e3|{version}|{item['name']}|"
                                        f"{engine}"),
                "kind": JOB_KIND, "class": f"e3:{engine}",
                "needs": ["ffmpeg", "ocr", "ocr3"] + (
                    ["parseq"] if engine in ("parseq", "together") else []),
                "label": f"{item['name'][:50]} ({engine})",
                "payload": mirror.tag_relative(
                    {"video": item["video"], "name": item["name"],
                     "engine": engine}, "video", queue.root)})
    steps = test_panel.Steps(report, CODE, len(jobs),
                             plan=[job["class"] for job in jobs],
                             forecast=work_queue.forecaster(queue, version))
    answers: dict[tuple[str, str], dict] = {}

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        payload = job["payload"]
        answers[(payload["name"], payload["engine"])] = dict(
            answer.get("result") or {}, worker=answer.get("worker", ""))
        steps.tick(kind=job.get("class"))
        report(0, f"{job.get('label', '')}  ({answer.get('worker', '')})")

    handlers = {JOB_KIND: run_round}
    if jobs:
        work_queue.run_jobs(
            queue, jobs, version, handlers, on_answer, cancelled,
            local_accept=work_queue.accept_for(local, handlers),
            can=sorted(local), test=CODE,
            useful=lambda answer: bool(((answer.get("result") or {})
                                        .get("read") or {}).get("lines")))
    results = judge_all(videos, answers)
    try:
        data_dir(queue).mkdir(parents=True, exist_ok=True)
        (data_dir(queue) / "results.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=1),
            encoding="utf-8")
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)
    return report_text(results)


def spaces_read(read: dict, reference_lines: list[str]) -> tuple[int, int]:
    """Of the lines read that are lyrics (ten letters or more): how many
    were read with the spaces between their words."""
    from . import lyrics_fetch

    known = ["".join(lyrics_fetch.normal_words(line))
             for line in reference_lines]
    total = good = 0
    for line in read.get("lines", ()):
        words = lyrics_fetch.normal_words(line.get("text", ""))
        joined = "".join(words)
        if len(joined) < 10 or not any(joined in k for k in known):
            continue
        total += 1
        # the same letters, as many words as the line of the lyrics
        right = next(len(lyrics_fetch.normal_words(r))
                     for r, k in zip(reference_lines, known) if joined in k)
        good += len(words) >= min(right, 3)
    return good, total


def _lines_of(truth: dict, read: dict) -> list[str]:
    from . import video_learning

    lines = truth.get("lines") or []
    if truth.get("versions"):
        lines, _site = video_learning.best_version(truth["versions"], read,
                                                   lines)
    return [line.get("text", "") if isinstance(line, dict) else str(line)
            for line in lines]


def judge_all(videos: list[dict], answers: dict) -> dict:
    """Per text reader, per video: the figures against the truth."""
    from . import video_learning, video_lyrics

    out: dict = {engine: {} for engine in video_lyrics.OCR_ENGINES}
    for item in videos:
        for engine in video_lyrics.OCR_ENGINES:
            got = answers.get((item["name"], engine)) or {}
            row = {"kind": item["kind"], "seconds": got.get("seconds"),
                   "worker": got.get("worker")}
            if "read" not in got:
                row["failed"] = str(got.get("failed", "-"))[:200]
            else:
                found = video_learning.judge_read(got["read"], item["truth"])
                row.update(starts=found.get("starts_on_time"),
                           on_time=found.get("on_time"),
                           ends=found.get("ends_on_time"),
                           words=found.get("words_paired", 0) / max(
                               1, int(found.get("hand_words") or 0)))
                if item["kind"] == "lines":
                    # v1.0.48: a line truth has its starts as "on time"
                    row["starts"] = found.get("on_time")
                elif item["kind"] == "text":
                    # v1.0.48: a text has no times - the lines of the text
                    # found, as 1.5.21 counts them
                    row["words"] = text_found(got["read"], item["truth"])
                if item["kind"] != "lines":
                    good, total = spaces_read(
                        got["read"], _lines_of(item["truth"], got["read"]))
                    row["spaces"] = good / total if total else None
            out[engine][item["name"]] = row
    return out


def text_found(read: dict, truth: dict) -> float | None:
    """The share of the lines of a text that were read (1.5.21's
    coverage)."""
    from . import lyrics_fetch, video_lyrics, video_trial

    lines = _lines_of(truth, read)
    if not lines:
        return None
    found = video_trial.compare(video_lyrics.VideoLyrics.from_dict(read),
                                lyrics_fetch.Reference("", "", lines))
    return found.coverage


def _mean(rows, key) -> str:
    values = [r[key] for r in rows if r.get(key) is not None]
    return f"{100 * statistics.mean(values):.0f}%" if values else "-"


def report_text(results: dict) -> str:
    lines = ["## " + t("ocr_experiment_title"), "",
             t("ocr_experiment_intro"), "",
             t("ocr_experiment_cols"),
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: "
             "| ---: | ---: | ---: |"]
    for engine, per in results.items():
        rows = [r for r in per.values() if "failed" not in r]
        kind = {k: [r for r in rows if r["kind"] == k] for k in KINDS}
        seconds = [r["seconds"] for r in rows if r.get("seconds")]
        lines.append(
            f"| {engine} | {len(kind['words'])} | "
            f"{_mean(kind['words'], 'starts')} | "
            f"{_mean(kind['words'], 'on_time')} | "
            f"{_mean(kind['words'], 'ends')} | "
            f"{len(kind['lines'])} | {_mean(kind['lines'], 'starts')} | "
            f"{len(kind['text'])} | {_mean(kind['text'], 'words')} | "
            f"{_mean(kind['words'] + kind['text'], 'spaces')} | "
            f"{statistics.mean(seconds):.0f} |" if seconds else
            f"| {engine} | - | - | - | - | - | - | - | - | - | - |")
    failed = sum(1 for per in results.values() for r in per.values()
                 if "failed" in r)
    if failed:
        lines += ["", t("ocr_experiment_failed").format(count=failed)]
    lines += ["", t("ocr_experiment_legend")]
    return "\n".join(lines)
