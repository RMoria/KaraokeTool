"""v1.0.229: M.8 - the language of a song from what was read of it.

The owner, 4 December: "Maak een taak om aan de hand van de uitgelezen
teksten een taal bij de liedjes te vinden voor alles waar het nog niet
duidelijk is".

For every song in the register without a language (the register of the
discs and the Dutch artists said nothing): the text read of its files
(``reading``: the CDs, the karaoke videos' readers), else its lyrics
(``lyrics``), through the language detector the program has
(``langdetect``, :mod:`modules.language_packs`). Set only when it is
clear - at least :data:`LEAST_WORDS` words and a share of at least
:data:`LEAST_SHARE` - as ``language_from='text'``; otherwise the song is
marked ``unsure`` (tried again when its files change) and listed in
``nakijken\\taal\\twijfel.csv``. A Dutch artist keeps making his songs
Dutch (:func:`modules.library.settle`). On the laptop, in portions of
:data:`PORTION`, on the board as M.8.

v1.0.351 (the owner, 29 December: over the whole song, there are enough
songs in more than one language, or with many words that are none): the
whole text in parts of :data:`PART` words, every line once; the language
most of the parts are in, when that is :data:`LEAST_SHARE` of the song. The
maker's advertising - rows of words read in many songs - goes first
(:func:`adverts_in`): it made Dutch songs of English ones and songs in
doubt of Dutch ones.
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
#: v1.0.351: one more, and what was in doubt or came from the model is
#: told again.
RULES = 2
STATE = "song_language.json"
#: Words in one part, and the share of the song in its language.
PART, LEAST_SHARE = 30, 0.6
#: So many words in a row, read in so many songs, are advertising.
ROW, ROW_SONGS = 4, 6
#: A few words between two such rows belong to them.
GAP = 6
#: With less than this share of a reading sung, it does not tell.
SUNG_LEAST = 0.6
FROM_TEXT = "text"
UNSURE = "unsure"
#: Asked the language model, and it did not know either.
NOT_TOLD = "none"
#: Where a song's text is taken from, the finished readings first.
READINGS = ("karafun", "karaokecd", "k1_read", "karaokecd_read",
            "k10_colour", "carnaval_heard")
CODES = frozenset((
    "aa ab ae af ak am an ar as av ay az ba be bg bh bi bm bn bo br bs ca ce "
    "ch co cr cs cu cv cy da de dv dz ee el en eo es et eu fa ff fi fj fo fr "
    "fy ga gd gl gn gu gv ha he hi ho hr ht hu hy hz ia id ie ig ii ik io is "
    "it iu ja jv ka kg ki kj kk kl km kn ko kr ks ku kv kw ky la lb lg li ln "
    "lo lt lu lv mg mh mi mk ml mn mr ms mt my na nb nd ne ng nl nn no nr nv "
    "ny oc oj om or os pa pi pl ps pt qu rm rn ro ru rw sa sc sd se sg si sk "
    "sl sm sn so sq sr ss st su sv sw ta te tg th ti tk tl tn to tr ts tt tw "
    "ty ug uk ur uz ve vi vo wa wo xh yi yo za zh zu").split())
_WORD = re.compile(r"[^\W\d_]+")


def _texts(found, out: list[str]) -> None:
    """The lines of a reading, in order."""
    if isinstance(found, dict):
        words = found.get("words")
        if isinstance(words, list) and words:
            out.append(" ".join(word["text"] for word in words
                                if isinstance(word, dict) and
                                isinstance(word.get("text"), str)))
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


def lines_of(blob) -> list[str]:
    """The lines of a reading or of lyrics kept in the register."""
    if blob is None:
        return []
    try:
        raw = zlib.decompress(blob).decode("utf-8")
    except (zlib.error, UnicodeDecodeError, TypeError):
        return []
    try:
        found = json.loads(raw)
    except ValueError:
        return raw.splitlines()
    if isinstance(found, str):
        return found.splitlines()
    out: list[str] = []
    _texts(found, out)
    return out


def text_of(blob) -> str:
    """The words of a reading or of lyrics kept in the register."""
    return " ".join(lines_of(blob))


def code_of(said) -> str:
    """The language in an answer of two letters; ``""`` for anything
    else."""
    code = str(said or "").strip().lower()
    return code if code in CODES else ""


# -- the whole song --------------------------------------------------------------

def _rows(lines) -> list[str]:
    return [word.lower() for line in lines for word in _WORD.findall(line)]


def adverts_in(songs: dict) -> set:
    """The rows of :data:`ROW` words read in :data:`ROW_SONGS` songs of
    another title or more; ``songs``: ``{key: lines}``."""
    seen: dict = {}
    for key, lines in songs.items():
        title = str(key).rpartition(" - ")[2]
        words = _rows(lines)
        for at in range(len(words) - ROW + 1):
            row = tuple(words[at:at + ROW])
            if len(set(row)) > 2:           # ("la la la la" is sung)
                seen.setdefault(row, set()).add(title)
    return {row for row, titles in seen.items() if len(titles) >= ROW_SONGS}


def words_of(lines, adverts=()) -> list[str]:
    """The words of a whole song, every line once, without the maker's
    advertising."""
    words = [word for line in dict.fromkeys(
        " ".join(str(line).split()) for line in lines)
        for word in _WORD.findall(line)]
    small = [word.lower() for word in words]
    away: list[int] = []
    for at in range(len(small) - ROW + 1) if adverts else ():
        if tuple(small[at:at + ROW]) in adverts:
            if away and at - away[-1] <= GAP:
                away += range(away[-1] + 1, at)
            away += range(max(at, away[-1] + 1 if away else 0), at + ROW)
    gone = set(away)
    return [word for at, word in enumerate(words) if at not in gone]


def spread(words: list[str], most: int) -> list[str]:
    """At most ``most`` words, in pieces from the whole song."""
    if len(words) <= most:
        return words
    pieces = max(1, most // PART)
    out: list[str] = []
    for number in range(pieces):
        at = number * (len(words) - PART) // max(1, pieces - 1)
        out += words[at:at + PART]
    return out


def judge(words, detect=None) -> tuple[str, float, int]:
    """``(language, its share of the song, words)``; the language ``""``
    when it cannot be told. ``words``: a text, or :func:`words_of`."""
    if isinstance(words, str):
        words = _WORD.findall(words)
    if len(words) < LEAST_WORDS:
        return "", 0.0, len(words)
    if detect is None:
        from . import language_packs

        def detect(sample: str) -> list:
            try:
                from langdetect import DetectorFactory, detect_langs

                DetectorFactory.seed = 0
                # (capitals on the screen tell it nothing)
                return [(str(item.lang), float(item.prob))
                        for item in detect_langs(sample.lower())
                        if str(item.lang) in language_packs.LANGS]
            except Exception:  # noqa: BLE001 - no language is an answer
                return []
    parts = max(1, round(len(words) / PART))
    shares: dict = {}
    for number in range(parts):
        part = words[number * len(words) // parts:
                     (number + 1) * len(words) // parts]
        for language, chance in detect(" ".join(part)):
            shares[language] = shares.get(language, 0.0) + chance / parts
    if not shares:
        return "", 0.0, len(words)
    language = max(shares, key=lambda one: shares[one])
    return str(language), float(shares[language]), len(words)


# -- the register ----------------------------------------------------------------

def kept_adverts(config_dir: Path) -> set:
    return {tuple(row) for row in _state(config_dir).get("adverts") or ()}


def _state(config_dir: Path) -> dict:
    try:
        found = json.loads((Path(config_dir) / STATE).read_text(
            encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _again(db, config_dir: Path) -> None:
    """Once per :data:`RULES`: what was in doubt, and every language the
    model gave (29 December: a damaged model had answered)."""
    state = _state(config_dir)
    if state.get("rules") == RULES:
        return
    with db:
        count = db.execute(
            "UPDATE song SET language='', language_from='' WHERE "
            "language_from IN ('llm', ?, ?)", (UNSURE, NOT_TOLD)).rowcount
    _keep(config_dir, dict(state, rules=RULES))
    logger.info(t("log_language_again"), count)


def _keep(config_dir: Path, state: dict) -> None:
    try:
        Path(config_dir).mkdir(parents=True, exist_ok=True)
        (Path(config_dir) / STATE).write_text(json.dumps(
            state, ensure_ascii=False), encoding="utf-8")
    except OSError:
        logger.warning(t("log_report_write_failed"), STATE)


def _songs(db) -> list[tuple[str, str]]:
    return [(row[0], row[1] or "") for row in db.execute(
        "SELECT key, title FROM song WHERE (language IS NULL OR "
        "language='') AND COALESCE(language_from, '') NOT IN (?, ?) "
        "ORDER BY key", (UNSURE, NOT_TOLD))]


def lines_of_song(db, key: str) -> tuple[list[str], str]:
    """``(lines, where)``: the best reading of its files, else its
    lyrics."""
    order = " ".join(f"WHEN '{place}' THEN {number}"
                     for number, place in enumerate(READINGS))
    best: list[str] = []
    for (blob,) in db.execute(
            "SELECT r.data FROM reading r JOIN file f ON r.name = f.name "
            "COLLATE NOCASE WHERE f.song_key=? AND f.status='present' AND "
            f"r.data IS NOT NULL AND r.place IN {READINGS} "
            f"ORDER BY CASE r.place {order} END", (key,)):
        lines = lines_of(blob)
        if len(_rows(lines)) >= LEAST_WORDS:
            return lines, "reading"
        best = best or lines
    for (blob,) in db.execute(
            "SELECT data FROM lyrics WHERE song_key=? AND data IS NOT NULL "
            "ORDER BY chosen DESC", (key,)):
        lines = lines_of(blob)
        if len(_rows(lines)) >= LEAST_WORDS:
            return lines, "lyrics"
    return best, "reading" if best else ""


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
        config_dir = Path(context.paths.config_dir)
        _again(db, config_dir)
        songs = _songs(db)
        counts["songs"] = len(songs)
        if not songs:
            return counts
        adverts = kept_adverts(config_dir)
        test_board.running(CODE, done=0, total=len(songs),
                           phase=t("m8_phase"))
        for start in range(0, len(songs), PORTION):
            if cancelled():
                break
            # v1.0.230 (4 December: C.11 found the register locked while
            # M.8 held it): first read and judge, then one short write
            sure, unsure = [], []
            texts = {key: lines_of_song(db, key)
                     for key, _title in songs[start:start + PORTION]}
            adverts |= adverts_in({key: lines for key, (lines, where) in
                                   texts.items() if where == "reading"})
            for key, title in songs[start:start + PORTION]:
                lines, where = texts[key]
                sung = words_of(lines, adverts)
                language, chance, words = judge(sung, detect)
                # (mostly advertising: what is left may be that as well)
                if len(sung) < len(words_of(lines)) * SUNG_LEAST:
                    chance = min(chance, LEAST_SHARE / 2)
                if not where:
                    counts["no_text"] += 1
                elif language and chance >= LEAST_SHARE:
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
        _keep(config_dir, dict(_state(config_dir),
                               adverts=sorted(adverts)))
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
