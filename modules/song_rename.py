"""v1.0.365: the files of a song under its real name (C.24), with all that
goes by the name of a file.

A name of a file is one thing, wherever it stands: a disc of the collection
and its copy at 100 % share their reading. So all files of one name go
together, with what stands beside them (sound, timing, text, voice,
karaoke version, what the language model was asked), or none does. The
computer of the storage does that on its own disk (:func:`on_disk`), never
over another file; then the register follows (:func:`in_register`):
readings, discs, files, lyrics, links, what the guests asked for.

Every name of before is in ``nakijken\\namen\\hernoemd.csv``;
:func:`undo` gives them back.
"""
from __future__ import annotations

import csv
import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Sequence

from . import song_names
from .translations import t

logger = logging.getLogger(__name__)

TASK = "rename_songs"
LOG = "hernoemd.csv"
FIELDS = ("at", "old", "new", "old key", "new key", "artist", "title")
PORTION = 25
STEM_MOST = 150
#: What belongs to a song by its name, beside it ...
SUFFIXES = (".cdg", ".mp3", ".mp2", ".wav", ".m4a", ".opus", ".ogg", ".flac",
            ".mp4", ".mkv", ".avi", ".webm", ".mov", ".m4v", ".timing.json",
            ".usdb.json", ".txt", ".json")
#: ... in these folders under its folder ...
UNDER = ("stem", "karaoke", "soft", "cdg_text", "nacontrole", "originelen",
         "vertaald")
#: ... in these under the media, wherever it stands itself ...
MEDIA_FOLDERS = (("karaokevideo", "karaokecd", "cdg_text"),
                 ("karaokecd_read", "cdg_text"),
                 ("karaokecd_read", "nacontrole"))
#: ... and with the open words: ``cd_<name>.json``.
OPEN_FOLDERS = ("open", "for_chat", "answers", "answers_haiku",
                "answers_haiku2", "answers_llm")
#: Lists of names of files the program keeps.
LISTS = ("cdg_again.json", "vaste_set_cd.txt", "counterparts.json",
         "e25_songs.json", "e32_songs.json")
_BRACKETS = re.compile(r"\[[^\]]*\]|\([^)]*\)|\{[^}]*\}")


# ---------------------------------------------------------------- the names

def new_stem(stem: str, artist: str, title: str) -> str:
    """The name of a file under the real name, with what stood in brackets
    (the maker, "with vocals") where it stood."""
    from . import library

    bare = library._TWIN.sub("", stem)
    pieces = [piece.strip() for piece in bare.split(" - ") if piece.strip()]
    if len(pieces) > 2 and library._CODE.match(pieces[0]):
        pieces = pieces[1:]
    first, rest = pieces[0], " - ".join(pieces[1:])
    if song_names.turned(stem):
        first, rest = pieces[-1], " - ".join(pieces[:-1])

    def extras(text: str, name: str) -> str:
        said = song_names.letters(name)
        kept = [piece for piece in _BRACKETS.findall(text)
                if song_names.letters(piece) and
                song_names.letters(piece) not in said]
        return "".join(f" {piece}" for piece in kept)

    return (f"{artist}{extras(first, artist)} - "
            f"{title}{extras(rest, title)}")


def plan(db, keys: Sequence[str], what: dict) -> dict[str, str]:
    """``{name of a file: its new name}`` of the files of these songs."""
    from . import library

    out: dict[str, str] = {}
    apart = (*song_names.KARAFUN, *song_names.APART)
    for key in keys:
        for (name,) in db.execute(
                "SELECT DISTINCT name FROM file WHERE song_key=? AND "
                "status='present' AND place NOT IN (?,?,?)",
                (key, *apart)).fetchall():
            if db.execute("SELECT 1 FROM file WHERE name=? AND status="
                          "'present' AND place IN (?,?,?)",
                          (name, *apart)).fetchone():
                continue                # (one of that name keeps its own)
            stem = library.stem_of(name)
            stem_new = new_stem(stem, what["artist"], what["title"])
            if len(stem_new) > STEM_MOST or library.key_of(
                    *library.names_of(stem_new + ".cdg")) != what["key"]:
                continue
            if stem_new != stem:
                out[name] = stem_new + name[len(stem):]
    return out


