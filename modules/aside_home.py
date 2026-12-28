"""M.20 (v1.0.335) - what was put aside lies in one place on the storage,
and the register knows where every file went.

The owner, 26 December: "Op de opslag kan het wel blijven, maar wel in de
root folder, anders kan ik het slecht terug vinden". Until then
``_to_delete`` lay in ``kt_media`` and in ``kt_media\\karaokevideo``.
:func:`modules.library.aside_of` is the one place now, the root of the
storage; this moves what was put aside before there, once:

* on the computer of the storage, on its own disk (:func:`gather`, never
  over the network, nothing deleted, nothing written over);
* the register follows: ``file.moved_to`` of what lay there, and (the files
  that went before v1.0.334 kept it) of every file gone whose name and size
  are found in one other place (:func:`fill_in`).
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import threading
import time
from pathlib import Path, PureWindowsPath

from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.20"
STATE = "aside_home.json"


def _merge(source: Path, target: Path, went: list) -> None:
    """``source`` to ``target``; a folder that is there takes what is in
    it, a file never goes over another."""
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(source), str(target))
        went.append([str(source), str(target)])
        return
    if source.is_dir() and target.is_dir():
        for part in sorted(source.iterdir()):
            _merge(part, target / part.name, went)
        try:
            source.rmdir()              # empty now
        except OSError:
            pass
        return
    number, free = 2, target
    while free.exists():
        free = target.with_name(f"{target.stem} ({number}){target.suffix}")
        number += 1
    shutil.move(str(source), str(free))
    went.append([str(source), str(free)])


def gather(media: str) -> dict:
    """Task: every ``_to_delete`` in the media to the root; ``{"went":
    [[from, to], ...], "files": [[path, size], ...], "failed": [...]}``
    (``files``: what lies aside now)."""
    from . import library, test_board

    media, went, failed = Path(media), [], []
    root = library.aside_of(media)
    places = [media / library.ASIDE] + sorted(
        path / library.ASIDE for path in media.iterdir() if path.is_dir()
        and path.name != library.ASIDE)
    for place in places:
        if place == root or not place.is_dir():
            continue
        for part in sorted(place.iterdir()):
            test_board.running(CODE, done=len(went), phase=t("m20_moving"))
            try:
                _merge(part, root / part.name, went)
            except OSError as exc:
                failed.append(f"{part}: {exc}"[:200])
        try:
            place.rmdir()
        except OSError:
            pass
    files = []
    for top, _dirs, names in os.walk(root):
        for name in names:
            path = os.path.join(top, name)
            try:
                files.append([path, os.path.getsize(path)])
            except OSError:
                continue
    return {"went": went, "files": files, "failed": failed}


def _name(path: str) -> str:
    return PureWindowsPath(path).name.lower()


def follow(db, went) -> int:
    """``moved_to`` of what lay in a folder that went."""
    count = 0
    for old, new in went:
        for path, there in db.execute(
                "SELECT path, moved_to FROM file WHERE moved_to = ? OR "
                "substr(moved_to, 1, ?) IN (?, ?)",
                (old, len(old) + 1, old + "\\", old + "/")).fetchall():
            db.execute("UPDATE file SET moved_to=? WHERE path=?",
                       (new + there[len(old):], path))
            count += 1
    return count


def fill_in(db, files) -> int:
    """Every file gone without a word where to: where one file of its name
    and size is (among those present, and ``files`` that lie aside), or a
    song that went to ``carnaval_read`` (the register has its timing)."""
    from . import library

    places: dict = {}
    for path, size in list(files) + db.execute(
            "SELECT path, size FROM file WHERE status='present'").fetchall():
        places.setdefault((_name(path), size), []).append(path)
    ending = ".timing.json"
    read = {_name(path)[:-len(ending)]: path[:-len(ending)] for (path,) in
            db.execute("SELECT path FROM file WHERE status='present' AND "
                       "place=?", (library.READ_MP3,))
            if path.lower().endswith(ending)}
    count = 0
    for path, size, kind in db.execute(
            "SELECT path, size, kind FROM file WHERE status='gone' AND "
            "COALESCE(moved_to, '')=''").fetchall():
        found = places.get((_name(path), size)) or []
        name = PureWindowsPath(path)
        there = found[0] if len(found) == 1 else ""
        if not there and kind == "mp3" and name.stem.lower() in read:
            there = read[name.stem.lower()] + name.suffix
        if there and there != path:
            db.execute("UPDATE file SET moved_to=? WHERE path=?",
                       (there, path))
            count += 1
    return count


def run_once(context) -> dict | None:
    from . import carnaval_mp3, library, song_db, storage_host, test_board

    config_dir = Path(context.paths.config_dir)
    base = song_db.path_of(config_dir)
    if (config_dir / STATE).exists() or not base.exists() or \
            not storage_host.settings(config_dir):
        return None
    try:
        got = storage_host.ask(
            context, "aside_home",
            {"media": str(carnaval_mp3.media_root(context))},
            lambda: False, CODE, keep_free=False)
        if isinstance(got, dict) and isinstance(got.get("result"), dict):
            got = got["result"]
        if not isinstance(got, dict) or "went" not in got:
            return None                 # the next hour again
        with library._LOCK:
            db = library.connect(base)
            try:
                with db:
                    counts = {"followed": follow(db, got["went"]),
                              "found": fill_in(db, got.get("files") or [])}
            finally:
                db.close()
    except Exception:  # noqa: BLE001 - tidying, never the program
        logger.exception(t("log_m20_failed"), "-")
        return None
    finally:
        test_board.done(CODE)
    for line in got.get("failed") or []:
        logger.warning(t("log_m20_failed"), line)
    counts.update(moved=len(got["went"]), left=len(got.get("failed") or []))
    if not counts["left"]:
        (config_dir / STATE).write_text(json.dumps(
            dict(counts, at=time.time())), encoding="utf-8")
    logger.info(t("log_m20_done"), counts["moved"], counts["followed"],
                counts["found"])
    return counts


def beside(context) -> threading.Thread:
    thread = threading.Thread(target=run_once, args=(context,), daemon=True,
                              name="aside_home")
    thread.start()
    return thread
