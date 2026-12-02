"""K.8 - the golden set as a fixed yardstick (v1.0.167, letter A).

The owner checked songs line by line on the pages of the golden set
(``C:/Muziek\\gouden_set``): his answers per page (per line right, or
the right text) and, in the folder :data:`SHOWN`, the lines the
page showed (time and text). Every line he answered is a line whose text
is known for sure. K.8 holds what the program has now for those songs -
the CDs as read (``karaokecd\\cdg_text``, or ``karaokecd_read`` when
finished), the videos as K.1 finished them (or ``karafun_read``) -
against those lines: a line is right when its letters are the same
(capitals aside), a word when it stands at its place. Nothing changes.
``gouden_set\\measure_k8.csv`` has a row per song; ``measures_k8.csv`` keeps a
row per run, so every build can be held against the one before.
"""
from __future__ import annotations

import csv
import difflib
import json
import logging
import re
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "K.8"
FOLDER = "gouden_set"
MEASURE = "measure_k8.csv"
HISTORY = "measures_k8.csv"
#: The lines the pages showed (the folder made with the pages).
SHOWN = "regels"
#: A line of the program is the yardstick's line when it starts this
#: close to it.
NEAR_S = 2.0
COLUMNS = ("n", "soort", "song", "lines", "lines_right", "words",
           "words_right", "not_found")
HISTORY_COLUMNS = ("at", "version", "songs", "lines", "lines_right",
                   "words", "words_right")


def _words(text: str) -> list[str]:
    return [w for w in re.sub(r"[^\w' ]", " ", str(text or "").lower())
            .replace("'", "").split() if w]


