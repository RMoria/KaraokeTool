"""C.5: one disc per font, and the sheets to check it by (v1.0.75).

The way to 100 % (the owner): take one song per font and bring it to
100 %, then a larger set, then everything again for what is left. A font
is named by its "e" (:meth:`modules.cdg_glyphs.Table.font_of`); per font
the disc with the most words that is no duet stands for it.

For every chosen disc two pictures are made in ``cdg_text/controle``:

* ``<font>_glyphs.png``: every shape of the disc, numbered, with the
  character the program takes it for, coloured by how sure it is (blue:
  checked by hand, green: learned, orange: put together from known
  glyphs or nearly a known one, purple: one of two, red: unknown), and
  ``<font>_glyphs.csv`` with the number, the key and the character - a
  wrong or missing character is set in ``glyph_labels.json`` by key;
* ``<font>_lines.png``: every sung line twice - as the disc draws it, and
  under every glyph the character read - so a line can be checked at a
  glance.

``restjes.csv`` / ``restjes.png`` list the glyphs not known over all
discs, the most frequent first: the list to work through after the
fonts (fase 3).

The pictures hold the disc's text and stay on this computer, in the
discs' folder; nothing of it goes into logs or the report.
"""
from __future__ import annotations

import csv
import logging
from collections import Counter
from pathlib import Path
from typing import Sequence

import numpy as np

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.5"
FOLDER = "controle"
#: Pixels per shape pixel in the sheets.
SCALE = 3
#: Glyphs per row of a glyph sheet.
PER_ROW = 16
#: The leftovers in the list, at most.
LEFTOVERS = 300

COLOURS = {"fixed": (40, 90, 220), "learned": (30, 150, 60),
           "made": (230, 140, 20), "twin": (150, 60, 170),
           "unknown": (210, 40, 40)}


def control_folder(discs_folder: Path) -> Path:
    from . import cdg_text

    return cdg_text.folder_of(discs_folder) / FOLDER


# ---------------------------------------------------------------------------
# Fonts
# ---------------------------------------------------------------------------

def survey(discs_folder: Path, discs: Sequence[Path], table,
           cancelled=lambda: False) -> tuple[dict, Counter]:
    """Every kept disc's font and size: ``{font: [(words, name), ...]}``,
    and how often every glyph that is not known occurs."""
    from . import cdg_survey, cdg_text

    fonts: dict[str, list] = {}
    leftovers: Counter = Counter()
    twins: Counter = Counter()
    for disc in discs:
        if cancelled():
            break
        kept = cdg_text.load(discs_folder, disc)
        if not kept or not kept.get("song"):
            continue
        song = kept["song"]
        font = table.font_of(song) or "-"
        words = sum(len(line.get("words") or []) for line in song["lines"])
        fonts.setdefault(font, []).append(
            (words, disc.name, cdg_survey.is_duet(disc)))
        for line in song["lines"]:
            for glyph in line.get("glyphs") or []:
                sure, shared = table.glyph_choice(glyph)
                if sure is None:
                    # v1.0.77: a shape two characters share is decided
                    # by its word - apart from the glyphs not known
                    (twins if shared else leftovers)[glyph[0]] += 1
    survey.twins = twins
    return fonts, leftovers


def representatives(fonts: dict, per_font: int = 1) -> dict[str, list]:
    """Per font the discs that stand for it: no duets, the most words
    (v1.0.77: ``per_font`` of them, C.6)."""
    out = {}
    for font, entries in fonts.items():
        if font == "-":
            continue
        plain = [entry for entry in entries if not entry[2]] or entries
        out[font] = [entry[1] for entry in sorted(plain, reverse=True)
                     [:per_font]]
    return out


# ---------------------------------------------------------------------------
# Sheets
# ---------------------------------------------------------------------------

