"""v1.0.167 (C): the letters of the KaraFun videos learned, like the CDs.

The owner, 24 November (letter C): KaraFun writes every song in the same
few fonts. A line both readers read as it stands is cut in its letters
(the white of the letters not sung yet, column by column:
:func:`segments`); when the pieces are as many as the letters, each piece
is a sample of its letter (:func:`samples`). The program adds them up in
``kt_data/karafun/glyphs.json`` (:func:`learn`): a mean picture per
letter. :func:`read` reads a strip with those pictures - the third reader,
once every letter has enough samples (:data:`ENOUGH`). This first version
learns and measures how often the cut fits; it decides nothing yet.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

#: The white of letters not sung yet (smallest of the three colours).
WHITE = 170
#: A sample's size (width, height).
SIZE = (8, 12)
#: Samples kept per letter at most (the mean stays).
MOST = 500
#: A letter is read once it has this many samples.
ENOUGH = 20
FILE = "glyphs.json"


def _letters(text: str) -> str:
    return re.sub(r"[^\w]", "", str(text or "").lower())


def segments(band: np.ndarray) -> list[tuple[int, int]]:
    """The runs of columns holding white, left to right."""
    white = band.min(axis=2) > WHITE if band.ndim == 3 else band > WHITE
    filled = white.sum(axis=0) > 0
    out, begin = [], None
    for x, on in enumerate(filled):
        if on and begin is None:
            begin = x
        elif not on and begin is not None:
            out.append((begin, x))
            begin = None
    if begin is not None:
        out.append((begin, len(filled)))
    return out


def _vector(band: np.ndarray, x0: int, x1: int) -> np.ndarray:
    white = band.min(axis=2) > WHITE if band.ndim == 3 else band > WHITE
    piece = white[:, x0:x1]
    rows = np.where(piece.any(axis=1))[0]
    if len(rows):
        piece = piece[rows.min():rows.max() + 1]
    width, height = SIZE
    ys = (np.arange(height) * piece.shape[0] / height).astype(int)
    xs = (np.arange(width) * piece.shape[1] / width).astype(int)
    return piece[np.ix_(ys, xs)].astype(np.uint8).ravel()


def samples(band: np.ndarray, text: str) -> list[tuple[str, str]] | None:
    """``[(letter, bits as hex)]`` when the strip cuts in as many pieces
    as ``text`` has letters, else ``None``."""
    letters = _letters(text)
    pieces = segments(band)
    if not letters or len(pieces) != len(letters):
        return None
    return [(letter, np.packbits(_vector(band, a, b)).tobytes().hex())
            for letter, (a, b) in zip(letters, pieces)]


def load(place: Path) -> dict:
    try:
        found = json.loads((Path(place) / FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def learn(place: Path, found: list) -> int:
    """Add samples ``[[letter, hex], ...]``; returns how many."""
    table = load(place)
    size = SIZE[0] * SIZE[1]
    added = 0
    for item in found or []:
        try:
            letter, bits = str(item[0]), bytes.fromhex(str(item[1]))
        except (TypeError, ValueError, IndexError):
            continue
        vector = np.unpackbits(np.frombuffer(bits, np.uint8))[:size]
        if len(vector) != size or len(letter) != 1:
            continue
        entry = table.setdefault(letter, {"n": 0, "sum": [0] * size})
        if entry["n"] >= MOST:
            continue
        entry["n"] += 1
        entry["sum"] = [int(a) + int(b) for a, b in zip(entry["sum"],
                                                        vector)]
        added += 1
    if added:
        Path(place).mkdir(parents=True, exist_ok=True)
        (Path(place) / FILE).write_text(json.dumps(table), encoding="utf-8")
    return added


def read(table: dict, band: np.ndarray) -> str | None:
    """The strip read with the learned letters (``None`` while too few
    letters have :data:`ENOUGH` samples)."""
    means = {letter: np.array(entry["sum"], float) / entry["n"]
             for letter, entry in table.items()
             if int(entry.get("n") or 0) >= ENOUGH}
    if len(means) < 10:
        return None
    names = list(means)
    stack = np.stack([means[name] for name in names])
    out = []
    for a, b in segments(band):
        vector = _vector(band, a, b).astype(float)
        out.append(names[int(np.argmin(((stack - vector) ** 2).sum(1)))])
    return "".join(out)
