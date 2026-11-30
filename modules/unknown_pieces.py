"""v1.0.104: unknown pieces of a reading kept for analysis.

The owner (31 October / 2 November): when an unknown sign or word in a
reading (a karaoke CD of C.3, a KaraFun video of K.1) is solved through
the internet lyrics or the word list, reason back and keep it: is it so
for this example only, or in general (then it is applied to everything in
the next runs)? When it cannot be solved: a picture of that piece is
kept, so the disc or the video does not have to be read again.

Nothing of the lyrics goes in here: a piece is a glyph (its shape and its
id), the letter it was solved as, and how; never a word or a line.

* :func:`collect` - what one finished reading says (in the round);
* :func:`keep` - the program adds it to the ledger and saves pictures;
* :func:`analyse` - per glyph: one letter everywhere (``general``), one
  disc (``single``), or conflicting (``mixed``), and a short report.
"""
from __future__ import annotations

import atexit
import json
import logging
import threading
import time
from collections import Counter
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

FOLDER = "unknown_pieces"
LEDGER = "ledger.json"
#: A glyph solved as the same letter on this many discs is general.
GENERAL_DISCS = 3
#: ... with at least this share of its solutions.
GENERAL_SHARE = 0.8


def collect(song: dict) -> list[dict]:
    """The unknown pieces a reading found (put in the song by
    ``Table.apply``): ``{"glyph", "shape", "letter", "how"}`` - ``how`` is
    ``lyrics``, ``other`` (a word list) or ``open`` (not solved).
    ``letter`` is only given when the word has one unknown glyph and as
    many characters as glyphs. The list leaves the song (it is not kept
    with it)."""
    found: dict[tuple, dict] = {}
    for piece in song.pop("unknown_pieces", None) or []:
        key = (piece["glyph"], piece.get("letter", ""), piece["how"])
        entry = found.setdefault(key, dict(piece))
        entry["count"] = entry.get("count", 0) + 1
    return list(found.values())


def _ledger_path(folder: Path) -> Path:
    return Path(folder) / FOLDER / LEDGER


#: v1.0.124 (9 November: the window hung while C.3 finished - every disc
#: read and wrote the whole ledger, 28,000 shapes, over the share): the
#: ledger is kept in memory and written at most this often (and at exit).
SAVE_S = 60.0
_KEPT: dict = {}
_LOCK = threading.Lock()


def load(folder: Path) -> dict:
    path = _ledger_path(folder)
    with _LOCK:
        kept = _KEPT.get(str(path))
        if kept is not None:
            return kept["ledger"]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path: Path, ledger: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_suffix(".tmp")
    spare.write_text(json.dumps(ledger, ensure_ascii=False),
                     encoding="utf-8")
    spare.replace(path)


def flush() -> None:
    """Write every ledger with changes not written yet."""
    with _LOCK:
        items = [(path, kept) for path, kept in _KEPT.items()
                 if kept["dirty"]]
    for path, kept in items:
        try:
            _write(Path(path), kept["ledger"])
            kept["dirty"], kept["written"] = False, time.monotonic()
        except OSError as exc:
            logger.warning(t("log_unknown_pieces_not_kept"), exc)


atexit.register(flush)


def keep(folder: Path, source: str, item: str, pieces: list[dict]) -> int:
    """Add ``pieces`` (of ``item``, read by ``source``: ``C.3`` or ``K.1``)
    to the ledger; a picture for every piece that stays open. Returns how
    many pieces were new for this item."""
    if not pieces:
        return 0
    path = _ledger_path(folder)
    with _LOCK:
        kept = _KEPT.get(str(path))
    if kept is None:
        kept = {"ledger": load(folder), "dirty": False,
                "written": time.monotonic()}
        with _LOCK:
            _KEPT[str(path)] = kept
    ledger = kept["ledger"]
    new = 0
    for piece in pieces:
        glyph = ledger.setdefault(piece["glyph"], {
            "shape": piece.get("shape", ""), "letters": {}, "open": {},
            "items": {}})
        seen = glyph["items"].setdefault(source, [])
        if item not in seen:
            seen.append(item)
            new += 1
        if piece["how"] == "open" or not piece.get("letter"):
            glyph["open"][source] = glyph["open"].get(source, 0) + 1
        else:
            glyph["letters"][piece["letter"]] = \
                glyph["letters"].get(piece["letter"], 0) + 1
        if piece["how"] == "open" and piece.get("shape"):
            save_picture(folder, piece["glyph"], piece["shape"])
    kept["dirty"] = True
    if time.monotonic() - kept["written"] >= SAVE_S:
        flush()
    return new


def save_picture(folder: Path, glyph: str, shape: str) -> Path | None:
    """The shape of an unsolved glyph as a picture (scaled up), once."""
    target = Path(folder) / FOLDER / "pictures" / f"{glyph}.png"
    if target.exists():
        return target
    try:
        import numpy as np
        from PIL import Image

        from .cdg_glyphs import shape_of

        pixels, _offset = shape_of(shape)
        image = Image.fromarray(np.where(pixels, 0, 255).astype("uint8"))
        image = image.resize((image.width * 8, image.height * 8),
                             Image.NEAREST)
        target.parent.mkdir(parents=True, exist_ok=True)
        image.save(target)
        return target
    except Exception:  # noqa: BLE001 - a picture is a help
        logger.debug(t("log_unknown_no_picture"), glyph)
        return None


def analyse(ledger: dict) -> dict:
    """Per glyph, what to conclude: ``{glyph: {"verdict": "general" |
    "single" | "mixed" | "open", "letter": str}}``."""
    out = {}
    for glyph, entry in ledger.items():
        letters = Counter(entry.get("letters") or {})
        discs = {item for found in (entry.get("items") or {}).values()
                 for item in found}
        if not letters:
            out[glyph] = {"verdict": "open", "letter": ""}
            continue
        letter, top = letters.most_common(1)[0]
        share = top / sum(letters.values())
        if len(discs) >= GENERAL_DISCS and share >= GENERAL_SHARE:
            verdict = "general"
        elif len(discs) < GENERAL_DISCS and len(letters) == 1:
            verdict = "single"
        else:
            verdict = "mixed"
        out[glyph] = {"verdict": verdict, "letter": letter}
    return out


def general_letters(folder: Path) -> dict[str, str]:
    """The glyphs that are one letter in general: to apply to everything
    in the next runs (``glyph id -> letter``)."""
    return {glyph: found["letter"]
            for glyph, found in analyse(load(folder)).items()
            if found["verdict"] == "general"}


def report(folder: Path) -> list[str]:
    """A short report (counts only, never text)."""
    flush()                  # v1.0.124: the ledger on disk at the end
    found = analyse(load(folder))
    counts = Counter(entry["verdict"] for entry in found.values())
    return [f"{kind}: {counts.get(kind, 0)}"
            for kind in ("general", "single", "mixed", "open")]


#: The weight of a general finding in the table's votes.
GENERAL_WEIGHT = 5


def apply_general(table, folder: Path) -> int:
    """What the analysis found general, as votes for the glyphs that are
    not certain yet. Returns how many glyphs got them."""
    applied = 0
    for glyph, letter in general_letters(folder).items():
        if table.choice(glyph)[0] is None:
            table._vote([glyph], letter, GENERAL_WEIGHT)
            applied += 1
    return applied
