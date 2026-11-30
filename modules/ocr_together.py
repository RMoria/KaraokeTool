"""E.13 - text readers together (v1.0.148).

The owner (17 November): "We hebben al meerdere ocr geprobeerd, maak een
test om te kijken of een combinatie van meerdere ocr op een paar bestanden
waar ondertussen een oplossing voor is, eigen fouten/onduidelijkheden kan
opvangen".

The truth: the words of the karaoke discs that two reviewers answered
alike (``votes`` of :func:`modules.open_words.answers`). For a sample of
those discs every word of the truth is read again on its band of the
screen by each text reader there is - the program's (``rapid1``), the
newest (``rapid3``), the newest for accented letters (``rapid3_latin``),
tesseract, and (v1.0.150) PARSeq when the helper has it - beside what the disc's own letters
gave (``glyphs``, kept in the disc's reading). Then the readers alone and
together are held against the truth: how often a reader or a way of
combining them says a word ("sure"), and how often that word is wrong. A
way of combining is of use for 100 % only when "sure and wrong" stays at
(nearly) nothing.
"""
from __future__ import annotations

import hashlib
import json
import logging
import time
from collections import Counter
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.13"
JOB_KIND = "ocr_together"
#: Discs in the sample, and words of the truth per disc at most.
SAMPLE_DISCS = 40
WORDS_PER_DISC = 15
#: The text readers of a round (tesseract only where it is there).
ENGINES = ("rapid1", "rapid3", "rapid3_latin", "tesseract", "parseq")
#: v1.0.150 (the owner: "Zijn er nog andere ocr mogelijkheden"): PARSeq,
#: built otherwise than rapid, reads one word at a time (``onnxtr``).
#: v1.0.152: Windows' own reader went (16 of 173 words read).
GLYPHS = "glyphs"
#: The ways of putting the readings together, in the report's order.
WAYS = ("majority", "two_alike", "all_alike", "glyphs_and_one")
#: The name of each reader and way in the report.
LABELS = {GLYPHS: "e13_glyphs", "rapid1": "e13_rapid1", "rapid3": "e13_rapid3",
          "rapid3_latin": "e13_rapid3_latin", "tesseract": "e13_tesseract",
          "parseq": "e13_parseq",
          "majority": "e13_majority", "two_alike": "e13_two_alike",
          "all_alike": "e13_all_alike",
          "glyphs_and_one": "e13_glyphs_and_one"}


def _plain(text: str) -> str:
    from . import text_check

    return text_check.plain(str(text or "")).replace("'", "")


# -- the truth ------------------------------------------------------------------------------

def truth(tools: Path, discs: dict[str, Path], discs_folder: Path,
          least: int = 2) -> list[dict]:
    """The discs with words two reviewers answered alike: ``[{"disc",
    "name", "words": [{"id", "start", "x0", "x1", "truth", "glyphs"}]}]``,
    a sample of :data:`SAMPLE_DISCS` the same every time."""
    from . import cdg_text, open_words

    found = []
    for name in sorted(discs):
        given = open_words.answers(tools, open_words.CD, name)
        sure = {key: str(value.get("choice") or "")
                for key, value in (given.get("answers") or {}).items()
                if int(value.get("votes") or 1) >= least and
                value.get("choice")}
        if not sure:
            continue
        try:
            song = json.loads(cdg_text.paths(discs_folder, discs[name])[0]
                              .read_text(encoding="utf-8")).get("song") or {}
        except (OSError, ValueError):
            continue
        words = []
        for line in song.get("lines") or []:
            for word in line.get("words") or []:
                key = open_words.cd_word_id(line, word)
                if key not in sure or "x0" not in word:
                    continue
                words.append({"id": key, "start": float(line["start"]),
                              "x0": int(word["x0"]), "x1": int(word["x1"]),
                              "truth": sure[key],
                              GLYPHS: str(word.get("read", word.get("text",
                                                                      "")))})
        if words:
            found.append({"disc": discs[name], "name": name,
                          "words": words[:WORDS_PER_DISC]})
    found.sort(key=lambda item: hashlib.sha1(item["name"].encode("utf-8"))
               .hexdigest())
    return found[:SAMPLE_DISCS]


