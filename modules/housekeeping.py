"""v1.0.201: M.3 - the program clears up after itself.

The owner, 2 December: "kijk of er nog meer vervuiling is om op te ruimen.
Laat het vervolgens door het programma zelf doen. Als het een command
krijgt en die is volledig uitgevoerd, moet die worden weggehaald".

* **Commands**: a command done is taken away (:func:`done_with`; what
  came of it is in the log and in ``status.json``). The receipts of
  before (``*.taken.*``, ``*.refused.*``) go too - the program's own
  administration.
* **Everything else goes aside**, never away: into
  ``_to_delete\\clear_up_<date>`` beside the program folder
  (:func:`aside_folder`), which the owner empties himself:

  - update zips of older versions than the :data:`KEEP_VERSIONS` newest
    (and their private zips);
  - logs not written for :data:`LOG_DAYS` days;
  - left-overs in the queue folder: files of names no longer used
    (:data:`OLD_NAMES`) and folders parked by hand (``_parked_*``) after
    :data:`PARKED_DAYS` days;
  - v1.0.227: copies of videos for K.6 (``files\\k6\\<key>``) that no
    round waits for or works on, after :data:`PARKED_DAYS` days.

At every start and then once a day (:func:`keep_clearing`), on the board
as M.3 with how far it is.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import threading
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.3"
STATE = "housekeeping.json"
EVERY_S = 24 * 3600.0
#: The update zips of this many newest versions stay.
KEEP_VERSIONS = 2
LOG_DAYS = 30
PARKED_DAYS = 7
#: Files in the queue folder whose name is no longer used.
OLD_NAMES = ("c11_voorbereid.json",)
#: Receipts of commands of before v1.0.201.
RECEIPTS = ("*.taken.*", "*.refused.*")
_VERSION = re.compile(r"_v(\d+(?:\.\d+)+)\.zip$")
#: v1.0.227: the folder of a copy of a video for a round of K.6.
_COPY = re.compile(r"^[0-9a-f]{16}$")


def done_with(path: Path) -> None:
    """A command carried out: taken away."""
    try:
        Path(path).unlink()
    except OSError:
        pass


def aside_folder(root: Path, day: str | None = None) -> Path:
    """``_to_delete\\clear_up_<date>`` beside the program folder (in it
    when beside cannot be written)."""
    day = day or time.strftime("%Y%m%d")
    root = Path(root)
    outside = root.parent
    try:
        if outside != root and outside.is_dir():
            return outside / "_to_delete" / f"clear_up_{day}"
    except OSError:
        pass
    return root / "_to_delete" / f"clear_up_{day}"


def _move(path: Path, base: Path, aside: Path) -> bool:
    target = aside / Path(path).relative_to(base)
    if target.exists():
        target = target.with_name(f"{target.stem}_{int(time.time())}"
                                  f"{target.suffix}")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), str(target))
        return True
    except OSError as exc:
        logger.warning(t("log_m3_move_failed"), path, exc)
        return False


def receipts(commands: Path) -> int:
    """The receipts of commands taken away; how many."""
    gone = 0
    for pattern in RECEIPTS:
        for path in Path(commands).glob(pattern):
            if path.is_file():
                try:
                    path.unlink()
                    gone += 1
                except OSError:
                    continue
    return gone


def _key(version: str) -> tuple:
    return tuple(int(part) for part in version.split("."))


def old_updates(updates: Path, current: str) -> list[Path]:
    """The update zips (and private zips) of versions older than the
    :data:`KEEP_VERSIONS` newest; never the running one or a newer."""
    updates = Path(updates)
    found: dict[str, list[Path]] = {}
    for place in (updates, updates / "private_backups"):
        if not place.is_dir():
            continue
        for path in place.glob("KaraokeTool_*.zip"):
            match = _VERSION.search(path.name)
            if match:
                found.setdefault(match.group(1), []).append(path)
    versions = sorted(found, key=_key, reverse=True)
    keep = set(versions[:KEEP_VERSIONS])
    try:
        keep |= {version for version in versions
                 if _key(version) >= _key(current)}
    except ValueError:
        pass
    return sorted(path for version in versions if version not in keep
                  for path in found[version])


def old_logs(logs: Path, now: float | None = None) -> list[Path]:
    """Logs not written for :data:`LOG_DAYS` days (``.log`` files, and
    everything in the folders of the logs)."""
    logs = Path(logs)
    if not logs.is_dir():
        return []
    now = time.time() if now is None else now
    limit = now - LOG_DAYS * 86400.0
    out = []
    for path in logs.rglob("*"):
        try:
            if not path.is_file() or path.stat().st_mtime >= limit:
                continue
        except OSError:
            continue
        if path.parent != logs or path.suffix.lower() == ".log":
            out.append(path)
    return sorted(out)


def old_outputs(folder: Path, now: float | None = None) -> list[Path]:
    """v1.0.232: what scripts on a helper (E.17) brought back and nobody
    looked at for :data:`LOG_DAYS` days, beside their scripts."""
    now = time.time() if now is None else now
    out = []
    for path in sorted(Path(folder).glob("*.out.json")):
        try:
            if now - path.stat().st_mtime > LOG_DAYS * 86400.0:
                out.append(path)
        except OSError:
            continue
    return out


def left_overs(queue_root: Path, now: float | None = None) -> list[Path]:
    """Files of names no longer used and folders parked by hand."""
    queue_root = Path(queue_root)
    now = time.time() if now is None else now
    out = [queue_root / name for name in OLD_NAMES
           if (queue_root / name).exists()]
    for path in queue_root.glob("_parked_*"):
        try:
            if now - path.stat().st_mtime > PARKED_DAYS * 86400.0:
                out.append(path)
        except OSError:
            continue
    # v1.0.227 (4 December: 289 folders, 6.8 GB, of 23 November) the
    # copies of K.6 whose round is gone
    copies = queue_root / "files" / "k6"
    for path in copies.iterdir() if copies.is_dir() else ():
        if not (path.is_dir() and _COPY.match(path.name)):
            continue
        if any((queue_root / folder / f"{path.name}.json").exists()
               for folder in ("jobs", "claimed")):
            continue
        try:
            if now - path.stat().st_mtime > PARKED_DAYS * 86400.0:
                out.append(path)
        except OSError:
            continue
    return sorted(out)


def clear(root: Path, logs: Path, queue_root: Path, current: str,
          cancelled=lambda: False) -> dict:
    """Everything of the module once; the counts."""
    from . import test_board

    root = Path(root)
    aside = aside_folder(root)
    counts = {"receipts": receipts(Path(queue_root) / "commands")}
    parts = (("updates", root, old_updates(root / "updates", current)),
             ("logs", root, old_logs(logs)),
             ("left_overs", root, left_overs(queue_root)),
             ("outputs", root, old_outputs(root / "nakijken" / "scripts")))
    total = sum(len(paths) for _name, _base, paths in parts)
    done = 0
    for name, base, paths in parts:
        counts[name] = 0
        for path in paths:
            if cancelled():
                return counts
            done += 1
            if done % 50 == 0:
                test_board.running(CODE, done=done, total=total,
                                   phase=t("m3_phase"))
            try:
                path.relative_to(base)
            except ValueError:
                base = path.parent
            counts[name] += _move(path, base, aside)
    logger.info(t("log_m3_done"), counts["receipts"], counts["updates"],
                counts["logs"], counts["left_overs"], aside)
    return counts


def _due(config_dir: Path, now: float) -> bool:
    try:
        last = float(json.loads((Path(config_dir) / STATE).read_text(
            encoding="utf-8")).get("at") or 0)
    except (OSError, ValueError, TypeError, AttributeError):
        last = 0.0
    return now - last >= EVERY_S


def _note(config_dir: Path, now: float, counts: dict) -> None:
    try:
        (Path(config_dir) / STATE).write_text(
            json.dumps({"at": now, "counts": counts}), encoding="utf-8")
    except OSError:
        pass


def run_once(context, force: bool = False) -> dict | None:
    """M.3 when it is due (at a start always: ``force``)."""
    from . import __version__, test_board, work_queue

    now = time.time()
    config_dir = Path(context.paths.config_dir)
    if not force and not _due(config_dir, now):
        return None
    test_board.running(CODE, phase=t("m3_phase"))
    try:
        counts = clear(context.paths.root, context.paths.logs_dir,
                       work_queue.queue_for(context).root, __version__)
    except Exception:  # noqa: BLE001 - clearing up, never the program
        logger.exception(t("log_m3_failed"))
        counts = {}
    finally:
        test_board.done(CODE)
    _note(config_dir, now, counts)
    return counts


def keep_clearing(context, stop: threading.Event | None = None,
                  every_s: float = 3600.0) -> threading.Thread:
    """At the start, then whenever a day has gone by (looked at every
    hour), in a thread of its own."""
    stop = stop or threading.Event()

    def loop() -> None:
        from . import aside_home, stems_done

        run_once(context, force=True)
        beside, gathering = None, aside_home.beside(context)
        while not stop.wait(every_s):
            run_once(context)
            # v1.0.321: M.19, once a day
            if beside is None or not beside.is_alive():
                beside = stems_done.beside(context)
            # v1.0.335: M.20, until it is done
            if not gathering.is_alive():
                gathering = aside_home.beside(context)

    thread = threading.Thread(target=loop, daemon=True, name="housekeeping")
    thread.start()
    return thread
