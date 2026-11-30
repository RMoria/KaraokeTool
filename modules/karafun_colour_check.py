"""K.10 - the colour reader held against K.1 on the KaraFun videos with
lyrics (v1.0.168).

The owner, 24 November: "stop alle karafun tests ... om dit eerst goed
te krijgen. Test aan de hand van liedjes waar we songtekst van hebben",
and on the measure of twenty videos: "ja gogo". Every KaraFun video K.1
finished and whose lyrics are known goes to the helpers once: the lines
found by their colours and read in their own strip
(:mod:`modules.karafun_colour`). The program holds three texts against
the lyrics - K.1's, the colour reader's and the two together
(:func:`modules.karafun_colour.combine`) - as the share of the lyrics'
letters found in order. Nothing in K.1's result changes yet: the lines of
the colour are kept (``kt_data/karafun/colour``) and
``karafun_check/colour_k10.csv`` has a row per video.
"""
from __future__ import annotations

import csv
import json
import logging
import queue as queues
import shutil
import statistics
import threading
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "K.10"
JOB_KIND = "karafun_colour"
OVERVIEW = "colour_k10.csv"
COLUMNS = ("file", "lyric_lines", "k1_lines", "colour_lines", "k1",
           "colour", "together", "from_colour", "missed", "appear_off")
#: Rounds out at once (a copy of the video each).
AHEAD = 12
#: Lyrics shorter than this are no measure.
LEAST_LYRIC_LINES = 8
FOLDER = "colour"


def run_round(job: dict, queue, stop) -> dict:
    import numpy as np

    from . import karafun_colour as kc
    from . import video_lyrics
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    try:
        rapid = video_lyrics.make_ocr("rapid3")
        parseq = video_lyrics.make_ocr("parseq")
    except video_lyrics.OcrUnavailable as exc:
        return {"failed": str(exc), "release": True}
    with fetched(queue.root, job["id"], [payload["video"]],
                 mirror=payload.get("mirror")) as (path,):
        try:
            duration, width, height = video_lyrics.video_info(Path(path))
        except video_lyrics.VideoLyricsError as exc:
            return {"failed": str(exc)}
        colours = kc.sung_colours(video_lyrics.iter_frames(
            Path(path), duration, kc.COLOUR_FPS, kc.SIZE))
        if not colours:
            return {"lines": [], "colours": [],
                    "seconds": round(time.monotonic() - began, 1)}
        tracker = kc.Tracker(colours)
        for moment, picture in video_lyrics.iter_frames(
                Path(path), duration, kc.FPS, kc.SIZE):
            if stop is not None and stop():
                return {"cancelled": True}
            tracker.feed(moment, picture)
        twice = (2 * kc.SIZE[0], 2 * kc.SIZE[1])
        lines = tracker.lines()
        for line in lines:
            if stop is not None and stop():
                return {"cancelled": True}
            frames = video_lyrics.read_frames(
                Path(path), line["best_t"] + 0.05, 0.1, 10, twice,
                kc.strip_crop(line["box"], twice))
            if not frames:
                continue
            strip = np.pad(frames[0][1], ((40, 40), (40, 40), (0, 0)))
            found = sorted(rapid(strip), key=lambda r: r.box[0])
            line["rapid"] = " ".join(r.text for r in found)
            line["parseq"] = " ".join(r.text for r in sorted(
                parseq.refine(strip, found), key=lambda r: r.box[0]))
    return {"lines": lines,
            "colours": [[int(v) for v in colour] for colour in colours],
            "seconds": round(time.monotonic() - began, 1)}


