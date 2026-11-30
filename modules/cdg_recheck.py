"""C.9: the karaoke CDs at 100 % checked again (v1.0.125).

The owner, 9 November: "test c.3 ook nog eens op de al 100% cdg's of er
geen fouten zijn ingeslopen of over het hoofd zijn gezien bij het
goedkeuren. De 100% wel op hun plek houden, registreren en later
analyseren". A check of that evening found "te", "litle", "dow" for
"the", "little", "down" in 3722 of 6405 discs at 100 %: two letters that
touch are one glyph, learned as one letter, and the word was then
confirmed by other discs or a word list.

Every disc in ``karaokecd_read`` is finished once more from its kept
reading (on the helpers, with the glyph table of C.3 and the rules of
v1.0.125); nothing moves. The new reading of a disc that changed is kept
beside it in ``karaokecd_read/nacontrole`` and every disc has a row in
``karaokecd_read/nacontrole_c9.csv``: still complete or not, what
changed, the words now open.
"""
from __future__ import annotations

import csv
import json
import logging
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.9"
#: Beside the discs at 100 %.
PLACE = "nacontrole"
OVERVIEW = "nacontrole_c9.csv"
COLUMNS = ("file", "complete", "changed_words", "open_words", "wide_glyphs",
           "short_taken", "short_open", "differs", "ocr_differs",
           "match_share", "status", "examples")


def changes(old: dict, new: dict) -> list[tuple[str, str]]:
    """The words that differ between two readings of a disc, in order."""
    import difflib

    def words(song: dict) -> list[str]:
        return [str(w.get("text", "")) for line in song.get("lines") or []
                for w in line.get("words") or []]

    before, after = words(old), words(new)
    out = []
    matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
    for op, a0, a1, b0, b1 in matcher.get_opcodes():
        if op != "equal":
            out.append((" ".join(before[a0:a1]), " ".join(after[b0:b1])))
    return out


#: v1.0.158: the discs sent back, with when.
SENT_BACK = "sent_back_c9.csv"