def _state(table, key: str) -> tuple[str, str]:
    """The character a glyph is taken for, and how sure."""
    if key in table.fixed:
        return table.fixed[key], "fixed"
    sure, twins = table.choice(key)
    if twins:
        return "|".join(twins), "twin"
    if sure is None:
        return "?", "unknown"
    votes = table.votes.get(key)
    if votes and votes.most_common(1)[0][0] == sure:
        return sure, "learned"
    return sure, "made"


def _font(size: int = 20):
    from PIL import ImageFont

    try:
        return ImageFont.load_default(size=size)
    except TypeError:                              # an older Pillow
        return ImageFont.load_default()


def glyph_sheet(song: dict, table, target: Path) -> list[tuple]:
    """Every shape of ``song`` numbered with its character; writes
    ``target`` (.png) and the .csv beside it. Returns the rows."""
    from PIL import Image, ImageDraw

    from .cdg_glyphs import shape_of

    counts = Counter(glyph[0] for line in song["lines"]
                     for glyph in line.get("glyphs") or [])
    keys = [key for key, _n in counts.most_common()
            if key in table.shapes]
    rows = []
    cells = []
    for number, key in enumerate(keys, 1):
        pixels, offset = shape_of(table.shapes[key])
        if pixels.shape[0] > 60 or pixels.shape[1] > 60:
            continue                     # a logo, no letter
        char, state = _state(table, key)
        rows.append((number, key, char, state, counts[key]))
        cells.append((pixels, offset))
    if not cells:
        return rows
    # every shape on one baseline: a comma and an apostrophe differ
    above = max(-offset for _p, offset in cells)
    below = max(p.shape[0] + offset for p, offset in cells)
    cell_w = max(p.shape[1] for p, _o in cells) * SCALE + 16
    cell_h = (above + max(0, below)) * SCALE + 40
    lines = (len(cells) + PER_ROW - 1) // PER_ROW
    picture = Image.new("RGB", (cell_w * min(PER_ROW, len(cells)),
                                cell_h * lines), "white")
    draw = ImageDraw.Draw(picture)
    font = _font()
    for index, ((pixels, offset), row) in enumerate(zip(cells, rows)):
        x = (index % PER_ROW) * cell_w + 8
        top = (index // PER_ROW) * cell_h + 4
        big = np.kron(pixels, np.ones((SCALE, SCALE), bool))
        colour = COLOURS[row[3]]
        image = Image.fromarray(np.where(big, 0, 255).astype(np.uint8))
        picture.paste(image.convert("RGB"),
                      (x, top + (above + offset) * SCALE))
        draw.text((x, top + (above + max(0, below)) * SCALE + 4),
                  f"{row[0]}: {row[2]}", fill=colour, font=font)
    target.parent.mkdir(parents=True, exist_ok=True)
    picture.save(target)
    with target.with_suffix(".csv").open("w", encoding="utf-8-sig",
                                          newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["nr", "key", "char", "state", "count"])
        writer.writerows(rows)
    return rows


#: Lines per picture of lines (a taller picture cannot be read at once).
LINES_PER_SHEET = 12


def lines_sheet(song: dict, table, target: Path, limit: int = 120) -> int:
    """Every sung line as the disc draws it, with the character read
    under every glyph (red where it is not certain), in pictures of
    :data:`LINES_PER_SHEET` lines (``<name>_1.png``, ...; a repeated line
    once). Returns the lines drawn."""
    seen, lines = set(), []
    for line in song["lines"]:
        keys = tuple(g[0] for g in line.get("glyphs") or [])
        if keys and keys not in seen:
            seen.add(keys)
            lines.append(line)
    lines = lines[:limit]
    for page in range(0, len(lines), LINES_PER_SHEET):
        name = f"{target.stem}_{page // LINES_PER_SHEET + 1}{target.suffix}"
        _lines_page(lines[page:page + LINES_PER_SHEET], table,
                    target.with_name(name))
    return len(lines)


def _lines_page(lines: list, table, target: Path) -> None:
    from PIL import Image, ImageDraw

    from .cdg_glyphs import shape_of

    width = max(g[2] for line in lines for g in line["glyphs"]) + 8
    band = 30 * SCALE + 40
    picture = Image.new("RGB", (width * SCALE, len(lines) * band), "white")
    draw = ImageDraw.Draw(picture)
    font = _font()
    for number, line in enumerate(lines):
        top = number * band
        baseline = top + 24 * SCALE
        for glyph in line["glyphs"]:
            shape = table.shapes.get(glyph[0])
            if shape is None:
                continue
            pixels, offset = shape_of(shape)
            if pixels.shape[0] > 40:
                continue
            big = np.kron(pixels, np.ones((SCALE, SCALE), bool))
            y = baseline + offset * SCALE
            image = Image.fromarray(np.where(big, 0, 255).astype(np.uint8))
            picture.paste(image.convert("RGB"),
                          (glyph[1] * SCALE, max(top, y)))
            char, state = _state(table, glyph[0])
            draw.text((glyph[1] * SCALE, baseline + 2 * SCALE + 4), char,
                      fill=COLOURS[state], font=font)
    target.parent.mkdir(parents=True, exist_ok=True)
    picture.save(target)


def leftover_sheet(table, leftovers: Counter, folder: Path) -> int:
    """The glyphs not known over all discs, most frequent first."""
    from PIL import Image, ImageDraw

    from .cdg_glyphs import shape_of

    chosen = [(key, n) for key, n in leftovers.most_common(LEFTOVERS)
              if key in table.shapes]
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "restjes.csv").open("w", encoding="utf-8-sig",
                                       newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["nr", "key", "count", "votes"])
        for number, (key, n) in enumerate(chosen, 1):
            votes = table.votes.get(key) or {}
            writer.writerow([number, key, n, " ".join(
                f"{c}={v}" for c, v in Counter(votes).most_common(3))])
    if not chosen:
        return 0
    cells = [shape_of(table.shapes[key])[0] for key, _n in chosen]
    cells = [c for c in cells if c.shape[0] <= 60 and c.shape[1] <= 60]
    cell = max(max(c.shape) for c in cells) * SCALE + 16 if cells else 40
    rows = (len(cells) + PER_ROW - 1) // PER_ROW
    picture = Image.new("RGB", (cell * PER_ROW, max(1, rows) * (cell + 18)),
                        "white")
    draw = ImageDraw.Draw(picture)
    font = _font()
    for index, pixels in enumerate(cells):
        x = (index % PER_ROW) * cell + 8
        y = (index // PER_ROW) * (cell + 18) + 4
        big = np.kron(pixels, np.ones((SCALE, SCALE), bool))
        picture.paste(Image.fromarray(np.where(big, 0, 255).astype(
            np.uint8)).convert("RGB"), (x, y))
        draw.text((x, y + big.shape[0] + 2), str(index + 1), fill=(0, 0, 0),
                  font=font)
    picture.save(folder / "restjes.png")
    return len(chosen)


# ---------------------------------------------------------------------------
# The test
# ---------------------------------------------------------------------------

def twin_sheet(table, twins: Counter, folder: Path) -> int:
    """v1.0.77: ``tweelingen.csv`` - the shapes two characters share,
    decided by their word, most frequent first."""
    folder.mkdir(parents=True, exist_ok=True)
    chosen = twins.most_common(LEFTOVERS)
    with (folder / "tweelingen.csv").open("w", encoding="utf-8-sig",
                                          newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["nr", "key", "count", "chars"])
        for number, (key, n) in enumerate(chosen, 1):
            writer.writerow([number, key, n, "|".join(table.choice(key)[1])])
    return len(chosen)


def review_sheet(song: dict, table, target: Path) -> int:
    """v1.0.77: the lines of a disc with a word that is not certain, as
    the disc draws them with the character under every glyph."""
    from .cdg_glyphs import is_read

    seen, lines = set(), []
    for line in song["lines"]:
        words = line.get("words") or []
        if all(is_read(w) for w in words):
            continue
        keys = tuple(g[0] for g in line.get("glyphs") or [])
        if keys and keys not in seen:
            seen.add(keys)
            lines.append(line)
    for page in range(0, len(lines), LINES_PER_SHEET):
        name = f"{target.stem}_{page // LINES_PER_SHEET + 1}{target.suffix}"
        _lines_page(lines[page:page + LINES_PER_SHEET], table,
                    target.with_name(name))
    return len(lines)


def run(context, report, cancelled, per_font: int = 1,
        code: str = "") -> str:
    from . import cdg_glyphs, cdg_survey, cdg_text, cdg_truth, video_trial

    folder = video_trial.videos_folder(context)
    discs_folder = Path(folder) / cdg_truth.CD_FOLDER
    discs = cdg_truth.cd_files(folder)
    if not discs:
        return t("cdg_truth_no_discs").format(folder=discs_folder)
    table = cdg_glyphs.Table.load(cdg_glyphs.table_path(
        cdg_text.folder_of(discs_folder)))
    report(0, t("cdg_fonts_survey").format(count=len(discs)))
    fonts, _leftovers = survey(discs_folder, discs, table, cancelled)
    chosen = representatives(fonts, per_font)
    by_name = {disc.name: disc for disc in discs}
    picked = [by_name[name] for name in sorted({name for names in
                                                chosen.values()
                                                for name in names})
              if name in by_name]
    return cdg_survey.run(context, report, cancelled,
                          chosen=picked, code=code or CODE)


def after(discs_folder: Path, discs: Sequence[Path], table,
          rows: Sequence[dict], cancelled=lambda: False) -> str:
    """The sheets of the chosen discs and the leftovers of all; the part
    of the report on the fonts."""
    from . import cdg_text, cdg_truth

    place = control_folder(discs_folder)
    per_font: Counter = Counter()
    for row in rows:
        disc = Path(discs_folder) / row["file"]
        kept = cdg_text.load(discs_folder, disc)
        if not kept or not kept.get("song"):
            continue
        name = row.get("font") or "-"
        per_font[name] += 1
        if per_font[name] > 1:               # v1.0.77: C.6, more a font
            name = f"{name}_{per_font[name]}"
        try:
            glyph_sheet(kept["song"], table, place / f"{name}_glyphs.png")
            lines_sheet(kept["song"], table, place / f"{name}_lines.png")
            review_sheet(kept["song"], table,
                         place / f"{name}_nakijken.png")
        except Exception:  # noqa: BLE001 - one sheet, not the test
            logger.exception(t("log_cdg_sheet_failed"), name)
    everything = cdg_truth.cd_files(Path(discs_folder).parent)
    fonts, leftovers = survey(discs_folder, everything, table, cancelled)
    count = leftover_sheet(table, leftovers, place)
    twin_sheet(table, getattr(survey, "twins", Counter()), place)
    out = ["", t("cdg_fonts_title"), "", t("cdg_fonts_cols"),
           "| --- | ---: | --- | ---: | ---: | ---: |"]
    sizes = {font: len(entries) for font, entries in fonts.items()}
    for row in sorted(rows, key=lambda r: -sizes.get(r.get("font"), 0)):
        out.append(f"| {row.get('font') or '-'} | {sizes.get(row.get('font'), 0)}"
                   f" | {row['file'][:50]} | {row.get('exact_share', 0)}%"
                   f" | {row.get('verified_words', 0)}"
                   f" | {row.get('unknown_glyphs', 0)} |")
    out += ["", t("cdg_fonts_after").format(
        fonts=len([f for f in fonts if f != "-"]),
        loose=len(fonts.get("-", [])), leftovers=count, folder=place)]
    return "\n".join(out)