def videos_with_lyrics(queue, videos_folder: Path, cancelled=lambda: False,
                       say=lambda done, total: None) -> dict:
    """``{key: {"video", "lyrics", "k1"}}``: the KaraFun videos K.1
    finished whose lyrics are known (K.1's lines with the start of their
    first word)."""
    from . import karafun_check, lyrics_fetch, video_trial
    from . import video_on_original as vo

    out = {}
    videos = list(karafun_check.karafun_videos(videos_folder))
    for number, video in enumerate(videos):
        if cancelled():
            break
        if number % 100 == 0:
            say(number, len(videos))
        artist, title = vo.names_of(video)
        reference = lyrics_fetch.load_cached(artist, title)
        lyrics = [line for line in (getattr(reference, "lines", None) or [])
                  if str(line).strip()]
        if len(lyrics) < LEAST_LYRIC_LINES:
            continue
        key = video_trial.video_key(videos_folder, video)
        try:
            kept = json.loads(karafun_check._kept_path(queue, key)
                              .read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        k1 = [{"start": (line.get("words") or [{}])[0].get("start"),
               "appear": line.get("read_appear", line.get("appear")),
               "text": line.get("text") or ""}
              for line in kept.get("lines") or []]
        out[key] = {"video": video, "lyrics": lyrics, "k1": k1}
    return out


def measure(item: dict, lines: list) -> tuple[dict, list]:
    """The three measures of a video and the lines together."""
    from . import karafun_colour as kc

    lyrics = item["lyrics"]
    for line in lines:
        # of the two readers the one the lyrics hold best
        line["text"] = max((line.get("rapid") or "", line.get("parseq")
                            or ""), key=lambda text: kc.fit(text, lyrics))
    k1 = sorted((line for line in item["k1"] if line.get("text")),
                key=lambda line: line["start"] if line.get("start")
                is not None else 0.0)
    together = kc.combine(lines, item["k1"], lyrics)
    row = {"lyric_lines": len(lyrics), "k1_lines": len(k1),
           "colour_lines": len(lines),
           "k1": kc.found_share([line["text"] for line in k1], lyrics),
           "colour": kc.found_share([line["text"] for line in lines],
                                    lyrics),
           "together": kc.found_share([line["text"] for line in together],
                                      lyrics),
           "from_colour": sum(1 for line in together
                              if line["from"] == "colour")}
    # the lines K.1 does not have that the lyrics hold, and K.1's lines
    # that came at another time than the colour saw
    timed = [line for line in item["k1"] if line.get("start") is not None]
    row["missed"] = row["appear_off"] = 0
    for line in lines:
        near = [other for other in timed if abs(float(other["start"]) -
                                                line["start"]) <= kc.NEAR_S]
        if not near:
            row["missed"] += int(kc.fit(line["text"], lyrics) >= kc.TAKE_FIT)
        elif near[0].get("appear") is not None and abs(
                float(near[0]["appear"]) - line["appear"]) > 0.5:
            row["appear_off"] += 1
    return row, together


def keep_colour(queue, key: str, lines: list) -> None:
    """The lines by their colours for K.1, in the readers' file of the
    video (:func:`modules.karafun_check.kept_readers`, key ``colour``)."""
    from . import karafun_check, work_queue

    seen = karafun_check.kept_readers(queue, key)
    seen["colour"] = [{name: line.get(name) for name in
                       ("appear", "start", "end", "vanish", "box", "text")}
                      for line in lines if line.get("start") is not None]
    place = karafun_check.readers_dir(queue)
    try:
        place.mkdir(parents=True, exist_ok=True)
        (place / f"{work_queue.job_id(key)}.json").write_text(
            json.dumps(seen, ensure_ascii=False), encoding="utf-8")
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)


def report_text(rows: list, failed: int, place: Path) -> str:
    if not rows:
        return t("k10_none")

    def middle(key: str) -> str:
        return f"{statistics.median(float(r[key]) for r in rows):.1f}"

    def mean(key: str) -> str:
        return f"{statistics.mean(float(r[key]) for r in rows):.1f}"

    return t("k10_report").format(
        videos=len(rows), failed=failed,
        k1_median=middle("k1"), colour_median=middle("colour"),
        together_median=middle("together"), k1_mean=mean("k1"),
        colour_mean=mean("colour"), together_mean=mean("together"),
        better=sum(1 for r in rows if r["together"] > r["k1"] + 1),
        same=sum(1 for r in rows if abs(r["together"] - r["k1"]) <= 1),
        worse=sum(1 for r in rows if r["together"] < r["k1"] - 1),
        missed=sum(r["missed"] for r in rows),
        appear_off=sum(r["appear_off"] for r in rows),
        k1_lines=sum(r["k1_lines"] for r in rows),
        file=place / OVERVIEW)


