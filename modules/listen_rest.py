"""v1.0.284: C.20 - the songs without text on the screen, listened to.

The owner, 15 December: "een mp4 zonder tekst in beeld, maar wel gezongen
tekst kan nog steeds omgezet worden naar een karaoke nummer". Two kinds:

* the karaoke videos V.1 read no text from (``overzicht_V.1.csv``: no
  line read) - a music video, a lyric video without text;
* the discs "(No Graphics)" M.15 put aside (their music, in
  ``_to_delete\\no_graphics_<date>``).

Each is listened to as C.19 does (:func:`modules.carnaval_listen.
run_round`: the voice apart, Whisper and murmel), laid on its lyrics when
there are some. A song in which hardly anything is sung
(``carnaval_listen.INSTRUMENTAL_WORDS``) is no karaoke: it stays where it
is. A disc without picture whose music is sung goes back out of
``_to_delete`` into ``kt_media\\luisteren`` (made into a karaoke from its
singing from there). Per song in ``nakijken\\luisteren\\c20.csv``, what
was heard in ``nakijken\\luisteren\\timing``.
"""
from __future__ import annotations

import csv
import glob
import json
import logging
from pathlib import Path

from . import library, proc
from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.20"
SOUNDS = (".mp3", ".m4a", ".ogg", ".flac", ".wav")
BACK = "luisteren"


def silent_videos(videos_folder: Path) -> list[Path]:
    """The videos V.1 read no line from."""
    from . import video_check

    sheet = video_check.check_folder(videos_folder) / \
        f"overzicht_{video_check.OTHER_CODE}.csv"
    out = []
    try:
        with open(sheet, encoding="utf-8-sig", newline="") as handle:
            for row in csv.DictReader(handle, delimiter=";"):
                if row.get("video") and not int(row.get("lines_read") or 0):
                    out.append(Path(videos_folder) / row["video"])
    except (OSError, ValueError):
        return []
    return [video for video in out if video.exists()]


def unseen_discs(media: Path, places=()) -> list[Path]:
    """The music of the discs without picture put aside. v1.0.291: M.15
    puts them in ``_to_delete`` beside each disc folder's parent (the
    videos folder), not beside the media - ``places`` are those parents."""
    out = []
    folders = []
    for parent in [Path(media), *[Path(place) for place in places]]:
        try:
            for aside in (library.aside_of(parent), parent / library.ASIDE):
                folders += sorted(aside.glob("no_graphics_*"))
        except OSError:
            continue
    folders = list(dict.fromkeys(folders))
    for folder in folders:
        try:
            out += sorted(path for path in folder.rglob("*")
                          if path.suffix.lower() in SOUNDS)
        except OSError:
            continue
    return out


def places_of(context) -> list[Path]:
    """Where M.15 put the discs without picture: beside the parents of
    its disc folders."""
    from . import no_graphics

    try:
        return [Path(folder).parent for folder in no_graphics.folders(context)]
    except Exception:  # noqa: BLE001 - the media alone then
        return []


def back_out(path: Path, media: Path) -> Path | None:
    """A sung disc without picture out of ``_to_delete``: its music and
    the files beside it to ``kt_media\\luisteren``."""
    target = Path(media) / BACK
    try:
        target.mkdir(parents=True, exist_ok=True)
        for part in path.parent.glob(f"{glob.escape(path.stem)}.*"):
            if not (target / part.name).exists():
                library.move(part, target / part.name)
    except OSError as exc:
        logger.warning(t("log_c20_back_failed"), path.name, exc)
        return None
    return target / path.name