# -- a round: one disc, its words read by every reader --------------------------------------

def has_parseq() -> bool:
    from . import cdg

    return cdg.has_parseq()


def _band_reader(engine: str):
    """``mask -> [(text, x0, x1, confidence)]`` for one reader, or
    ``None`` when it is not here."""
    from . import cdg, video_lyrics

    if engine == "parseq":
        if not has_parseq():
            return None
        try:
            return cdg._Parseq()
        except Exception:  # noqa: BLE001 - not working here: left out
            logger.warning(t("log_e13_reader_missing"), engine)
            return None
    if engine == "tesseract":
        program = cdg.tesseract()
        if not program:
            return None
        return lambda mask: cdg._tesseract_words(mask, program)
    try:
        read = video_lyrics.make_ocr(engine)
    except Exception:  # noqa: BLE001 - not here: left out
        return None

    def band(mask):
        import numpy as np

        picture = np.asarray(cdg._picture(mask).convert("RGB"))
        found = sorted(read(picture), key=lambda r: r.box[0])
        if not found:
            return []
        text = " ".join(reading.text for reading in found)
        return cdg.spread_words(text, cdg.word_boxes(mask), 0.0)
    return band


def read_words(data: bytes, words: list[dict], engines=ENGINES) -> dict:
    """``{id: {engine: text}}``: each word read on its band by each
    reader, the words of a reader that overlap the word put together."""
    from . import cdg

    reading = cdg.read(data)
    if not reading.lines:
        reading = cdg.read(data, redraw=True)
    lines = {f"{line.start:.2f}": line for line in reading.lines}
    readers = {engine: _band_reader(engine) for engine in engines}
    out: dict = {}
    masks: dict = {}
    for word in words:
        line = lines.get(f"{float(word['start']):.2f}")
        if line is None:
            continue
        key = f"{float(word['start']):.2f}"
        if key not in masks:
            masks[key] = {"mask": cdg.fill(line.last_index, line.background)}
        for engine, band in readers.items():
            if band is None:
                continue
            if engine not in masks[key]:
                try:
                    masks[key][engine] = [
                        (cdg._cleaned(text), x0, x1)
                        for text, x0, x1, _conf in band(masks[key]["mask"])]
                except Exception:  # noqa: BLE001 - one reader, one band
                    masks[key][engine] = []
            text = " ".join(found for found, x0, x1 in masks[key][engine]
                            if min(word["x1"], x1) - max(word["x0"], x0) > 0)
            out.setdefault(word["id"], {})[engine] = text
    return out


def run_round(job: dict, queue, stop) -> dict:
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    with fetched(queue.root, job["id"], [payload["disc"]]) as (path,):
        try:
            data = Path(path).read_bytes()
        except OSError as exc:
            return {"failed": str(exc)}
        try:
            read = read_words(data, payload["words"])
        except Exception as exc:  # noqa: BLE001 - this disc, not the test
            return {"failed": f"{type(exc).__name__}: {exc}"}
    if stop is not None and stop():
        return {"cancelled": True}
    return {"read": read, "seconds": round(time.monotonic() - began, 1)}


# -- together -------------------------------------------------------------------------------

def combine(readings: dict[str, str], way: str) -> str:
    """What a way of putting the readers together says (plain), or ""
    when it says nothing."""
    plain = {name: _plain(text) for name, text in readings.items()
             if _plain(text)}
    if not plain:
        return ""
    counts = Counter(plain.values())
    best, most = counts.most_common(1)[0]
    if way == "majority":
        return best if most * 2 > len(readings) else ""
    if way == "two_alike":
        tops = [value for value, count in counts.items() if count == most]
        return best if most >= 2 and len(tops) == 1 else ""
    if way == "all_alike":
        return best if len(counts) == 1 and len(plain) == len(readings) \
            and len(plain) >= 2 else ""
    if way == "glyphs_and_one":
        mine = plain.get(GLYPHS, "")
        return mine if mine and sum(1 for name, value in plain.items()
                                    if name != GLYPHS and value == mine) \
            else ""
    raise ValueError(way)


