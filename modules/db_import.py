"""M.6 - what was kept in loose files, into the register, and the files
put aside (v1.0.218; v1.0.219: the sweep).

The owner, 3 December: "Voeg alle bestanden samen in de database en maak
de juiste koppelingen. Denk eerst een goede database structuur uit" (the
structure: :mod:`modules.library`), "gogo" on step 1 (v1.0.218: the files
brought in once, written beside it still) and on step 2 (v1.0.219: the
program asks and keeps only the register, :mod:`modules.song_store`), with
"Zorg in het stappenplan ook dat het programma, de helpers, de tests en
alle andere dingen naar de juiste locatie kijken".

The sweep (:func:`run`, on the board as :data:`CODE`, once - the
register's meta :data:`modules.song_store.SWEPT`): every loose file is
brought in where the register has nothing newer of it, then put aside
(``_to_delete\\clear_up_<date>\\m6`` - on the storage by its computer, task
``set_aside``) so nothing reads it by mistake any more:

* what was read of the CDs (``cdg_text\\<disc>.json`` beside ``karaokecd``
  and beside the collection, ``<disc>.json`` beside the discs at 100 %
  and in ``nacontrole`` there) and what moved to 100 % (``verplaatst.csv``,
  events now) - on the storage, so its computer packs them into one file
  (task ``pack_readings``) and the program reads that one file;
* the finished KaraFun videos of K.1 (``kt_data\\karafun\\finished\\
  *.json``), by the name of their video (the pages of their sheets,
  pictures, stay);
* the lyrics of the sites (``cache\\reference_lyrics``), per song and file;
* the counterparts of the projects (``config\\counterparts.json``, the
  owner's setting - it stays, the register follows it).

Until the sweep, a reading or song not in the register yet is taken from
its file when it is asked (:func:`modules.song_store.legacy`). Nothing of
the texts goes into the log: numbers only.

v1.0.220, the second sweep (:func:`run_second`, meta
:data:`modules.song_store.SWEPT_2`; the owner: "daarna gogo" on the last
files of the songs): what K.6's readers read per video
(``kt_data\\karafun\\readers``), K.1's judgement per video (``reads``),
what K.10 read per video (``colour``), what C.8 read of a disc itself
(``kt_data\\cdg``) and the languages of the CDs (``cdg_text\\
languages.json``, now with the reading of each disc).
"""
from __future__ import annotations

import csv
import gzip
import io
import json
import logging
import os
import shutil
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.6"
#: Rows written in one go (the owner: portions of 500).
PORTION = 500
#: What moved to 100 %, kept by C.4 before v1.0.219 (an event now).
MOVED = "verplaatst.csv"
#: The folder on the storage the pack goes to (and is taken away from).
IMPORT_FOLDER = "_import"
#: Under the folder of the files put aside.
ASIDE = "m6"


# ---------------------------------------------------------------------------
# On the computer of the storage
# ---------------------------------------------------------------------------

def pack_readings(folders: list, out: str) -> dict:
    """Task: every ``*.json`` (not ``*.timing.json``) and
    ``verplaatst.csv`` directly in each of ``folders`` as a line
    ``{"folder", "name", "mtime", "text"}`` in the gzip file ``out``; the
    counts."""
    from . import test_board

    Path(out).parent.mkdir(parents=True, exist_ok=True)
    count = size = 0
    spare = out + ".tmp"
    with gzip.open(spare, "wt", encoding="utf-8") as handle:
        for number, folder in enumerate(folders):
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue
            for entry in entries:
                name = entry.name
                if not (name.endswith(".json") or name == MOVED) or \
                        name.endswith(".timing.json"):
                    continue
                try:
                    with open(entry.path, encoding="utf-8-sig") as source:
                        text = source.read()
                    mtime = entry.stat().st_mtime
                except (OSError, UnicodeDecodeError):
                    continue
                handle.write(json.dumps({"folder": number, "name": name,
                                         "mtime": round(mtime, 1),
                                         "text": text},
                                        ensure_ascii=False) + "\n")
                count += 1
                size += len(text)
                if count % PORTION == 0:
                    test_board.running(CODE, done=count,
                                       phase=t("m6_packing"))
    os.replace(spare, out)
    return {"count": count, "bytes": size, "out": out}