def run(context, report, cancelled) -> str:
    from . import (__version__, carnaval_listen, carnaval_mp3, lyrics_fetch,
                   test_board, video_trial, work_queue)

    videos_folder = Path(video_trial.videos_folder(context))
    media = carnaval_mp3.media_root(context)
    items = [("video", path) for path in silent_videos(videos_folder)] + \
        [("disc", path) for path in unseen_discs(media, places_of(context))]
    if not items:
        return t("c20_none")
    out = Path(context.paths.root) / "nakijken" / BACK
    timing = out / "timing"
    timing.mkdir(parents=True, exist_ok=True)
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__, False,
                                     kinds={carnaval_listen.JOB_KIND})
    texts, rounds, kinds = {}, [], {}
    for kind, path in items:
        artist, _, title = Path(path).stem.partition(" - ")
        found = lyrics_fetch.load_cached(artist.strip(), title.strip())
        texts[path.name] = [word for line in (found.lines if found else [])
                            for word in str(line).split()]
        kinds[path.name] = kind
        if (timing / f"{path.stem}.json").exists():
            continue
        rounds.append({
            "id": work_queue.job_id(f"{CODE}|{version}|{path}"),
            "kind": carnaval_listen.JOB_KIND, "class": "carn:listen",
            "needs": ["ffmpeg", "demucs", "whisper",
                      proc.at_least(queue.ram_need("carn:listen"))],
            "label": f"{CODE} {path.stem}"[:60],
            "payload": {"name": path.name, "language": "", "folder": "..",
                        "mp3": str(path)}})
    done = {"n": 0}

    def prepared(job: dict) -> dict:
        place = carnaval_listen.song_folder(queue, Path(job["payload"]["mp3"]))
        job["payload"]["folder"] = Path("..").joinpath(
            place.relative_to(queue.root.parent)).as_posix()
        return job

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        result = dict(answer.get("result") or {})
        name = job["payload"]["name"]
        where = Path(job["payload"]["mp3"])
        if "failed" not in result and "whisper" in result:
            words, wrong = carnaval_listen.score(
                texts.get(name) or [], result["whisper"],
                result.get("murmel"), result.get("others"))
            heard = max(len(result["whisper"]),
                        len(result.get("murmel") or []))
            sung = heard >= carnaval_listen.INSTRUMENTAL_WORDS
            kept = {"words": words, "heard": heard, "sung": sung,
                    "kind": kinds.get(name), "lyrics": bool(texts.get(name))
                    and not wrong, "lyrics_wrong": wrong,
                    "whisper": result["whisper"],
                    "murmel_words": result.get("murmel"),
                    "others": result.get("others") or {}}
            try:
                (timing / f"{Path(name).stem}.json").write_text(
                    json.dumps(kept, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
            if sung and kinds.get(name) == "disc":
                where = back_out(where, media) or where
        if "failed" not in result:
            # v1.0.292: its karaoke version beside it (where it is now)
            carnaval_listen.keep_karaoke(queue, job, result, where)
        done["n"] += 1
        test_board.running(CODE, done=done["n"], total=len(rounds),
                           phase=t("c20_phase"))

    if rounds:
        test_board.running(CODE, done=0, total=len(rounds),
                           phase=t("c20_phase"))
        portion = 40
        given = {"at": portion}

        def feed() -> list | None:
            if given["at"] >= len(rounds):
                return None
            some = [prepared(job) for job in
                    rounds[given["at"]:given["at"] + portion]]
            given["at"] += len(some)
            return some

        work_queue.run_jobs(queue, [prepared(job) for job in
                                    rounds[:portion]], version,
                            {carnaval_listen.JOB_KIND:
                             carnaval_listen.run_round}, on_answer,
                            cancelled, test=CODE, feed=feed,
                            feed_kinds=[carnaval_listen.JOB_KIND])
    return summary(out, timing)


def summary(out: Path, timing: Path) -> str:
    from . import carnaval_listen

    counts = {"videos": 0, "discs": 0, "sung": 0, "silent": 0, "sure": 0}
    rows = []
    for path in sorted(timing.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        kind = data.get("kind") or ""
        counts["videos" if kind == "video" else "discs"] += 1
        counts["sung" if data.get("sung") else "silent"] += 1
        share = carnaval_listen.sure_share(data.get("words") or [],
                                           bool(data.get("lyrics")))
        counts["sure"] += share >= carnaval_listen.SURE_SHARE
        rows.append([path.stem, kind, data.get("heard"),
                     "yes" if data.get("sung") else "no",
                     "yes" if data.get("lyrics") else "no",
                     round(share * 100)])
    with open(out / "c20.csv", "w", encoding="utf-8-sig",
              newline="") as sheet:
        writer = csv.writer(sheet, delimiter=";")
        writer.writerow(["song", "kind", "heard", "sung", "lyrics",
                         "sure_percent"])
        writer.writerows(rows)
    return t("c20_done").format(**counts)
