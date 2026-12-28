"""v1.0.282: E.24 - the OCR proof: what each part of reading a disc from
its letters adds.

The owner, 4 December (the plan) and 15 December ("Gogo voor ocr proef"):
on problem words of discs, with and without (a) the letters cut out apart
(touching letters split where the columns are emptiest), (b) the letters
held against the sure letters of the discs at 100 % of the same font,
(c) the choice limited to the words the lyrics can have there - and
whatever gains, built.

The reading of a disc from its letters (:meth:`modules.cdg_glyphs.Table.
apply`) has all three since v1.0.74-v1.0.125: the pieces of the screen
are the letters, a wide piece is split (``split_wide``), each is looked up
in the table of its font, and a word with an unknown letter is filled from
the lyrics and the word list. E.24 measures each on discs at 100 %
(the truth: their words as they stand there), by reading them again from
their letters with one part left out at a time:

* ``full`` - as C.3 reads;
* ``no_split`` - touching letters not split;
* ``no_lyrics`` - no lyrics to fill or choose from;
* ``no_wordlist`` - no word list of the language;
* ``letters_only`` - the letters alone (none of the three helps).

Counted per way: the words right, and the **problem words** right - those
the text reader got wrong (``ocr`` of the line differs from the truth).
In ``nakijken\\ocr\\e24.json``. Note: the truth of a disc at 100 % was
made partly by this reading itself, so ``full`` is an upper bound; what
counts is what each part adds. (d) - the video read just before it is
coloured, several frames voting - is measured apart (V.1, K.13).
"""
from __future__ import annotations

import copy
import json
import logging
import random
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.24"
DISCS = 150
SEED = 24
WAYS = ("full", "no_split", "no_lyrics", "no_wordlist", "letters_only")


def _plain(word) -> str:
    from . import lyric_align

    return lyric_align.plain(str(word or ""))


def truth_of(song: dict) -> dict:
    """``{(line, x0): word}`` of a disc as it stands."""
    out = {}
    for number, line in enumerate(song.get("lines") or []):
        for word in line.get("words") or []:
            if "x0" in word and str(word.get("text") or "").strip():
                out[(number, int(word["x0"]))] = _plain(word["text"])
    return out


def reader_of(song: dict) -> dict:
    """``{(line, x0): word}`` of what the text reader read."""
    out = {}
    for number, line in enumerate(song.get("lines") or []):
        for word in line.get("ocr") or []:
            if "x0" in word:
                out[(number, int(word["x0"]))] = _plain(word.get("read") or
                                                        word.get("text"))
    return out


def fresh(song: dict) -> dict:
    """The disc as the text reader left it: the reader's words back."""
    copied = copy.deepcopy(song)
    for line in copied.get("lines") or []:
        if line.get("ocr"):
            line["words"] = copy.deepcopy(line["ocr"])
        line.pop("ocr", None)
    return copied


def read_again(table, song: dict, vocabulary: list, lexicon,
               way: str) -> dict:
    """``{(line, x0): word}`` read from the letters by ``way``."""
    from . import cdg_glyphs

    again = fresh(song)
    vocab = [] if way in ("no_lyrics", "letters_only") else vocabulary
    words = frozenset() if way in ("no_wordlist", "letters_only") \
        else lexicon
    saved = cdg_glyphs.split_wide, cdg_glyphs.wide_glyphs
    if way in ("no_split", "letters_only"):
        cdg_glyphs.split_wide = lambda *a, **k: {}
        cdg_glyphs.wide_glyphs = lambda *a, **k: set()
    try:
        table.apply(again, vocab, words)
    finally:
        cdg_glyphs.split_wide, cdg_glyphs.wide_glyphs = saved
    return truth_of(again)


def judge(truth: dict, reader: dict, found: dict) -> dict:
    counts = {"words": 0, "right": 0, "problems": 0, "problems_right": 0}
    for place, word in truth.items():
        got = found.get(place)
        counts["words"] += 1
        counts["right"] += got == word
        if reader.get(place) not in (None, word):
            counts["problems"] += 1
            counts["problems_right"] += got == word
    return counts


def run(context, report, cancelled) -> str:
    from . import (cdg_glyphs, cdg_text, cdg_truth, language_packs, library,
                   lyrics_fetch, song_db, song_store, test_board,
                   video_trial)

    discs_folder = Path(video_trial.videos_folder(context)) / \
        cdg_truth.CD_FOLDER
    table_file = cdg_glyphs.table_path(cdg_text.folder_of(discs_folder))
    db = library.connect(song_db.path_of(context.paths.config_dir))
    try:
        rows = db.execute("SELECT name, data FROM reading WHERE place = "
                          "'karaokecd_read' AND data IS NOT NULL").fetchall()
    finally:
        db.close()
    rng = random.Random(SEED)
    rng.shuffle(rows)
    tables = {way: cdg_glyphs.Table.load(table_file) for way in WAYS}
    totals = {way: {"words": 0, "right": 0, "problems": 0,
                    "problems_right": 0} for way in WAYS}
    used = 0
    for name, blob in rows:
        if used >= DISCS or cancelled():
            break
        data = song_store.unpack(blob)
        song = (data or {}).get("song") if isinstance(data, dict) else None
        if not isinstance(song, dict) or not any(
                line.get("glyphs") and line.get("ocr")
                for line in song.get("lines") or []):
            continue
        truth, reader = truth_of(song), reader_of(song)
        if not truth:
            continue
        reference = lyrics_fetch.load_cached(*cdg_truth.search_names(
            Path(str(data.get("file") or name))))
        vocabulary = [word for line in (reference.lines if reference
                                        else []) for word in str(line)
                      .split()]
        language = language_packs.detect(
            language_packs.song_text(song) + " " + " ".join(vocabulary))
        lexicon = language_packs.words(language) if language \
            else frozenset()
        for way in WAYS:
            try:
                found = read_again(tables[way], song, vocabulary, lexicon,
                                   way)
            except Exception:  # noqa: BLE001 - one disc, not the proof
                logger.debug(t("log_e24_disc_failed"), name, way,
                             exc_info=True)
                continue
            for key, value in judge(truth, reader, found).items():
                totals[way][key] += value
        used += 1
        test_board.running(CODE, done=used, total=DISCS,
                           phase=t("e24_phase"))
    place = Path(context.paths.root) / "nakijken" / "ocr"
    place.mkdir(parents=True, exist_ok=True)
    (place / "e24.json").write_text(json.dumps(
        {"discs": used, "ways": totals}, indent=1), encoding="utf-8")
    text = summary(used, totals)
    logger.info(t("log_e24_done"), text)
    return text


def summary(discs: int, totals: dict) -> str:
    parts = [t("e24_way").format(
        way=way, right=totals[way]["right"], words=totals[way]["words"],
        problems_right=totals[way]["problems_right"],
        problems=totals[way]["problems"]) for way in WAYS]
    return t("e24_done").format(discs=discs) + " " + "; ".join(parts)