def set_aside(files: list, base: str, aside: str) -> dict:
    """Task: ``files`` (under ``base``) moved to ``aside`` with the same
    path under it, never over another; how many."""
    from . import test_board

    moved = 0
    for number, name in enumerate(files, 1):
        path = Path(name)
        try:
            target = Path(aside) / path.relative_to(base)
        except ValueError:
            target = Path(aside) / path.name
        if target.exists() or not path.exists():
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(target))
            moved += 1
        except OSError:
            continue
        if number % PORTION == 0:
            test_board.running(CODE, done=number, total=len(files),
                               phase=t("m6_aside"))
    return {"moved": moved}


# ---------------------------------------------------------------------------
# On the program's computer
# ---------------------------------------------------------------------------

def _places(context) -> list[Path]:
    """The folders of the readings of before on the storage."""
    from . import cd_collection, cdg_done, cdg_recheck, cdg_text, library

    discs = library.media_of(context) / library.VIDEOS / library.CDS
    read = cdg_done.read_folder(discs)
    out = [discs, cdg_text.folder_of(discs), read, read / cdg_recheck.PLACE]
    collection = cd_collection.folder_of(context)
    if collection:
        out.append(cdg_text.folder_of(Path(collection)))
    return out


def _owner_of(folder: Path) -> Path:
    """The folder of the discs a folder of readings belongs to."""
    from . import cdg_text

    return folder.parent if folder.name == cdg_text.FOLDER else folder


def _newer(db, place: str, name: str, mtime) -> bool:
    """Whether the file of before is newer than what the register has."""
    row = db.execute("SELECT at FROM reading WHERE place=? AND name=?",
                     (place, name)).fetchone()
    return row is None or row[0] is None or float(row[0]) < \
        float(mtime or 0) - 1.0


def _readings(db, lines, places, report) -> tuple[dict, list[str]]:
    """The packed lines into ``reading`` and ``event``; the counts and
    the files brought in (to put aside)."""
    from . import cdg_text, song_store

    counts = {"cd": 0, "cd_newer_here": 0, "moved": 0}
    files = []
    for number, line in enumerate(lines, 1):
        folder = Path(places[int(line["folder"])])
        name = str(line["name"])
        if name == MOVED:
            for row in csv.reader(io.StringIO(line["text"]), delimiter=";"):
                if len(row) < 2 or row[0] == "at":
                    continue
                path = str(folder / row[1])
                if db.execute("SELECT 1 FROM event WHERE path=? AND "
                              "what='moved_100'", (path,)).fetchone():
                    continue
                db.execute("INSERT INTO event (path, what, at, version, "
                           "detail) VALUES (?,?,?,?,?)",
                           (path, "moved_100", _moment(row[0]), "", ""))
                counts["moved"] += 1
            files.append(str(folder / name))
            continue
        try:
            data = json.loads(line["text"])
        except ValueError:
            continue
        if not isinstance(data, dict) or "song" not in data:
            continue                       # a table, a list: not a reading
        discs = _owner_of(folder)
        disc = discs / (name[:-len(".json")] + ".cdg")
        place = cdg_text.place_of(discs)
        files.append(str(folder / name))
        if not _newer(db, place, disc.name, line.get("mtime")):
            counts["cd_newer_here"] += 1
            continue
        mark = data.get("disc") or {}
        song = data.get("song") if isinstance(data.get("song"), dict) \
            else {}
        db.execute(
            "INSERT OR REPLACE INTO reading (place, name, data, source, at, "
            "size, mtime, reader, lines) VALUES (?,?,?,?,?,?,?,?,?)",
            (place, disc.name, song_store.pack(data), "file",
             line.get("mtime"), mark.get("size"), mark.get("mtime"),
             str(data.get("reader_version") or ""),
             len(song.get("lines") or [])))
        counts["cd"] += 1
        if number % PORTION == 0:
            db.commit()
            report(number)
    return counts, files


