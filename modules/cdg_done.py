"""Karaoke CDs read completely, out of the tests (v1.0.77).

The owner: "Dingen die op 100% staan, de txt maken en timing.json en
verplaatsen naar tools/karaokecd_read en uit de testlijst halen". A disc
whose every word was read exactly from its glyphs (or filled from its
lyrics, :meth:`modules.cdg_glyphs.Table._fill`) gets ``<name>.timing.json``
(its lines, words and syllables with their times) beside its ``.txt``,
and goes with its music and its kept reading to ``karaokecd_read`` beside
the videos folder - the tests read only ``karaokecd``. Videos made of it
stay where they are. What came when is an event in the register
(v1.0.219, ``moved_100``; it was ``verplaatst.csv``), where the kept
reading goes along to its new place (:mod:`modules.song_store`).

A disc is only moved when nothing of it is in the way at the place it
goes; nothing is overwritten.

Words that are not certain are listed in ``controle/nakijken.csv`` with
the line, the time and why: an unknown glyph, a shape two characters
share that the word did not decide, or (v1.0.78) a word that neither the
lyrics nor a word list nor the other discs confirm - to be checked.
"""
from __future__ import annotations

import csv
import json
import logging
import re
import shutil
import time
from pathlib import Path
from typing import Sequence

from .cdg_glyphs import counts_as_read
from .translations import t

logger = logging.getLogger(__name__)

FOLDER = "karaokecd_read"
REVIEW = "nakijken.csv"
AUDIO = (".mp3", ".wav", ".ogg", ".flac")


def read_folder(discs_folder: Path) -> Path:
    """``karaokecd_read`` beside the videos folder (``C:/Muziek``)."""
    return Path(discs_folder).parent.parent / FOLDER


def timing(song: dict) -> dict:
    """The lines, words and syllables of a disc with their times."""
    lines = []
    for line in song.get("lines") or []:
        words = line.get("words") or []
        if not words:
            continue
        lines.append({
            "start": min(word["start"] for word in words),
            "end": max(word["end"] for word in words),
            "singer": line.get("singer", ""),
            "kind": line.get("kind", ""),
            "text": " ".join(word["text"] for word in words),
            "words": [{"text": word["text"], "start": word["start"],
                       "end": word["end"],
                       "syllables": [{"text": part.get("text", ""),
                                      "start": part.get("start"),
                                      "end": part.get("end")}
                                     for part in word.get("syllables") or []]}
                      for word in words]})
    return {"singers": song.get("singers") or {}, "lines": lines}


def review_rows(name: str, song: dict) -> list[list]:
    """The words of a disc that are not certain: file, line, time, word,
    why."""
    out = []
    for number, line in enumerate(song.get("lines") or [], 1):
        for word in line.get("words") or []:
            if counts_as_read(word):         # v1.0.98: also screen text
                continue
            # v1.0.78: read but confirmed by nothing: to be checked too
            why = word.get("why") or ("unconfirmed" if word.get("exact")
                                      or word.get("filled") else "unknown")
            out.append([name, number, f"{float(word.get('start', 0)):.2f}",
                        word.get("text", ""), why])
    return out


def write_review(discs_folder: Path, rows: Sequence[dict],
                 target: Path) -> int:
    """``nakijken.csv``: every word to check of the discs of ``rows``."""
    from . import cdg_text

    found = []
    for row in rows:
        kept = cdg_text.load(discs_folder, Path(discs_folder) / row["file"])
        if kept and kept.get("song"):
            found += review_rows(row["file"], kept["song"])
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["file", "line", "time", "word", "why"])
        writer.writerows(found)
    return len(found)


def _parts(discs_folder: Path, name: str) -> list[Path]:
    """The files of one disc: the disc, its music, its text (and its
    reading while it is a file still - v1.0.219: in the register)."""
    from . import cdg_text

    disc = Path(discs_folder) / name
    out = [disc]
    out += [disc.with_suffix(ext) for ext in AUDIO
            if disc.with_suffix(ext).exists()]
    out += [path for path in cdg_text.paths(discs_folder, disc)
            if path.exists()]
    return out


#: v1.0.121: where a disc of a name that was taken goes.
TWINS = "karaokecd_twins"


def _aside(discs_folder: Path, files: Sequence[Path]) -> None:
    """Files to ``_to_delete\\karaokecd_twins\\<date>`` beside the
    programs (never over another)."""
    folder = Path(discs_folder).parent.parent / "_to_delete" / TWINS / \
        time.strftime("%Y%m%d")
    folder.mkdir(parents=True, exist_ok=True)
    from . import cdg_text

    for path in files:
        if not path.exists():
            continue
        if path.suffix.lower() == ".cdg":       # v1.0.219: its reading
            cdg_text.put_aside(path.parent, path)
            cdg_text.drop_reading(path.parent, path)
        place, number = folder / path.name, 1
        while place.exists():
            number += 1
            place = folder / f"{path.stem} ({number}){path.suffix}"
        shutil.move(str(path), str(place))


_TWIN = re.compile(r" \((\d+)\)$")


