"""v1.0.219: the one way to what was kept of a song - in the register.

The owner, 3 December: "Voeg alle bestanden samen in de database en maak
de juiste koppelingen" (step 1, v1.0.218: the tables and M.6) and "Zorg
in het stappenplan ook dat het programma, de helpers, de tests en alle
andere dingen naar de juiste locatie kijken" (step 2, this).

What was read of a file (``reading``: the CDs' readings, K.1's finished
videos) is asked and kept here only, by place and name (:mod:`modules.
library` has the tables). The register lives on the program's computer
(:func:`here`); a helper has none - what it needs of it comes along with
its round, and what it finds goes back in the answer, for the program to
keep. Until M.6 swept the loose files of before in a last time
(:data:`SWEPT`, :mod:`modules.db_import`), a reading not in the register
yet is taken from its file once (:func:`legacy`).
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
import zlib
from pathlib import Path

#: The register's meta: the loose files were swept in and put aside
#: (v1.0.219: the readings, K.1's finishes, the lyrics; v1.0.220,
#: :data:`SWEPT_2`: K.6's readers, K.1's judgements, C.8's discs, the
#: languages of the CDs).
SWEPT = "m6_swept"
SWEPT_2 = "m6_swept_2"

_LOCAL = threading.local()
_STATE: dict = {}


def db_path() -> Path:
    from . import case_rules, song_db

    return Path(_STATE.get("path") or
                song_db.path_of(case_rules.PROGRAM_CONFIG))


def use(path: Path | None) -> None:
    """The register at ``path`` from now on (``None``: the program's) -
    for the tests, and a fresh look at :data:`SWEPT`."""
    _STATE.clear()
    if path is not None:
        _STATE["path"] = str(path)
    old = getattr(_LOCAL, "db", None)
    if old is not None:
        try:
            old[1].close()
        except sqlite3.Error:
            pass
    _LOCAL.db = None


def here() -> bool:
    """Whether this computer has the register (the program's computer)."""
    return db_path().exists()


def connect():
    """This thread's connection to the register; ``None`` without one."""
    path = db_path()
    held = getattr(_LOCAL, "db", None)
    if held is not None and held[0] == str(path):
        return held[1]
    if not path.exists():
        return None
    from . import library

    db = library.connect(path)
    _LOCAL.db = (str(path), db)
    return db


def legacy(meta: str = SWEPT) -> bool:
    """Whether the loose files of before may still hold what the register
    has not (until M.6 swept them in: ``meta``)."""
    if meta not in _STATE:
        from . import song_db

        db = connect()
        _STATE[meta] = bool(db is not None and song_db.meta(db, meta))
    return not _STATE[meta]


def swept(meta: str = SWEPT) -> None:
    _STATE[meta] = True


def kept(place: str, name: str, old: Path, meta: str = SWEPT_2):
    """What is kept of ``name`` at ``place`` - until M.6 swept ``meta``
    in, from its file of before ``old`` once (then into the register)."""
    found = get(place, name)
    if found is not None or not legacy(meta) or known(place, name):
        return found
    try:
        found = json.loads(Path(old).read_text(encoding="utf-8"))
        put(place, name, found, "file", at=Path(old).stat().st_mtime)
    except (OSError, ValueError):
        return None
    return found


def keep(place: str, name: str, data, old: Path, source: str = "") -> None:
    """Kept in the register; a computer without it keeps the file ``old``
    as before."""
    if put(place, name, data, source):
        return
    old = Path(old)
    old.parent.mkdir(parents=True, exist_ok=True)
    spare = old.with_suffix(".tmp")
    spare.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    spare.replace(old)


def pack(data) -> bytes:
    if not isinstance(data, (bytes, str)):
        data = json.dumps(data, ensure_ascii=False)
    if isinstance(data, str):
        data = data.encode("utf-8")
    return zlib.compress(data, 6)


def unpack(blob):
    if not blob:
        return None
    try:
        return json.loads(zlib.decompress(blob).decode("utf-8"))
    except (zlib.error, ValueError, UnicodeDecodeError):
        return None


# ---------------------------------------------------------------------------
# reading
# ---------------------------------------------------------------------------

def get(place: str, name: str):
    """What was read of ``name`` at ``place`` (``None``: nothing)."""
    db = connect()
    if db is None:
        return None
    row = db.execute("SELECT data FROM reading WHERE place=? AND name=?",
                     (place, name)).fetchone()
    return unpack(row[0]) if row and row[0] is not None else None


def known(place: str, name: str) -> bool:
    """Whether the register knows of a reading there - also one gone (it
    keeps a mark of it until M.6's sweep, so its file of before does not
    come back)."""
    db = connect()
    if db is None:
        return False
    return db.execute("SELECT 1 FROM reading WHERE place=? AND name=?",
                      (place, name)).fetchone() is not None


def head(place: str, name: str):
    """``(size, mtime, reader, lines)`` of a reading without opening it
    (``None``: none kept)."""
    db = connect()
    if db is None:
        return None
    row = db.execute("SELECT size, mtime, reader, lines FROM reading WHERE "
                     "place=? AND name=? AND data IS NOT NULL",
                     (place, name)).fetchone()
    return tuple(row) if row else None


def put(place: str, name: str, data, source: str = "", size=None,
        mtime=None, reader: str = "", lines=None, at=None) -> bool:
    """Kept (over what was); whether there is a register to keep it in."""
    db = connect()
    if db is None:
        return False
    with db:
        # (v1.0.220: what else the row has - its language - stays)
        db.execute(
            "INSERT INTO reading (place, name, data, source, at, size, "
            "mtime, reader, lines) VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT "
            "(place, name) DO UPDATE SET data=excluded.data, "
            "source=excluded.source, at=excluded.at, size=excluded.size, "
            "mtime=excluded.mtime, reader=excluded.reader, "
            "lines=excluded.lines",
            (place, name, pack(data), source, at or time.time(), size,
             mtime, reader, lines))
    return True


def names(place: str) -> set[str]:
    db = connect()
    if db is None:
        return set()
    return {row[0] for row in db.execute(
        "SELECT name FROM reading WHERE place=? AND data IS NOT NULL",
        (place,))}


def move(place: str, name: str, to_place: str, to_name: str) -> bool:
    """A reading under another place and name (a disc moved or renamed)."""
    db = connect()
    if db is None:
        return False
    with db:
        db.execute("DELETE FROM reading WHERE place=? AND name=? AND NOT "
                   "(place=? AND name=?)", (to_place, to_name, place, name))
        done = db.execute("UPDATE reading SET place=?, name=? WHERE place=? "
                          "AND name=?", (to_place, to_name, place,
                                         name)).rowcount
        if done and (place, name) != (to_place, to_name):
            _gone(db, place, name)
    return bool(done)


def _gone(db, place: str, name: str) -> None:
    db.execute("INSERT INTO reading (place, name, data, source, at) VALUES "
               "(?, ?, NULL, 'gone', ?) ON CONFLICT (place, name) DO UPDATE "
               "SET data=NULL, source='gone', at=excluded.at",
               (place, name, time.time()))


def languages(place: str) -> dict[str, str]:
    """v1.0.220: the language of every disc of ``place`` that has one."""
    db = connect()
    if db is None:
        return {}
    return {row[0]: row[1] for row in db.execute(
        "SELECT name, language FROM reading WHERE place=? AND language "
        "!= ''", (place,))}


def set_languages(place: str, spoken: dict[str, str]) -> bool:
    """v1.0.220: the languages of discs of ``place`` (with the reading of
    each disc; a disc without a reading yet gets a row of its own)."""
    db = connect()
    if db is None:
        return False
    with db:
        db.executemany(
            "INSERT INTO reading (place, name, data, source, at, language) "
            "VALUES (?, ?, NULL, 'language', ?, ?) ON CONFLICT (place, name) "
            "DO UPDATE SET language=excluded.language",
            [(place, str(name), time.time(), str(code))
             for name, code in spoken.items()])
    return True


def remove(place: str, name: str) -> None:
    db = connect()
    if db is None:
        return
    with db:
        _gone(db, place, name)


def event(path: str, what: str, detail: str = "") -> None:
    """What happened to a file, in the register (when it is here)."""
    db = connect()
    if db is None:
        return
    from . import library

    with db:
        library.event(db, str(path), what, detail)


# ---------------------------------------------------------------------------
# lyrics (:mod:`modules.lyrics_fetch`: a song's kept files by their name)
# ---------------------------------------------------------------------------

def _text(blob) -> str | None:
    if blob is None:
        return None
    try:
        return zlib.decompress(blob).decode("utf-8")
    except (zlib.error, UnicodeDecodeError):
        return None


def lyrics_get(cache_key: str, source: str) -> str | None:
    db = connect()
    if db is None:
        return None
    row = db.execute("SELECT data FROM lyrics WHERE cache_key=? AND "
                     "source=?", (cache_key, source)).fetchone()
    return _text(row[0]) if row else None


def lyrics_sources(cache_key: str) -> list[str]:
    db = connect()
    if db is None:
        return []
    return [row[0] for row in db.execute(
        "SELECT source FROM lyrics WHERE cache_key=? ORDER BY source",
        (cache_key,))]


def lyrics_put(cache_key: str, source: str, text: str, song_key: str = "",
               chosen: bool = False, at=None) -> bool:
    db = connect()
    if db is None:
        return False
    with db:
        db.execute(
            "INSERT OR REPLACE INTO lyrics (cache_key, source, song_key, "
            "data, fetched_at, chosen) VALUES (?,?,?,?,?,?)",
            (cache_key, source, song_key, pack(text), at or time.time(),
             int(chosen)))
        if song_key:
            db.execute("UPDATE lyrics SET song_key=? WHERE cache_key=?",
                       (song_key, cache_key))
    return True


def lyrics_remove(cache_key: str, source: str) -> None:
    db = connect()
    if db is None:
        return
    with db:
        db.execute("DELETE FROM lyrics WHERE cache_key=? AND source=?",
                   (cache_key, source))