def _moment(text: str) -> float | None:
    for form in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return time.mktime(time.strptime(str(text).strip()[:19], form))
        except ValueError:
            continue
    return None


def tidy(db) -> dict:
    """What v1.0.218 brought in that is no reading (the tables and lists
    beside the readings), and K.1's finishes it found no video for, out;
    the readings without what says what they are of get it."""
    from . import song_store

    counts = {"not_readings": 0, "heads": 0}
    with db:
        counts["not_readings"] += db.execute(
            "DELETE FROM reading WHERE place='karafun' AND name LIKE '#%'"
            ).rowcount
        rows = db.execute("SELECT place, name, data FROM reading WHERE "
                          "place != 'karafun' AND data IS NOT NULL AND "
                          "(size IS NULL OR lines IS NULL)").fetchall()
        for place, name, blob in rows:
            data = song_store.unpack(blob)
            if not isinstance(data, dict) or "song" not in data:
                db.execute("DELETE FROM reading WHERE place=? AND name=?",
                           (place, name))
                counts["not_readings"] += 1
                continue
            mark = data.get("disc") or {}
            song = data.get("song") if isinstance(data.get("song"), dict) \
                else {}
            db.execute("UPDATE reading SET size=?, mtime=?, reader=?, "
                       "lines=? WHERE place=? AND name=?",
                       (mark.get("size"), mark.get("mtime"),
                        str(data.get("reader_version") or ""),
                        len(song.get("lines") or []), place, name))
            counts["heads"] += 1
    return counts


def _video_names(db, videos: Path) -> dict[str, str]:
    """``{round id: video name}``: K.1 kept its finishes by the id of the
    video's key (its path in the videos folder); a video at 100 % had the
    key of its place before."""
    from . import karafun_check, library, work_queue

    out = {}
    base = str(videos).rstrip("\\/")
    for (path,) in db.execute("SELECT path FROM file WHERE kind IN "
                              "('karafun', 'video', '100')"):
        parts = library._parts(path)
        stem = library.stem_of(path)
        keys = []
        if path.startswith(base):
            keys.append(path[len(base):].lstrip("\\/").replace("\\", "/"))
        if karafun_check.READ_FOLDER in [part.lower() for part in parts]:
            keys += [f"{library.KARAFUN}/{stem}{suffix}"
                     for suffix in library.VIDEO_SUFFIXES]
        for key in keys:
            out[work_queue.job_id(key)] = Path(key).name
    return out


def _finished(db, folder: Path, videos: Path, report, cancelled
              ) -> tuple[dict, list[str]]:
    """K.1's finished videos into ``reading`` (place ``karafun``), by the
    name of their video; the counts and the files brought in."""
    from . import karafun_check, song_store

    names = _video_names(db, videos)
    counts = {"karafun": 0, "karafun_newer_here": 0, "karafun_unknown": 0}
    files = []
    try:
        entries = [entry for entry in os.scandir(folder)
                   if entry.name.endswith(".json")]
    except OSError:
        return counts, files
    for number, entry in enumerate(entries, 1):
        if cancelled():
            break
        name = names.get(entry.name[:-len(".json")])
        if name is None:
            counts["karafun_unknown"] += 1      # stays where it is
            continue
        try:
            with open(entry.path, encoding="utf-8") as handle:
                data = json.loads(handle.read())
            mtime = entry.stat().st_mtime
        except (OSError, ValueError):
            continue
        files.append(entry.path)
        if not _newer(db, karafun_check.FINISH_PLACE, name, mtime):
            counts["karafun_newer_here"] += 1
            continue
        db.execute("INSERT OR REPLACE INTO reading (place, name, data, "
                   "source, at) VALUES (?,?,?,?,?)",
                   (karafun_check.FINISH_PLACE, name, song_store.pack(data),
                    "file", round(mtime, 1)))
        counts["karafun"] += 1
        if number % PORTION == 0:
            db.commit()
            report(number, len(entries))
    return counts, files


