"""v1.0.198: the register of the discs - what is where and what was done.

The owner, 2 December: "Dubbellen zoeken hoeft echt niet iedere keer,
alleen als er wat nieuws is", "Houdt ergens een lijstje bij waar kan
worden 'afgevinkt' wat gebeurd is", and a database for the songs' data,
such as the language and where they stand.

One SQLite file (:func:`path_of`, beside the program's settings: on the
laptop's own disk - SQLite on a share with several writers is not safe),
written by the program's processes only. A row per disc and place
(``collection``, ...): its size and time, whether it is a double, whether
it was read (and if not, why), complete, the language, when the interim
pass went over it. What happens is ticked off in it (:func:`tick`); a
start compares only the listing of the folder (names, sizes, times) with
it, and only what is new or changed is looked at
(:func:`changed`).

A copy goes to the storage at every close of the program and every hour
(:func:`backup`); when the storage is away, beside the file.
"""
from __future__ import annotations

import logging
import shutil
import sqlite3
import threading
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

FILE = "kt_songs.db"
BACKUP_FOLDER = "_backup"
COLLECTION = "collection"
#: v1.0.199: the KaraFun videos (``reason``: what holds one from 100 %,
#: ``blockers``: the counts by kind, as JSON).
KARAFUN = "karafun"
#: The columns of a disc, beside ``place`` and ``name``.
FIELDS = ("size", "mtime", "double_of", "reason", "reader", "read_at",
          "complete", "language", "interim_at", "updated", "blockers",
          "version")
#: ``reason`` of a disc read and kept; other values say why not
#: (:mod:`modules.cdg_text`: none, unreadable, no_lines, stamp, reader;
#: and ``failed``, ``waiting`` - a disc of that name is ours already).
READ = ""
BACKUP_EVERY_S = 3600.0

_SCHEMA = """
CREATE TABLE IF NOT EXISTS discs (
    place TEXT NOT NULL, name TEXT NOT NULL,
    size INTEGER, mtime REAL, double_of TEXT DEFAULT '',
    reason TEXT DEFAULT 'none', reader TEXT DEFAULT '',
    read_at REAL, complete TEXT DEFAULT '', language TEXT DEFAULT '',
    interim_at REAL, updated REAL,
    PRIMARY KEY (place, name));
CREATE INDEX IF NOT EXISTS discs_reason ON discs (place, reason);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""

_LOCK = threading.Lock()
#: v1.0.217 (the owner, 3 December: which version read a video last, to
#: read again with a newer one and a higher standard): ``version`` - the
#: program's version of the last reading (only the last).
_ADDED = (("blockers", "TEXT DEFAULT ''"), ("version", "TEXT DEFAULT ''"))


def path_of(config_dir: Path) -> Path:
    return Path(config_dir).parent / "data" / FILE


def connect(path: Path) -> sqlite3.Connection:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path), timeout=60.0)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA busy_timeout=60000")
    db.executescript(_SCHEMA)
    # v1.0.199: columns added later
    have = {row[1] for row in db.execute("PRAGMA table_info(discs)")}
    for column, kind in _ADDED:
        if column not in have:
            db.execute(f"ALTER TABLE discs ADD COLUMN {column} {kind}")
    return db


def count(db, place: str) -> int:
    return int(db.execute("SELECT COUNT(*) FROM discs WHERE place=?",
                          (place,)).fetchone()[0])


def meta(db, key: str, default: str = "") -> str:
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return str(row[0]) if row else default


def set_meta(db, key: str, value) -> None:
    with db:
        db.execute("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                   (key, str(value)))


def changed(db, place: str, listing: dict[str, tuple[int, float]]
            ) -> tuple[list[str], list[str]]:
    """``listing`` (name -> size, time) against the register: the names
    new or changed, and those gone (taken out of it)."""
    known = {row["name"]: (row["size"], row["mtime"]) for row in db.execute(
        "SELECT name, size, mtime FROM discs WHERE place=?", (place,))}
    new = [name for name, (size, mtime) in listing.items()
           if name not in known or known[name][0] != size
           or abs(float(known[name][1] or 0) - float(mtime)) > 0.05]
    gone = [name for name in known if name not in listing]
    if gone:
        with db:
            db.executemany("DELETE FROM discs WHERE place=? AND name=?",
                           [(place, name) for name in gone])
    return new, gone


def put(db, place: str, rows: dict[str, dict]) -> int:
    """Rows (name -> fields) written: new ones made, known ones changed
    in the fields given."""
    now = time.time()
    with db:
        for name, fields in rows.items():
            fields = {key: value for key, value in dict(fields).items()
                      if key in FIELDS}
            fields["updated"] = now
            db.execute("INSERT OR IGNORE INTO discs (place, name) "
                       "VALUES (?, ?)", (place, name))
            if fields:
                db.execute(
                    "UPDATE discs SET " + ", ".join(
                        f"{key}=?" for key in fields) +
                    " WHERE place=? AND name=?",
                    [*fields.values(), place, name])
    return len(rows)


def tick(path: Path, place: str, name: str, **fields) -> None:
    """One thing that happened to one disc, ticked off (a fault is said,
    never the work's)."""
    try:
        with _LOCK:
            db = connect(path)
            try:
                put(db, place, {name: fields})
            finally:
                db.close()
    except sqlite3.Error as exc:
        logger.warning(t("log_db_tick_failed"), name, exc)


def names(db, place: str, where: str = "1=1", args=()) -> list[str]:
    return [row[0] for row in db.execute(
        f"SELECT name FROM discs WHERE place=? AND {where} ORDER BY name",
        (place, *args))]


def reasons(db, place: str) -> dict[str, int]:
    return {row[0]: row[1] for row in db.execute(
        "SELECT reason, COUNT(*) FROM discs WHERE place=? AND "
        "double_of='' GROUP BY reason", (place,))}


#: v1.0.247 (8 December: the register emptied in the night and the empty
#: one was copied over the good copies): a register with fewer songs than
#: this share of the copy there is not copied over it.
KEEP_SHARE = 0.95


def _songs(path: Path) -> int | None:
    try:
        db = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro",
                             uri=True, timeout=30.0)
        try:
            return int(db.execute("SELECT COUNT(*) FROM song").fetchone()[0])
        finally:
            db.close()
    except sqlite3.Error:
        return None