def _free(db, new: str, old: str, taken: set) -> str:
    """``new``, or with a number behind it when another file has it."""
    from . import library

    stem = library.stem_of(new)
    end = new[len(stem):]
    for number in range(1, 30):
        name = new if number == 1 else f"{stem} ({number}){end}"
        if name.lower() == old.lower():
            return name
        if name.lower() not in taken and not db.execute(
                "SELECT 1 FROM file WHERE name=? COLLATE NOCASE AND "
                "status='present'", (name,)).fetchone() and not db.execute(
                "SELECT 1 FROM reading WHERE name IN (?,?) AND data IS NOT "
                "NULL", (name, f"{library.stem_of(name)}.json")).fetchone():
            return name
    return old


# ------------------------------------------------- on the storage's computer

def on_disk(units: list, media: str) -> dict:
    """Task: ``[{"old", "new", "folders"}]`` (names without suffix) on the
    own disk; ``{"done": [old], "left": {old: why}}``."""
    from . import open_words, test_board

    done, left = [], {}
    base = Path(media)
    for number, unit in enumerate(units):
        test_board.running(song_names.CODE, done=number, total=len(units),
                           phase=t("c24_phase_rename"))
        old, new = unit["old"], unit["new"]
        folders = [Path(folder) for folder in unit["folders"]]
        folders += [folder / name for folder in list(folders)
                    for name in UNDER]
        folders += [base.joinpath(*parts) for parts in MEDIA_FOLDERS]
        pairs = [(folder / f"{old}{end}", folder / f"{new}{end}")
                 for folder in dict.fromkeys(folders) for end in SUFFIXES]
        asked = base / open_words.FOLDER
        pairs += [(asked / name / f"{kind}_{old}.json",
                   asked / name / f"{kind}_{new}.json")
                  for name in OPEN_FOLDERS for kind in ("cd", "video")]
        pairs = [pair for pair in pairs if pair[0].is_file()]
        why = _all_or_none(pairs, old.lower() == new.lower())
        if why:
            left[old] = why
            continue
        for name in OPEN_FOLDERS[:2]:
            for kind in ("cd", "video"):
                _name_in(asked / name / f"{kind}_{new}.json", old, new)
        done.append(old)
    return {"done": done, "left": left}


def _all_or_none(pairs: list, same: bool) -> str:
    """Every file to its new name, or all back; why not, else ""."""
    if not pairs:
        return "gone"
    if not same and any(new.exists() for _old, new in pairs):
        return "taken"
    went = []
    for old, new in pairs:
        try:
            os.rename(old, new)
            went.append((old, new))
        except OSError as exc:
            for back, there in reversed(went):
                os.rename(there, back)
            return f"{type(exc).__name__}: {exc.strerror or ''}"[:80]
    return ""