def _lyrics(db, cache: Path, report, cancelled) -> tuple[dict, list[str]]:
    """The lyrics cache into ``lyrics``, per song (its folder's name) and
    file; the counts and the folders brought in."""
    from . import library, song_store

    counts = {"lyrics_songs": 0, "lyrics_files": 0}
    done = []
    try:
        folders = [entry for entry in os.scandir(cache) if entry.is_dir()]
    except OSError:
        return counts, done
    for number, folder in enumerate(folders, 1):
        if cancelled():
            break
        have = {row[0]: row[1] for row in db.execute(
            "SELECT source, fetched_at FROM lyrics WHERE cache_key=?",
            (folder.name,))}
        song_key = ""
        try:
            files = [entry for entry in os.scandir(folder.path)
                     if entry.is_file()]
        except OSError:
            continue
        for entry in files:
            try:
                text = Path(entry.path).read_text(encoding="utf-8")
                mtime = entry.stat().st_mtime
            except (OSError, UnicodeDecodeError):
                continue
            if entry.name == "reference.json":
                try:
                    found = json.loads(text)
                    song_key = library.key_of(found.get("artist", ""),
                                              found.get("title", ""))
                except (ValueError, AttributeError):
                    pass
            if entry.name in have and float(have[entry.name] or 0) >= \
                    mtime - 1.0:
                continue
            db.execute(
                "INSERT OR REPLACE INTO lyrics (cache_key, source, song_key, "
                "data, fetched_at, chosen) VALUES (?,?,?,?,?,?)",
                (folder.name, entry.name, "", song_store.pack(text),
                 round(mtime, 1), int(entry.name == "reference.json")))
            counts["lyrics_files"] += 1
        if song_key:
            db.execute("UPDATE lyrics SET song_key=? WHERE cache_key=?",
                       (song_key, folder.name))
        counts["lyrics_songs"] += 1
        done.append(folder.path)
        if number % PORTION == 0:
            db.commit()
            report(number, len(folders))
    return counts, done


def _aside_here(paths: list[str], base: Path, aside: Path) -> int:
    """Files or folders on this computer moved to ``aside`` (the same path
    under it); how many."""
    moved = 0
    for name in paths:
        path = Path(name)
        try:
            target = aside / path.relative_to(base)
        except ValueError:
            target = aside / path.name
        if target.exists() or not path.exists():
            continue
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(path), str(target))
            moved += 1
        except OSError:
            continue
    return moved