def yardstick(folder: Path) -> dict:
    """``{n: {"soort", "name", "lines": [{"t", "text"}]}}``: every line
    the owner answered, with its right text."""
    folder = Path(folder)
    out = {}
    for path in sorted((folder / "kijken").glob("gouden_*.json")):
        try:
            answers = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for number, song in (answers or {}).items():
            try:
                shown = json.loads((folder / SHOWN /
                                    f"{int(number):02d}.json")
                                   .read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            lines = []
            for index, answer in sorted((song.get("lines") or {}).items(),
                                        key=lambda kv: int(kv[0])):
                if int(index) >= len(shown.get("lines") or ()):
                    continue
                text = answer.get("old") if answer.get("ok") else \
                    answer.get("text")
                lines.append({"t": float(shown["lines"][int(index)]["t"]),
                              "text": str(text or "")})
            if lines:
                out[str(int(number))] = {"soort": shown.get("soort") or
                                         song.get("soort"),
                                         "name": song.get("name") or
                                         shown.get("name"),
                                         "lines": lines}
    return out


def _disc_lines(videos_folder: Path, name: str) -> list[tuple[float, str]]:
    from . import cdg_done, cdg_text

    discs = Path(videos_folder) / "karaokecd"
    for path in (cdg_text.folder_of(discs) / (name + ".json"),
                 cdg_done.read_folder(discs) / (name + ".timing.json")):
        try:
            found = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        lines = (found.get("song") or found).get("lines") or []
        return [(float(line.get("start") or 0), " ".join(
            str(w.get("text") or "") for w in line.get("words") or []))
            for line in lines if line.get("words")]
    return []


def _video_lines(context, videos_folder: Path, name: str
                 ) -> list[tuple[float, str]]:
    from . import karafun_check, video_trial, work_queue

    lines = None
    queue = work_queue.queue_for(context)
    for video in karafun_check.karafun_videos(videos_folder):
        if video.stem == name:
            key = video_trial.video_key(videos_folder, video)
            try:
                lines = json.loads(karafun_check._kept_path(queue, key)
                                   .read_text(encoding="utf-8"))["lines"]
            except (OSError, ValueError, KeyError):
                lines = None
            break
    if lines is None:
        try:
            lines = json.loads((karafun_check.read_folder(videos_folder) /
                                (name + ".timing.json")).read_text(
                encoding="utf-8")).get("lines") or []
        except (OSError, ValueError):
            return []
    out = []
    for line in lines:
        words = line.get("words") or []
        if not words:
            continue
        begin = words[0].get("start", line.get("appear"))
        out.append((float(begin if begin is not None else 0),
                    " ".join(str(w.get("text") or "") for w in words)))
    return out


def measure(wanted: list, have: list[tuple[float, str]]) -> dict:
    """The yardstick's lines of a song against what the program has."""
    row = {"lines": 0, "lines_right": 0, "words": 0, "words_right": 0,
           "not_found": 0}
    for item in wanted:
        right = _words(item["text"])
        if not right:
            continue
        row["lines"] += 1
        row["words"] += len(right)
        near = [(abs(at - item["t"]), text) for at, text in have
                if abs(at - item["t"]) <= NEAR_S]
        if not near:
            row["not_found"] += 1
            continue
        # the nearest line, or a near one with the same words
        best = max(near, key=lambda pair: (
            difflib.SequenceMatcher(None, right, _words(pair[1])).ratio(),
            -pair[0]))[1]
        theirs = _words(best)
        if "".join(theirs) == "".join(right):
            row["lines_right"] += 1
        matcher = difflib.SequenceMatcher(None, right, theirs,
                                          autojunk=False)
        row["words_right"] += sum(block.size for block in
                                  matcher.get_matching_blocks())
    return row


def _share(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}" if whole else "0.0"


def folder_of(context, videos_folder) -> Path:
    """v1.0.199 (the owner: everything in C:/Muziek/KaraokeTool):
    ``nakijken\\gouden_set`` in the program's folder; else beside the
    videos (as before)."""
    for folder in (Path(context.paths.root) / "nakijken" / FOLDER,
                   Path(videos_folder).parent / FOLDER,
                   Path(context.paths.root).parent / FOLDER):
        if folder.is_dir():
            return folder
    return Path(context.paths.root) / "nakijken" / FOLDER


def run(context, report, cancelled) -> str:
    from . import __version__, video_trial

    videos_folder = video_trial.videos_folder(context)
    folder = folder_of(context, videos_folder)
    wanted = yardstick(folder)
    if not wanted:
        return t("k8_none").format(folder=folder)
    rows = []
    for number, song in sorted(wanted.items(), key=lambda kv: int(kv[0])):
        if cancelled():
            break
        report(0, f"{CODE} {song['name']}", len(rows), len(wanted))
        have = _disc_lines(videos_folder, song["name"]) \
            if song["soort"] == "cd" else \
            _video_lines(context, videos_folder, song["name"])
        row = measure(song["lines"], have)
        rows.append(dict(row, n=number, soort=song["soort"],
                         song=song["name"]))
    total = {key: sum(row[key] for row in rows) for key in
             ("lines", "lines_right", "words", "words_right", "not_found")}
    before = None
    try:
        with (folder / MEASURE).open("w", encoding="utf-8-sig",
                                     newline="") as handle:
            writer = csv.DictWriter(handle, COLUMNS, delimiter=";",
                                    extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        history = folder / HISTORY
        if history.exists():
            with history.open(encoding="utf-8-sig") as handle:
                old = list(csv.DictReader(handle, delimiter=";"))
            before = old[-1] if old else None
        new = not history.exists()
        with history.open("a", encoding="utf-8-sig" if new else "utf-8",
                          newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            if new:
                writer.writerow(HISTORY_COLUMNS)
            writer.writerow([time.strftime("%Y-%m-%d %H:%M"), __version__,
                             len(rows), total["lines"], total["lines_right"],
                             total["words"], total["words_right"]])
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)
    parts = [t("k8_report").format(
        songs=len(rows), cds=sum(1 for r in rows if r["soort"] == "cd"),
        videos=sum(1 for r in rows if r["soort"] != "cd"),
        lines=total["lines"], lines_right=total["lines_right"],
        lines_share=_share(total["lines_right"], total["lines"]),
        words=total["words"], words_right=total["words_right"],
        words_share=_share(total["words_right"], total["words"]),
        not_found=total["not_found"], file=folder / MEASURE)]
    if before:
        parts.append(t("k8_before").format(
            version=before.get("version"),
            lines_share=_share(int(before.get("lines_right") or 0),
                               int(before.get("lines") or 0)),
            words_share=_share(int(before.get("words_right") or 0),
                               int(before.get("words") or 0))))
    return "\n\n".join(parts)