def shrunk(path: Path, target: Path) -> bool:
    """The register at ``path`` holds far fewer songs than the copy at
    ``target`` (no copy there, or none readable: not)."""
    if not Path(target).exists():
        return False
    old, new = _songs(target), _songs(path)
    return bool(old) and new is not None and new < KEEP_SHARE * old


def backup(path: Path, target_folder: Path | None) -> Path | None:
    """A copy of the register (consistent, also while it is written):
    ``kt_songs.db`` and one per weekday in ``target_folder``; when that
    cannot be written, beside the file. The copy made, or ``None``."""
    path = Path(path)
    if not path.exists():
        return None
    places = [Path(target_folder)] if target_folder else []
    places.append(path.parent / BACKUP_FOLDER)
    for folder in places:
        try:
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / FILE
            if shrunk(path, target):
                logger.warning(t("log_db_backup_shrunk"), folder)
                continue
            source = sqlite3.connect(str(path), timeout=60.0)
            try:
                copy = sqlite3.connect(str(target))
                try:
                    source.backup(copy)
                finally:
                    copy.close()
            finally:
                source.close()
            day = folder / f"kt_songs_{time.strftime('%a').lower()}.db"
            # v1.0.220: in pieces (the register is 1.8 GB since M.6; the
            # whole file in memory every hour before)
            shutil.copyfile(target, day)
            logger.info(t("log_db_backup"), target)
            return target
        except (OSError, sqlite3.Error) as exc:
            logger.warning(t("log_db_backup_failed"), folder, exc)
    return None


def backup_folder(context) -> Path | None:
    """``kt_media\\_backup`` on the storage (beside the videos)."""
    from . import video_trial

    try:
        videos = Path(video_trial.videos_folder(context))
    except Exception:  # noqa: BLE001 - then only beside the file
        return None
    return videos.parent / BACKUP_FOLDER


def keep_backing_up(context, stop: threading.Event | None = None,
                    every_s: float = BACKUP_EVERY_S) -> threading.Thread:
    """:func:`backup` every ``every_s`` in a thread of its own."""
    stop = stop or threading.Event()
    path = path_of(context.paths.config_dir)

    def loop() -> None:
        while not stop.wait(every_s):
            backup(path, backup_folder(context))

    thread = threading.Thread(target=loop, daemon=True, name="db-backup")
    thread.start()
    return thread