def run(context, cancelled=lambda: False, force: bool = False) -> dict:
    """The sweep once (``force``: again); the counts (``{}`` when done
    before or stopped)."""
    from . import (counterparts, housekeeping, karafun_check, library,
                   lyrics_fetch, song_db, song_store, storage_host,
                   test_board, work_queue)

    path = song_db.path_of(context.paths.config_dir)
    db = library.connect(path)
    try:
        if not force and song_db.meta(db, song_store.SWEPT):
            return {}
    finally:
        db.close()
    counts: dict = {}
    test_board.running(CODE, phase=t("m6_packing"))
    places = _places(context)
    media = library.media_of(context)
    out = media / IMPORT_FOLDER / \
        f"readings_{time.strftime('%Y%m%d_%H%M')}.jsonl.gz"
    args = {"folders": [str(folder) for folder in places], "out": str(out)}
    got = storage_host.ask(context, "pack_readings", args, cancelled, CODE)
    if got is None and not cancelled():
        got = pack_readings(**args)
    if cancelled() or not got:
        test_board.done(CODE)
        return {}

    def report(done, total=None, phase="m6_readings"):
        test_board.running(CODE, done=done, total=total, phase=t(phase))

    day = time.strftime("%Y%m%d")
    db = library.connect(path)
    try:
        counts.update(tidy(db))
        with gzip.open(str(out), "rt", encoding="utf-8") as handle:
            found, storage_files = _readings(
                db, (json.loads(line) for line in handle), places, report)
        counts.update(found)
        db.commit()
        queue = work_queue.queue_for(context).ensure()
        videos = media / library.VIDEOS
        found, finished = _finished(
            db, karafun_check.finished_dir(queue), videos,
            lambda done, total=None: report(done, total, "m6_finished"),
            cancelled)
        counts.update(found)
        db.commit()
        found, folders = _lyrics(
            db, Path(lyrics_fetch.CACHE_DIR),
            lambda done, total=None: report(done, total, "m6_lyrics"),
            cancelled)
        counts.update(found)
        db.commit()
    finally:
        db.close()
    counts["links"] = len(counterparts.links(context.paths.config_dir))
    if cancelled():
        test_board.done(CODE)
        return counts
    # put aside: on the storage by its computer, here by the program
    test_board.running(CODE, phase=t("m6_aside"))
    aside = media / "_to_delete" / f"clear_up_{day}" / ASIDE
    storage_files.append(str(out))
    args = {"files": storage_files, "base": str(media), "aside": str(aside)}
    got = storage_host.ask(context, "set_aside", args, cancelled, CODE)
    if got is None and not cancelled():
        got = set_aside(**args)
    counts["aside_storage"] = int((got or {}).get("moved") or 0)
    root = Path(context.paths.root)
    here = housekeeping.aside_folder(root, day) / ASIDE
    counts["aside_here"] = _aside_here(finished + folders, root, here)
    old_list = root / "nakijken" / "library" / "library.csv"
    counts["aside_here"] += _aside_here([str(old_list)], root, here)
    if not cancelled():
        db = library.connect(path)
        try:
            # the marks of readings gone were for the files of before
            db.execute("DELETE FROM reading WHERE data IS NULL")
            song_db.set_meta(db, song_store.SWEPT, time.time())
            db.commit()
        finally:
            db.close()
        song_store.swept()
    test_board.done(CODE)
    logger.info(t("log_m6_swept"), counts.get("cd", 0),
                counts.get("cd_newer_here", 0), counts.get("moved", 0),
                counts.get("karafun", 0), counts.get("karafun_unknown", 0),
                counts.get("lyrics_songs", 0), counts.get("lyrics_files", 0),
                counts.get("links", 0), counts.get("not_readings", 0),
                counts.get("aside_storage", 0), counts.get("aside_here", 0))
    return counts


# ---------------------------------------------------------------------------
# v1.0.220: the second sweep
# ---------------------------------------------------------------------------

def _per_video(db, folder: Path, place: str, names: dict, cancelled
               ) -> tuple[int, list[str]]:
    """The files of a folder kept a video each (by the id of its key)
    into ``place`` by the name of the video; how many, and the files."""
    from . import song_store

    count, files = 0, []
    try:
        entries = [entry for entry in os.scandir(folder)
                   if entry.name.endswith(".json")]
    except OSError:
        return count, files
    for entry in entries:
        if cancelled():
            break
        name = names.get(entry.name[:-len(".json")])
        if name is None:
            continue                         # no video: it stays
        try:
            data = json.loads(Path(entry.path).read_text(encoding="utf-8"))
            mtime = entry.stat().st_mtime
        except (OSError, ValueError):
            continue
        files.append(entry.path)
        if not _newer(db, place, name, mtime):
            continue
        song_store.put(place, name, data, "file", at=round(mtime, 1))
        count += 1
    return count, files


