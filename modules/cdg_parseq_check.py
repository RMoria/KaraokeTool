"""C.10 - the karaoke CDs at 100 % read again with PARSeq (v1.0.152).

The owner, 17 November: "PARSeq als standaard gebruiken als die beter is,
rapidocr als tweede meter ... Test de 100% nogmaals met PARSeq". E.13 had
PARSeq right for 121 of 173 doubtful words (rapid: 111), and E.14 showed
that discs at 100 % can hold the misreadings of their twin discs.

Every disc in ``karaokecd_read`` goes to the helpers once: each word of
its kept reading is read again on its band by PARSeq and by rapid (the
program's own). Per word: both readers say the disc's word,
one of them does, or neither - and when neither does while the two agree
with each other, the word is a strong doubt. Beside it, per disc, the
words a disc of the same song had answered otherwise by two reviewers
(:func:`modules.counterpart_check.twin_conflicts`). Nothing moves and no
reading changes: ``karaokecd_read/parseq_c10.csv`` (a row per disc) and
``parseq_c10_doubts.json`` (the doubtful words) are for the owner to
decide on.
"""
from __future__ import annotations

import csv
import json
import logging
import queue as queues
import shutil
import threading
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.10"
JOB_KIND = "cdg_parseq"
#: rapid1, the program's: on a disc of 360 words 26 s with PARSeq, the
#: newest rapid took 233 s
ENGINES = ("parseq", "rapid1")
OVERVIEW = "parseq_c10.csv"
DOUBTS = "parseq_c10_doubts.json"
COLUMNS = ("file", "words", "both_right", "parseq_right", "rapid_right",
           "neither", "neither_alike", "twin_answers")
#: Rounds of this run out at once (a copy of the disc each, as C.3).
AHEAD = 100


def words_of(song: dict) -> list[dict]:
    from . import open_words

    return [{"id": open_words.cd_word_id(line, word),
             "start": float(line["start"]), "x0": int(word["x0"]),
             "x1": int(word["x1"])}
            for line in song.get("lines") or []
            for word in line.get("words") or [] if "x0" in word]


def run_round(job: dict, queue, stop) -> dict:
    from . import ocr_together
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    with fetched(queue.root, job["id"], [payload["disc"]],
                 mirror=payload.get("mirror")) as (path,):
        try:
            data = Path(path).read_bytes()
            read = ocr_together.read_words(data, payload["words"], ENGINES)
        except Exception as exc:  # noqa: BLE001 - this disc, not the test
            return {"failed": f"{type(exc).__name__}: {exc}"[:300]}
    if read and not all(set(ENGINES) <= set(got) for got in read.values()):
        # a reader not here: another computer reads this disc
        return {"failed": t("c10_reader_missing")}
    if stop is not None and stop():
        return {"cancelled": True}
    return {"read": read, "seconds": round(time.monotonic() - began, 1)}


def judge(song: dict, read: dict) -> tuple[dict, list]:
    """The counts of one disc, and its doubtful words ``{id, text, parseq,
    rapid, alike}``."""
    from . import cdg, open_words
    from .text_check import spelled_alike

    row = {key: 0 for key in COLUMNS[1:-1]}
    doubts = []
    for line in song.get("lines") or []:
        for word in line.get("words") or []:
            got = read.get(open_words.cd_word_id(line, word))
            if "x0" not in word or not got:
                continue
            text = str(word.get("text", ""))
            first, second = got.get(ENGINES[0], ""), got.get(ENGINES[1], "")
            # v1.0.158: written another way (an apostrophe, British or
            # American) counts as the disc's word
            one = cdg._same_word(first, text) or spelled_alike(first, text)
            two = cdg._same_word(second, text) or spelled_alike(second, text)
            row["words"] += 1
            if one and two:
                row["both_right"] += 1
            elif one:
                row["parseq_right"] += 1
            elif two:
                row["rapid_right"] += 1
            else:
                row["neither"] += 1
                alike = cdg._same_word(first, second)
                row["neither_alike"] += int(alike)
                doubts.append({"id": open_words.cd_word_id(line, word),
                               "text": text, "parseq": first,
                               "rapid": second, "alike": alike})
    return row, doubts


