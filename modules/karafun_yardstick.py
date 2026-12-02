"""K.13 - a fixed yardstick of KaraFun videos at 100 % (v1.0.199).

The owner, 2 December: KaraFun reliably to 100 %, and - as C.13 does for
the CDs - a fixed set to hold every idea against.

* **Choosing** (once): videos K.1 finished at 100 % (``overzicht.csv``
  and the register) whose finish has every word confirmed and timed by
  the video itself - no time spread over the line, none estimated - with
  :data:`LEAST_LINES` lines or more. Spread over the artists' first
  letters. :data:`SIZE` videos; a set that came out smaller is filled up
  once (what is in it stays).
* **Fixed**: the keys in ``config\\vaste_set_karafun.txt`` and, per video,
  its lines and word times as they were then (``vaste_set_karafun`` in
  K.1's folder). Nothing changes them afterwards.
* **Measuring**: what K.1 has now for those videos (its kept finish)
  against the fixed lines, as C.13 does (:func:`modules.cdg_yardstick.
  compare`): ``measure_k13.csv`` a row per video, ``measures_k13.csv`` a
  row per run with the version.
"""
from __future__ import annotations

import csv
import json
import logging
import time
from collections import defaultdict
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "K.13"
SIZE = 200
LEAST_LINES = 8
LIST = "vaste_set_karafun.txt"
FOLDER = "vaste_set_karafun"
CHOICE = "_choice.json"
MEASURE = "measure_k13.csv"
HISTORY = "measures_k13.csv"


def lines_of(found: dict) -> list[dict]:
    """The lines of a kept finish with their words and times."""
    out = []
    for line in found.get("lines") or []:
        words = [{"text": str(word.get("text") or ""),
                  "start": float(word["start"]), "end": float(word["end"])}
                 for word in line.get("words") or []
                 if word.get("text") and "start" in word and "end" in word]
        if words:
            out.append({"text": " ".join(word["text"] for word in words),
                        "start": words[0]["start"], "end": words[-1]["end"],
                        "words": words})
    return out


def fits(found: dict | None) -> str:
    """``""`` when the video may be in the set, else why not."""
    if not found:
        return "no_finish"
    numbers = found.get("numbers") or {}
    if numbers.get("complete") != "yes":
        return "not_complete"
    try:
        if float(numbers.get("coverage") or 0) < 100.0:
            return "not_lyrics"
    except (TypeError, ValueError):
        return "not_lyrics"
    words = [word for line in found.get("lines") or []
             for word in line.get("words") or []]
    if not words or any(not word.get("confirmed") for word in words):
        return "not_confirmed"
    if any("start" not in word or "end" not in word or
           word.get("estimated") or word.get("timing") == "line"
           for word in words):
        return "times"
    if len(lines_of(found)) < LEAST_LINES:
        return "short"
    return ""