def _per_disc(db, folder: Path, place: str, cancelled
              ) -> tuple[int, list[str]]:
    """C.8's discs (``<disc>.json``) into ``place``."""
    from . import song_store

    count, files = 0, []
    try:
        entries = [entry for entry in os.scandir(folder)
                   if entry.name.endswith(".json")]
    except OSError:
        return count, files
    for entry in entries:
        if cancelled():
            break
        name = entry.name[:-len(".json")] + ".cdg"
        try:
            data = json.loads(Path(entry.path).read_text(encoding="utf-8"))
            mtime = entry.stat().st_mtime
        except (OSError, ValueError):
            continue
        files.append(entry.path)
        if _newer(db, place, name, mtime):
            song_store.put(place, name, data, "file", at=round(mtime, 1))
            count += 1
    return count, files


def run_second(context, cancelled=lambda: False, force: bool = False
               ) -> dict:
    """The second sweep once (``force``: again); the counts."""
    from . import (cd_collection, cdg_survey, cdg_text, cdg_truth,
                   housekeeping, karafun_check, karafun_colour_check,
                   library, song_db, song_store, storage_host, test_board,
                   video_on_original, work_queue)

    path = song_db.path_of(context.paths.config_dir)
    db = library.connect(path)
    try:
        if not force and song_db.meta(db, song_store.SWEPT_2):
            return {}
    finally:
        db.close()
    test_board.running(CODE, phase=t("m6_second"))
    queue = work_queue.queue_for(context).ensure()
    media = library.media_of(context)
    counts: dict = {}
    here_files: list[str] = []
    db = song_store.connect()
    names = _video_names(db, media / library.VIDEOS)
    for place, folder in (
            (karafun_check.READERS_PLACE, karafun_check.readers_dir(queue)),
            (karafun_check.READS_PLACE, karafun_check.reads_dir(queue)),
            (karafun_colour_check.PLACE, karafun_check.readers_dir(queue)
             .parent / karafun_colour_check.FOLDER)):
        count, files = _per_video(db, folder, place, names, cancelled)
        counts[place] = count
        here_files += files
    count, files = _per_disc(db, video_on_original.data_dir(queue).parent /
                             "cdg", cdg_truth.C8_PLACE, cancelled)
    counts[cdg_truth.C8_PLACE] = count
    here_files += files
    # the languages of the CDs: their file is on the storage, one a folder
    storage_files = []
    discs = media / library.VIDEOS / library.CDS
    folders = [discs]
    collection = cd_collection.folder_of(context)
    if collection:
        folders.append(Path(collection))
    counts["languages"] = 0
    for folder in folders:
        old = cdg_text.folder_of(folder) / cdg_survey.LANGUAGES_FILE
        try:
            data = json.loads(old.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict):
            have = song_store.languages(cdg_text.place_of(folder))
            new = {str(k): str(v) for k, v in data.items() if str(k)
                   not in have}
            song_store.set_languages(cdg_text.place_of(folder), new)
            counts["languages"] += len(new)
            storage_files.append(str(old))
    if cancelled():
        test_board.done(CODE)
        return counts
    test_board.running(CODE, phase=t("m6_aside"))
    day = time.strftime("%Y%m%d")
    root = Path(context.paths.root)
    counts["aside_here"] = _aside_here(
        here_files, root, housekeeping.aside_folder(root, day) / ASIDE)
    counts["aside_storage"] = 0
    if storage_files:
        args = {"files": storage_files, "base": str(media),
                "aside": str(media / "_to_delete" / f"clear_up_{day}" /
                             ASIDE)}
        got = storage_host.ask(context, "set_aside", args, cancelled, CODE)
        if got is None and not cancelled():
            got = set_aside(**args)
        counts["aside_storage"] = int((got or {}).get("moved") or 0)
    if not cancelled():
        song_db.set_meta(db, song_store.SWEPT_2, time.time())
        db.commit()
        song_store.swept(song_store.SWEPT_2)
    test_board.done(CODE)
    logger.info(t("log_m6_second"), counts.get(karafun_check.READERS_PLACE,
                                               0),
                counts.get(karafun_check.READS_PLACE, 0),
                counts.get(karafun_colour_check.PLACE, 0),
                counts.get(cdg_truth.C8_PLACE, 0), counts["languages"],
                counts["aside_here"], counts["aside_storage"])
    return counts