def report_text(rows: dict, twins: dict, failed: int) -> str:
    total = {key: sum(int(row.get(key) or 0) for row in rows.values())
             for key in COLUMNS[1:-1]}
    return "\n".join([
        "## " + t("c10_title"), "",
        t("c10_intro").format(discs=len(rows), words=total["words"],
                              failed=failed), "",
        t("c10_cols"), "| --- | ---: |",
        f"| {t('c10_both')} | {total['both_right']} |",
        f"| {t('c10_parseq')} | {total['parseq_right']} |",
        f"| {t('c10_rapid')} | {total['rapid_right']} |",
        f"| {t('c10_neither')} | {total['neither']} |",
        f"| {t('c10_neither_alike')} | {total['neither_alike']} |", "",
        t("c10_discs").format(
            doubt=sum(1 for row in rows.values() if row.get("neither_alike")),
            twins=sum(1 for name in rows if twins.get(Path(name).stem)),
            both=sum(1 for name, row in rows.items()
                     if row.get("neither_alike") and
                     twins.get(Path(name).stem))), "",
        t("c10_legend")])


def run(context, report, cancelled) -> str:
    from . import (__version__, cdg_done, cdg_truth, counterpart_check,
                   karafun_check, test_panel, video_trial, work_queue)
    from .separation_trial import local_capabilities

    folder = Path(video_trial.videos_folder(context))
    discs_folder = folder / cdg_truth.CD_FOLDER
    read = cdg_done.read_folder(discs_folder)
    discs = sorted(disc for disc in read.glob("*.cdg")
                   if (read / (disc.stem + ".json")).exists())
    if not discs:
        return t("c10_none")
    report(2, t("c10_step_twins"))
    index = counterpart_check.counterparts({
        counterpart_check.CD: read,
        counterpart_check.VIDEO: karafun_check.read_folder(folder)})
    twins = counterpart_check.twin_conflicts(counterpart_check.truth_words(
        folder.parent, discs_folder, cancelled), index)
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    local = local_capabilities()
    from .media_mirror import Mirror

    mirror = Mirror.for_context(context)
    made: "queues.Queue" = queues.Queue(maxsize=AHEAD)
    by_name = {disc.name: disc for disc in discs}

    def copy_all() -> None:
        for disc in discs:
            if cancelled():
                break
            try:
                song = json.loads((read / (disc.stem + ".json")).read_text(
                    encoding="utf-8")).get("song") or {}
            except (OSError, ValueError):
                continue
            words = words_of(song)
            if not words:
                continue
            key = work_queue.job_id(f"c10|{version}|{disc.name}")
            place = queue.files / "c10" / key
            try:
                place.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(disc, place / "disc.cdg")
            except OSError:
                logger.exception(t("log_cdg_copy_failed"), disc.name)
                continue
            made.put({"id": key, "kind": JOB_KIND, "class": "c10:read",
                      "needs": ["ocr", "parseq"],
                      "label": disc.stem[:60],
                      "payload": mirror.tag(
                          {"name": disc.name, "words": words,
                           "disc": (place / "disc.cdg").relative_to(
                               queue.root).as_posix()}, "disc", disc)})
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

    steps = test_panel.Steps(report, CODE, len(discs),
                             forecast=work_queue.forecaster(queue, version))
    rows: dict[str, dict] = {}
    doubts: dict[str, list] = {}
    failed = [0]

    def on_answer(answer: dict) -> None:
        portion["in"] += 1
        job = answer["job"]
        name = job["payload"]["name"]
        shutil.rmtree(queue.root / Path(job["payload"]["disc"]).parent,
                      ignore_errors=True)
        steps.tick(kind=job.get("class"))
        result = dict(answer.get("result") or {})
        disc = by_name.get(name)
        if disc is None or "read" not in result:
            failed[0] += 1
            return
        try:
            song = json.loads((read / (disc.stem + ".json")).read_text(
                encoding="utf-8")).get("song") or {}
        except (OSError, ValueError):
            failed[0] += 1
            return
        row, found = judge(song, result["read"])
        rows[name] = dict(row, file=name,
                          twin_answers=twins.get(disc.stem, 0))
        if found:
            doubts[name] = found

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
    try:
        with (read / OVERVIEW).open("w", encoding="utf-8-sig",
                                    newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(COLUMNS)
            for row in sorted(rows.values(), key=lambda r: (
                    -int(r.get("neither_alike") or 0),
                    -int(r.get("twin_answers") or 0), r["file"])):
                writer.writerow([row.get(key, "") for key in COLUMNS])
        (read / DOUBTS).write_text(json.dumps(doubts, ensure_ascii=False,
                                              indent=1), encoding="utf-8")
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)
    return report_text(rows, twins, failed[0])
