"""v1.0.215: the library of every song we have - in the register.

The owner, 3 December: "We gaan ook een knappe lijst/database maken van
alle liedjes die we hebben. Ook later voor renderen en voor de (nog te
bouwen) speler. Waar staan de bestanden. Classificatie: 100%, cdg,
karafun, overig-karaoke-video, best-effort vanaf losse mp3 ... 100% en cdg
kunnen met custom achtergrond. Verder taal (nederlandse artiest, maar
engels lied, geld als Nederlands)", "zorg dat de bibliotheek en database
zijn gekoppeld, zodat alle informatie direct door gaat. En niet dubbel
ergens staat" and "Dat als er nieuwe komen, dat alles meteen wordt
verwerkt ... aanpassingen (bijvoorbeeld door verschuiving naar 100%) en
alle andere wijzigingen moeten goed (door het programma) worden
doorgevoerd".

**One place**: the register (:mod:`modules.song_db`, ``kt_songs.db``),
since v1.0.218 (the owner: "Voeg alle bestanden samen in de database en
maak de juiste koppelingen") in these tables:

* ``artist`` - once, with ``dutch`` (most of his known songs Dutch: the
  others too, :func:`settle`);
* ``song`` - a song once: its artist, title, language (and where that
  came from: ``disc`` - the register, ``artist`` - the rule), best kind;
* ``file`` - every file that plays it, a row each: its kind
  (:data:`KINDS`, best first: ``100``, ``cdg``, ``karafun``, ``video``,
  ``mp3``), whether it takes a background of our own (100 and cdg), its
  sound and timing beside it, ``double_of`` (the same kind and size as
  another file of the song), ``status`` (``present`` / ``gone``);
* ``reading`` - what was read of a file (the JSON, packed), by place and
  the file's name - the same name as its row in ``discs`` (complete,
  reason, reader, version: there, not twice);
* ``lyrics`` - the lyrics of a song per source (packed); ``link`` - a
  song tied to something else (a project); ``event`` - what happened
  to a file (in, gone, another kind, moved to 100 %), with the version.

**Kept up to date by the program**: every place that makes, moves or puts
aside a file of a song tells it at once (:func:`touch`: the paths looked
at again - there: in, gone: out); at every start the folders on the
storage are compared with it by the computer of the storage (task
``lib_listing``, only what is new, changed or gone is looked at:
:func:`sync`), for what changed outside the program. On the board as
:data:`CODE`. What was kept in files before comes in once with M.6
(:mod:`modules.db_import`).

Loose mp3s (carnival, USDB, the songs with priority; v1.0.328) are the
kind ``mp3``: a song of which only that is there has no karaoke version
(:data:`KARAOKE`). What was heard in them is a ``reading`` too
(:mod:`modules.heard_store`).
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import unicodedata
from pathlib import Path, PureWindowsPath
from typing import Sequence

from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.5"
#: The kinds, best first; those with a background of our own.
KINDS = ("100", "cdg", "karafun", "video", "mp3")
OWN_BACKGROUND = ("100", "cdg")
#: The folders under the media on the storage and what they hold.
READ_CD, READ_KF = "karaokecd_read", "karafun_read"
#: v1.0.272 (the owner, 14 December: mp3s in the overviews only at 90 % or
#: better): the carnival songs C.19 heard for 90 % or more, with their
#: timing (``<name>.timing.json``).
READ_MP3 = "carnaval_read"
VIDEOS, CDS, KARAFUN, COLLECTION = ("karaokevideo", "karaokecd", "karafun",
                                    "cd_collectie")
#: v1.0.328 (the owner, 25 December: the music files belong in the
#: database, with the rest): the folders of loose songs - carnival (and
#: what K.14 fetched per year), USDB (K.15), the songs with priority (K.16).
MP3_FOLDERS = re.compile(r"(?i)^(?:carnaval_mp3|carnaval_20\d\d|usdb|"
                         r"voorrang)$")
#: In SQL on ``file``: the song has a karaoke version (100 %, a disc, a
#: video, or a carnival song heard well), not only a loose mp3.
KARAOKE = f"(kind != 'mp3' OR place = '{READ_MP3}')"
VIDEO_SUFFIXES = (".mp4", ".mkv", ".avi", ".webm", ".mov", ".m4v")
SOUND_SUFFIXES = (".mp3", ".m4a", ".ogg", ".flac", ".opus", ".wav")
SKIP = ("_to_delete", "_backup")
#: What is put aside, never deleted (:func:`aside_of`), and the folder of
#: the songs on the storage.
ASIDE = "_to_delete"
MEDIA = "kt_media"
#: v1.0.218: the library is the register itself - no list beside it.

#: v1.0.218 (the owner, 3 December: everything in the database, with the
#: right ties between it): one artist, his songs, their files; what was read of
#: a file (``reading``, beside the register ``discs`` by the file's name),
#: the lyrics of a song, its links and what happened to its files.
_SCHEMA = """
CREATE TABLE IF NOT EXISTS artist (
    key TEXT PRIMARY KEY, name TEXT, dutch INTEGER DEFAULT 0,
    updated REAL);
CREATE TABLE IF NOT EXISTS song (
    key TEXT PRIMARY KEY, artist_key TEXT, title TEXT,
    language TEXT DEFAULT '', language_from TEXT DEFAULT '',
    best TEXT DEFAULT '', updated REAL);
CREATE INDEX IF NOT EXISTS song_artist ON song (artist_key);
CREATE TABLE IF NOT EXISTS file (
    path TEXT PRIMARY KEY, song_key TEXT NOT NULL,
    name TEXT COLLATE NOCASE, place TEXT, kind TEXT NOT NULL,
    size INTEGER, mtime REAL, status TEXT DEFAULT 'present',
    background INTEGER DEFAULT 0, sound TEXT DEFAULT '',
    timing TEXT DEFAULT '', double_of TEXT DEFAULT '', updated REAL);
