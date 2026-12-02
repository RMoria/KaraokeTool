"""C.13 - a fixed yardstick of CDs at 100 % (v1.0.196).

The owner, 2 December: the songs that fit their downloaded lyrics fully
and have a very reliable timing, set fast, to hold new ideas against.

* **Choosing** (once, :func:`candidates`, :func:`choose`): discs whose
  kept reading is complete, fits its downloaded lyrics fully
  (``match_share`` 100 with lyrics lines), has no doubtful word and no
  word filled in from elsewhere - every word read from the disc, so its
  time is the disc's own colour change - with at least
  :data:`LEAST_LINES` lines, no duet. Spread over the makers (the brand
  in the name) and the languages (Dutch first, then English, as far as
  there are). :data:`SIZE` songs. From ``karaokecd_read`` (the discs
  finished) and the collection's discs the interim pass of C.11 found
  complete. Done by the computer of the storage when there is one
  (:mod:`modules.storage_host`, ``c13_choose``).
* **Fixed**: the names in ``config\\vaste_set_cd.txt`` and, per song, its
  lines and word times as they were then in the folder ``vaste_set_cd``
  (beside the control files). Nothing changes them afterwards; the owner
  may take a line out of the list or add one (a song added gets its
  reference at the next run).
* **Measuring** (:func:`run`): what the program has now for those songs
  (the kept readings) against the fixed lines: lines right, words right,
  the word starts within 0.05 / 0.1 / 0.3 s, the median deviation.
  ``measure_c13.csv`` a row per song, ``measures_c13.csv`` a row per run,
  so every idea can be held against the build before. Nothing changes.
"""
from __future__ import annotations

import csv
import json
import logging
import re
import statistics
import time
from collections import defaultdict
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.13"
SIZE = 200
LEAST_LINES = 8
LIST = "vaste_set_cd.txt"
#: v1.0.197: when the set was chosen or filled up (in its folder).
CHOICE = "_choice.json"
FOLDER = "vaste_set_cd"
MEASURE = "measure_c13.csv"
HISTORY = "measures_c13.csv"
#: The languages first in the set, in this order.
LANGUAGES = ("nl", "en")
#: At most this share of the set from one maker.
MAKER_SHARE = 0.15
WITHIN = (0.05, 0.1, 0.3)
HISTORY_COLUMNS = ("at", "version", "songs", "missing", "lines",
                   "lines_right", "words", "words_right", "within_005",
                   "within_01", "within_03", "median_ms")
MEASURE_COLUMNS = ("song", "lines", "lines_right", "words", "words_right",
                   "within_005", "within_01", "within_03", "median_ms",
                   "why")


# ---------------------------------------------------------------------------
# Choosing
# ---------------------------------------------------------------------------

def maker(name: str) -> str:
    """The maker of a disc by its name: ``[SF Karaoke]`` or ``SF123``."""
    stem = Path(name).stem
    found = re.search(r"\[([^\]]+)\]\s*$", stem)
    if found:
        return re.sub(r"(?i)\s*karaoke\s*", "", found.group(1)).strip() \
            or found.group(1).strip()
    found = re.match(r"([A-Za-z]{2,6})\s*-?\s*\d", stem)
    return found.group(1).upper() if found else "-"