def judge(items: list[dict], answers: dict) -> dict:
    """Per reader and per way: words, sure, right, wrong."""
    rows: dict[str, Counter] = {}

    def note(name: str, said: str, right: str) -> None:
        row = rows.setdefault(name, Counter())
        row["words"] += 1
        if said:
            row["sure"] += 1
            row["right" if said == right else "wrong"] += 1

    for item in items:
        read = (answers.get(item["name"]) or {}).get("read") or {}
        for word in item["words"]:
            got = read.get(word["id"])
            if got is None:
                continue
            right = _plain(word["truth"])
            readings = dict(got, **{GLYPHS: word[GLYPHS]})
            for name, text in readings.items():
                note(name, _plain(text), right)
            for way in WAYS:
                note(way, combine(readings, way), right)
    return {name: dict(row) for name, row in rows.items()}


def report_text(results: dict, discs: int) -> str:
    out = ["## " + t("e13_title"), "",
           t("e13_intro").format(discs=discs, words=max(
               (row.get("words", 0) for row in results.values()),
               default=0)), "",
           t("e13_cols"), "| --- | ---: | ---: | ---: | ---: |"]
    for name in (GLYPHS,) + ENGINES + WAYS:
        row = results.get(name)
        if not row:
            continue
        sure = row.get("sure", 0)
        out.append(f"| {t(LABELS[name])} | {row.get('words', 0)} | {sure} "
                   f"| {row.get('right', 0)} | {row.get('wrong', 0)} "
                   f"({100.0 * row.get('wrong', 0) / sure if sure else 0:.1f}"
                   f"%) |")
    out += ["", t("e13_legend")]
    return "\n".join(out)


def run(context, report, cancelled) -> str:
    """E.13 itself, through the work queue."""
    import shutil

    from . import __version__, cdg_truth, test_panel, video_trial, work_queue
    from .separation_trial import local_capabilities

    folder = video_trial.videos_folder(context)
    discs_folder = Path(folder) / cdg_truth.CD_FOLDER
    discs = {disc.stem: disc for disc in cdg_truth.cd_files(folder)}
    tools = discs_folder.parent.parent
    items = truth(tools, discs, discs_folder)
    if not items:
        return t("e13_nothing")
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    local = local_capabilities() & {"ocr", "ocr3", "parseq"}
    jobs = []
    for item in items:
        key = work_queue.job_id(f"e13|{version}|{item['name']}")
        place = queue.files / "e13" / key
        try:
            place.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(item["disc"], place / "disc.cdg")
        except OSError:
            continue
        jobs.append({"id": key, "kind": JOB_KIND, "class": "e13:read",
                     "needs": ["ocr", "ocr3", "parseq"],
                     "label": item["name"][:60],
                     "payload": {"name": item["name"],
                                 "disc": (place / "disc.cdg").relative_to(
                                     queue.root).as_posix(),
                                 "words": [{key2: word[key2] for key2 in
                                            ("id", "start", "x0", "x1")}
                                           for word in item["words"]]}})
    steps = test_panel.Steps(report, CODE, len(jobs),
                             forecast=work_queue.forecaster(queue, version))
    answers: dict = {}

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        answers[job["payload"]["name"]] = dict(answer.get("result") or {})
        steps.tick(kind=job.get("class"))

    if jobs:
        work_queue.run_jobs(queue, jobs, version, {JOB_KIND: run_round},
                            on_answer, cancelled,
                            local_accept=work_queue.accept_for(
                                local, {JOB_KIND: run_round}),
                            can=sorted(local), test=CODE)
    results = judge(items, answers)
    try:
        place = work_queue.data_root(queue) / "ocr_together"
        place.mkdir(parents=True, exist_ok=True)
        (place / "results.json").write_text(json.dumps(
            results, ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)
    return report_text(results, len(answers))