def _kept(queue, key: str) -> dict | None:
    from . import karafun_check

    try:
        found = json.loads(karafun_check._kept_path(queue, key).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def complete_keys(context, queue) -> list[str]:
    """The videos K.1 finished at 100 %: its overview and the register."""
    from . import karafun_check, song_db, video_trial

    keys = set()
    place = karafun_check.check_folder(video_trial.videos_folder(context))
    try:
        with (place / "overzicht.csv").open(encoding="utf-8-sig",
                                            newline="") as handle:
            keys |= {row["video"] for row in csv.DictReader(
                handle, delimiter=";") if row.get("complete") == "yes"}
    except (OSError, KeyError, csv.Error):
        pass
    path = song_db.path_of(context.paths.config_dir)
    if path.exists():
        db = song_db.connect(path)
        try:
            keys |= set(song_db.names(db, song_db.KARAFUN,
                                      "complete='yes'"))
        finally:
            db.close()
    return sorted(keys)


def _initial(key: str) -> str:
    stem = Path(key).stem.strip()
    return stem[:1].upper() if stem else "-"


def choose(found: list[str], size: int) -> list[str]:
    """``size`` of ``found``, the first letters in turn."""
    by_letter: dict[str, list] = defaultdict(list)
    for key in sorted(found):
        by_letter[_initial(key)].append(key)
    out: list[str] = []
    while len(out) < size and any(by_letter.values()):
        for letter in sorted(by_letter):
            if by_letter[letter] and len(out) < size:
                out.append(by_letter[letter].pop(0))
    return out


def listed(config_dir: Path) -> list[str] | None:
    try:
        text = (Path(config_dir) / LIST).read_text(encoding="utf-8-sig")
    except OSError:
        return None
    return [line.strip() for line in text.splitlines()
            if line.strip() and not line.strip().startswith("#")]


def _references(place: Path, keys: list[str]) -> dict[str, dict]:
    from . import work_queue

    out = {}
    for key in keys:
        try:
            out[key] = json.loads((place / f"{work_queue.job_id(key)}.json")
                                  .read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return out


def run(context, report, cancelled) -> str:
    from . import (__version__, cdg_yardstick, karafun_check, test_board,
                   video_trial, work_queue)

    queue = work_queue.queue_for(context).ensure()
    config_dir = Path(context.paths.config_dir)
    place = karafun_check.check_folder(
        video_trial.videos_folder(context)) / FOLDER
    names = listed(config_dir)
    try:
        topped = json.loads((place / CHOICE).read_text(
            encoding="utf-8")).get("topped")
    except (OSError, ValueError, AttributeError):
        topped = None
    said = ""
    if names is None or (len(names) < SIZE and not topped):
        keep = list(names or [])
        test_board.running(CODE, phase=t("k13_looking"))
        why: dict[str, int] = defaultdict(int)
        fit = []
        candidates = [key for key in complete_keys(context, queue)
                      if key not in keep]
        for key in candidates:
            found = _kept(queue, key)
            reason = fits(found)
            if reason:
                why[reason] += 1
            else:
                fit.append(key)
        names = keep + choose(fit, max(0, SIZE - len(keep)))
        if not names:
            # nothing to fix yet (K.1 keeps the key of a video in its
            # finish from v1.0.199 on): chosen at a next run
            return t("k13_nothing").format(looked=len(candidates))
        place.mkdir(parents=True, exist_ok=True)
        for key in names:
            target = place / f"{work_queue.job_id(key)}.json"
            found = _kept(queue, key)
            if target.exists() or found is None:
                continue
            target.write_text(json.dumps({
                "key": key, "fixed_at": time.strftime("%Y-%m-%d %H:%M"),
                "lines": lines_of(found)}, ensure_ascii=False, indent=1),
                encoding="utf-8")
        (config_dir / LIST).write_text(
            "# " + t("k13_list_head").format(
                at=time.strftime("%Y-%m-%d %H:%M")) + "\n" +
            "".join(f"{key}\n" for key in names), encoding="utf-8")
        (place / CHOICE).write_text(json.dumps(
            {"topped": time.strftime("%Y-%m-%d %H:%M"),
             "size": len(names)}), encoding="utf-8")
        said = t("k13_chosen").format(
            chosen=len(names), fits=len(fit), looked=len(candidates),
            why=", ".join(f"{k}: {v}" for k, v in sorted(why.items()))
            or "-", list=config_dir / LIST)
        logger.info(t("log_k13_chosen"), len(names), len(fit),
                    len(candidates))
    fixed = _references(place, names)
    rows, deltas = [], []
    totals: dict[str, int] = defaultdict(int)
    for number, key in enumerate(names, 1):
        if cancelled():
            return t("k13_stopped")
        if number % 20 == 0:
            test_board.running(CODE, done=number, total=len(names),
                               phase=t("c13_measuring"))
            report(0, f"{CODE} {number}/{len(names)}", number, len(names))
        ref = fixed.get(key)
        if ref is None:
            rows.append({"song": key, "why": "no_reference"})
            continue
        now = lines_of(_kept(queue, key) or {})
        found = cdg_yardstick.compare(ref["lines"], now)
        for part in ("lines", "lines_right", "words", "words_right"):
            totals[part] += found[part]
        deltas += found["deltas"]
        rows.append({"song": key, **{part: found[part] for part in (
            "lines", "lines_right", "words", "words_right")},
            **cdg_yardstick._shares(found["deltas"], found["words"]),
            "why": "" if now else "no_finish"})
    shares = cdg_yardstick._shares(deltas, totals["words"])
    place.mkdir(parents=True, exist_ok=True)
    measure = place.parent / MEASURE
    with measure.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, cdg_yardstick.MEASURE_COLUMNS,
                                delimiter=";", extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    history = place.parent / HISTORY
    before = cdg_yardstick._last(history)
    new = not history.exists()
    with history.open("a", encoding="utf-8-sig" if new else "utf-8",
                      newline="") as handle:
        writer = csv.DictWriter(handle, cdg_yardstick.HISTORY_COLUMNS,
                                delimiter=";", extrasaction="ignore")
        if new:
            writer.writeheader()
        writer.writerow({"at": time.strftime("%Y-%m-%d %H:%M"),
                         "version": __version__, "songs": len(names),
                         "missing": sum(1 for key in names
                                        if key not in fixed),
                         **totals, **shares})
    text = t("k13_report").format(
        songs=len(names), lines=totals["lines"],
        lines_right=totals["lines_right"], words=totals["words"],
        words_right=totals["words_right"], w005=shares["within_005"],
        w01=shares["within_01"], w03=shares["within_03"],
        median=shares["median_ms"] if shares["median_ms"] != "" else "-",
        place=measure, history=history)
    if before:
        text += "\n\n" + t("c13_before").format(
            at=before.get("at", "?"), version=before.get("version", "?"),
            words_right=before.get("words_right", "?"),
            w01=before.get("within_01", "?"))
    return (said + "\n\n" + text).strip()
