"""v1.0.229: M.8 - the language of a song from what was read of it.

The owner, 4 December: "Maak een taak om aan de hand van de uitgelezen
teksten een taal bij de liedjes te vinden voor alles waar het nog niet
duidelijk is".

For every song in the register without a language (the register of the
discs and the Dutch artists said nothing): the text read of its files
(``reading``: the CDs, the karaoke videos' readers), else its lyrics
(``lyrics``), through the language detector the program has
(``langdetect``, :mod:`modules.language_packs`). Set only when it is
clear - at least :data:`LEAST_WORDS` words and a chance of at least
:data:`LEAST_CHANCE` - as ``language_from='text'``; otherwise the song is
marked ``unsure`` (tried again when its files change) and listed in
``nakijken\\taal\\twijfel.csv``. A Dutch artist keeps making his songs
Dutch (:func:`modules.library.settle`). On the laptop, in portions of
:data:`PORTION`, on the board as M.8.
"""
from __future__ import annotations

import csv
import json
import logging
import re
import zlib
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.8"
PORTION = 500
LEAST_WORDS = 30
LEAST_CHANCE = 0.9
#: Enough text to tell; more only costs time.
MOST_WORDS = 400
FROM_TEXT = "text"
UNSURE = "unsure"
_WORD = re.compile(r"[^\W\d_]+")


def _texts(found, out: list[str]) -> None:
    """Every ``text`` of a reading (its lines and words), in order."""
    if isinstance(found, dict):
        words = found.get("words")
        if isinstance(words, list) and words:
            for word in words:
                if isinstance(word, dict) and \
                        isinstance(word.get("text"), str):
                    out.append(word["text"])
            return
        if isinstance(found.get("lines"), list):
            # v1.0.231: the lines only (a reference also lists its sites)
            _texts(found["lines"], out)
            return
        for key, value in found.items():
            if key == "text" and isinstance(value, str):
                out.append(value)
            elif isinstance(value, (dict, list)):
                _texts(value, out)
    elif isinstance(found, list):
        for item in found:
            if isinstance(item, str):
                # v1.0.230: the lines of a reference are plain texts
                out.append(item)
            else:
                _texts(item, out)


def text_of(blob) -> str:
    """The words of a reading or of lyrics kept in the register."""
    if blob is None:
        return ""
    try:
        raw = zlib.decompress(blob).decode("utf-8")
    except (zlib.error, UnicodeDecodeError, TypeError):
        return ""
    try:
        found = json.loads(raw)
    except ValueError:
        return raw
    if isinstance(found, str):
        return found
    out: list[str] = []
    _texts(found, out)
    return " ".join(out)


def judge(text: str, detect=None) -> tuple[str, float, int]:
    """``(language, chance, words)``; the language ``""`` when it cannot
    be told."""
    words = _WORD.findall(str(text))[:MOST_WORDS]
    if len(words) < LEAST_WORDS:
        return "", 0.0, len(words)
    if detect is None:
        from . import language_packs

        def detect(sample: str) -> list:
            try:
                from langdetect import DetectorFactory, detect_langs

                DetectorFactory.seed = 0
                return [(str(item.lang), float(item.prob))
                        for item in detect_langs(sample)
                        if str(item.lang) in language_packs.LANGS]
            except Exception:  # noqa: BLE001 - no language is an answer
                return []
    found = detect(" ".join(words))
    if not found:
        return "", 0.0, len(words)
    language, chance = found[0]
    return str(language), float(chance), len(words)


def _songs(db) -> list[tuple[str, str]]:
    return [(row[0], row[1] or "") for row in db.execute(
        "SELECT key, title FROM song WHERE (language IS NULL OR "
        "language='') AND COALESCE(language_from, '') != ? ORDER BY key",
        (UNSURE,))]


def _text_of_song(db, key: str) -> tuple[str, str]:
    """``(text, where)``: the readings of its files, else its lyrics."""
    parts: list[str] = []
    for (blob,) in db.execute(
            "SELECT r.data FROM reading r JOIN file f ON r.name = f.name "
            "COLLATE NOCASE WHERE f.song_key=? AND f.status='present' AND "
            "r.data IS NOT NULL", (key,)):
        parts.append(text_of(blob))
        if len(_WORD.findall(" ".join(parts))) >= MOST_WORDS:
            break
    text = " ".join(part for part in parts if part)
    if len(_WORD.findall(text)) >= LEAST_WORDS:
        return text, "reading"
    for (blob,) in db.execute(
            "SELECT data FROM lyrics WHERE song_key=? AND data IS NOT NULL "
            "ORDER BY chosen DESC", (key,)):
        lyric = text_of(blob)
        if len(_WORD.findall(lyric)) >= LEAST_WORDS:
            return lyric, "lyrics"
    return text, "reading" if text else ""


def run(context, cancelled=lambda: False, detect=None,
        db_path: Path | None = None) -> dict:
    """Once over every song without a language; the counts."""
    from . import library, song_db, test_board

    path = db_path or song_db.path_of(context.paths.config_dir)
    counts = {"songs": 0, "set": 0, "unsure": 0, "no_text": 0}
    if not Path(path).exists():
        return counts
    db = library.connect(path)
    unsure_rows = []
    try:
        songs = _songs(db)
        counts["songs"] = len(songs)
        if not songs:
            return counts
        test_board.running(CODE, done=0, total=len(songs),
                           phase=t("m8_phase"))
        for start in range(0, len(songs), PORTION):
            if cancelled():
                break
            # v1.0.230 (4 December: C.11 found the register locked while
            # M.8 held it): first read and judge, then one short write
            sure, unsure = [], []
            for key, title in songs[start:start + PORTION]:
                text, where = _text_of_song(db, key)
                language, chance, words = judge(text, detect)
                if not where:
                    counts["no_text"] += 1
                elif language and chance >= LEAST_CHANCE:
                    sure.append((language, FROM_TEXT, key))
                else:
                    unsure.append((UNSURE, key))
                    unsure_rows.append([key, title, where, words,
                                        language, round(chance, 2)])
            with db:
                db.executemany(
                    "UPDATE song SET language=?, language_from=? WHERE "
                    "key=? AND (language IS NULL OR language='')", sure)
                db.executemany("UPDATE song SET language_from=? WHERE "
                               "key=?", unsure)
            counts["set"] += len(sure)
            counts["unsure"] += len(unsure)
            test_board.running(CODE, done=min(start + PORTION, len(songs)),
                               total=len(songs), phase=t("m8_phase"))
    finally:
        db.close()
        test_board.done(CODE)
    if unsure_rows:
        _list(Path(context.paths.root) / "nakijken" / "taal" / "twijfel.csv",
              unsure_rows)
    logger.info(t("log_m8_done"), counts["songs"], counts["set"],
                counts["unsure"], counts["no_text"])
    return counts


def _list(path: Path, rows: list) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(["song", "title", "from", "words", "language",
                             "chance"])
            writer.writerows(rows)
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)
