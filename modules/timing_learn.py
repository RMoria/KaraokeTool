"""v1.0.249: E.22 - can the program learn from where its timing goes wrong?

The owner, 7 December: "Kan het model ook bij-leren om bijvoorbeeld om te
gaan met timing van liedjes" - not the language model (it hears nothing),
but the program from its own measurements. The karaoke tracks of the CDs
and KaraFun have no singing to hear, so their word timing cannot be held
against what the program makes; what can: the songs with a timing made by
hand that the program made front to back already -

* JamendoLyrics (1.5.16, ``kt_data\\jamendo\\results.json``): 79 songs in
  four languages, every line with what the program made and the hand
  timing, and per line what it heard (``heard``), the pause before it,
  words per second, its quality;
* the owner's own projects (1.5.13, ``kt_data\\own_front_to_back``).

Per song the newest measurement of the program's own way (``baseline``).
A correction is learned on half the songs and held against the other half
(and the halves swapped): none; one shift for every line; a shift per kind
of line (heard well or not, after a pause or not, quality); and learned on
Jamendo, held against the own songs. The measure of 1.5.13: lines within
0.3 s, the error capped at 2 s. Nothing is changed in the program: when a
correction helps on songs it did not learn from, it can be built.
"""
from __future__ import annotations

import json
import logging
import statistics
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.22"
SOURCES = {"jamendo": ("jamendo", "results.json"),
           "own": ("own_front_to_back", "results.json")}
WITHIN = 0.3
CAP = 2.0


def _version(text: str) -> tuple:
    try:
        return tuple(int(part) for part in text.split("."))
    except ValueError:
        return (0,)


def newest(results: dict) -> dict:
    """``{song: entry}``: the newest ``baseline`` of each song."""
    best: dict = {}
    for key, entry in results.items():
        parts = key.split("|")
        if len(parts) < 3 or parts[1] != "baseline" or \
                not isinstance(entry, dict):
            continue
        if not entry.get("starts") or not entry.get("hand"):
            continue
        song, version = parts[0], _version(parts[2])
        if song not in best or version > best[song][0]:
            best[song] = (version, entry)
    return {song: entry for song, (_v, entry) in best.items()}


def lines_of(entry: dict) -> list[dict]:
    """Per line: the error (made - hand) and what is known of it."""
    out = []
    info = (entry.get("diagnosis") or {}).get("lines") or []
    for number, (made, hand) in enumerate(zip(entry["starts"],
                                              entry["hand"])):
        if made is None or hand is None:
            continue
        row = info[number] if number < len(info) and \
            isinstance(info[number], dict) else {}
        out.append({"error": float(made) - float(hand), "row": row})
    return out


def kind(row: dict) -> str:
    """The kind of a line a shift is learned for."""
    heard = row.get("heard")
    gap = row.get("gap_before")
    return "|".join((
        "heard" if heard is not None and float(heard) >= 0.8 else
        "half" if heard is not None and float(heard) >= 0.4 else
        "unheard" if heard is not None else "-",
        "pause" if gap is not None and float(gap) >= 2.0 else
        "close" if gap is not None else "-",
        str(row.get("quality") or "-")))


def measure(errors: list[float]) -> dict:
    if not errors:
        return {"lines": 0, "within": 0.0, "mean": 0.0}
    capped = [min(CAP, abs(error)) for error in errors]
    return {"lines": len(errors),
            "within": round(100.0 * sum(c <= WITHIN for c in capped) /
                            len(capped), 1),
            "mean": round(statistics.fmean(capped), 3)}


def learn(songs: list[list[dict]], by_kind: bool) -> dict:
    """``{kind: shift}`` (``"*"`` for every line): the median error, of the
    lines that are not far off (those are another problem)."""
    groups: dict = {}
    for lines in songs:
        for line in lines:
            if abs(line["error"]) > CAP:
                continue
            key = kind(line["row"]) if by_kind else "*"
            groups.setdefault(key, []).append(line["error"])
    shifts = {key: statistics.median(values)
              for key, values in groups.items() if len(values) >= 10}
    if by_kind:
        every = [e for values in groups.values() for e in values]
        if every:
            shifts["*"] = statistics.median(every)
    return shifts


def apply(songs: list[list[dict]], shifts: dict, by_kind: bool) -> list:
    out = []
    for lines in songs:
        for line in lines:
            key = kind(line["row"]) if by_kind else "*"
            shift = shifts.get(key, shifts.get("*", 0.0))
            out.append(line["error"] - shift)
    return out


def compare(train: list, test: list) -> dict:
    plain = [line["error"] for lines in test for line in lines]
    found = {"none": measure(plain)}
    for name, by_kind in (("one_shift", False), ("per_kind", True)):
        shifts = learn(train, by_kind)
        found[name] = measure(apply(test, shifts, by_kind))
        found[name]["shift"] = round(shifts.get("*", 0.0), 3)
    return found


def halves(songs: dict) -> tuple[list, list]:
    names = sorted(songs)
    return ([lines_of(songs[n]) for n in names[0::2]],
            [lines_of(songs[n]) for n in names[1::2]])


def judge(sets: dict) -> dict:
    out: dict = {}
    for name, songs in sets.items():
        if len(songs) < 4:
            continue
        one, two = halves(songs)
        first, second = compare(one, two), compare(two, one)
        out[name] = {"songs": len(songs), "half_1": first,
                     "half_2": second}
    if sets.get("jamendo") and sets.get("own"):
        train = [lines_of(entry) for entry in sets["jamendo"].values()]
        test = [lines_of(entry) for entry in sets["own"].values()]
        out["jamendo_on_own"] = compare(train, test)
    return out


def run(context, report, cancelled) -> str:
    from . import test_board, work_queue

    queue = work_queue.queue_for(context).ensure()
    root = work_queue.data_root(queue)
    sets = {}
    for name, (folder, file_name) in SOURCES.items():
        try:
            sets[name] = newest(json.loads(
                (Path(root) / folder / file_name).read_text(
                    encoding="utf-8")))
        except (OSError, ValueError):
            sets[name] = {}
    test_board.running(CODE, phase=t("e22_phase"))
    try:
        found = judge(sets)
    finally:
        test_board.done(CODE)
    place = Path(context.paths.root) / "nakijken" / "timing"
    place.mkdir(parents=True, exist_ok=True)
    (place / "e22.json").write_text(json.dumps(found, indent=1),
                                    encoding="utf-8")
    parts = []
    for name in ("jamendo", "own"):
        if name in found:
            one = found[name]["half_1"]
            parts.append(t("e22_part").format(
                name=name, songs=found[name]["songs"],
                none=one["none"]["within"], shift=one["one_shift"]["within"],
                kind=one["per_kind"]["within"],
                value=one["one_shift"]["shift"]))
    if "jamendo_on_own" in found:
        both = found["jamendo_on_own"]
        parts.append(t("e22_cross").format(
            none=both["none"]["within"], shift=both["one_shift"]["within"],
            kind=both["per_kind"]["within"]))
    text = t("e22_done").format(parts="; ".join(parts) or "-")
    logger.info(t("log_e22_done"), text)
    return text