def send_back(main: Path, rows: dict) -> list[str]:
    """Every disc of ``karaokecd_read`` that C.9 found not complete goes
    back to ``karaokecd`` with its new reading (from ``nacontrole``), so
    its open words go to the task again. Its old reading goes to
    ``_to_delete``. Returns the names sent back."""
    import shutil

    from . import cdg_done, cdg_text

    read = cdg_done.read_folder(main)
    place = read / PLACE
    aside = Path(main).parent.parent / "_to_delete" / \
        f"karaokecd_read_old_{time.strftime('%Y%m%d')}"
    back = []
    for name, row in sorted(rows.items()):
        if row.get("complete") == "yes":
            continue
        disc = read / name
        new_file = place / (disc.stem + ".json")
        if not disc.is_file() or not new_file.is_file() or \
                (Path(main) / name).exists():
            continue
        try:
            new = json.loads(new_file.read_text(encoding="utf-8"))
            old = json.loads((read / (disc.stem + ".json")).read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            continue
        try:
            for ext in (".cdg",) + cdg_done.AUDIO:
                part = disc.with_suffix(ext)
                if part.exists():
                    shutil.move(str(part), str(Path(main) / part.name))
            cdg_text.save(Path(main), Path(main) / name, new.get("song")
                          or {}, new.get("compare") or {},
                          str(new.get("reader_version") or ""),
                          str(old.get("artist") or ""),
                          str(old.get("title") or ""))
            aside.mkdir(parents=True, exist_ok=True)
            for ext in (".json", ".txt", ".timing.json"):
                part = read / (disc.stem + ext)
                if part.exists() and not (aside / part.name).exists():
                    shutil.move(str(part), str(aside / part.name))
        except OSError as exc:
            logger.warning(t("log_cdg_done_failed"), name, exc)
            continue
        back.append(name)
    if back:
        ledger = read / SENT_BACK
        new_ledger = not ledger.exists()
        with ledger.open("a", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            if new_ledger:
                writer.writerow(["at", "file", "open_words"])
            stamp = time.strftime("%Y-%m-%d %H:%M")
            writer.writerows([stamp, name, rows[name].get("open_words", "")]
                             for name in back)
    return back


def take_new(main: Path, rows: dict) -> list[str]:
    """Every disc of ``karaokecd_read`` still complete whose words changed
    takes its new reading (from ``nacontrole``): its ``.json``, ``.txt``
    and timing; the old ones go to ``_to_delete``. A text the owner
    changed himself is left alone. Returns the names."""
    import shutil

    from . import cdg_done, cdg_text

    read = cdg_done.read_folder(main)
    place = read / PLACE
    aside = Path(main).parent.parent / "_to_delete" / \
        f"karaokecd_read_old_{time.strftime('%Y%m%d')}"
    out = []
    for name, row in sorted(rows.items()):
        if row.get("complete") != "yes" or not int(
                row.get("changed_words") or 0):
            continue
        stem = Path(name).stem
        new_file, old_file = place / (stem + ".json"), read / (stem + ".json")
        text_file, timing_file = read / (stem + ".txt"), \
            read / (stem + ".timing.json")
        try:
            new = json.loads(new_file.read_text(encoding="utf-8"))
            old = json.loads(old_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if text_file.exists() and old.get("text_sha1") and \
                cdg_text._digest(text_file) != old["text_sha1"]:
            continue                        # the owner's own text
        song = new.get("song") or {}
        cdg_text.sentence_case(song)
        try:
            aside.mkdir(parents=True, exist_ok=True)
            for part in (old_file, text_file, timing_file):
                if part.exists() and not (aside / part.name).exists():
                    shutil.copy2(part, aside / part.name)
            text_file.write_text(cdg_text.karaoke_text(song),
                                 encoding="utf-8")
            data = dict(old, song=song,
                        compare=new.get("compare") or old.get("compare"),
                        reader_version=new.get("reader_version")
                        or old.get("reader_version"),
                        text_sha1=cdg_text._digest(text_file))
            old_file.write_text(json.dumps(data, ensure_ascii=False,
                                           indent=1), encoding="utf-8")
            timing_file.write_text(json.dumps(
                cdg_done.timing(song), ensure_ascii=False, indent=1),
                encoding="utf-8")
        except OSError as exc:
            logger.warning(t("log_cdg_done_failed"), name, exc)
            continue
        out.append(name)
    return out


def run(context, report, cancelled) -> str:
    from . import cdg_done, cdg_glyphs, cdg_survey, cdg_text, cdg_truth
    from . import video_trial, work_queue

    folder = video_trial.videos_folder(context)
    main = Path(folder) / cdg_truth.CD_FOLDER
    read = cdg_done.read_folder(main)
    discs = sorted(p for p in read.glob("*.cdg")
                   if (read / (p.stem + ".json")).exists())
    if not discs:
        return t("c9_none").format(folder=read)
    table = cdg_glyphs.Table.load(cdg_glyphs.table_path(
        cdg_text.folder_of(main)))
    queue = work_queue.queue_for(context).ensure()
    progress = cdg_survey.FinalProgress(main, CODE)
    # v1.0.149: discs answered since they were done are done again
    rows = cdg_survey.answered_again(main, progress.rows())
    ready = [disc for disc in discs if disc.name not in rows]
    if rows:
        logger.info(t("log_cdg_final_resumed"), len(rows), len(ready))
    place = read / PLACE

    def keep(disc, song, numbers, row, reader) -> None:
        try:
            old = json.loads((read / (disc.stem + ".json")).read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            old = {}
        # v1.0.130: the task's answers, and what is still open for it
        cdg_survey.with_task(main, disc, song, numbers, row)
        changed = changes(old.get("song") or {}, song)
        open_words = [str(w.get("text", "")) for line in
                      song.get("lines") or [] for w in line.get("words")
                      or [] if not cdg_glyphs.counts_as_read(w)]
        if changed or numbers.get("complete") != "yes":
            try:
                place.mkdir(parents=True, exist_ok=True)
                (place / (disc.stem + ".json")).write_text(json.dumps(
                    {"file": disc.name, "reader_version": reader,
                     "song": song, "compare": numbers},
                    ensure_ascii=False), encoding="utf-8")
                (place / (disc.stem + ".txt")).write_text(
                    cdg_text.karaoke_text(song), encoding="utf-8")
            except OSError as exc:
                logger.warning(t("log_cdg_done_failed"), disc.name, exc)
        progress.add(disc.name, {
            "file": disc.name, "complete": numbers.get("complete", ""),
            "changed_words": len(changed), "open_words": len(open_words),
            "wide_glyphs": numbers.get("wide_glyphs", 0),
            "short_taken": numbers.get("short_taken", 0),
            "short_open": numbers.get("short_open", 0),
            "differs": numbers.get("differs", 0),
            "ocr_differs": numbers.get("ocr_differs", 0),
            "match_share": numbers.get("match_share", ""),
            "status": numbers.get("status", ""),
            "examples": " ".join(f"{a}>{b}" for a, b in changed[:5])})

    if ready and not cancelled():
        cdg_survey.finish_on_helpers(
            main, ready, table, queue, "", CODE, report, cancelled, keep,
            sources={disc.name: read / (disc.stem + ".json")
                     for disc in ready})
    progress.save()
    rows = progress.rows()
    if not cancelled():
        progress.done()
    overview = read / OVERVIEW
    try:
        with overview.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(COLUMNS)
            for row in sorted(rows.values(), key=lambda r: (
                    r.get("complete") == "yes", -int(r.get("open_words")
                                                     or 0), r["file"])):
                writer.writerow([row.get(key, "") for key in COLUMNS])
    except OSError as exc:
        logger.warning(t("log_cdg_done_failed"), overview.name, exc)
    # v1.0.158 (the golden set: a disc at 100 % with an old reading full
    # of errors): what is not complete any more goes back to be checked
    back = [] if cancelled() else send_back(main, rows)
    if back:
        logger.info(t("log_c9_sent_back"), len(back))
    # v1.0.163 (the owner: "Gogo" - the lyrics' word where a disc at 100 %
    # missed letters): a disc still complete takes its new reading
    renewed = [] if cancelled() else take_new(main, rows)
    if renewed:
        logger.info(t("log_c9_renewed"), len(renewed))
    still = sum(1 for row in rows.values() if row.get("complete") == "yes")
    changed = sum(1 for row in rows.values() if row.get("changed_words"))
    return t("c9_report").format(
        discs=len(rows), still=still, not_now=len(rows) - still,
        changed=changed,
        words=sum(int(row.get("changed_words") or 0)
                  for row in rows.values()),
        overview=overview, place=place,
        at=time.strftime("%Y-%m-%d %H:%M"))
