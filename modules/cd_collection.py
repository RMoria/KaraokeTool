"""C.11 - the owner's collection of karaoke CDs on the storage (v1.0.169).

The owner, 24 November: the collection (about 93,000 files) does not fit
on the laptop; "Het liefst heb ik het op 1 schijf zodat iedereen erbij
kan" - ``G:\\kt_media\\cd_collectie`` on the storage (Pav's disks, for the
others ``\\\\10.0.0.242\\g\\kt_media\\cd_collectie``). "Het programma moet
wel gaan vergelijken en dubbele weghalen ... ook op basis van
bestandsgrootte. ... meerdere versies van hetzelfde lied mogen blijven
staan", and "Ook subdirs maken voor de 'vreemde' talen ... wel eerst
uitlezen. Map aanmaken en verplaatsen pas bij 10 of meer. Engels en
Nederlands dus laten staan".

* **Doubles** (:func:`doubles`): a disc of the collection that we have
  already (``karaokecd`` or ``karaokecd_read``): the same size and the
  same bytes, and its sound of the same size; the name does not count
  (the names changed). It goes with its sound to ``_dubbel`` in the
  collection (a move on the same disk); ``dubbelen.csv`` says where it
  stands already. Another version of a song is other bytes and stays.
* **Reading**: a portion of the discs not read yet (v1.0.172: 500 a run,
  :mod:`modules.portions`; the first run was a trial of 200) read as C.3 reads (:func:`modules.cdg_survey.run`):
  the helpers on the network read them on the storage itself, the others
  get a copy per round. What was read stays in ``karaokecd\\cdg_text``;
  nothing of the collection moves to ``karaokecd_read``. A disc with the
  name of one we have (another version) waits: the text is kept by name.
* **Languages** (:func:`sort_languages`): once read, the language of every
  disc is known; a language other than English and Dutch with ten discs
  or more gets a folder of its own in the collection, and its discs move
  there with their sound (``talen.csv``).

Nothing is ever removed from the collection.
"""
from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path, PureWindowsPath

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.11"
CONFIG = "cd_collection.json"
FOLDER = "cd_collectie"
DOUBLES = "_dubbel"
DOUBLES_LIST = "dubbelen.csv"
LANGUAGES_LIST = "talen.csv"
#: These languages stay where they are.
STAY = ("en", "nl")
#: A language gets a folder of its own from this many discs.
LEAST_FOR_FOLDER = 10
#: v1.0.190 (the owner, 1 December: the last pass every 5 portions, what
#: was learned put to use at once, beginning with what was read; the
#: helpers keep their work): an interim pass (:func:`interim`) over the
#: discs read since the one before, in a process of its own beside the
#: reading - its rounds draw from the line as those of the reading do.
#: At the end the last pass learns anew and goes over every disc read
#: that is not complete.
INTERIM_EVERY = 5
INTERIM_CODE = "C.11T"
INTERIM_STATE = "c11_interim.json"
SOUNDS = (".mp3", ".wav", ".ogg", ".flac", ".m4a")


