"""v1.0.268: M.15 - the discs "(No Graphics)" go aside.

The owner, 11 December: "Bij C.3 zag ik 'no graphics' cd's. Die kunnen wel
weg, daar hebben we niets aan." A disc that shows no text is never read to
100 % (:func:`modules.cdg_survey.no_graphics`). At every start, the discs
whose names say "No Graphics" in ``karaokecd``, ``karaokecd_read`` and the
collection (as the register knows them, v1.0.283) move with their music and text to
``_to_delete\\no_graphics_<date>`` beside the media (never deleted); the
register marks their files gone.
"""
from __future__ import annotations

import logging
import time
from pathlib import Path

from . import library
from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.15"
MARK = "no graphics"
#: Looked once a day (the collection is large).
STATE = "no_graphics.json"


def folders(context) -> list[Path]:
    from . import cd_collection, cdg_done, cdg_truth, video_trial

    discs = Path(video_trial.videos_folder(context)) / cdg_truth.CD_FOLDER
    out = [discs, cdg_done.read_folder(discs)]
    try:
        collection = cd_collection.folder_of(context)
    except Exception:  # noqa: BLE001 - without the collection
        collection = None
    if collection is not None:
        out.append(Path(collection))
    return out


def found_in(folder: Path, names: list[str]) -> list[Path]:
    """v1.0.283 (15 December: walking the whole collection on the storage
    at every start held the window - 352 times "not answering"): the
    discs the register knows under ``folder`` whose names say it
    (``names``, their paths), with the files beside them of the same
    name (music, text)."""
    out = []
    base = str(folder).replace("/", "\\").lower().rstrip("\\") + "\\"
    for name in names:
        path = Path(name)
        if not str(name).replace("/", "\\").lower().startswith(base) or \
                "_to_delete" in path.parts:
            continue
        try:
            out += [part for part in path.parent.glob(
                glob_escape(path.stem) + ".*") if part.is_file()]
        except OSError:
            continue
    return sorted(set(out))


def glob_escape(text: str) -> str:
    import glob

    return glob.escape(text)


def register_names(db) -> list[str]:
    """The paths of the files in the register whose names say it."""
    return [str(path) for (path,) in db.execute(
        "SELECT path FROM file WHERE status = 'present' AND "
        "lower(name) LIKE ?", (f"%{MARK}%",))]


def move_aside(paths: list[Path], base: Path, aside: Path) -> list[Path]:
    """``paths`` moved under ``aside`` (as they lay under ``base``); the
    ones moved."""
    moved = []
    for path in paths:
        try:
            target = aside / Path(path).relative_to(base)
        except ValueError:
            target = aside / Path(path).name
        if target.exists():
            target = target.with_name(f"{target.stem}_{int(time.time())}"
                                      f"{target.suffix}")
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            library.move(path, target)
            moved.append(path)
        except OSError as exc:
            logger.warning(t("log_m15_failed"), path, exc)
    return moved


def run(context) -> int:
    """How many files went aside."""
    import json

    from . import song_db

    state = Path(context.paths.config_dir) / STATE
    today = time.strftime("%Y-%m-%d")
    try:
        if json.loads(state.read_text(encoding="utf-8")).get("day") == today:
            return 0
    except (OSError, ValueError, AttributeError):
        pass
    total = []
    path = song_db.path_of(Path(context.paths.config_dir))
    if not path.exists():
        return 0
    db = library.connect(path)
    try:
        names = register_names(db)
    finally:
        db.close()
    for folder in folders(context):
        found = found_in(folder, names)
        if not found:
            continue
        aside = library.aside_of(Path(folder).parent) / \
            f"no_graphics_{time.strftime('%Y%m%d')}" / Path(folder).name
        total += move_aside(found, Path(folder), aside)
    if total:
        logger.info(t("log_m15_done"), len(total))
    try:
        state.write_text(json.dumps({"day": today, "moved": len(total)}),
                         encoding="utf-8")
    except OSError:
        pass
    return len(total)