def _kept_file(keep: Path, key: str) -> dict:
    from . import work_queue

    try:
        found = json.loads((keep / f"{work_queue.job_id(key)}.json")
                           .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _kept(keep: Path, key: str) -> list | None:
    """The lines read of a video before (``None``: not read yet)."""
    lines = _kept_file(keep, key).get("lines")
    return lines if isinstance(lines, list) else None


def _row_of(found: dict) -> dict | None:
    """A row of the overview with its numbers as numbers."""
    if not isinstance(found, dict) or not found:
        return None
    row = {}
    for name in COLUMNS:
        value = found.get(name)
        if name != "file":
            try:
                value = float(value)
            except (TypeError, ValueError):
                return None
            value = int(value) if value.is_integer() and name not in (
                "k1", "colour", "together") else value
        row[name] = value
    return row


def rows_before(place: Path) -> dict[str, dict]:
    """v1.0.176: the rows of the last overview, by video - measuring all
    4012 videos again took over an hour."""
    try:
        with (Path(place) / OVERVIEW).open(encoding="utf-8-sig",
                                           newline="") as handle:
            found = list(csv.DictReader(handle, delimiter=";"))
    except OSError:
        return {}
    out = {}
    for line in found:
        row = _row_of(line)
        if row is not None and row.get("file"):
            out[str(row["file"])] = row
    return out


def _tidy_copies(queue) -> int:
    """v1.0.174: the copies of videos no round needs any more out of the
    work folder. v1.0.177 (27 November: 40 GB of copies, the disk 98 %
    full): every copy but those of rounds in the queue now - the others
    are made again just before their round goes out."""
    folder = queue.files / "k10"
    out = set()
    for place in (queue.jobs, queue.claimed):
        try:
            out |= {entry.name.split(".")[0] for entry in place.iterdir()}
        except OSError:
            continue
    gone = 0
    try:
        places = list(folder.iterdir())
    except OSError:
        return 0
    for place in places:
        if place.name in out:
            continue
        shutil.rmtree(place, ignore_errors=True)
        gone += 1
    if gone:
        logger.info(t("log_k10_tidied"), gone)
    return gone


def run(context, report, cancelled) -> str:
    from . import __version__, karafun_check, test_panel, video_trial
    from . import work_queue
    from .media_mirror import Mirror
    from .separation_trial import local_capabilities

    videos_folder = video_trial.videos_folder(context)
    queue = work_queue.queue_for(context).ensure()
    # v1.0.176 (the owner: always show what the program is busy with)
    wanted = videos_with_lyrics(
        queue, videos_folder, cancelled, lambda done, total: report(
            0, f"{CODE} {t('k10_looking')}", done, total))
    if not wanted:
        return t("k10_none")
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    local = local_capabilities()
    mirror = Mirror.for_context(context)
    keep = karafun_check.readers_dir(queue).parent / FOLDER
    made: "queues.Queue" = queues.Queue(maxsize=AHEAD)
    rows: list[dict] = []
    # v1.0.174 (26 November: started anew, K.10 copied all 4012 videos
    # again - 62 GB - before it saw they were done): a video read already
    # counts at once from what was kept, without a copy or a round
    todo = dict(wanted) if test_panel.REMEASURE else {}
    if not test_panel.REMEASURE:
        before = rows_before(karafun_check.check_folder(videos_folder))
        for number, (key, item) in enumerate(sorted(wanted.items())):
            if cancelled():
                break
            if number % 50 == 0:
                report(0, f"{CODE} {t('k10_counting')}", number,
                       len(wanted))
            found = _kept_file(keep, key)
            kept = found.get("lines")
            if not isinstance(kept, list):
                todo[key] = item
                continue
            row = before.get(key) or _row_of(dict(found.get("row") or {},
                                                  file=key))
            if row is None:
                row, _together = measure(item, kept)
            rows.append(dict(row, file=key))
    _tidy_copies(queue)

    def copy_all() -> None:
        for key, item in sorted(todo.items()):
            if cancelled():
                break
            video = item["video"]
            job_id = work_queue.job_id(f"k10|{version}|{key}")
            place = queue.files / "k10" / job_id
            try:
                place.mkdir(parents=True, exist_ok=True)
                target = place / ("video" + video.suffix.lower())
                shutil.copyfile(video, target)
            except OSError:
                logger.exception(t("log_cdg_copy_failed"), video.name)
                continue
            made.put({"id": job_id, "kind": JOB_KIND, "class": "k10:read",
                      "needs": ["ffmpeg", "ocr", "ocr3", "parseq"],
                      "label": video.stem[:60],
                      "payload": mirror.tag(
                          {"name": key, "video": target.relative_to(
                              queue.root).as_posix()}, "video", video)})
        made.put(None)

    portion = {"out": 0, "in": 0, "done": False}

    def feed() -> list | None:
        out = []
        while portion["out"] + len(out) - portion["in"] < AHEAD:
            try:
                job = made.get_nowait()
            except queues.Empty:
                break
            if job is None:
                portion["done"] = True
                break
            out.append(job)
        portion["out"] += len(out)
        if portion["done"] and not out:
            return None
        return out

    steps = test_panel.Steps(report, CODE, len(todo),
                             forecast=work_queue.forecaster(queue, version))
    failed = [0]

    def on_answer(answer: dict) -> None:
        portion["in"] += 1
        job = answer["job"]
        key = job["payload"]["name"]
        shutil.rmtree(queue.root / Path(job["payload"]["video"]).parent,
                      ignore_errors=True)
        steps.tick(kind=job.get("class"))
        result = dict(answer.get("result") or {})
        item = wanted.get(key)
        if item is None or not isinstance(result.get("lines"), list):
            failed[0] += 1
            return
        row, together = measure(item, result["lines"])
        rows.append(dict(row, file=key))
        keep_colour(queue, key, result["lines"])
        try:
            keep.mkdir(parents=True, exist_ok=True)
            (keep / f"{work_queue.job_id(key)}.json").write_text(
                json.dumps({"lines": result["lines"],
                            "row": row,
                            "colours": result.get("colours") or [],
                            "together": together}, ensure_ascii=False),
                encoding="utf-8")
        except OSError as exc:
            logger.warning(t("log_report_write_failed"), exc)

    copier = threading.Thread(target=copy_all, daemon=True)
    copier.start()
    handlers = {JOB_KIND: run_round}
    try:
        work_queue.run_jobs(queue, [], version, handlers, on_answer,
                            cancelled,
                            local_accept=work_queue.accept_for(local,
                                                               handlers),
                            can=sorted(local), test=CODE, feed=feed,
                            feed_kinds=[JOB_KIND])
    finally:
        while copier.is_alive():
            try:
                made.get_nowait()
            except queues.Empty:
                pass
            copier.join(timeout=0.2)
    if not cancelled():
        _tidy_copies(queue)
    place = karafun_check.check_folder(videos_folder)
    try:
        place.mkdir(parents=True, exist_ok=True)
        with (place / OVERVIEW).open("w", encoding="utf-8-sig",
                                     newline="") as handle:
            writer = csv.DictWriter(handle, COLUMNS, delimiter=";",
                                    extrasaction="ignore")
            writer.writeheader()
            writer.writerows(sorted(rows, key=lambda r: r["together"] -
                                    r["k1"]))
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)
    return report_text(rows, failed[0], place)
