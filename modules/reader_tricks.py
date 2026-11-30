"""E.11 - the video reader reading fewer pictures (v1.0.107, I1).

The owner (3 November) had three open-source karaoke projects looked
through; VideOCR, which takes burned-in subtitles out of videos, lets its
text reader look only at pictures that changed, can keep only the light
letters, and puts several pictures together for one look. The video
reader of 1.5.21 and K.1 looks at a picture every second, changed or
not. This experiment reads a few videos (the owner: a small sample, not
the whole set) in each way of :data:`modules.video_lyrics.TRICKS`, from
start to end and without what was kept of them, and holds what comes
out against the truth of E.2 and against reading every picture:

* how many looks the text reader took, and the seconds per video;
* line starts and word times on time (JamendoLyrics, own hand timing),
  and the lines of the text found (own videos with the sites' text);
* how many of the lines read when every picture is read were read too.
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

CODE = "E.11"
JOB_KIND = "reader_trick"
#: Videos of each kind of truth (the owner: a small sample).
#: v1.0.124 (the owner: take it over only when every song was positive,
#: else a bigger set, with the moving backgrounds in mind): 9 -> 24
#: videos, the most of them KaraFun's (moving backgrounds, "text").
PER_KIND = {"words": 6, "lines": 6, "text": 12}
KINDS = ("words", "lines", "text")


def data_dir(queue) -> Path:
    from . import work_queue

    return work_queue.data_root(queue) / "reader_tricks"


def _pick(names: list[str], count: int) -> list[str]:
    return sorted(names, key=lambda n: hashlib.sha1(n.encode()).hexdigest()
                  )[:count]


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


def run_round(job: dict, queue, stop) -> dict:
    """One video read start to end in one way, nothing kept."""
    from . import video_lyrics
    from .local_copy import fetched

    payload = job["payload"]
    trick = str(payload.get("trick") or "")
    began = time.monotonic()
    stats: dict = {}
    with fetched(queue.root, job["id"], [payload["video"]]) as (path,):
        try:
            read = video_lyrics.read_video(path, stop=stop, trick=trick,
                                           stats=stats)
        except video_lyrics.VideoLyricsError as exc:
            if stop is not None and stop():
                return {"cancelled": True}
            return {"failed": str(exc)}
    if stop is not None and stop():
        return {"cancelled": True}
    return {"read": read.as_dict(), "trick": trick,
            "looks": stats.get("looks", 0),
            "pictures": stats.get("pictures", 0),
            "seconds": round(time.monotonic() - began, 1)}


def run(context, report, cancelled) -> str:
    from . import __version__, test_panel, video_learning, video_lyrics
    from . import work_queue
    from .separation_trial import local_capabilities

    queue = work_queue.queue_for(context).ensure()
    local = local_capabilities() & {"ffmpeg", "ocr"}
    videos = choose(video_learning.gather(context, queue, report))
    if not videos:
        return t("reader_tricks_none")
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    jobs = []
    for item in videos:
        for trick in video_lyrics.TRICKS:
            jobs.append({
                "id": work_queue.job_id(f"e11|{version}|{item['name']}|"
                                        f"{trick}"),
                "kind": JOB_KIND, "class": f"e11:{trick or 'every'}",
                "needs": ["ffmpeg", "ocr"],
                "label": f"{item['name'][:50]} ({trick or 'every'})",
                "payload": {"video": item["video"], "name": item["name"],
                            "trick": trick}})
    steps = test_panel.Steps(report, CODE, len(jobs),
                             plan=[job["class"] for job in jobs],
                             forecast=work_queue.forecaster(queue, version))
    answers: dict[tuple[str, str], dict] = {}

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        payload = job["payload"]
        answers[(payload["name"], payload["trick"])] = dict(
            answer.get("result") or {}, worker=answer.get("worker", ""))
        steps.tick(kind=job.get("class"))
        report(0, f"{job.get('label', '')}  ({answer.get('worker', '')})")

    handlers = {JOB_KIND: run_round}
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


def same_lines(read: dict, every: dict) -> float | None:
    """The share of the lines read from every picture that were read in
    this way as well (the same text, near the same moment)."""
    from . import video_lyrics

    base = [line for line in every.get("lines") or []]
    if not base:
        return None
    mine = list(read.get("lines") or [])
    hit = 0
    for line in base:
        if any(video_lyrics._similar(str(line.get("text", "")),
                                     str(other.get("text", "")))
               and abs(float(line.get("appear", 0))
                       - float(other.get("appear", 0))) <= 1.5
               for other in mine):
            hit += 1
    return hit / len(base)


def judge_all(videos: list[dict], answers: dict) -> dict:
    """Per way of reading, per video: the figures."""
    from . import ocr_experiment, video_learning, video_lyrics

    out: dict = {trick: {} for trick in video_lyrics.TRICKS}
    for item in videos:
        every = (answers.get((item["name"], "")) or {}).get("read") or {}
        for trick in video_lyrics.TRICKS:
            got = answers.get((item["name"], trick)) or {}
            row = {"kind": item["kind"], "seconds": got.get("seconds"),
                   "looks": got.get("looks"), "pictures": got.get("pictures"),
                   "worker": got.get("worker")}
            if "read" not in got:
                row["failed"] = str(got.get("failed", "-"))[:200]
                out[trick][item["name"]] = row
                continue
            found = video_learning.judge_read(got["read"], item["truth"])
            row.update(starts=found.get("starts_on_time"),
                       on_time=found.get("on_time"))
            if item["kind"] == "lines":
                row["starts"] = found.get("on_time")
            elif item["kind"] == "text":
                row["words"] = ocr_experiment.text_found(got["read"],
                                                         item["truth"])
            row["same"] = same_lines(got["read"], every) if every else None
            out[trick][item["name"]] = row
    return out


def _mean(rows, key) -> str:
    values = [r[key] for r in rows if r.get(key) is not None]
    return f"{100 * statistics.mean(values):.0f}%" if values else "-"


def _number(rows, key) -> str:
    values = [r[key] for r in rows if r.get(key)]
    return f"{statistics.mean(values):.0f}" if values else "-"


#: v1.0.124: a way of reading is worse on a video when it lost this much.
WORSE_BY = 0.005


def worse_than(row: dict, every: dict) -> bool:
    """Did this way of reading do worse on this video than reading every
    picture: lines of that reading missed, or fewer on time or found."""
    if row.get("same") is not None and row["same"] < 1.0 - WORSE_BY:
        return True
    return any(row.get(key) is not None and every.get(key) is not None
               and row[key] < every[key] - WORSE_BY
               for key in ("starts", "on_time", "words"))


def report_text(results: dict) -> str:
    lines = ["## " + t("reader_tricks_title"), "",
             t("reader_tricks_intro"), "", t("reader_tricks_cols"),
             "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for trick, per in results.items():
        rows = [r for r in per.values() if "failed" not in r]
        timed = [r for r in rows if r["kind"] in ("words", "lines")]
        text = [r for r in rows if r["kind"] == "text"]
        lines.append(
            f"| {trick or t('reader_tricks_every')} | {len(rows)} | "
            f"{_number(rows, 'looks')} | {_number(rows, 'seconds')} | "
            f"{_mean(timed, 'starts')} | {_mean(timed, 'on_time')} | "
            f"{_mean(text, 'words')} | {_mean(rows, 'same')} |")
    every = results.get("") or {}
    for trick, per in results.items():
        if not trick:
            continue
        compared = [name for name, row in per.items()
                    if "failed" not in row and name in every
                    and "failed" not in every[name]]
        worse = [name for name in compared if worse_than(per[name],
                                                         every[name])]
        lines += ["", t("reader_tricks_worse").format(
            trick=trick, worse=len(worse), videos=len(compared),
            names=", ".join(sorted(worse))[:300] or "-")]
    failed = sum(1 for per in results.values() for r in per.values()
                 if "failed" in r)
    if failed:
        lines += ["", t("ocr_experiment_failed").format(count=failed)]
    lines += ["", t("reader_tricks_legend")]
    return "\n".join(lines)