def _raw(discs_folder: Path, disc: Path) -> dict | None:
    """The kept reading of ``disc``, read as it is (a disc moved to the
    storage may have another time than when it was read)."""
    from . import cdg_text

    disc = Path(disc)
    # v1.0.197 (3459 of 6387 found no reading): also the reading beside a
    # finished disc (C.9), and that of a second disc of the song, kept
    # under its own name ("Artist - Title (2)")
    places = [cdg_text.paths(discs_folder, disc)[0],
              disc.with_suffix(".json")]
    places += [cdg_text.folder_of(discs_folder) / f"{disc.stem} ({n}).json"
               for n in range(2, 5)]
    for place in places:
        try:
            found = json.loads(place.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(found, dict) and found.get("song"):
            return found
    return None


def lines_of(song: dict) -> list[dict]:
    """The lines with words and their times."""
    out = []
    for line in song.get("lines") or []:
        if line.get("disabled") or line.get("bg"):
            continue
        words = [{"text": str(word.get("text") or ""),
                  "start": float(word["start"]), "end": float(word["end"])}
                 for word in line.get("words") or []
                 if word.get("text") and word.get("start") is not None
                 and word.get("end") is not None]
        if words:
            out.append({"text": " ".join(word["text"] for word in words),
                        "start": words[0]["start"], "end": words[-1]["end"],
                        "words": words})
    return out


def fits(kept: dict | None, name: str) -> str:
    """``""`` when the disc may be in the set, else why not."""
    from . import cdg_survey

    if not kept or not kept.get("song"):
        return "no_reading"
    numbers = kept.get("compare") or {}
    if numbers.get("complete") != "yes":
        return "not_complete"
    try:
        if float(numbers.get("match_share") or 0) < 100.0 or \
                int(numbers.get("reference_lines") or 0) <= 0:
            return "not_lyrics"
        if int(numbers.get("doubtful") or 0) or \
                int(numbers.get("filled_lyrics") or 0) or \
                int(numbers.get("filled_other") or 0):
            return "not_read_all"
    except (TypeError, ValueError):
        return "not_lyrics"
    if cdg_survey.is_duet(Path(name)):
        return "duet"
    lines = lines_of(kept["song"])
    if len(lines) < LEAST_LINES:
        return "short"
    last = -1.0
    for line in lines:
        for word in line["words"]:
            if word["end"] <= word["start"] or word["start"] < last - 0.01:
                return "times"
            last = word["start"]
    return ""


def candidates(discs_folder: str, read_folder: str, collection: str,
               complete: list, target: str, keep: list | None = None,
               size: int = SIZE) -> dict:
    """On the computer of the storage (or here): the discs that fit, the
    set chosen from them, and its references written to ``target``.
    Names back."""
    from . import cdg_survey, test_board

    discs_folder, read_folder = Path(discs_folder), Path(read_folder)
    places = []
    try:
        places += sorted(entry for entry in read_folder.iterdir()
                         if entry.suffix.lower() == ".cdg")
    except OSError:
        pass
    places += [Path(collection) / name for name in complete]
    spoken = cdg_survey.load_languages(discs_folder)
    found, why = [], defaultdict(int)
    for number, disc in enumerate(places, 1):
        if number % 500 == 0:
            test_board.running(CODE, done=number, total=len(places),
                               phase=t("c13_looking"))
        kept = _raw(discs_folder, disc)
        reason = fits(kept, disc.name)
        if reason:
            why[reason] += 1
            continue
        found.append({"name": disc.name, "path": str(disc),
                      "maker": maker(disc.name),
                      "language": spoken.get(disc.name, "")})
    # v1.0.197: ``keep`` - the set as it is, filled up to ``size``
    keep = list(keep or [])
    chosen = [item for item in found if item["name"] in set(keep)]
    chosen += choose([item for item in found if item["name"] not in
                      set(keep)], max(0, size - len(keep)))
    written = freeze(discs_folder, Path(target), chosen)
    return {"fits": len(found), "why": dict(why), "places": len(places),
            "chosen": keep + [item["name"] for item in chosen
                              if item["name"] not in set(keep)],
            "written": written}


def choose(found: list[dict], size: int = SIZE) -> list[dict]:
    """``size`` of ``found``: the languages of :data:`LANGUAGES` first,
    the makers in turn, no maker more than :data:`MAKER_SHARE`."""
    most = max(1, int(size * MAKER_SHARE))
    ordered = sorted(found, key=lambda item: (
        LANGUAGES.index(item["language"]) if item["language"] in LANGUAGES
        else len(LANGUAGES), item["name"].lower()))
    by_maker: dict[str, list] = defaultdict(list)
    for item in ordered:
        by_maker[item["maker"]].append(item)
    chosen: list[dict] = []
    taken: dict[str, int] = defaultdict(int)
    # (too few makers for the cap: the rest without it)
    for cap, wanted in [(most, lang) for lang in list(LANGUAGES) + [None]] \
            + [(size, lang) for lang in list(LANGUAGES) + [None]]:
        while len(chosen) < size:
            added = False
            for name in sorted(by_maker):
                waiting = by_maker[name]
                if taken[name] >= cap:
                    continue
                for item in waiting:
                    if wanted is not None and item["language"] != wanted:
                        continue
                    waiting.remove(item)
                    chosen.append(item)
                    taken[name] += 1
                    added = True
                    break
                if len(chosen) >= size:
                    break
            if not added:
                break
    return chosen


def freeze(discs_folder: Path, target: Path, chosen: list[dict]) -> int:
    """The references of ``chosen``, written once (one already there is
    left as it is). Returns how many were written."""
    target.mkdir(parents=True, exist_ok=True)
    written = 0
    for item in chosen:
        path = target / (Path(item["name"]).stem + ".json")
        if path.exists():
            continue
        kept = _raw(discs_folder, Path(item["path"])) or {}
        lines = lines_of(kept.get("song") or {})
        if not lines:
            continue
        path.write_text(json.dumps({
            "name": item["name"], "disc": item["path"],
            "maker": item.get("maker", ""),
            "language": item.get("language", ""),
            "fixed_at": time.strftime("%Y-%m-%d %H:%M"),
            "reader": kept.get("reader_version") or "",
            "lines": lines}, ensure_ascii=False, indent=1), encoding="utf-8")
        written += 1
    return written


# ---------------------------------------------------------------------------
# Measuring
# ---------------------------------------------------------------------------

def _plain(text: str) -> str:
    return re.sub(r"[^\w]", "", str(text).lower())


def compare(fixed: list[dict], now: list[dict]) -> dict:
    """``now`` (lines with words and times) against the ``fixed`` ones."""
    import difflib

    out = {"lines": len(fixed), "lines_right": 0, "words": 0,
           "words_right": 0, "deltas": []}
    plain_fixed = [_plain(line["text"]) for line in fixed]
    plain_now = [_plain(line["text"]) for line in now]
    matcher = difflib.SequenceMatcher(a=plain_fixed, b=plain_now,
                                      autojunk=False)
    pairs = []
    for tag, a1, a2, b1, b2 in matcher.get_opcodes():
        if tag == "equal":
            pairs += [(a, b, True) for a, b in zip(range(a1, a2),
                                                   range(b1, b2))]
        elif tag == "replace":
            pairs += [(a, b, False) for a, b in zip(range(a1, a2),
                                                    range(b1, b2))]
    for line in fixed:
        out["words"] += len(line["words"])
    for a, b, same in pairs:
        out["lines_right"] += 1 if same else 0
        words_a = fixed[a]["words"]
        words_b = now[b]["words"]
        sub = difflib.SequenceMatcher(
            a=[_plain(word["text"]) for word in words_a],
            b=[_plain(word["text"]) for word in words_b], autojunk=False)
        for block in sub.get_matching_blocks():
            for offset in range(block.size):
                one = words_a[block.a + offset]
                other = words_b[block.b + offset]
                out["words_right"] += 1
                out["deltas"].append(abs(one["start"] - other["start"]))
    return out


def _shares(deltas: list[float], words: int) -> dict:
    return {f"within_{str(limit).replace('.', '')}":
            round(100.0 * sum(1 for d in deltas if d <= limit + 1e-9)
                  / words, 1) if words else 0.0 for limit in WITHIN} | {
        "median_ms": round(1000 * statistics.median(deltas))
        if deltas else ""}


def references(place: Path, names: list[str]) -> dict[str, dict]:
    out = {}
    for name in names:
        try:
            out[name] = json.loads((place / (Path(name).stem + ".json"))
                                   .read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
    return out


def listed(config_dir: Path) -> list[str] | None:
    """The names of the set (``None`` when it was never fixed); a line
    with ``#`` is a remark."""
    try:
        text = (Path(config_dir) / LIST).read_text(encoding="utf-8-sig")
    except OSError:
        return None
    return [line.strip() for line in text.splitlines()
            if line.strip() and not line.strip().startswith("#")]


def _write_list(config_dir: Path, names: list[str]) -> None:
    head = "# " + t("c13_list_head").format(
        at=time.strftime("%Y-%m-%d %H:%M")) + "\n"
    (Path(config_dir) / LIST).write_text(
        head + "".join(f"{name}\n" for name in names), encoding="utf-8")


def _complete_in_collection(context) -> list[str]:
    """The discs of the collection that are complete (v1.0.198: from the
    register, :mod:`modules.song_db`)."""
    from . import song_db

    path = song_db.path_of(context.paths.config_dir)
    if not path.exists():
        return []
    db = song_db.connect(path)
    try:
        return song_db.names(db, song_db.COLLECTION,
                             "complete='yes' AND double_of=''")
    finally:
        db.close()


def run(context, report, cancelled) -> str:
    from . import (__version__, cd_collection, cdg_done, cdg_fonts,
                   cdg_truth, storage_host, test_board, video_trial)

    discs_folder = Path(video_trial.videos_folder(context)) / \
        cdg_truth.CD_FOLDER
    config_dir = Path(context.paths.config_dir)
    place = cdg_fonts.control_folder(discs_folder) / FOLDER
    names = listed(config_dir)
    said = ""
    choice = place / CHOICE
    try:
        topped = json.loads(choice.read_text(encoding="utf-8")).get("topped")
    except (OSError, ValueError, AttributeError):
        topped = None
    # v1.0.197: a set that came out smaller than SIZE is filled up once
    # (what is in it stays); after that it is the owner's list
    fill = names is not None and len(names) < SIZE and not topped
    if names is None or fill:
        collection = cd_collection.folder_of(context) or ""
        args = {"discs_folder": str(discs_folder),
                "read_folder": str(cdg_done.read_folder(discs_folder)),
                "collection": str(collection),
                "complete": _complete_in_collection(context),
                "target": str(place), "keep": list(names or [])}
        found = storage_host.ask(context, "c13_choose", args, cancelled,
                                 CODE)
        if found is None:
            found = candidates(**args)
        if cancelled():
            return t("c13_stopped")
        names = list(found.get("chosen") or [])
        _write_list(config_dir, names)
        try:
            place.mkdir(parents=True, exist_ok=True)
            choice.write_text(json.dumps({"topped": time.strftime(
                "%Y-%m-%d %H:%M"), "size": len(names)}), encoding="utf-8")
        except OSError:
            pass
        said = t("c13_chosen").format(
            places=found.get("places", 0), fits=found.get("fits", 0),
            chosen=len(names), why=", ".join(
                f"{key}: {value}" for key, value in
                sorted((found.get("why") or {}).items())) or "-",
            list=config_dir / LIST)
        logger.info(t("log_c13_chosen"), len(names), found.get("fits", 0),
                    found.get("places", 0))
    fixed = references(place, names)
    missing = [name for name in names if name not in fixed]
    if missing:
        # a name the owner added: its reference now
        from . import cdg_survey

        spoken = cdg_survey.load_languages(discs_folder)
        read_folder = cdg_done.read_folder(discs_folder)
        freeze(discs_folder, place, [
            {"name": name, "path": str(read_folder / name),
             "maker": maker(name), "language": spoken.get(name, "")}
            for name in missing])
        fixed = references(place, names)
        missing = [name for name in names if name not in fixed]
    rows, deltas = [], []
    totals = defaultdict(int)
    for number, name in enumerate(names, 1):
        if cancelled():
            return t("c13_stopped")
        if number % 20 == 0:
            test_board.running(CODE, done=number, total=len(names),
                               phase=t("c13_measuring"))
            report(0, f"{CODE} {number}/{len(names)}", number, len(names))
        ref = fixed.get(name)
        if ref is None:
            rows.append({"song": name, "why": "no_reference"})
            continue
        kept = _raw(discs_folder, Path(ref["disc"]))
        now = lines_of((kept or {}).get("song") or {})
        found = compare(ref["lines"], now)
        for key in ("lines", "lines_right", "words", "words_right"):
            totals[key] += found[key]
        deltas += found["deltas"]
        rows.append({"song": name, **{key: found[key] for key in (
            "lines", "lines_right", "words", "words_right")},
            **_shares(found["deltas"], found["words"]),
            "why": "" if now else "no_reading"})
    shares = _shares(deltas, totals["words"])
    measure = place.parent / MEASURE
    with measure.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, MEASURE_COLUMNS, delimiter=";",
                                extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    history = place.parent / HISTORY
    before = _last(history)
    row = {"at": time.strftime("%Y-%m-%d %H:%M"), "version": __version__,
           "songs": len(names), "missing": len(missing), **totals,
           **shares}
    new = not history.exists()
    with history.open("a", encoding="utf-8-sig" if new else "utf-8",
                      newline="") as handle:
        writer = csv.DictWriter(handle, HISTORY_COLUMNS, delimiter=";",
                                extrasaction="ignore")
        if new:
            writer.writeheader()
        writer.writerow(row)
    text = t("c13_report").format(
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


def _last(history: Path) -> dict:
    try:
        with history.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle, delimiter=";"))
    except (OSError, csv.Error):
        return {}
    return rows[-1] if rows else {}


def build():
    from .test_panel import TestAction

    return TestAction(CODE, "c13_name", "c13_hint", True, run,
                      on_request=True)
