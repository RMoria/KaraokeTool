"""v1.0.232: M.9 - the lyrics in the register written out whole.

The owner, 4 December: "Laat een check lopen over de gedownload
songteksten of alles volledig is uitgeschreven" - a text with "refrein
x2", "Repeat chorus", "(x2)" makes the lines read from a disc or video
look like extra lines.

Once over every lyric in the register (the sites' texts and the chosen
reference) that still holds such a mark: written out with
:func:`modules.lyrics_fetch.expand_repeats` and put back; what could not
be filled in (a part the text never wrote out - its heading was taken
away when it was fetched) is listed in
``nakijken\\songteksten\\open_marks.csv``. New downloads are
written out as they come in (``lyrics_fetch._tidy``/``clean_text``).
Done again only when the rules change (:data:`RULES`), in portions of
:data:`PORTION`, on the board as M.9.
"""
from __future__ import annotations

import csv
import json
import logging
import zlib
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.9"
#: v1.0.243: 2 - also the lines a site puts at the top and bottom
#: (:func:`modules.lyrics_fetch.site_lines`).
RULES = 2
STATE = "lyrics_whole.json"
PORTION = 500


def _text(blob) -> str | None:
    try:
        return zlib.decompress(blob).decode("utf-8")
    except (zlib.error, UnicodeDecodeError, TypeError):
        return None


def whole(source: str, text: str) -> tuple[str | None, int]:
    """``(the new text or None when nothing changed, marks left open)``
    for one stored lyric (a ``.txt`` or a ``reference.json``): a site's
    own lines out (v1.0.243), repeats written out."""
    from . import lyrics_fetch

    if source.endswith(".json"):
        try:
            data = json.loads(text)
        except ValueError:
            return None, 0
        lines = [line for line in data.get("lines") or []
                 if isinstance(line, str)] if isinstance(data, dict) else []
        if not lines:
            return None, 0
        new = lyrics_fetch.site_lines(lines)
        left = 0
        if lyrics_fetch.has_marks("\n".join(new)):
            new, left = lyrics_fetch.expand_repeats(new)
            new = lyrics_fetch._tidy(new)
        if new == lines:
            return None, left
        data["lines"] = new
        return json.dumps(data, ensure_ascii=False, indent=1), left
    lines = text.splitlines()
    new = lyrics_fetch.site_lines(lines)
    left = 0
    if lyrics_fetch.has_marks("\n".join(new)):
        new, left = lyrics_fetch.expand_repeats(new)
        new = lyrics_fetch._tidy(new)
    if new == lines:
        return None, left
    return "\n".join(new) + "\n", left


def _done(config_dir: Path) -> bool:
    try:
        return int(json.loads((Path(config_dir) / STATE).read_text(
            encoding="utf-8")).get("rules") or 0) >= RULES
    except (OSError, ValueError, AttributeError):
        return False


def run(context, cancelled=lambda: False, db_path: Path | None = None,
        force: bool = False) -> dict:
    from . import library, song_db, test_board

    config_dir = Path(context.paths.config_dir)
    counts = {"texts": 0, "marked": 0, "written": 0, "open": 0}
    if not force and _done(config_dir):
        return counts
    path = db_path or song_db.path_of(config_dir)
    if not Path(path).exists():
        return counts
    db = library.connect(path)
    left_rows = []
    try:
        keys = [(row[0], row[1]) for row in db.execute(
            "SELECT cache_key, source FROM lyrics WHERE data IS NOT NULL "
            "AND (source LIKE '%.txt' OR source = 'reference.json')")]
        counts["texts"] = len(keys)
        test_board.running(CODE, done=0, total=len(keys),
                           phase=t("m9_phase"))
        for start in range(0, len(keys), PORTION):
            if cancelled():
                break
            changes = []
            for cache_key, source in keys[start:start + PORTION]:
                row = db.execute("SELECT data FROM lyrics WHERE cache_key=? "
                                 "AND source=?", (cache_key, source)
                                 ).fetchone()
                text = _text(row[0]) if row else None
                if text is None:
                    continue
                new, left = whole(source, text)
                if new is None and not left:
                    continue
                counts["marked"] += 1
                if left:
                    counts["open"] += 1
                    left_rows.append([cache_key, source, left])
                if new is not None:
                    changes.append((zlib.compress(new.encode("utf-8"), 6),
                                    cache_key, source))
            if changes:
                with db:
                    db.executemany("UPDATE lyrics SET data=? WHERE "
                                   "cache_key=? AND source=?", changes)
                counts["written"] += len(changes)
            test_board.running(CODE, done=min(start + PORTION, len(keys)),
                               total=len(keys), phase=t("m9_phase"))
    finally:
        db.close()
        test_board.done(CODE)
    if left_rows:
        place = Path(context.paths.root) / "nakijken" / "songteksten"
        try:
            place.mkdir(parents=True, exist_ok=True)
            with (place / "open_marks.csv").open(
                    "w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle, delimiter=";")
                writer.writerow(["song", "source", "open_marks"])
                writer.writerows(left_rows)
        except OSError as exc:
            logger.warning(t("log_report_write_failed"), exc)
    if not cancelled():
        try:
            (config_dir / STATE).write_text(json.dumps(
                {"rules": RULES, **counts}), encoding="utf-8")
        except OSError:
            pass
    logger.info(t("log_m9_done"), counts["texts"], counts["marked"],
                counts["written"], counts["open"])
    return counts
