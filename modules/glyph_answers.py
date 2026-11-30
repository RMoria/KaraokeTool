"""E.15 - the letters of the karaoke CDs learned from the reviewers'
answers (v1.0.149).

The owner, 17 November: "Wat kan er nog meer gedaan worden aan wat er nu
open staat" - then "Bouw alles en start de tests". Every word two
reviewers chose alike says which letter each glyph of that word is. The
glyph table of C.3 learns from the reader and the lyrics only; this
measures what the answers would add.

The discs with such words are split in two halves (the same every time).
The words of the one half vote in a copy of the table (as the lyrics do);
the words of the other half are then read from their glyphs with the
table as it is and with the copy: right, wrong, or not known (a glyph
without a sure letter). Of use when "right" grows and "wrong" stays at
(nearly) nothing. Only measured: C.3 learns nothing from it before the
owner says so.
"""
from __future__ import annotations

import hashlib
import json
import logging
from collections import Counter
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.15"
BEFORE, AFTER = "before", "after"
LABELS = {BEFORE: "e15_before", AFTER: "e15_after"}


def half(stem: str) -> int:
    return hashlib.sha1(stem.encode("utf-8")).digest()[0] % 2


def groups(song: dict):
    """``(line, word, glyphs of the word)`` where one group of glyphs
    covers just that word (as :meth:`Table.learn` takes them)."""
    from . import cdg_glyphs

    gap = cdg_glyphs.word_gap(line.get("glyphs") or []
                              for line in song.get("lines") or [])
    for line in song.get("lines") or []:
        glyphs = line.get("glyphs") or []
        if not glyphs:
            continue
        ours = cdg_glyphs.words_of(glyphs, gap)
        for word in line.get("words") or []:
            if "x0" not in word:
                continue
            theirs = [group for group in ours
                      if min(group[-1][2], word["x1"])
                      - max(group[0][1], word["x0"]) > 0]
            if len(theirs) != 1:
                continue
            if sum(1 for other in line["words"] if "x0" in other and
                   min(theirs[0][-1][2], other["x1"]) -
                   max(theirs[0][0][1], other["x0"]) > 0) != 1:
                continue
            yield line, word, theirs[0]


def read(table, group: list) -> str | None:
    """The word of a group of glyphs; ``None`` when a glyph is not sure."""
    letters = []
    for glyph in group:
        char, _options = table.glyph_choice(glyph)
        if char is None:
            return None
        letters.append(char)
    return "".join(letters)


def _plain(text) -> str:
    from . import cdg_glyphs

    return cdg_glyphs._plain(str(text or ""))


def measure(table, songs, cancelled=lambda: False) -> dict:
    """``songs``: ``(stem, song, {word id: truth})``. Per table (before,
    after): words, right, wrong, unknown; and the votes the answers gave."""
    from . import cdg_glyphs, open_words

    learn, test = [], []
    for stem, song, sure in songs:
        if cancelled():
            break
        found = [(group, sure[open_words.cd_word_id(line, word)])
                 for line, word, group in groups(song)
                 if open_words.cd_word_id(line, word) in sure]
        if not found:
            continue
        (test if half(stem) else learn).append((song, found))
    out = {BEFORE: Counter(), AFTER: Counter(), "votes": 0,
           "learn_words": sum(len(found) for _s, found in learn)}

    def score(row: Counter) -> None:
        for song, found in test:
            table.shapes.update(song.get("shapes") or {})
            for group, truth in found:
                got = read(table, group)
                row["words"] += 1
                if got is None:
                    row["unknown"] += 1
                else:
                    row["right" if _plain(got) == _plain(truth)
                        else "wrong"] += 1

    score(out[BEFORE])
    for song, found in learn:
        table.shapes.update(song.get("shapes") or {})
        for group, truth in found:
            letters = cdg_glyphs._letters(truth)
            if len(letters) != len(group):
                continue
            for glyph, letter in zip(group, letters):
                table._vote(glyph, letter, cdg_glyphs.LYRICS_WEIGHT)
                out["votes"] += 1
    table._explained, table._near, table._by_offset = {}, {}, None
    score(out[AFTER])
    out[BEFORE], out[AFTER] = dict(out[BEFORE]), dict(out[AFTER])
    return out


def report_text(found: dict) -> str:
    out = ["## " + t("e15_title"), "",
           t("e15_intro").format(learned=found.get("learn_words", 0),
                                 votes=found.get("votes", 0)), "",
           t("e15_cols"), "| --- | ---: | ---: | ---: | ---: |"]
    for name in (BEFORE, AFTER):
        row = found.get(name) or {}
        words = row.get("words", 0)
        out.append(f"| {t(LABELS[name])} | {words} | {row.get('right', 0)}"
                   f" | {row.get('wrong', 0)} | {row.get('unknown', 0)} |")
    out += ["", t("e15_legend")]
    return "\n".join(out)


def run(context, report, cancelled) -> str:
    from . import (cdg_glyphs, cdg_text, cdg_truth, counterpart_check,
                   open_words, video_trial)

    folder = Path(video_trial.videos_folder(context))
    discs_folder = folder / cdg_truth.CD_FOLDER
    tools = folder.parent
    report(5, t("e15_step_table"))
    table = cdg_glyphs.Table.load(cdg_glyphs.table_path(
        cdg_text.folder_of(discs_folder)))
    report(20, t("e15_step_measure"))
    found = measure(table, counterpart_check.truth_songs(
        tools, discs_folder, cancelled), cancelled)
    try:
        place = open_words.home(tools) / counterpart_check.MEASURED
        place.mkdir(parents=True, exist_ok=True)
        (place / "e15.json").write_text(json.dumps(found, indent=1),
                                        encoding="utf-8")
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)
    return report_text(found)