def twin_base(stem: str) -> str:
    """v1.0.124: a second disc of a song kept beside the first
    ("Artist - Title (2)") is that song. v1.0.235 (the owner: "omgekeerde
    namen ... Gayner, Gloria"): at 100 % the artist in order ("Gloria
    Gaynor - ...", "The Beatles - ...")."""
    base = _TWIN.sub("", str(stem))
    artist, sep, rest = base.partition(" - ")
    if sep and rest:
        from .library import in_order

        base = f"{in_order(artist)}{sep}{rest}"
    return base


def settle_twin(discs_folder: Path, disc: Path, target: Path) -> bool:
    """A disc at 100 % whose name is taken in ``karaokecd_read`` (rule of
    ``hernoem_regels.md``): the same disc - the new one goes aside; else
    the bigger disc stays, the other goes aside with its music and
    reading. ``True`` when the new one is to move in. v1.0.124: both are
    at 100 % here - the only moment a double may go."""
    there = Path(target) / (twin_base(disc.stem) + disc.suffix)
    if not there.exists():
        return True
    new_size, old_size = disc.stat().st_size, there.stat().st_size
    same = new_size == old_size and disc.read_bytes() == there.read_bytes()
    if same or new_size <= old_size:
        _aside(discs_folder, _parts(discs_folder, disc.name))
        return False
    old = [there] + [there.with_suffix(ext) for ext in AUDIO] + \
        [there.with_suffix(ext) for ext in (".json", ".txt")] + \
        [Path(target) / (there.stem + ".timing.json")]
    _aside(discs_folder, old)
    return True


def settle_others(discs_folder: Path, base: str, size: int) -> list[str]:
    """v1.0.124 (the owner: doubles go only once a version is at 100 %; a
    better one must reach 100 % itself before it replaces): once the disc
    ``base`` is at 100 %, the other discs of it waiting in the discs
    folder - the same or smaller go aside, a bigger one stays to be read
    (it replaces the one at 100 % when it gets there itself)."""
    out = []
    try:
        others = [path for path in Path(discs_folder).glob("*.cdg")
                  if twin_base(path.stem) == base]
    except OSError:
        return out
    for path in others:
        try:
            if path.stat().st_size > size:
                continue
            _aside(discs_folder, _parts(discs_folder, path.name))
            out.append(path.name)
        except OSError:
            continue
    if out:
        logger.info(t("log_cdg_done_others_aside"), base, len(out))
    return out


def move_complete(discs_folder: Path, rows: Sequence[dict]) -> list[str]:
    """Every disc of ``rows`` marked complete: its timing written, and it
    moved to :func:`read_folder`. Returns the names moved."""
    from . import case_rules, cdg_text, song_store

    target = read_folder(discs_folder)
    moved = []
    for row in rows:
        if row.get("complete") != "yes":
            continue
        disc = Path(discs_folder) / row["file"]
        kept = cdg_text.load(discs_folder, disc)
        if not disc.exists() or not kept or not kept.get("song"):
            continue
        parts = _parts(discs_folder, row["file"])
        base = twin_base(disc.stem)
        if any((target / (base + part.name[len(disc.stem):])).exists()
               for part in parts) or \
                (target / (base + ".timing.json")).exists():
            # v1.0.121 (9 November: 20 discs at 100 % stayed, another disc
            # of the same name was at 100 % already): the rule of the
            # names - the same disc goes, else the bigger disc stays
            try:
                kept_new = settle_twin(discs_folder, disc, target)
            except OSError as exc:
                logger.warning(t("log_cdg_done_failed"), disc.name, exc)
                continue
            if not kept_new:
                logger.info(t("log_cdg_done_twin_aside"), disc.name)
                continue
            logger.info(t("log_cdg_done_twin_replaced"), disc.name)
            parts = _parts(discs_folder, row["file"])
        try:
            target.mkdir(parents=True, exist_ok=True)
            size = disc.stat().st_size
            # v1.0.206: the capitals by the rules (C.14)
            song = timing(kept["song"])
            case_rules.fix_song(song, case_rules.load_keep(
                case_rules.PROGRAM_CONFIG))
            (target / (base + ".timing.json")).write_text(
                json.dumps(song, ensure_ascii=False,
                           indent=1), encoding="utf-8")
            # v1.0.124: a second disc of a song takes the song's name
            for part in parts:
                shutil.move(str(part), str(
                    target / (base + part.name[len(disc.stem):])))
            # v1.0.219: the reading goes along, in the register
            cdg_text.move_reading(discs_folder, disc, target,
                                  base + disc.suffix)
        except OSError as exc:
            logger.warning(t("log_cdg_done_failed"), disc.name, exc)
            continue
        moved.append(disc.name)
        settle_others(discs_folder, base, size)
        # v1.0.215: the library follows at once (M.5)
        from . import library

        library.touch(disc, target / (base + disc.suffix))
        song_store.event(str(target / (base + disc.suffix)), "moved_100",
                         str(disc))
    if moved:
        logger.info(t("log_cdg_done_moved"), len(moved), target)
    return moved