def _name_in(path: Path, old: str, new: str) -> None:
    """The open words say themselves whose they are."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("name") != old:
            return
        data["name"] = new
        info = path.stat()
        path.write_text(json.dumps(data, ensure_ascii=False),
                        encoding="utf-8")
        os.utime(path, (info.st_atime, info.st_mtime))
    except (OSError, ValueError, AttributeError):
        pass


# ------------------------------------------------------------- the register

def in_register(db, names: dict[str, str], keys: Sequence[str],
                artist: str, title: str) -> int:
    """The files ``names`` (old: new) were renamed: everything in the
    register follows; how many files."""
    from . import library, lyrics_fetch, song_store

    now = time.time()
    new_key = library.key_of(artist, title)
    tables = {row[0] for row in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    before = {tuple(row) for name in names for row in db.execute(
        "SELECT path, size, mtime, sound, timing FROM file WHERE name=? AND "
        "status='present'", (name,))}
    spoken = {library.names_of(path) for path, *_rest in before}
    for old, new in names.items():
        old_stem, new_stem_ = library.stem_of(old), library.stem_of(new)
        for one, two in {(old, new), (f"{old_stem}.json",
                                      f"{new_stem_}.json")}:
            db.execute("DELETE FROM reading WHERE name=? AND data IS NULL "
                       "AND ?<>? COLLATE NOCASE", (two, one, two))
            for place, blob in db.execute(
                    "SELECT place, data FROM reading WHERE name=? AND data "
                    "IS NOT NULL", (one,)).fetchall():
                data = song_store.unpack(blob)
                if isinstance(data, dict) and data.get("file") == one:
                    data["file"] = two
                    db.execute("UPDATE reading SET data=? WHERE place=? AND "
                               "name=?", (song_store.pack(data), place, one))
            db.execute("UPDATE reading SET name=? WHERE name=?", (two, one))
        db.execute("UPDATE OR IGNORE discs SET name=? WHERE name=?",
                   (new, old))
        db.execute("UPDATE discs SET double_of=? WHERE double_of=?",
                   (new, old))
    rows, moves = [], []
    for path, size, mtime, sound, timing in sorted(before):
        name = library._parts(path)[-1]
        new = names[name]
        stem, stem_new = library.stem_of(name), library.stem_of(new)

        def beside(text: str, stem=stem, stem_new=stem_new) -> str:
            folder = text[:len(text) - len(library._parts(text)[-1])] \
                if text else ""
            last = library._parts(text)[-1] if text else ""
            return folder + stem_new + last[len(stem):] \
                if last.startswith(stem) else text
        target = path[:len(path) - len(name)] + new
        rows.append([target, size, mtime, beside(sound), beside(timing)])
        moves.append((path, target))
    touched = library.drop(db, [old for old, _new in moves])
    touched |= library.put(db, rows)
    for old, new in moves:
        db.execute("UPDATE file SET moved_to=? WHERE path=?", (new, old))
        library.event(db, old, "renamed", new)
    # the lyrics are kept under artist and title
    cache = lyrics_fetch.cache_key(artist, title)
    if not db.execute("SELECT 1 FROM lyrics WHERE cache_key=? AND source="
                      "'reference.json'", (cache,)).fetchone():
        for one in sorted({lyrics_fetch.cache_key(*name) for name in spoken
                           if name[1]} - {cache}):
            if db.execute("SELECT 1 FROM lyrics WHERE cache_key=? AND "
                          "source='reference.json'", (one,)).fetchone():
                db.execute("DELETE FROM lyrics WHERE cache_key=? AND "
                           "source='nothing.json'", (cache,))
                db.execute(
                    "INSERT OR IGNORE INTO lyrics (cache_key, source, "
                    "song_key, data, fetched_at, chosen) SELECT ?, source, "
                    "?, data, fetched_at, chosen FROM lyrics WHERE "
                    "cache_key=?", (cache, new_key, one))
                break
    # and the song itself: the other spellings are this one (KaraFun's
    # files too, that keep their name)
    artist_key = new_key.partition(" - ")[0]
    for key in keys:
        if key == new_key:
            db.execute("UPDATE song SET title=? WHERE key=?", (title, key))
            continue
        if db.execute("SELECT 1 FROM song WHERE key=?", (key,)).fetchone():
            library._move_song(db, key, new_key, artist_key, artist, title,
                               now)
        else:
            db.execute("UPDATE lyrics SET song_key=? WHERE song_key=?",
                       (new_key, key))
        for table in ("kate_asked", "kate_lyrics"):
            if table in tables:
                db.execute(f"UPDATE OR IGNORE {table} SET song_key=? WHERE "
                           "song_key=?", (new_key, key))
        touched.discard(key)
    db.execute("UPDATE artist SET name=? WHERE key=?", (artist, artist_key))
    library.settle(db, sorted(touched | {new_key}))
    return len(rows)


# -------------------------------------------------------------- all together

def _in_work(queue) -> str:
    """Every round waiting or being done, as text: a file one of them names
    is left for another time."""
    out = []
    for folder in (queue.jobs, queue.claimed):
        for path in Path(folder).glob("*.json"):
            try:
                out.append(path.read_text(encoding="utf-8"))
            except OSError:
                continue
    return "\n".join(out)


def _named(stem: str, text: str) -> bool:
    return json.dumps(stem)[1:-1] in text or \
        json.dumps(stem, ensure_ascii=False)[1:-1] in text


def carry_out(context, rows: list[dict], cancelled) -> dict:
    """The songs ``rows`` of :func:`modules.song_names.run` under their
    name: ``{"songs", "files", "left": {name: why}}``."""
    from . import library, song_db, storage_host, test_board, work_queue

    config_dir = Path(context.paths.config_dir)
    queue = work_queue.queue_for(context).ensure()
    media = str(library.media_of(context))
    out: dict = {"songs": 0, "files": 0, "left": {}}
    for start in range(0, len(rows), PORTION):
        if cancelled():
            break
        test_board.running(song_names.CODE, done=start, total=len(rows),
                           phase=t("c24_phase_rename"))
        busy = _in_work(queue)
        db = library.connect(song_db.path_of(config_dir))
        try:
            units, songs, taken = {}, [], set()
            for row in rows[start:start + PORTION]:
                names = {}
                for old, new in row["files"].items():
                    if _named(library.stem_of(old), busy):
                        out["left"][old] = "in work"
                        continue
                    new = _free(db, new, old, taken)
                    if new == old:
                        continue
                    folders = sorted({
                        path[:len(path) - len(old) - 1] for (path,) in
                        db.execute("SELECT path FROM file WHERE name=? AND "
                                   "status='present'", (old,))})
                    if library.stem_of(old) in units or not folders:
                        out["left"][old] = "one name, two songs"
                        continue
                    taken.add(new.lower())
                    names[old] = new
                    units[library.stem_of(old)] = {
                        "old": library.stem_of(old),
                        "new": library.stem_of(new), "folders": folders}
                if names:
                    songs.append((row, names))
        finally:
            db.close()
        if not units:
            continue
        got = storage_host.ask(context, TASK, {
            "units": list(units.values()), "media": media}, lambda: False,
            song_names.CODE)
        if not isinstance(got, dict) or "done" not in got:
            out["left"].update({stem: "storage away" for stem in units})
            break
        out["left"].update(got["left"])
        _follow(context, songs, set(got["done"]), out,
                {stem: unit["folders"] for stem, unit in units.items()})
    return out


def _follow(context, songs: list, done: set, out: dict,
            folders: dict) -> None:
    from . import library, song_db, storage_host

    config_dir = Path(context.paths.config_dir)
    db = library.connect(song_db.path_of(config_dir))
    log, given, pairs, wrong = [], {}, {}, {}
    try:
        for row, names in songs:
            names = {old: new for old, new in names.items()
                     if library.stem_of(old) in done}
            if not names:
                continue
            try:
                with library._LOCK, db:
                    out["files"] += in_register(db, names, row["keys"],
                                                row["artist"], row["title"])
            except Exception:  # noqa: BLE001 - then its files go back
                logger.exception(t("log_c24_register_failed"), row["title"])
                wrong.update(names)
                continue
            out["songs"] += 1
            pairs.update({library.stem_of(old): library.stem_of(new)
                          for old, new in names.items()})
            given.update({key: [row["artist"], row["title"]]
                          for key in row["keys"] if key != row["key"]})
            log += [[time.strftime("%Y-%m-%d %H:%M:%S"), old, new,
                     " | ".join(row["keys"]), row["key"], row["artist"],
                     row["title"]] for old, new in names.items()]
            # (kept at once: what went is never without its way back)
            _keep_log(context, log)
            log = []
    finally:
        db.close()
        _keep_given(config_dir, given)
        _keep_lists(context, pairs)
    if wrong:
        out["left"].update({old: "register" for old in wrong})
        storage_host.ask(context, TASK, {
            "units": [{"old": library.stem_of(new),
                       "new": library.stem_of(old), "folders":
                       folders[library.stem_of(old)]}
                      for old, new in wrong.items()],
            "media": str(library.media_of(context))}, lambda: False,
            song_names.CODE)


def _log_path(context) -> Path:
    return Path(context.paths.root) / "nakijken" / "namen" / LOG


def _keep_log(context, rows: list) -> None:
    path = _log_path(context)
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with open(path, "a", encoding="utf-8-sig" if new else "utf-8",
              newline="") as sheet:
        writer = csv.writer(sheet, delimiter=";")
        if new:
            writer.writerow(FIELDS)
        writer.writerows(rows)


def _keep_given(config_dir: Path, given: dict, gone=()) -> None:
    from . import library

    if not given and not gone:
        return
    path = Path(config_dir) / library.REAL_NAMES
    data = {key: name for key, name in
            {**library.real_names(config_dir), **given}.items()
            if key not in gone}
    spare = path.with_suffix(".tmp")
    spare.write_text(json.dumps(data, ensure_ascii=False, indent=0),
                     encoding="utf-8")
    spare.replace(path)


def _keep_lists(context, pairs: dict[str, str]) -> None:
    """The names in the lists the program keeps (:data:`LISTS`)."""
    from . import work_queue

    folders = (Path(context.paths.config_dir), work_queue.data_root(
        work_queue.queue_for(context).ensure()))
    for path in (folder / name for folder in folders for name in LISTS):
        try:
            text = now = path.read_text(encoding="utf-8-sig")
        except OSError:
            continue
        for old, new in pairs.items():
            for one, two in ((json.dumps(old)[1:-1], json.dumps(new)[1:-1]),
                             (json.dumps(old, ensure_ascii=False)[1:-1],
                              json.dumps(new, ensure_ascii=False)[1:-1])) \
                    if path.suffix == ".json" else ((old, new),):
                # (a whole name: it ends at its suffix, a quote or a line)
                now = re.sub(r'(?m)(^|")' + re.escape(one) +
                             r'(?=\.[a-z0-9]{2,4}\b|"|$)',
                             lambda found, two=two: found.group(1) + two,
                             now)
        if now != text:
            spare = path.with_suffix(".tmp")
            spare.write_text(now, encoding="utf-8")
            spare.replace(path)


def undo(context, which, cancelled) -> int:
    """The names of before back: ``which`` new names, or ``"all"``."""
    from . import library, song_db, storage_host

    config_dir = Path(context.paths.config_dir)
    try:
        with open(_log_path(context), encoding="utf-8-sig",
                  newline="") as sheet:
            rows = list(csv.DictReader(sheet, delimiter=";"))
    except OSError:
        return 0
    back = {row["new"]: row["old"] for row in rows}
    if which != "all":
        back = {new: old for new, old in back.items() if new in which}
    count = 0
    items = list(back.items())
    for start in range(0, len(items), PORTION):
        if cancelled():
            break
        db = library.connect(song_db.path_of(config_dir))
        try:
            units = [{"old": library.stem_of(new),
                      "new": library.stem_of(old), "folders": sorted({
                          path[:len(path) - len(new) - 1] for (path,) in
                          db.execute("SELECT path FROM file WHERE name=? "
                                     "AND status='present'", (new,))})}
                     for new, old in items[start:start + PORTION]]
        finally:
            db.close()
        got = storage_host.ask(context, TASK, {
            "units": [unit for unit in units if unit["folders"]],
            "media": str(library.media_of(context))}, lambda: False,
            song_names.CODE)
        done = set((got or {}).get("done") or ())
        names = {new: old for new, old in items[start:start + PORTION]
                 if library.stem_of(new) in done}
        _keep_given(config_dir, {}, {library.key_of(
            *library.names_of(old)) for old in names.values()})
        db = library.connect(song_db.path_of(config_dir))
        try:
            for new, old in names.items():
                artist, title = library.names_of(old)
                with library._LOCK, db:
                    count += in_register(db, {new: old}, [], artist, title)
        finally:
            db.close()
        _keep_log(context, [[time.strftime("%Y-%m-%d %H:%M:%S"), new, old,
                             "undo", "", "", ""] for new, old in
                            names.items()])
        _keep_lists(context, {library.stem_of(new): library.stem_of(old)
                              for new, old in names.items()})
    return count