CREATE INDEX IF NOT EXISTS file_song ON file (song_key);
CREATE INDEX IF NOT EXISTS file_name ON file (name COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS reading (
    place TEXT NOT NULL, name TEXT NOT NULL COLLATE NOCASE,
    data BLOB, source TEXT DEFAULT '', at REAL,
    size INTEGER, mtime REAL, reader TEXT DEFAULT '', lines INTEGER,
    language TEXT DEFAULT '', PRIMARY KEY (place, name));
CREATE INDEX IF NOT EXISTS reading_name ON reading (name COLLATE NOCASE);
CREATE TABLE IF NOT EXISTS lyrics (
    cache_key TEXT NOT NULL, source TEXT NOT NULL,
    song_key TEXT DEFAULT '', data BLOB, fetched_at REAL,
    chosen INTEGER DEFAULT 0, PRIMARY KEY (cache_key, source));
CREATE INDEX IF NOT EXISTS lyrics_song ON lyrics (song_key);
CREATE TABLE IF NOT EXISTS link (
    song_key TEXT NOT NULL, kind TEXT NOT NULL, target TEXT NOT NULL,
    note TEXT DEFAULT '', PRIMARY KEY (song_key, kind, target));
CREATE TABLE IF NOT EXISTS event (
    id INTEGER PRIMARY KEY AUTOINCREMENT, path TEXT, what TEXT, at REAL,
    version TEXT DEFAULT '', detail TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS event_path ON event (path);
CREATE INDEX IF NOT EXISTS discs_name ON discs (name COLLATE NOCASE);
"""
_LOCK = threading.Lock()


def connect(path: Path):
    from . import song_db

    db = song_db.connect(path)
    # v1.0.219: the lyrics by the name of the song in the cache (as the
    # sites were asked), tied to the song - the table of v1.0.218 anew
    lyrics = {row[1] for row in db.execute("PRAGMA table_info(lyrics)")}
    if lyrics and "cache_key" not in lyrics:
        db.execute("DROP TABLE lyrics")
        db.commit()
    db.executescript(_SCHEMA)
    have = {row[1] for row in db.execute("PRAGMA table_info(reading)")}
    for column, kind in _READING_ADDED:
        if column not in have:
            db.execute(f"ALTER TABLE reading ADD COLUMN {column} {kind}")
    # v1.0.334: where a file that is gone went
    if "moved_to" not in {row[1] for row in db.execute(
            "PRAGMA table_info(file)")}:
        db.execute("ALTER TABLE file ADD COLUMN moved_to TEXT DEFAULT ''")
    _from_before(db)
    return db


#: v1.0.219: what says a reading is still of its disc, without opening it
#: (:mod:`modules.song_store`).
_READING_ADDED = (("size", "INTEGER"), ("mtime", "REAL"),
                  ("reader", "TEXT DEFAULT ''"), ("lines", "INTEGER"),
                  # v1.0.220: the language of the disc (languages.json)
                  ("language", "TEXT DEFAULT ''"))


def _from_before(db) -> None:
    """v1.0.218: the tables of v1.0.215 (``songs``, ``versions``) into the
    new ones, once, without looking at the files again; then gone."""
    have = {row[0] for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    if "versions" not in have:
        return
    with db:
        for row in db.execute("SELECT path, song, kind, size, mtime, "
                              "background, sound, timing, updated FROM "
                              "versions").fetchall():
            path = row[0]
            db.execute(
                "INSERT OR IGNORE INTO file (path, song_key, name, place, "
                "kind, size, mtime, background, sound, timing, updated) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (path, row[1], _parts(path)[-1], place_of(path), *row[2:]))
        if "songs" in have:
            for key, artist, title, best, updated in db.execute(
                    "SELECT key, artist, title, best, updated FROM songs"
                    ).fetchall():
                _artist(db, artist, updated)
                db.execute("INSERT OR IGNORE INTO song (key, artist_key, "
                           "title, best, updated) VALUES (?,?,?,?,?)",
                           (key, artist_norm(artist), title, best, updated))
            db.execute("DROP TABLE songs")
        db.execute("DROP TABLE versions")
    settle(db)
    db.commit()


def _artist(db, name: str, now: float) -> str:
    key = artist_norm(name)
    db.execute("INSERT OR IGNORE INTO artist (key, name, updated) VALUES "
               "(?,?,?)", (key, in_order(name), now))
    return key


def place_of(path) -> str:
    """The folder a file lies in (its name)."""
    parts = _parts(path)
    return parts[-2] if len(parts) > 1 else ""


def event(db, path: str, what: str, detail: str = "") -> None:
    from . import __version__

    db.execute("INSERT INTO event (path, what, at, version, detail) VALUES "
               "(?,?,?,?,?)", (path, what, time.time(), __version__,
                               detail))


# ---------------------------------------------------------------------------
# What a file is
# ---------------------------------------------------------------------------

def _parts(path) -> list[str]:
    text = str(path)
    return [part for part in (PureWindowsPath(text).parts if "\\" in text
                              else Path(text).parts)]


def kind_of(path) -> str | None:
    """The kind of the main file of a version (``None``: not one)."""
    parts = [part.lower() for part in _parts(path)]
    if not parts or any(skip in parts for skip in SKIP):
        return None
    name = parts[-1]
    folders = parts[:-1]
    suffix = os.path.splitext(name)[1]
    if READ_CD in folders:
        return "100" if suffix == ".cdg" else None
    if READ_KF in folders:
        return "100" if name.endswith(".timing.json") else None
    if READ_MP3 in folders:
        return "mp3" if name.endswith(".timing.json") else None
    if suffix == ".mp3" and folders and MP3_FOLDERS.match(folders[-1]):
        return "mp3"
    if suffix == ".cdg" and (CDS in folders or COLLECTION in folders):
        return "cdg"
    if suffix in VIDEO_SUFFIXES and VIDEOS in folders:
        return "karafun" if KARAFUN in folders else "video"
    return None


_BRACKETS = re.compile(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}")
_CODE = re.compile(r"^[A-Za-z]{0,5}\d[\w.-]*$")
_TWIN = re.compile(r"\s*\(\d+\)$")


def stem_of(path) -> str:
    name = _parts(path)[-1]
    if name.endswith(".timing.json"):
        return name[:-len(".timing.json")]
    return os.path.splitext(name)[0]


def names_of(path) -> tuple[str, str]:
    """Artist and title from the name of the file."""
    from .filesystem import without_pictures

    stem = without_pictures(_TWIN.sub("", stem_of(path)))
    pieces = [piece.strip() for piece in stem.split(" - ") if piece.strip()]
    if len(pieces) > 2 and _CODE.match(pieces[0]):
        pieces = pieces[1:]                  # a disc number in front
    if len(pieces) < 2:
        return "", _BRACKETS.sub("", stem).strip()
    artist = _BRACKETS.sub("", pieces[0]).strip()
    title = _BRACKETS.sub("", " - ".join(pieces[1:])).strip()
    return artist, title


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "")).encode(
        "ascii", "ignore").decode("ascii").lower()
    text = re.sub(r"[^a-z0-9 ]+", " ", text.replace("&", " and "))
    words = text.split()
    if len(words) > 1 and words[-1] == "the":      # "Beatles, The"
        words = ["the"] + words[:-1]
    return " ".join(words)


#: v1.0.235 (the owner, 7 December: names turned round, "Gayner,
#: Gloria"): "Surname, First name" and "Band, The" in the right
#: order - not a name of more people ("Earth, Wind & Fire", "Peter, Paul
#: and Mary").
_LIST_WORDS = re.compile(r"(?i)(?:&|\band\b|\ben\b|\by\b|\bund\b|\bet\b|,.*,)")


def in_order(name: str) -> str:
    """``"Gaynor, Gloria"`` -> ``"Gloria Gaynor"``; ``"Beatles, The"`` ->
    ``"The Beatles"``; anything else as it is."""
    text = " ".join(str(name or "").split())
    if text.count(",") != 1 or _LIST_WORDS.search(text):
        return text
    last, first = (part.strip() for part in text.split(","))
    if not last or not first or len(first.split()) > 2 or \
            len(last.split()) > 4:
        return text
    return f"{first} {last}"


#: v1.0.235: other names of an artist (``config\artiest_aliassen.txt``,
#: "name = the name"; lines the program found itself are marked).
ALIASES = "artiest_aliassen.txt"
_ALIASES: dict = {}


def _read_aliases(config_dir) -> dict[str, str]:
    path = Path(config_dir) / ALIASES
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return {}
    found = {}
    for line in text.splitlines():
        line = line.split("#", 1)[0]
        if "=" in line:
            other, real = (part.strip() for part in line.split("=", 1))
            if other and real and artist_norm(other, {}) != \
                    artist_norm(real, {}):
                found[artist_norm(other, {})] = artist_norm(real, {})
    return found


#: v1.0.241 (the owner, 7 December: "Ik zie nog Elvis en Elivs Presley"):
#: misspellings looked over (``config\artiest_tikfouten_nagekeken.txt``,
#: "ja | name = the name" one artist, "nee | name = name" two artists that
#: are never put together - also where an alias says so).
TYPOS_REVIEWED = "artiest_tikfouten_nagekeken.txt"


def _read_typos(config_dir) -> tuple[dict[str, str], set]:
    """``({key: key it is}, {frozenset of two keys never one})``."""
    try:
        text = (Path(config_dir) / TYPOS_REVIEWED).read_text(
            encoding="utf-8-sig")
    except OSError:
        return {}, set()
    same, differ = {}, set()
    for line in text.splitlines():
        line = line.split("#", 1)[0]
        what, sep, pair = line.partition("|")
        if not sep or "=" not in pair:
            continue
        other, real = (artist_norm(part.strip(), {}) for part in
                       pair.split("=", 1))
        if not other or not real or other == real:
            continue
        if what.strip().lower() in ("ja", "yes"):
            same[other] = real
        elif what.strip().lower() in ("nee", "no"):
            differ.add(frozenset((other, real)))
    return same, differ


def _stamp(config_dir) -> tuple:
    found = []
    for name in (ALIASES, TYPOS_REVIEWED):
        try:
            found.append((Path(config_dir) / name).stat().st_mtime)
        except OSError:
            found.append(None)
    return tuple(found)


def load_aliases(config_dir) -> dict[str, str]:
    """``{key: key it is}``, read once per change of the files: the aliases
    and the misspellings looked over (v1.0.241), without what was looked
    over as two artists, followed to the end ("a" = "b", "b" = "c")."""
    stamp = _stamp(config_dir)
    if stamp == (None, None):
        _ALIASES.clear()
        return {}
    if _ALIASES.get("_at") == stamp:
        return _ALIASES["map"]
    found = _read_aliases(config_dir)
    same, differ = _read_typos(config_dir)
    found.update(same)
    found = {other: real for other, real in found.items()
             if frozenset((other, real)) not in differ}
    for other in list(found):
        real, seen = found[other], {other}
        while real in found and real not in seen:
            seen.add(real)
            real = found[real]
        found[other] = real
    _ALIASES.clear()
    _ALIASES.update({"_at": stamp, "map": found, "differ": differ})
    return found


def never_one(config_dir) -> set:
    """The pairs of artist keys looked over as two artists."""
    load_aliases(config_dir)
    return _ALIASES.get("differ") or set()


def artist_norm(name: str, aliases: dict | None = None) -> str:
    """The key of an artist: in order, without "The" in front (v1.0.235:
    "Beatles" and "The Beatles" are one), through the aliases."""
    key = norm(in_order(name))
    if key.startswith("the ") and len(key) > 4:
        key = key[4:]
    if aliases is None:
        from .case_rules import PROGRAM_CONFIG

        aliases = load_aliases(PROGRAM_CONFIG)
    return aliases.get(key, key)


#: v1.0.337 (the owner, 26 December, saw many "Cats": the band and the
#: musical were one artist): two under one name, told apart by the title. ``config\\artiest_splitsen.txt``: "Cats | Memory;
#: Mister Mistoffelees = Cats (musical)"; a line "Cats | * = The Cats"
#: only gives the others their name.
SPLIT = "artiest_splitsen.txt"
_SPLIT: dict = {}


def splits(config_dir) -> dict:
    """``{"titles": {artist key: {title: name}}, "names": {artist key:
    name}}``, read once per change of the file."""
    path = Path(config_dir) / SPLIT
    try:
        stamp = path.stat().st_mtime
        if _SPLIT.get("_at") == (str(path), stamp):
            return _SPLIT["map"]
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return {"titles": {}, "names": {}}
    found: dict = {"titles": {}, "names": {}}
    for line in text.splitlines():
        line = line.split("#", 1)[0]
        left, sep, name = line.rpartition("=")
        artist, bar, titles = left.partition("|")
        name = " ".join(name.split())
        if not sep or not bar or not name:
            continue
        key = artist_norm(artist.strip())
        if titles.strip() == "*":
            found["names"][key] = name
        else:
            found["names"][artist_norm(name)] = name
            found["titles"].setdefault(key, {}).update(
                {norm(title): name for title in titles.split(";")
                 if norm(title)})
    _SPLIT.clear()
    _SPLIT.update({"_at": (str(path), stamp), "map": found})
    return found


def split_name(artist_key: str, title: str) -> str:
    """The name of who sings ``title`` when two share this one, or ``""``."""
    return splits(_config_dir())["titles"].get(artist_key, {}).get(
        norm(title), "")


def key_of(artist: str, title: str) -> str:
    key = artist_norm(artist)
    return f"{artist_norm(split_name(key, title) or key)} - {norm(title)}"


def beside(path, names: set[str]) -> tuple[str, str]:
    """The sound and timing that belong to a main file (from ``names``:
    the files of its folder)."""
    stem = stem_of(path)
    folder = str(path)[:len(str(path)) - len(_parts(path)[-1])]
    sound = next((folder + stem + suffix for suffix in SOUND_SUFFIXES
                  if stem + suffix in names), "")
    timing = next((folder + stem + end for end in (
        ".timing.json", ".usdb.json") if stem + end in names), "")
    return sound, timing


# ---------------------------------------------------------------------------
# The listing (a task for the computer of the storage)
# ---------------------------------------------------------------------------

def lib_listing(media: str) -> dict:
    """Every main file of a song under ``media`` with its size and time,
    and the sound and timing beside it: ``{"files": [[path, size, mtime,
    sound, timing], ...]}``."""
    from . import test_board

    out = []
    for number, (top, dirs, files) in enumerate(os.walk(media), 1):
        dirs[:] = [d for d in dirs if d.lower() not in SKIP]
        names = set(files)
        for name in files:
            path = os.path.join(top, name)
            if kind_of(path) is None:
                continue
            try:
                info = os.stat(path)
            except OSError:
                continue
            sound, timing = beside(path, names)
            out.append([path, info.st_size, round(info.st_mtime, 1), sound,
                        timing])
        if number % 200 == 0:
            test_board.running(CODE, done=len(out), phase=t("m5_listing"))
    return {"files": out}


# ---------------------------------------------------------------------------
# The register
# ---------------------------------------------------------------------------

def _config_dir() -> Path:
    from .case_rules import PROGRAM_CONFIG

    return PROGRAM_CONFIG


_TITLES: dict = {}


def cleaned_titles(config_dir) -> dict:
    """v1.0.243: ``{song key: its clean title}`` C.16 found (read once per
    change of the file)."""
    path = Path(config_dir) / "titles_cleaned.json"
    try:
        stamp = path.stat().st_mtime
    except OSError:
        return {}
    if _TITLES.get("_at") != stamp:
        try:
            found = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            found = {}
        _TITLES.clear()
        _TITLES.update({"_at": stamp, "map": found if isinstance(
            found, dict) else {}})
    return _TITLES["map"]


#: v1.0.365: ``{key of a spelling: [artist, title]}`` of the songs whose
#: real name C.24 found (:mod:`modules.song_names`).
REAL_NAMES = "echte_namen_gegeven.json"
_REAL: dict = {}


def real_names(config_dir) -> dict:
    path = Path(config_dir) / REAL_NAMES
    try:
        stamp = (str(path), path.stat().st_mtime)
        if _REAL.get("_at") != stamp:
            found = json.loads(path.read_text(encoding="utf-8"))
            _REAL.clear()
            _REAL.update({"_at": stamp, "map": found if isinstance(
                found, dict) else {}})
        return _REAL["map"]
    except (OSError, ValueError):
        return {}


def put(db, rows: list[list]) -> set:
    """Files ``[path, size, mtime, sound, timing]`` in; the songs
    touched. What is new or changed of kind is an event."""
    touched = set()
    now = time.time()
    for path, size, mtime, sound, timing in rows:
        kind = kind_of(path)
        if kind is None:
            continue
        # v1.0.337: a karaoke video that is not KaraFun's, read completely
        # (V.1): its timing stands beside it
        if kind == "video" and timing:
            kind = "100"
        artist, title = names_of(path)
        if not title:
            continue
        key = key_of(artist, title)
        # v1.0.243: a title C.16 cleaned
        clean = cleaned_titles(_config_dir()).get(key)
        if clean and clean != title:
            title = clean
            key = key_of(artist, title)
        # v1.0.365: a spelling of a song that has its real name (C.24)
        real_name = real_names(_config_dir()).get(key)
        if real_name:
            artist, title = real_name
            key = key_of(artist, title)
        # v1.0.239: an orchestra version, and a name looked over as turned
        band = band_key(key)
        if band:
            artist, title = title, f"{band[1].title()} (orkestband)"
            key = band[0]
        elif key in reviewed(_config_dir()).get("turn", ()):
            artist, title = title, artist
            key = key_of(artist, title)
        # v1.0.241: a new artist a letter or two from a big one is that one
        artist_key = key.partition(" - ")[0]
        if artist and not db.execute("SELECT 1 FROM artist WHERE key=?",
                                     (artist_key,)).fetchone():
            real = typo_in(db, artist_key)
            if real:
                artist = (db.execute("SELECT name FROM artist WHERE key=?",
                                     (real,)).fetchone() or [real])[0]
                key = f"{real} - {key.partition(' - ')[2]}"
        if artist and turned_round(db, key, key_of(title, artist)):
            # v1.0.237: "Title - Artist" - the song is known the right way
            artist, title = title, artist
            key = key_of(artist, title)
        # v1.0.337: two under one name
        artist = split_name(artist_norm(artist), title) or artist
        old = db.execute("SELECT song_key, kind, status FROM file WHERE "
                         "path=?", (path,)).fetchone()
        if old is None or old[2] != "present":
            event(db, path, "in", kind)
        elif old[1] != kind:
            event(db, path, "kind", f"{old[1]} > {kind}")
        if old and old[0] != key:
            touched.add(old[0])
        db.execute(
            "INSERT OR REPLACE INTO file (path, song_key, name, place, "
            "kind, size, mtime, status, background, sound, timing, "
            "updated) VALUES (?,?,?,?,?,?,?,'present',?,?,?,?)",
            (path, key, _parts(path)[-1], place_of(path), kind, size,
             mtime, int(kind in OWN_BACKGROUND), sound or "", timing or "",
             now))
        artist_key = _artist(db, artist, now)
        db.execute("INSERT OR IGNORE INTO song (key, artist_key, title, "
                   "updated) VALUES (?,?,?,?)", (key, artist_key, title,
                                                  now))
        touched.add(key)
    return touched


def drop(db, paths) -> set:
    """Files gone (kept as gone, with an event); the songs touched."""
    touched = set()
    for path in paths:
        row = db.execute("SELECT song_key FROM file WHERE path=? AND "
                         "status='present'", (path,)).fetchone()
        if row:
            touched.add(row[0])
            db.execute("UPDATE file SET status='gone', updated=? WHERE "
                       "path=?", (time.time(), path))
            event(db, path, "gone")
    return touched


def settle(db, keys=None) -> None:
    """The songs of ``keys`` (all: ``None``) after their files changed:
    gone without files, their best kind, the doubles among their files,
    their language - the language the register (``discs``) has for most
    of their files, and Dutch for the songs of a Dutch artist of which
    nothing says it."""
    if keys is None:
        keys = [row[0] for row in db.execute("SELECT key FROM song")]
    order = {kind: number for number, kind in enumerate(KINDS)}
    now = time.time()
    for key in keys:
        rows = db.execute(
            # v1.0.220: the language of the register (discs), else that
            # the reading of the disc has (the CDs of karaokecd)
            "SELECT f.path, f.kind, f.size, COALESCE(NULLIF(d.language, "
            "''), (SELECT r.language FROM reading r WHERE r.name = f.name "
            "COLLATE NOCASE AND r.language != '' LIMIT 1)) FROM file f LEFT "
            "JOIN discs d ON d.name = f.name COLLATE NOCASE WHERE "
            "f.song_key=? AND f.status='present' ORDER BY f.path",
            (key,)).fetchall()
        if not rows:
            db.execute("DELETE FROM song WHERE key=?", (key,))
            continue
        best = min((row[1] for row in rows), key=lambda k: order.get(k, 99))
        first: dict = {}
        for path, kind, size, _language in rows:
            twin = first.setdefault((kind, size), path)
            db.execute("UPDATE file SET double_of=? WHERE path=?",
                       ("" if twin == path else twin, path))
        spoken = [row[3] for row in rows if row[3]]
        language = max(set(spoken), key=spoken.count) if spoken else ""
        if language:
            db.execute("UPDATE song SET best=?, language=?, language_from="
                       "'disc', updated=? WHERE key=?",
                       (best, language, now, key))
        else:
            # v1.0.229: a language found in its text (M.8) stays; one
            # that was unsure is tried again (its files changed)
            # v1.0.243: and one the language model gave (C.16)
            db.execute("UPDATE song SET best=?, updated=?, language=CASE "
                       "WHEN language_from IN ('text', 'llm') THEN language "
                       "ELSE '' END, language_from=CASE WHEN language_from "
                       "IN ('text', 'llm') THEN language_from ELSE '' END "
                       "WHERE key=?",
                       (best, now, key))
    # a Dutch artist: his songs of which nothing says the language are
    # Dutch. v1.0.337 (26 December: one disc read as Dutch had made 71
    # songs of the Eagles Dutch): most of his songs whose language is
    # known, two at least - and what is known of a song stays
    dutch = {row[0] for row in db.execute(
        "SELECT artist_key FROM song WHERE language != '' AND "
        "language_from IN ('disc', 'text', 'llm') GROUP BY artist_key "
        "HAVING SUM(language IN ('nl', 'Dutch', 'dutch')) >= 2 AND "
        "2 * SUM(language IN ('nl', 'Dutch', 'dutch')) > COUNT(*)")}
    db.execute("UPDATE artist SET dutch=0 WHERE dutch=1")
    db.execute("UPDATE song SET language='', language_from='' WHERE "
               "language_from='artist'")
    for artist in dutch:
        if not artist:
            continue
        db.execute("UPDATE artist SET dutch=1 WHERE key=?", (artist,))
        db.execute("UPDATE song SET language='nl', language_from='artist' "
                   "WHERE artist_key=? AND language=''",
                   (artist,))
    db.execute("DELETE FROM artist WHERE key NOT IN (SELECT artist_key "
               "FROM song)")


# ---------------------------------------------------------------------------
# v1.0.235: M.10 - one artist under one name
# ---------------------------------------------------------------------------

MERGE_CODE = "M.10"
MERGE_RULES = 6
MERGE_STATE = "artists_merged.json"
#: An artist this much smaller than one a letter or two from it is a
#: misspelling of it.
TYPO_RATIO = 5
TYPO_BIG = 20
#: v1.0.241 ("Elivs Presley": 110 songs, "Elvis Presley": 504 - not 5
#: times): from this much smaller it is listed to be looked over
#: (``nakijken\namen\typos_new.txt``); what is looked over is in
#: :data:`TYPOS_REVIEWED`.
TYPO_MAYBE = 2
TYPO_MAYBE_BIG = 5


def rekey(db, aliases: dict | None = None) -> dict:
    """Every song under the key its names give now (in order, without
    "The", the aliases); songs that meet are one song. The counts."""
    artists = dict(db.execute("SELECT key, name FROM artist"))
    moves = {}
    for key, artist_key in db.execute("SELECT key, artist_key FROM song"):
        title = key.split(" - ", 1)[1] if " - " in key else key
        name = artists.get(artist_key) or artist_key
        new_artist = artist_norm(name, aliases)
        # v1.0.337: two under one name
        other = split_name(new_artist, title)
        if other:
            name, new_artist = other, artist_norm(other, aliases)
        new = f"{new_artist} - {title}"
        if new != key:
            moves[key] = (new, new_artist, in_order(name))
    merged = 0
    now = time.time()
    with db:
        for old, (new, new_artist, name) in moves.items():
            db.execute("INSERT OR IGNORE INTO artist (key, name, updated) "
                       "VALUES (?,?,?)", (new_artist, name, now))
            there = db.execute("SELECT 1 FROM song WHERE key=?",
                               (new,)).fetchone()
            if there:
                merged += 1
            else:
                db.execute("INSERT INTO song (key, artist_key, title, "
                           "language, language_from, best, updated) SELECT "
                           "?, ?, title, language, language_from, best, ? "
                           "FROM song WHERE key=?",
                           (new, new_artist, now, old))
            db.execute("UPDATE file SET song_key=? WHERE song_key=?",
                       (new, old))
            db.execute("UPDATE lyrics SET song_key=? WHERE song_key=?",
                       (new, old))
            db.execute("INSERT OR IGNORE INTO link (song_key, kind, target, "
                       "note) SELECT ?, kind, target, note FROM link WHERE "
                       "song_key=?", (new, old))
            db.execute("DELETE FROM link WHERE song_key=?", (old,))
            db.execute("DELETE FROM song WHERE key=?", (old,))
        if moves:
            settle(db, sorted({new for new, _a, _n in moves.values()}))
    return {"moved": len(moves), "merged": merged}


#: v1.0.237 (the owner, 7 December: a name is "artist - title", and he
#: saw the two turned round now and then): a "title" that is an
#: artist with this many songs, an "artist" with at most this many.
TURNED_ARTIST = 3
TURNED_TITLE = 2


def turned_round(db, key: str, other: str) -> bool:
    """Is ``key`` ("a - t") the song ``other`` ("t - a") turned round: no
    song of its own, ``t`` an artist with songs, ``a`` hardly one, and
    ``other`` known?"""
    if key == other or db.execute("SELECT 1 FROM song WHERE key=?",
                                  (key,)).fetchone():
        return False
    if not db.execute("SELECT 1 FROM song WHERE key=?", (other,)).fetchone():
        return False
    artist, _sep, title = key.partition(" - ")
    real = other.partition(" - ")[0]
    many = db.execute("SELECT COUNT(*) FROM song WHERE artist_key=?",
                      (real,)).fetchone()[0]
    few = db.execute("SELECT COUNT(*) FROM song WHERE artist_key=?",
                     (artist,)).fetchone()[0]
    return many >= TURNED_ARTIST and few <= TURNED_TITLE


def unturn(db) -> dict:
    """The songs in the register that are another song turned round, into
    that song; the ones only maybe turned (the "title" an artist, but the
    song not known the right way) listed. ``{"turned", "maybe"}``."""
    counts = dict(db.execute("SELECT artist_key, COUNT(*) FROM song GROUP "
                             "BY artist_key"))
    turned, maybe = {}, []
    for key, artist_key in db.execute("SELECT key, artist_key FROM song"
                                      ).fetchall():
        title = key.split(" - ", 1)[1] if " - " in key else ""
        as_artist = title[4:] if title.startswith("the ") else title
        if counts.get(as_artist, 0) < TURNED_ARTIST or \
                counts.get(artist_key, 0) > TURNED_TITLE:
            continue
        other = f"{as_artist} - {artist_key}"
        if db.execute("SELECT 1 FROM song WHERE key=?", (other,)).fetchone():
            turned[key] = other
        else:
            maybe.append(key)
    with db:
        for old, new in turned.items():
            db.execute("UPDATE file SET song_key=? WHERE song_key=?",
                       (new, old))
            db.execute("UPDATE lyrics SET song_key=? WHERE song_key=?",
                       (new, old))
            db.execute("INSERT OR IGNORE INTO link (song_key, kind, target, "
                       "note) SELECT ?, kind, target, note FROM link WHERE "
                       "song_key=?", (new, old))
            db.execute("DELETE FROM link WHERE song_key=?", (old,))
            db.execute("DELETE FROM song WHERE key=?", (old,))
        if turned:
            settle(db, sorted(set(turned.values())))
    return {"turned": len(turned), "maybe": maybe}


#: v1.0.239 (the owner, 7 December: a list is to be looked over and
#: carried out, not only written): the songs maybe turned round, looked
#: over (``config\\omgedraaid.txt``: "omdraaien:
#: key", "blijft: key", "twijfel: key"), carried out.
REVIEWED = "omgedraaid.txt"
_REVIEWED: dict = {}
#: An orchestra version named "Orkestband Title - Artist".
_BAND = "orkestband "


def reviewed(config_dir) -> dict[str, set]:
    """``{"turn": keys, "keep": keys, "doubt": keys}`` of the file (read
    once per change)."""
    path = Path(config_dir) / REVIEWED
    try:
        stamp = path.stat().st_mtime
    except OSError:
        return {"turn": set(), "keep": set(), "doubt": set()}
    if _REVIEWED.get("_at") != stamp:
        found = {"turn": set(), "keep": set(), "doubt": set()}
        words = {"omdraaien": "turn", "turn": "turn", "blijft": "keep",
                 "keep": "keep", "twijfel": "doubt", "doubt": "doubt"}
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            line = line.split("#", 1)[0]
            what, sep, key = line.partition(":")
            if sep and words.get(what.strip().lower()) and key.strip():
                found[words[what.strip().lower()]].add(key.strip())
        _REVIEWED.clear()
        _REVIEWED.update({"_at": stamp, "map": found})
    return _REVIEWED["map"]


def band_key(key: str) -> tuple[str, str] | None:
    """``"orkestband back home - golden earring"`` -> (``"golden earring -
    back home orkestband"``, title ``"back home"``)."""
    artist, sep, title = key.partition(" - ")
    if not sep or not artist.startswith(_BAND) or not title:
        return None
    rest = artist[len(_BAND):].strip()
    return f"{artist_norm(title, {})} - {rest} orkestband", rest


def _move_song(db, old: str, new: str, artist_key: str, artist_name: str,
               title: str, now: float) -> bool:
    """``old`` under ``new`` (merged when it is there); True when merged."""
    db.execute("INSERT OR IGNORE INTO artist (key, name, updated) VALUES "
               "(?,?,?)", (artist_key, artist_name, now))
    there = db.execute("SELECT 1 FROM song WHERE key=?", (new,)).fetchone()
    if not there:
        db.execute("INSERT INTO song (key, artist_key, title, language, "
                   "language_from, best, updated) SELECT ?, ?, ?, language, "
                   "language_from, best, ? FROM song WHERE key=?",
                   (new, artist_key, title, now, old))
    db.execute("UPDATE file SET song_key=? WHERE song_key=?", (new, old))
    db.execute("UPDATE lyrics SET song_key=? WHERE song_key=?", (new, old))
    db.execute("INSERT OR IGNORE INTO link (song_key, kind, target, note) "
               "SELECT ?, kind, target, note FROM link WHERE song_key=?",
               (new, old))
    db.execute("DELETE FROM link WHERE song_key=?", (old,))
    db.execute("DELETE FROM song WHERE key=?", (old,))
    return bool(there)


def carry_out(db, config_dir) -> dict:
    """What was decided in :data:`REVIEWED`, and every orchestra version,
    done in the register. ``{"turned", "bands", "merged"}``."""
    decided = reviewed(config_dir)
    counts = {"turned": 0, "bands": 0, "merged": 0}
    touched = set()
    now = time.time()
    rows = db.execute("SELECT s.key, s.title, a.name FROM song s LEFT JOIN "
                      "artist a ON a.key = s.artist_key").fetchall()
    with db:
        for key, title, artist_name in rows:
            band = band_key(key)
            if band:
                new, rest = band
                new_artist = new.partition(" - ")[0]
                counts["merged"] += _move_song(
                    db, key, new, new_artist, title or new_artist,
                    f"{rest.title()} (orkestband)", now)
                counts["bands"] += 1
                touched.add(new)
            elif key in decided["turn"]:
                artist, _sep, name = key.partition(" - ")
                new_artist = artist_norm(title or name, {})
                new = f"{new_artist} - {artist}"
                counts["merged"] += _move_song(
                    db, key, new, new_artist, title or name,
                    artist_name or artist, now)
                counts["turned"] += 1
                touched.add(new)
        if touched:
            settle(db, sorted(touched))
    return counts


def osa(a: str, b: str, most: int) -> int:
    """Letters apart, two letters swapped counting as one ("Elivs" -
    "Elvis"); above ``most``: ``most + 1``."""
    if abs(len(a) - len(b)) > most:
        return most + 1
    before, row = None, list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        new = [i] + [0] * len(b)
        for j in range(1, len(b) + 1):
            value = min(row[j] + 1, new[j - 1] + 1,
                        row[j - 1] + (a[i - 1] != b[j - 1]))
            if before is not None and i > 1 and j > 1 and \
                    a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                value = min(value, before[j - 2] + 1)
            new[j] = value
        if min(new) > most:
            return most + 1
        before, row = row, new
    return row[-1]


def _most(key: str) -> int:
    return 1 if len(key) < 10 else 2


def typo_of(key: str, count: int, counts: dict, big: list,
            differ: set, ratio: float) -> str:
    """The artist ``key`` (``count`` songs) is a misspelling of: one of
    ``big`` a letter or two from it with ``ratio`` times its songs, not
    looked over as another artist; else ``""``."""
    if len(key) < 6:
        return ""
    for other in big:
        # v1.0.280 (14 December: an artist without a name stopped M.5
        # with "string index out of range")
        if not other or other == key or \
                counts.get(other, 0) < ratio * count or \
                other[0] != key[0] or abs(len(other) - len(key)) > 2 or \
                frozenset((key, other)) in differ:
            continue
        if osa(key, other, _most(key)) <= _most(key):
            return other
    return ""


def typos(db, differ: set = frozenset(), known: dict | None = None
          ) -> tuple[dict[str, str], dict[str, str]]:
    """``({small: big} sure, {small: big} to look over)``: sure is an
    artist with :data:`TYPO_RATIO` times the songs (at least
    :data:`TYPO_BIG`); to look over, :data:`TYPO_MAYBE` times (at least
    :data:`TYPO_MAYBE_BIG`). Pairs looked over already (``known``, or
    ``differ``) are not given again."""
    counts = dict(db.execute("SELECT artist_key, COUNT(*) FROM song GROUP "
                             "BY artist_key"))
    known = known or {}
    big = sorted((key for key, count in counts.items()
                  if count >= TYPO_MAYBE_BIG and len(key) >= 6),
                 key=lambda key: -counts[key])
    sure_big = [key for key in big if counts[key] >= TYPO_BIG]
    sure, maybe = {}, {}
    for key, count in counts.items():
        if key in known:
            continue
        found = typo_of(key, count, counts, sure_big, differ, TYPO_RATIO)
        if found:
            sure[key] = found
            continue
        found = typo_of(key, count, counts, big, differ, TYPO_MAYBE)
        if found:
            maybe[key] = found
    return sure, maybe


#: v1.0.241: a new artist's name a letter or two from a big one is taken
#: as that one when it comes in (the big ones, kept a while).
_BIG: dict = {}


def typo_in(db, key: str) -> str:
    """For a new artist ``key``: the big artist it is a misspelling of,
    else ``""``."""
    if len(key) < 6:
        return ""
    if time.time() - _BIG.get("_at", 0) > 600:
        _BIG.clear()
        _BIG.update({"_at": time.time(), "counts": dict(db.execute(
            "SELECT artist_key, COUNT(*) FROM song GROUP BY artist_key "
            "HAVING COUNT(*) >= ?", (TYPO_BIG,)))})
    counts = _BIG["counts"]
    return typo_of(key, 1, counts, sorted(counts, key=lambda k: -counts[k]),
                   never_one(_config_dir()), TYPO_RATIO)


def split_wrong(db, differ: set) -> dict:
    """v1.0.241: songs put under another artist by a misspelling that was
    none (looked over as two artists: "Johnny Nash" under "Johnny Cash")
    back under their own name, by the names of their files."""
    counts = {"songs": 0, "files": 0}
    now = time.time()
    touched = set()
    with db:
        for pair in differ:
            for small, big in (tuple(pair), tuple(pair)[::-1]):
                rows = db.execute(
                    "SELECT f.path, f.song_key, s.title FROM file f JOIN "
                    "song s ON s.key = f.song_key WHERE s.artist_key=?",
                    (big,)).fetchall()
                for path, key, title in rows:
                    artist, _title = names_of(path)
                    if not artist or artist_norm(artist, {}) != small:
                        continue
                    new = f"{small} - {key.partition(' - ')[2]}"
                    db.execute("INSERT OR IGNORE INTO artist (key, name, "
                               "updated) VALUES (?,?,?)",
                               (small, in_order(artist), now))
                    if not db.execute("SELECT 1 FROM song WHERE key=?",
                                      (new,)).fetchone():
                        db.execute(
                            "INSERT INTO song (key, artist_key, title, "
                            "language, language_from, best, updated) SELECT "
                            "?, ?, title, language, language_from, best, ? "
                            "FROM song WHERE key=?", (new, small, now, key))
                        counts["songs"] += 1
                    db.execute("UPDATE file SET song_key=? WHERE path=?",
                               (new, path))
                    counts["files"] += 1
                    touched.update((new, key))
                    if not db.execute("SELECT 1 FROM file WHERE song_key=?",
                                      (key,)).fetchone():
                        _move_song(db, key, new, small, in_order(artist),
                                   title, now)
                        touched.discard(key)
        if touched:
            settle(db, sorted(key for key in touched if db.execute(
                "SELECT 1 FROM song WHERE key=?", (key,)).fetchone()))
    return counts


_MC = re.compile(r"\bMc([a-z])")


def best_names(db) -> int:
    """v1.0.268 (the owner, 11 December: "Tim McGraw en Tim Mcgraw, kies 1
    van de 2"): every artist under the name most of its files give it (the
    most capitals when as many), "Mc" with a capital after it; how many
    names changed."""
    from collections import Counter

    seen: dict = {}
    for name, artist_key in db.execute(
            "SELECT f.name, s.artist_key FROM file f JOIN song s ON "
            "s.key = f.song_key"):
        part = re.split(r"[\\/]", str(name or ""))[-1].split(" - ")[0]
        part = part.strip()
        if part and norm(part) == artist_key:
            seen.setdefault(artist_key, Counter())[part] += 1
    changed = 0
    names = splits(_config_dir())["names"]
    with db:
        for key, name in db.execute("SELECT key, name FROM artist") \
                .fetchall():
            found = seen.get(key)
            best = max(found.items(), key=lambda item: (
                item[1], sum(c.isupper() for c in item[0])))[0] \
                if found else str(name or "")
            best = names.get(key) or best
            best = _MC.sub(lambda m: "Mc" + m.group(1).upper(), best)
            if best and best != name:
                db.execute("UPDATE artist SET name=? WHERE key=?",
                           (best, key))
                changed += 1
    return changed


def merge_artists(context, db_path: Path | None = None,
                  force: bool = False) -> dict:
    """M.10, at the start once per :data:`MERGE_RULES`: the songs under
    their artist's one name; misspellings found are written to
    ``config\\artiest_aliassen.txt`` (marked, for the owner to look at)
    and merged too."""
    from . import song_db, test_board

    config_dir = Path(context.paths.config_dir)
    state = config_dir / MERGE_STATE
    try:
        if not force and int(json.loads(state.read_text(
                encoding="utf-8")).get("rules") or 0) >= MERGE_RULES:
            return {}
    except (OSError, ValueError, AttributeError):
        pass
    path = db_path or song_db.path_of(config_dir)
    if not Path(path).exists():
        return {}
    test_board.running(MERGE_CODE, phase=t("m10_phase"))
    db = connect(path)
    try:
        _ALIASES.clear()
        aliases = load_aliases(config_dir)
        # v1.0.241: what was put together wrongly apart again first
        differ = never_one(config_dir)
        split = split_wrong(db, differ)
        counts = rekey(db, aliases)
        counts["split"] = split["files"]
        found, maybe = typos(db, differ, aliases)
        if found:
            names = dict(db.execute("SELECT key, name FROM artist"))
            lines = [f"# {t('m10_found')} {time.strftime('%Y-%m-%d')}"] + [
                f"{names.get(small, small)} = {names.get(big, big)}"
                for small, big in sorted(found.items())]
            target = config_dir / ALIASES
            old = target.read_text(encoding="utf-8-sig") \
                if target.exists() else ""
            target.write_text((old.rstrip("\n") + "\n" if old else "") +
                              "\n".join(lines) + "\n", encoding="utf-8")
            _ALIASES.clear()
            again = rekey(db, load_aliases(config_dir))
            counts["moved"] += again["moved"]
            counts["merged"] += again["merged"]
        counts["typos"] = len(found)
        counts["typos_maybe"] = len(maybe)
        if maybe:
            place = Path(context.paths.root) / "nakijken" / "namen"
            names = dict(db.execute("SELECT key, name FROM artist"))
            try:
                place.mkdir(parents=True, exist_ok=True)
                (place / "typos_new.txt").write_text("\n".join(
                    f"? | {names.get(small, small)} = {names.get(big, big)}"
                    for small, big in sorted(maybe.items())) + "\n",
                    encoding="utf-8")
            except OSError:
                pass
        # v1.0.268: the name as most of its files write it
        counts["named"] = best_names(db)
        # v1.0.237: and "Title - Artist" turned the right way
        unturned = unturn(db)
        counts["turned"] = unturned["turned"]
        # v1.0.239: what was looked over, carried out; and only what was
        # not looked over yet stays to be looked at
        done = carry_out(db, config_dir)
        counts["turned"] += done["turned"]
        counts["bands"] = done["bands"]
        seen = set().union(*reviewed(config_dir).values())
        unturned["maybe"] = [key for key in unturned["maybe"]
                             if key not in seen and
                             db.execute("SELECT 1 FROM song WHERE key=?",
                                        (key,)).fetchone()]
        counts["maybe_turned"] = len(unturned["maybe"])
        if unturned["maybe"]:
            place = Path(context.paths.root) / "nakijken" / "namen"
            try:
                place.mkdir(parents=True, exist_ok=True)
                (place / "turned_maybe.txt").write_text(
                    "\n".join(unturned["maybe"]) + "\n", encoding="utf-8")
            except OSError:
                pass
        counts["artists"] = int(db.execute(
            "SELECT COUNT(*) FROM artist").fetchone()[0])
        counts["songs"] = int(db.execute(
            "SELECT COUNT(*) FROM song").fetchone()[0])
    finally:
        db.close()
        test_board.done(MERGE_CODE)
    try:
        state.write_text(json.dumps({"rules": MERGE_RULES, **counts}),
                         encoding="utf-8")
    except OSError:
        pass
    logger.info(t("log_m10_done"), counts["moved"], counts["merged"],
                counts["typos"], counts["artists"], counts["songs"])
    logger.info(t("log_m10_turned"), counts["turned"],
                counts["maybe_turned"])
    logger.info(t("log_m10_typos"), counts.get("split", 0),
                counts.get("typos_maybe", 0))
    if counts.get("bands"):
        logger.info(t("log_m10_bands"), counts["bands"])
    return counts


def touch(*paths, db_path: Path | None = None) -> int:
    """v1.0.215: files of songs made, moved or put aside: each looked at
    again - there: in (or changed), gone: out. Called where the program
    does it, so the library follows at once. How many changed."""
    from . import case_rules, song_db

    path = Path(db_path) if db_path else \
        song_db.path_of(case_rules.PROGRAM_CONFIG)
    if not path.exists():
        return 0
    wanted = [str(p) for p in paths if p and kind_of(p) is not None]
    if not wanted:
        return 0
    try:
        with _LOCK:
            db = connect(path)
            try:
                with db:
                    rows, gone, listed = [], [], {}
                    for item in wanted:
                        try:
                            info = os.stat(item)
                        except OSError:
                            gone.append(item)
                            continue
                        folder = Path(item).parent
                        if folder not in listed:
                            try:
                                listed[folder] = {entry.name for entry in
                                                  os.scandir(folder)}
                            except OSError:
                                listed[folder] = set()
                        names = listed[folder]
                        sound, timing = beside(item, names)
                        rows.append([item, info.st_size,
                                     round(info.st_mtime, 1), sound,
                                     timing])
                    touched = put(db, rows) | drop(db, gone)
                    settle(db, touched)
            finally:
                db.close()
    except Exception as exc:  # noqa: BLE001 - the library, never the work
        logger.warning(t("log_library_failed"), exc)
        return 0
    return len(wanted)


def aside_of(folder) -> Path:
    """v1.0.335 (the owner, 26 December: what is put aside on the storage
    lies in the root of it, or he cannot find it): ``_to_delete`` beside
    ``kt_media`` for whatever lies in there; elsewhere under ``folder``."""
    folder = Path(folder)
    for part in (folder, *folder.parents):
        if part.name.lower() == MEDIA:
            return part.parent / ASIDE
    return folder / ASIDE


def move(source, target) -> Path:
    """v1.0.334 (the owner, 26 December: where a song stands belongs with
    the song in the database; what moves a file keeps it there): the file
    moved and the register told (:func:`moved`). Every move of a song goes
    through here."""
    import shutil

    source, target = Path(source), Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(source), str(target))
    moved((source, target))
    return target


def moved(*pairs, db_path: Path | None = None) -> int:
    """``(from, to)`` of files another moved: both looked at, and the old
    place says where the file is now. How many of them the register knew."""
    from . import case_rules, song_db

    known = [(str(old), str(new)) for old, new in pairs
             if kind_of(old) is not None]
    touch(*[path for pair in pairs for path in pair], db_path=db_path)
    path = Path(db_path) if db_path else \
        song_db.path_of(case_rules.PROGRAM_CONFIG)
    if not known or not path.exists():
        return 0
    count = 0
    try:
        with _LOCK:
            db = connect(path)
            try:
                with db:
                    for old, new in known:
                        count += _went(db, old, new)
            finally:
                db.close()
    except Exception as exc:  # noqa: BLE001 - the library, never the work
        logger.warning(t("log_library_failed"), exc)
    return count


def _went(db, old: str, new: str) -> int:
    done = db.execute("UPDATE file SET moved_to=? WHERE path=? AND "
                      "status='gone'", (new, old)).rowcount
    if done:
        event(db, old, "moved", new)
        # what was heard of a song goes by its name
        if kind_of(old) == "mp3" and stem_of(old) != stem_of(new):
            db.execute("UPDATE OR IGNORE reading SET name=? WHERE "
                       "place='carnaval_heard' AND name=?",
                       (f"{stem_of(new)}.json", f"{stem_of(old)}.json"))
    return max(0, done)


def now(path, db_path: Path | None = None) -> Path:
    """Where the file that stood at ``path`` is now, as the register has
    it (through every move); ``path`` itself when it knows of none."""
    from . import case_rules, song_db

    base = Path(db_path) if db_path else \
        song_db.path_of(case_rules.PROGRAM_CONFIG)
    at = str(path)
    if not base.exists():
        return Path(at)
    try:
        with _LOCK:
            db = connect(base)
            try:
                for _step in range(10):
                    row = db.execute("SELECT status, moved_to FROM file "
                                     "WHERE path=?", (at,)).fetchone()
                    if row is None or row[0] == "present" or not row[1]:
                        break
                    at = row[1]
            finally:
                db.close()
    except Exception as exc:  # noqa: BLE001 - then where it was
        logger.warning(t("log_library_failed"), exc)
    return Path(at)


def went_where(gone, new: Sequence[Sequence], known: dict) -> dict:
    """v1.0.334: files moved outside the program (by hand, by a helper):
    gone from one folder and new, with the same name and size, in one other:
    ``{old: new}``."""
    fresh: dict = {}
    for row in new:
        fresh.setdefault((_parts(row[0])[-1].lower(), row[1]),
                         []).append(row[0])
    out = {}
    for old in gone:
        found = fresh.get((_parts(old)[-1].lower(), known[old][0])) or []
        if len(found) == 1:
            out[old] = found[0]
    return out


def paths_under(folder, kinds, db_path: Path | None = None
                ) -> list[Path] | None:
    """v1.0.217 (the owner: no scan at the start of a test): the main
    files of ``kinds`` the library has under ``folder`` - ``None`` when it
    has none there (then the caller lists, as before)."""
    from . import case_rules, song_db

    path = Path(db_path) if db_path else \
        song_db.path_of(case_rules.PROGRAM_CONFIG)
    if not path.exists():
        return None
    base = str(folder).rstrip("\\/")
    base += "\\" if "\\" in base else "/"
    marks = ",".join("?" for _ in kinds)
    try:
        with _LOCK:
            db = connect(path)
            try:
                found = [row[0] for row in db.execute(
                    f"SELECT path FROM file WHERE kind IN ({marks}) "
                    "AND status='present' AND substr(path, 1, ?) = ?",
                    (*kinds, len(base), base))]
            finally:
                db.close()
    except Exception:  # noqa: BLE001 - then listed, as before
        return None
    return sorted(Path(item) for item in found) or None


def media_of(context) -> Path:
    from . import video_trial

    return Path(video_trial.videos_folder(context)).parent


#: v1.0.217: a sync this recent is not done again (the start and the
#: look for new files come together).
FRESH_S = 600.0
_SYNCED = {"at": 0.0}
_SYNCING = threading.Lock()


def sync(context, cancelled=lambda: False, fresh_s: float = FRESH_S
         ) -> dict:
    """The library against the folders on the storage: what is new,
    changed or gone; the counts. The listing is made by the computer of
    the storage (by the program itself when it has none). One at a time;
    within ``fresh_s`` of the last one nothing (``{}``)."""
    with _SYNCING:
        if time.monotonic() - _SYNCED["at"] < fresh_s and _SYNCED["at"]:
            return {}
        found = _sync(context, cancelled)
        if found:
            _SYNCED["at"] = time.monotonic()
        return found


#: v1.0.246: M.5 takes at most this share of the files away in one look
#: (and always this many): more is a storage that did not answer.
GONE_SHARE = 0.05
GONE_LEAST = 200


def too_many_gone(known: int, gone: int) -> bool:
    return gone > max(GONE_LEAST, GONE_SHARE * known)


def _sync(context, cancelled) -> dict:
    from . import song_db, storage_host, test_board

    media = media_of(context)
    test_board.running(CODE, phase=t("m5_listing"))
    got = storage_host.ask(context, "lib_listing", {"media": str(media)},
                           cancelled, CODE)
    if got is None and not cancelled():
        got = lib_listing(str(media))
    if cancelled() or got is None:
        test_board.done(CODE)
        return {}
    files = {row[0]: row for row in got.get("files") or []}
    path = song_db.path_of(context.paths.config_dir)
    with _LOCK:
        db = connect(path)
        try:
            known = {row[0]: (row[1], row[2]) for row in db.execute(
                "SELECT path, size, mtime FROM file WHERE "
                "status='present'")}
            new = [row for name, row in files.items()
                   if name not in known or known[name][0] != row[1]
                   or abs(float(known[name][1] or 0) - float(row[2])) > 0.5]
            gone = [name for name in known if name not in files]
            # v1.0.246 (8 December 02:35: the share did not answer, the
            # list was empty and every file went): a list that would take
            # too many away is not believed
            if too_many_gone(len(known), len(gone)):
                logger.warning(t("log_m5_too_many_gone"), len(gone),
                               len(known), len(files))
                gone = []
            test_board.running(CODE, done=0, total=len(new) + len(gone),
                               phase=t("m5_putting"))
            with db:
                touched = put(db, new) | drop(db, gone)
                for old, there in went_where(gone, new, known).items():
                    _went(db, old, there)
                settle(db, touched)
            counts = {"files": len(files), "new": len(new),
                      "gone": len(gone)}
            counts.update(numbers(db))
        finally:
            db.close()
    test_board.done(CODE)
    logger.info(t("log_library_synced"), counts["files"], counts["new"],
                counts["gone"], counts["songs"], ", ".join(
                    f"{kind}: {counts.get('best_' + kind, 0)}"
                    for kind in KINDS))
    return counts


def numbers(db) -> dict:
    out = {"songs": int(db.execute("SELECT COUNT(*) FROM song")
                        .fetchone()[0])}
    for kind, count in db.execute("SELECT best, COUNT(*) FROM song "
                                  "GROUP BY best"):
        out[f"best_{kind}"] = count
    return out


def keep_in_step(context) -> threading.Thread:
    """At the start, beside the window: :func:`sync` once; then (v1.0.218)
    what was kept in files brought in, once (M.6)."""
    def work() -> None:
        # v1.0.279 (the owner, 14 December: the site's overview stood at
        # 04:48 - its publishing came after the listing, which waited
        # hours for Pav): the numbers to the site first, beside the rest
        try:
            from . import site_stats

            site_stats.keep_publishing(context)
        except Exception:  # noqa: BLE001 - a page, never the library
            pass
        try:
            # v1.0.246: the register of before the night of 8 December
            # back first (once, when it is empty)
            from . import register_restore

            register_restore.run(context)
            sync(context)
            # v1.0.328: what C.19 heard, into the register (once)
            from . import heard_store

            heard_store.bring_in(Path(context.paths.root) / "nakijken" /
                                 "carnaval" / "timing")
            from . import db_import

            db_import.run(context)
            db_import.run_second(context)
            # v1.0.235: one artist under one name (once per rules)
            merge_artists(context)
            # v1.0.259: the lyrics under the name without the maker's
            # mark (once, M.13)
            from . import lyrics_keys

            lyrics_keys.run(context)
            # v1.0.264: the words the language model alone settled, open
            # again (once, M.14)
            from . import llm_undo

            llm_undo.run(context)
            # v1.0.268: the discs without picture aside (M.15)
            from . import no_graphics

            no_graphics.run(context)
            # v1.0.229: the songs without a language, from their text
            from . import song_language

            song_language.run(context)
            # v1.0.232: the lyrics written out whole (once per rules)
            from . import lyrics_whole

            lyrics_whole.run(context)
            # v1.0.254: the lyrics sites' weights, once a month (M.12)
            from . import lyrics_versions

            lyrics_versions.keep_measured(context)
        except Exception:  # noqa: BLE001 - the library, never the program
            logger.exception(t("log_library_failed"), "-")
            from . import test_board

            test_board.done(CODE)

    thread = threading.Thread(target=work, daemon=True, name="library")
    thread.start()
    return thread
