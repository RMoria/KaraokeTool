"""v1.0.246: the register put back after the night of 8 December.

At 02:35 M.5 asked Pav for the list of the files on the storage; the share
did not answer (time-outs since 01:44), the program listed the share itself
and found nothing, and took that as every file gone: 118,207 files marked
gone, every song and artist away with them (the owner: "waarom er niets op
index.php te zien is"). The readings and the lyrics were untouched.

Once, at the start, before M.5 looks again (:func:`run`), when the register
is in that state (no songs, many files gone):

* the files that went in that run are present again (and the "gone" of
  that run is no longer in the history);
* the songs and artists come back from the newest copy of the register of
  before that run that holds them (``kt_media\\_backup_veilig`` - the
  owner's copy of ``_backup`` made after Pav's restart - else ``_backup``);
* a file whose song is not in that copy (a key changed since) is put in
  again (:func:`modules.library.put`), as are the files of the titles C.16
  cleaned wrongly (:func:`modules.llm_rounds.prune_titles`).

M.5 itself no longer takes an empty or much shorter list for files gone
(:func:`modules.library.too_many_gone`).
"""
from __future__ import annotations

import json
import logging
import sqlite3
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.11"
STATE = "register_restore.json"
#: The run that emptied the register (local time) and a margin round it.
BAD_FROM = "2026-12-08 02:20"
BAD_TO = "2026-12-08 02:50"
FOLDERS = ("_backup_veilig", "_backup")


def _moment(text: str) -> float:
    return time.mktime(time.strptime(text, "%Y-%m-%d %H:%M"))


def broken(db) -> bool:
    """No songs, many files gone in the bad run."""
    if db.execute("SELECT 1 FROM song LIMIT 1").fetchone():
        return False
    gone = db.execute("SELECT COUNT(*) FROM file WHERE status='gone' AND "
                      "updated BETWEEN ? AND ?",
                      (_moment(BAD_FROM), _moment(BAD_TO))).fetchone()[0]
    return gone >= 1000


def _songs_in(path: Path) -> int:
    try:
        other = sqlite3.connect(f"file:{path}?immutable=1", uri=True)
        try:
            return int(other.execute("SELECT COUNT(*) FROM song")
                       .fetchone()[0])
        finally:
            other.close()
    except sqlite3.Error:
        return 0


def choose(folders: list[Path], before: float) -> Path | None:
    """The newest copy written before ``before`` that holds songs."""
    found = []
    for folder in folders:
        try:
            copies = list(Path(folder).glob("kt_songs*.db"))
        except OSError:
            continue
        for path in copies:
            try:
                moment = path.stat().st_mtime
            except OSError:
                continue
            if moment < before:
                found.append((moment, path))
    for _moment_, path in sorted(found, reverse=True):
        if _songs_in(path) > 0:
            return path
    return None


def restore(db, copy: Path, config_dir: Path) -> dict:
    from . import library, llm_rounds

    counts = {"files": 0, "songs": 0, "artists": 0, "put": 0}
    low, high = _moment(BAD_FROM), _moment(BAD_TO)
    with db:
        counts["files"] = db.execute(
            "UPDATE file SET status='present' WHERE status='gone' AND "
            "updated BETWEEN ? AND ?", (low, high)).rowcount
        db.execute("DELETE FROM event WHERE what='gone' AND at BETWEEN ? "
                   "AND ?", (low, high))
    db.execute("ATTACH DATABASE ? AS kept", (str(copy),))
    try:
        with db:
            counts["artists"] = db.execute(
                "INSERT OR IGNORE INTO artist (key, name, dutch, updated) "
                "SELECT key, name, dutch, updated FROM kept.artist"
            ).rowcount
            counts["songs"] = db.execute(
                "INSERT OR IGNORE INTO song (key, artist_key, title, "
                "language, language_from, best, updated) SELECT key, "
                "artist_key, title, language, language_from, best, updated "
                "FROM kept.song").rowcount
    finally:
        db.execute("DETACH DATABASE kept")
    # the titles C.16 cleaned wrongly: their files go to their own name
    wrong = llm_rounds.prune_titles(config_dir)
    rows = db.execute(
        "SELECT path, size, mtime, sound, timing, song_key FROM file WHERE "
        "status='present'").fetchall()
    keys = {row[0] for row in db.execute("SELECT key FROM song")}
    again = [list(row[:5]) for row in rows
             if row[5] not in keys or row[5] in wrong]
    with db:
        touched = library.put(db, again)
        touched |= {row[5] for row in rows if row[5] in wrong}
        library.settle(db, sorted(touched))
    counts["put"] = len(again)
    return counts


def run(context) -> dict:
    from . import library, song_db

    config_dir = Path(context.paths.config_dir)
    state = config_dir / STATE
    if state.exists():
        return {}
    path = song_db.path_of(config_dir)
    if not Path(path).exists():
        return {}
    db = library.connect(path)
    try:
        if not broken(db):
            state.write_text(json.dumps({"done": "not needed"}),
                             encoding="utf-8")
            return {}
        base = song_db.backup_folder(context)
        folders = [Path(base).parent / name for name in FOLDERS] if base \
            else []
        copy = choose(folders, _moment("2026-12-08 02:35"))
        if copy is None:
            logger.warning(t("log_m11_no_copy"), ", ".join(
                str(folder) for folder in folders) or "-")
            return {}                      # tried again at the next start
        counts = restore(db, copy, config_dir)
    finally:
        db.close()
    state.write_text(json.dumps({"done": time.strftime("%Y-%m-%d %H:%M"),
                                 "copy": str(copy), **counts}),
                     encoding="utf-8")
    logger.info(t("log_m11_done"), counts["files"], counts["songs"],
                counts["artists"], counts["put"], copy.name)
    return counts