def settings(config_dir: Path) -> dict:
    try:
        found = json.loads((Path(config_dir) / CONFIG).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        found = {}
    return found if isinstance(found, dict) else {}


def folder_of(context) -> Path | None:
    """Where the collection is: ``folder`` in ``config/cd_collection.json``,
    else ``cd_collectie`` in the copy of the media on the storage."""
    from . import media_mirror

    own = settings(context.paths.config_dir).get("folder")
    if own:
        return Path(str(own))
    target = media_mirror.target_of(context.paths.config_dir)
    if not target:
        return None
    return Path(str(PureWindowsPath(target, FOLDER))) \
        if target.startswith("\\\\") or ":" in target[:3] \
        else Path(target) / FOLDER


def _sha1(path: Path) -> str:
    digest = hashlib.sha1()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


#: v1.0.183: the sizes the folder's listing gave (no question per file
#: over the network: C.11 took 4 hours to begin on 28 November).
SIZES: dict[str, int] = {}
MTIMES: dict[str, float] = {}
#: v1.0.184 (29 November: the start of C.11 read the discs of the same
#: size over the network every time - hours): the hash of a disc kept by
#: its path, size and time.
SHA_FILE = "_sha.json"


def index(folder: Path) -> dict[str, list[Path]]:
    """The files at the top of a folder by their name without extension
    (lower case) - read once: the collection holds tens of thousands."""
    out: dict[str, list[Path]] = defaultdict(list)
    try:
        for entry in os.scandir(folder):
            if entry.is_file():
                path = Path(entry.path)
                out[path.stem.lower()].append(path)
                try:
                    info = entry.stat()
                    SIZES[str(path)] = info.st_size
                    MTIMES[str(path)] = info.st_mtime
                except OSError:
                    pass
    except OSError:
        pass
    return out


def size_of(path: Path) -> int:
    found = SIZES.get(str(path))
    return Path(path).stat().st_size if found is None else found


def _sound(disc: Path, files: dict | None = None) -> Path | None:
    parts = (files or index(disc.parent)).get(disc.stem.lower(), ())
    return next((part for part in parts
                 if part.suffix.lower() in SOUNDS), None)


def discs_in(folder: Path, files: dict | None = None) -> list[Path]:
    """The discs at the top of the collection (not those in ``_dubbel``
    or in a language's folder)."""
    files = index(folder) if files is None else files
    return sorted(part for parts in files.values() for part in parts
                  if part.suffix.lower() == ".cdg")


def ours(videos_folder: Path) -> list[Path]:
    """The discs we have: ``karaokecd`` and ``karaokecd_read``."""
    from . import cdg_done, cdg_truth

    discs = Path(videos_folder) / cdg_truth.CD_FOLDER
    out = []
    for place in (discs, cdg_done.read_folder(discs)):
        try:
            out += [entry for entry in place.iterdir() if entry.is_file()
                    and entry.suffix.lower() == ".cdg"]
        except OSError:
            continue
    return out


def _move_with_sound(disc: Path, target: Path, files: dict | None = None
                     ) -> list[str]:
    """``disc`` and every file of its name to ``target`` (never over
    another file). Returns what moved."""
    target.mkdir(parents=True, exist_ok=True)
    moved = []
    for part in sorted((files or index(disc.parent)).get(
            disc.stem.lower(), ())):
        goal = target / part.name
        if goal.exists():
            continue
        os.replace(part, goal)
        moved.append(part.name)
    return moved


def doubles(collection: Path, mine: list[Path], cancelled=lambda: False,
            say=lambda text: None, files: dict | None = None,
            kept: Path | None = None, only=None) -> list[dict]:
    """The discs of the collection we have already, moved to
    :data:`DOUBLES`. Returns ``[{"file", "same_as"}]``. v1.0.184:
    ``kept`` - the file the hashes are kept in from run to run.
    v1.0.198: ``only`` - these names alone (what is new)."""
    from . import test_board

    by_size: dict[int, list[Path]] = defaultdict(list)
    for number, disc in enumerate(mine, 1):
        if number % 500 == 0:
            test_board.running(CODE, done=number, total=len(mine),
                               phase=t("c11_ours"))
        try:
            info = disc.stat()
            by_size[info.st_size].append(disc)
            MTIMES[str(disc)] = info.st_mtime
            SIZES[str(disc)] = info.st_size
        except OSError:
            continue
    hashes = _load_hashes(kept)
    new = [0]

    def sha(path: Path) -> str:
        # v1.0.185: the same key here and on the computer of the storage
        key = f"{Path(path).parent.name}/{Path(path).name}|" \
            f"{size_of(path)}|{round(MTIMES.get(str(path), 0), 1)}"
        if key not in hashes:
            hashes[key] = _sha1(path)
            new[0] += 1
            if new[0] % 500 == 0:
                _save_hashes(kept, hashes)
        return hashes[key]

    found = []
    files = index(collection) if files is None else files
    everything = discs_in(collection, files)
    if only is not None:
        only = set(only)
        everything = [disc for disc in everything if disc.name in only]
    for number, disc in enumerate(everything, 1):
        if cancelled():
            break
        if number % 500 == 0:
            test_board.running(CODE, done=number, total=len(everything),
                               phase=t("c11_doubles"))
        if number % 2000 == 0:
            say(f"{number}/{len(everything)}")
        try:
            size = size_of(disc)
            if size not in by_size:
                continue
            same = [other for other in by_size.get(size, ())
                    if sha(other) == sha(disc)]
        except OSError:
            continue
        if not same:
            continue
        sound, theirs = _sound(disc, files), _sound(same[0])
        try:
            if sound is not None and theirs is not None and \
                    sound.stat().st_size != theirs.stat().st_size:
                continue
            _move_with_sound(disc, collection / DOUBLES, files)
        except OSError as exc:
            logger.warning(t("log_collection_move_failed"), disc.name, exc)
            continue
        found.append({"file": disc.name, "same_as": str(same[0])})
    if new[0]:
        _save_hashes(kept, hashes)
    if found:
        _append(collection / DOUBLES_LIST, ("file", "same_as"), found)
    return found


def _load_hashes(path: Path | None) -> dict:
    if path is None:
        return {}
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _save_hashes(path: Path | None, hashes: dict) -> None:
    if path is None:
        return
    try:
        part = Path(path).with_name(Path(path).name + ".part")
        part.write_text(json.dumps(hashes), encoding="utf-8")
        part.replace(path)
    except OSError:
        pass


def _append(path: Path, columns, rows) -> None:
    new = not path.exists()
    with path.open("a", encoding="utf-8-sig" if new else "utf-8",
                   newline="") as handle:
        writer = csv.DictWriter(handle, columns, delimiter=";",
                                extrasaction="ignore")
        if new:
            writer.writeheader()
        writer.writerows(rows)


def say_reasons(reasons: dict) -> str:
    """The reasons in the log, in words."""
    from . import cdg_text

    words = {cdg_text.NOT_READ: t("c11_why_none"),
             cdg_text.UNREADABLE: t("c11_why_unreadable"),
             cdg_text.NO_LINES: t("c11_why_no_lines"),
             cdg_text.OTHER_DISC: t("c11_why_stamp"),
             cdg_text.OLD_READER: t("c11_why_reader"),
             FAILED: t("c11_why_failed"), WAITING: t("c11_why_waiting"),
             "": t("c11_why_read")}
    text = ", ".join(f"{words.get(why, why)}: {count}"
                     for why, count in sorted(dict(reasons).items()))
    if text:
        logger.info(t("log_c11_reasons"), text)
    return text


def sort_languages(collection: Path, spoken: dict[str, str]) -> dict:
    """The discs of a language other than :data:`STAY` with at least
    :data:`LEAST_FOR_FOLDER` discs (read so far) to a folder of that
    language. Returns ``{language: moved}``."""
    files = index(collection)
    here = {disc.name: disc for disc in discs_in(collection, files)}
    # v1.0.170: only the discs of the collection count (not ours)
    counts = Counter(language for name, language in spoken.items()
                     if name in here and language and language not in STAY)
    # those in their folder already count too
    for language in {value for value in spoken.values()
                     if value and value not in STAY}:
        place = collection / language
        if place.is_dir():
            counts[language] += sum(1 for entry in place.iterdir()
                                    if entry.suffix.lower() == ".cdg")
    moved: dict[str, int] = {}
    rows = []
    for name, language in sorted(spoken.items()):
        if name not in here or not language or language in STAY or \
                counts[language] < LEAST_FOR_FOLDER:
            continue
        try:
            if _move_with_sound(here[name], collection / language, files):
                moved[language] = moved.get(language, 0) + 1
                rows.append({"file": name, "language": language,
                             "at": time.strftime("%Y-%m-%d %H:%M")})
        except OSError as exc:
            logger.warning(t("log_collection_move_failed"), name, exc)
    if rows:
        _append(collection / LANGUAGES_LIST, ("file", "language", "at"),
                rows)
    return moved


def cdg_done_read(discs_folder: Path) -> Path:
    from . import cdg_done

    return cdg_done.read_folder(discs_folder)


#: v1.0.198: ``reason`` in the register of a disc whose reading failed,
#: and of one that waits because a disc of its name is ours already.
FAILED, WAITING = "failed", "waiting"


def _listing_here(collection: Path) -> dict[str, list]:
    """The discs at the top of the collection: name -> [size, time]."""
    out = {}
    try:
        for entry in os.scandir(collection):
            if entry.is_file() and entry.name.lower().endswith(".cdg"):
                info = entry.stat()
                out[entry.name] = [info.st_size, info.st_mtime]
    except OSError:
        pass
    return out


def listing(collection: str) -> dict:
    """v1.0.198: a task for the computer of the storage - the listing of
    the collection (names, sizes, times; nothing opened)."""
    from . import test_board

    test_board.running(CODE, phase=t("c11_listing"))
    return {"listing": _listing_here(Path(collection))}


def check(collection: str, discs_folder: str, ours: list,
          names: list, readings: bool = True) -> dict:
    """v1.0.198: a task for the computer of the storage - the discs
    ``names`` (new or changed) looked at once: a double of ours (moved
    aside), waiting (a disc of its name is ours), or read and kept (and
    complete), or why not. Names back."""
    from . import cdg, cdg_text, test_board

    collection, discs_folder = Path(collection), Path(discs_folder)
    mine = []
    for folder in ours:
        try:
            mine += [entry for entry in Path(folder).iterdir()
                     if entry.is_file() and entry.suffix.lower() == ".cdg"]
        except OSError:
            continue
    files = index(collection)
    found = doubles(collection, mine, lambda: False, lambda text: None,
                    files, collection / SHA_FILE, only=names)
    moved = {item["file"]: item["same_as"] for item in found}
    taken = {disc.name.lower() for disc in mine}
    kept = cdg_text.kept_stems(discs_folder) if readings else set()
    rows = {}
    for number, name in enumerate(names, 1):
        if number % 2000 == 0:
            test_board.running(CODE, done=number, total=len(names),
                               phase=t("c11_to_read"))
        if name in moved:
            rows[name] = {"double_of": Path(moved[name]).name,
                          "reason": cdg_text.NOT_READ}
            continue
        disc = collection / name
        try:
            info = disc.stat()
        except OSError:
            continue
        row = {"size": info.st_size, "mtime": info.st_mtime,
               "double_of": ""}
        if name.lower() in taken:
            row["reason"] = WAITING
        elif not readings:
            row["reason"] = ASK
        else:
            row["reason"] = cdg_text.kept_reason(
                discs_folder, disc, cdg.READER_VERSION) \
                if disc.stem in kept else cdg_text.NOT_READ
            if not row["reason"]:
                reading = cdg_text.load(discs_folder, disc) or {}
                row["complete"] = (reading.get("compare") or {}).get(
                    "complete") or ""
        rows[name] = row
    return {"rows": rows, "doubles": found}


#: v1.0.219: a reason the program's computer fills in from the register.
ASK = "?"


def read_reasons(collection: Path, discs_folder: Path, rows: dict) -> int:
    """v1.0.219: for the rows the computer of the storage left (:data:`ASK`)
    whether the disc was read and kept (and complete), from the register;
    how many."""
    from . import cdg, cdg_text

    count = 0
    for name, row in rows.items():
        if row.get("reason") != ASK:
            continue
        disc = Path(collection) / name
        row["reason"] = cdg_text.kept_reason(
            discs_folder, disc, cdg.READER_VERSION,
            now={"size": int(row["size"]),
                 "mtime": round(float(row["mtime"]), 1)})
        if not row["reason"]:
            reading = cdg_text.raw(discs_folder, disc) or {}
            row["complete"] = (reading.get("compare") or {}).get(
                "complete") or ""
        count += 1
    return count


def register(context, cancelled) -> tuple[Path, list[dict]]:
    """v1.0.198: the register of the collection brought up to date - only
    what is new or changed is looked at (the first time everything, once).
    Returns its file and the doubles moved aside now."""
    from . import (cdg_survey, cdg_truth, song_db, storage_host,
                   update_hold, video_trial, work_queue)

    collection = Path(folder_of(context))
    discs_folder = Path(video_trial.videos_folder(context)) / \
        cdg_truth.CD_FOLDER
    path = song_db.path_of(context.paths.config_dir)
    commands = work_queue.queue_for(context).ensure().root / "commands"
    db = song_db.connect(path)
    try:
        try:
            stamp = str(collection.stat().st_mtime)
        except OSError:
            stamp = ""
        if song_db.count(db, song_db.COLLECTION) and stamp and \
                song_db.meta(db, "collection_mtime") == stamp:
            return path, []
        with update_hold.hold(commands, CODE, t("c11_hold_register")):
            got = storage_host.ask(context, "c11_listing",
                                   {"collection": str(collection)},
                                   cancelled, CODE)
            found = (got or {}).get("listing") if got else None
            if found is None:
                found = _listing_here(collection)
            new, gone = song_db.changed(db, song_db.COLLECTION,
                                        {name: (int(size), float(mtime))
                                         for name, (size, mtime)
                                         in found.items()})
            logger.info(t("log_c11_register"), len(found), len(new),
                        len(gone))
            moved: list = []
            if new and not cancelled():
                args = {"collection": str(collection),
                        "discs_folder": str(discs_folder),
                        "ours": [str(discs_folder),
                                 str(cdg_done_read(discs_folder))],
                        "names": sorted(new), "readings": False}
                got = storage_host.ask(context, "c11_check", args,
                                       cancelled, CODE)
                if got is None:
                    got = check(**args)
                rows = dict(got.get("rows") or {})
                read_reasons(collection, discs_folder, rows)
                spoken = cdg_survey.load_languages(discs_folder)
                for name, row in rows.items():
                    if spoken.get(name):
                        row["language"] = spoken[name]
                # what the interim passes went over before the register
                state = _interim_state(work_queue.queue_for(context).root)
                for name in state.pop("done", ()) or ():
                    if name in rows:
                        rows[name]["interim_at"] = time.time()
                _save_interim_state(work_queue.queue_for(context).root,
                                    state)
                song_db.put(db, song_db.COLLECTION, rows)
                moved = list(got.get("doubles") or [])
            if not cancelled():
                try:
                    song_db.set_meta(db, "collection_mtime",
                                     collection.stat().st_mtime)
                except OSError:
                    pass
        return path, moved
    finally:
        db.close()


def _interim_state(queue_root: Path) -> dict:
    try:
        found = json.loads((Path(queue_root) / INTERIM_STATE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _save_interim_state(queue_root: Path, state: dict) -> None:
    path = Path(queue_root) / INTERIM_STATE
    try:
        part = path.with_name(path.name + ".part")
        part.write_text(json.dumps(state), encoding="utf-8")
        part.replace(path)
    except OSError:
        pass


def last_pass(context, report, cancelled, learn_first: bool = False,
              code: str = INTERIM_CODE) -> str:
    """The last pass over discs of the collection read: the interim one
    (``learn_first`` False: the discs read since the one before, with the
    table as learned while reading) or the one at the end (every disc read
    that is not complete, learned anew)."""
    from . import (cdg_glyphs, cdg_survey, cdg_text, cdg_truth,
                   counterparts, test_board, video_trial, work_queue)
    from . import __version__

    collection = folder_of(context)
    if collection is None:
        return ""
    collection = Path(collection)
    discs_folder = Path(video_trial.videos_folder(context)) / \
        cdg_truth.CD_FOLDER
    queue = work_queue.queue_for(context).ensure()
    state = _interim_state(queue.root)
    if state.get("seq") is not None:
        work_queue.SEQ_AS = int(state["seq"])
    test_board.running(code, phase=t("c11_listing"))
    # v1.0.198: what was read, from the register - not looked for again
    from . import song_db

    path = song_db.path_of(context.paths.config_dir)
    db = song_db.connect(path)
    try:
        where = "reason='' AND double_of=''" + (
            "" if learn_first else " AND interim_at IS NULL")
        ready = song_db.names(db, song_db.COLLECTION,
                              where + " AND complete<>'yes'")
        complete = song_db.names(db, song_db.COLLECTION,
                                 where + " AND complete='yes'")
    finally:
        db.close()
    there = None if learn_first else {
        "ready": ready,
        "complete": {name: {"complete": "yes"} for name in complete}}
    discs = sorted(collection / name for name in ready + complete)
    if not discs:
        return t("c11_interim_none")
    logger.info(t("log_c11_interim_begins"), code, len(discs))
    table = cdg_glyphs.Table.load(cdg_glyphs.table_path(
        cdg_text.folder_of(discs_folder)))
    spoken = cdg_survey.load_languages(discs_folder)
    lyrics: dict = {}
    if learn_first:
        # the end: learned anew with the lyrics kept
        from . import lyrics_fetch

        for disc in discs:
            lyrics[disc.name] = lyrics_fetch.load_cached(
                *cdg_truth.search_names(disc))
    rows = cdg_survey.final_pass(
        discs_folder, discs, table, lyrics, {}, report, cancelled,
        queue=queue,
        version=__version__, code=code,
        first=counterparts.first_discs(context), learn_first=learn_first,
        prepared=there)
    if cancelled():
        return t("c11_interim_stopped")
    for row in rows:
        if row.get("language"):
            spoken[row["file"]] = row["language"]
    fresh = cdg_survey.load_languages(discs_folder)   # meanwhile written
    fresh.update(spoken)
    cdg_survey.save_languages(discs_folder, fresh)
    from . import cdg_fonts

    place = cdg_fonts.control_folder(discs_folder)
    place.mkdir(parents=True, exist_ok=True)
    slug = code.lower().replace(".", "")
    cdg_survey._write_rows(place / f"{slug}.csv", rows)
    complete = sum(1 for row in rows if row.get("complete") == "yes")
    # v1.0.198: ticked off in the register
    now = time.time()
    db = song_db.connect(path)
    try:
        song_db.put(db, song_db.COLLECTION, {
            row["file"]: {"complete": row.get("complete") or "",
                          "interim_at": now,
                          **({"language": row["language"]}
                             if row.get("language") else {})}
            for row in rows if row.get("file")})
    finally:
        db.close()
    logger.info(t("log_c11_interim_done"), code, len(rows), complete)
    return t("c11_interim_report").format(
        discs=len(rows), complete=complete,
        place=place / f"{slug}.csv") + "\n\n" + \
        cdg_survey.report_text(code, rows, place / f"{slug}.csv")


def interim(context, report, cancelled) -> str:
    """The interim pass, as a test of its own (:mod:`modules.test_child`
    ``target``)."""
    return last_pass(context, report, cancelled, learn_first=False)


class Interim:
    """The interim pass in a process beside the reading."""

    def __init__(self, context, cancelled) -> None:
        self.context, self.cancelled = context, cancelled
        self.thread: threading.Thread | None = None

    def busy(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def start(self) -> bool:
        if self.busy() or self.cancelled():
            return False
        self.thread = threading.Thread(target=self._run, daemon=True,
                                       name="c11-interim")
        self.thread.start()
        return True

    #: The reading has its run number this soon after its start (s).
    SEQ_WAIT_S = 300.0

    def _run(self) -> None:
        from types import SimpleNamespace

        from . import test_board, test_child, work_queue

        # the place in the line of the reading, for the rounds of the pass
        began = time.monotonic()
        while test_board.run_of(CODE) is None and not self.cancelled() \
                and time.monotonic() - began < self.SEQ_WAIT_S:
            time.sleep(2)
        queue_root = work_queue.queue_for(self.context).ensure().root
        state = _interim_state(queue_root)
        seq = test_board.run_of(CODE)
        if seq is not None:
            state["seq"] = seq
            _save_interim_state(queue_root, state)
        if self.cancelled():
            return

        try:
            text = test_child.run(SimpleNamespace(code=INTERIM_CODE),
                                  self.context, lambda *parts: None,
                                  self.cancelled,
                                  target="modules.cd_collection:interim")
            logger.info(t("log_c11_interim_text"), text.split("\n")[0])
        except work_queue.Paused:
            # v1.0.197: paused - it goes on at the next start
            logger.info(t("log_c11_interim_paused"))
        except Exception:  # noqa: BLE001 - the reading goes on
            logger.exception(t("log_c11_interim_failed"))

    def join(self) -> None:
        if self.thread is not None:
            self.thread.join()


def run(context, report, cancelled) -> str:
    from . import cdg_survey, cdg_truth, video_trial

    collection = folder_of(context)
    if collection is None or not Path(collection).is_dir():
        return t("c11_no_folder").format(folder=collection or FOLDER)
    collection = Path(collection)
    videos_folder = video_trial.videos_folder(context)
    discs_folder = Path(videos_folder) / cdg_truth.CD_FOLDER
    from . import portions, work_queue

    queue_root = work_queue.queue_for(context).ensure().root
    # v1.0.198 (the owner: doubles and the rest only when there is
    # something new; a list on which what happened is ticked off): the
    # register of the collection, brought up to date
    from . import song_db

    report(0, f"{CODE} {t('c11_listing')}", 0, 1)
    path, found = register(context, cancelled)
    if cancelled():
        return t("c11_stopped")
    db = song_db.connect(path)
    try:
        say_reasons(song_db.reasons(db, song_db.COLLECTION))
        waiting = len(song_db.names(db, song_db.COLLECTION,
                                    "reason=? AND double_of=''",
                                    (WAITING,)))
        # the discs never read first, those that failed last
        todo = song_db.names(db, song_db.COLLECTION,
                             "reason NOT IN ('', ?, ?) AND double_of=''",
                             (WAITING, FAILED))
        todo += song_db.names(db, song_db.COLLECTION,
                              "reason=? AND double_of=''", (FAILED,))
    finally:
        db.close()
    everything = [collection / name for name in todo]
    # v1.0.172: portions of portions.SIZE (500). v1.0.182 (the owner: on
    # to the next 500 when the first is nearly done, so the line never
    # runs dry): the next portion is taken while the last rounds of this
    # one go out, in the same run
    size = int(settings(context.paths.config_dir).get("portion")
               or portions.SIZE)
    chosen, name, left = portions.take(queue_root, CODE, everything, size)
    rest = list(everything[len(chosen):])
    names = [name]
    going = [list(chosen)]
    # v1.0.235: the block says all that is left, not only these portions
    from . import test_board

    test_board.after(CODE, len(rest))

    # v1.0.190: the interim pass - now (what was read so far) and every
    # INTERIM_EVERY portions
    beside = Interim(context, cancelled)
    beside.start()

    def more() -> list:
        if not rest:
            return []
        part, next_name, _left = portions.take(queue_root, CODE, rest, size)
        del rest[:len(part)]
        test_board.after(CODE, len(rest))
        names.append(next_name)
        going.append(list(part))
        if len(going) % INTERIM_EVERY == 1:
            beside.start()
        return part

    parts = [t("c11_report").format(
        doubles=len(found), place=collection / DOUBLES,
        portion=len(chosen), waiting=waiting)]
    if chosen and not cancelled():
        def kept_one(disc) -> None:
            from . import cdg

            from . import __version__

            song_db.tick(path, song_db.COLLECTION, disc.name, reason="",
                         reader=cdg.READER_VERSION, read_at=time.time(),
                         version=__version__)

        def failed_one(disc) -> None:
            song_db.tick(path, song_db.COLLECTION, disc.name, reason=FAILED)

        parts.append(cdg_survey.run(context, report, cancelled,
                                    chosen=chosen, code=CODE, fonts=False,
                                    more=more, last_pass=False,
                                    on_kept=kept_one, on_failed=failed_one))
    beside.join()
    if not rest and not cancelled():
        # v1.0.190: every disc read that is not complete, once more with
        # all that was learned
        parts.append(last_pass(context, report, cancelled, learn_first=True,
                               code=CODE))
    if rest and not cancelled():
        portions.again(queue_root, CODE)
    parts.append(t("c11_portions").format(
        names=", ".join(names), done=len(everything) - len(rest),
        left=len(rest)))
    if not cancelled():
        moved = sort_languages(collection,
                               cdg_survey.load_languages(discs_folder))
        parts.append(t("c11_languages").format(
            moved=", ".join(f"{language}: {count}" for language, count
                            in sorted(moved.items())) or "-",
            least=LEAST_FOR_FOLDER))
    return "\n\n".join(parts)
