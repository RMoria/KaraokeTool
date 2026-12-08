"""v1.0.248: E.21 - the problem words by the text around them.

The owner, 4 December ("Kan er nog meer worden verzonnen voor de probleem
woorden") and 8 December ("bouw alles dat open staat"): three ways that
need no model, measured on the same 150 words as E.19 (a word of a disc at
100 % made as a reader gets it wrong, two readings,
:func:`modules.llm_trial.problems`), on this computer:

* **near** - the lyric word nearest to the readings (E.19: 122);
* **align** - the line laid on the lyrics word for word
  (:mod:`modules.lyric_align`, letters a reader confuses cheaper): the
  lyric word on the place of the word in doubt;
* **repeat** - the same line elsewhere in the song (a chorus): the word on
  that place there, by vote;
* **counterpart** - the same song read at 100 % elsewhere (another disc,
  a KaraFun video): laid on that text as on the lyrics;
* **combo** - the repeat when there is one, else the lyrics laid on,
  else the counterpart, else the nearest word; **combo_blind** - the same
  without the lyrics (for the songs that have none).

Note: the repeats here are lines read wholly right; on a disc that is not
at 100 % a repeat can be read wrong too - the vote then weighs less.
Right of 150 per way: the log and ``nakijken\\llm\\e21.json``.
"""
from __future__ import annotations

import json
import logging
from collections import Counter
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.21"
WORDS = 150
#: A line counts as a repeat when this share of its other words is alike.
REPEAT_SHARE = 0.7


def repeats(item: dict) -> list[str]:
    """The words on the place of the word in doubt in the other lines that
    are the same line (a chorus)."""
    from . import lyric_align

    line = item["line"]
    at = line.index("[?]")
    mine = [lyric_align.plain(w) for i, w in enumerate(line) if i != at]
    found = []
    for number, other in enumerate(item.get("song") or []):
        if number == item.get("at"):
            continue
        words = other.split()
        if abs(len(words) - len(line)) > 1 or not mine:
            continue
        placed = lyric_align.align(line[:at] + ["?"] + line[at + 1:],
                                   words)
        alike = sum(1 for i, j in enumerate(placed)
                    if i != at and j is not None and
                    lyric_align.plain(words[j]) == lyric_align.plain(line[i]))
        if alike >= REPEAT_SHARE * len(mine) and placed[at] is not None:
            found.append(words[placed[at]])
    return found


def vote(words: list[str]) -> str:
    from . import lyric_align

    if not words:
        return ""
    counts = Counter(lyric_align.plain(word) for word in words)
    return counts.most_common(1)[0][0]


def counterpart_text(db, item: dict) -> str:
    """Another reading at 100 % of the same song (not this disc)."""
    from . import song_language

    for (blob,) in db.execute(
            "SELECT r.data FROM reading r JOIN file f ON f.name = r.name "
            "COLLATE NOCASE WHERE f.song_key = ? AND r.name != ? COLLATE "
            "NOCASE AND r.place IN ('karaokecd_read', 'karafun_read') AND "
            "r.data IS NOT NULL LIMIT 3", (item.get("key"),
                                           item.get("name") or "")):
        text = song_language.text_of(blob)
        if len(text.split()) >= 30:
            return text
    return ""


def judge(items: list[dict], db=None) -> dict:
    from . import lyric_align, word_help

    names = ("near", "align", "repeat", "counterpart", "combo",
             "combo_blind")
    right = {name: 0 for name in names}
    had = {"repeat": 0, "counterpart": 0}
    each = []
    for item in items:
        truth = lyric_align.plain(item["truth"])
        readings = [r for r in item["readings"] if r]
        lyric = lyric_align.words(item.get("lyric") or "")
        at = item["line"].index("[?]")
        near = word_help.nearest(readings, sorted(set(lyric)))[0] \
            if lyric else ""
        aligned = lyric_align.word_at(item["line"], at, lyric,
                                      readings=readings) if lyric else ""
        voted = vote(repeats(item))
        other = counterpart_text(db, item) if db is not None else ""
        theirs = lyric_align.word_at(item["line"], at,
                                     lyric_align.words(other),
                                     readings=readings) if other else ""
        had["repeat"] += bool(voted)
        had["counterpart"] += bool(theirs)
        got = {"near": near, "align": aligned, "repeat": voted,
               "counterpart": theirs,
               "combo": voted or aligned or theirs or near,
               "combo_blind": voted or theirs}
        for name, word in got.items():
            right[name] += lyric_align.plain(word) == truth
        each.append([item.get("key", ""), item["truth"],
                     *[got[name] for name in names]])
    return {"asked": len(items), **{f"{n}_right": v for n, v in
                                    right.items()},
            "had_repeat": had["repeat"],
            "had_counterpart": had["counterpart"], "each": each}


def run(context, report, cancelled) -> str:
    from . import library, llm_trial, song_db, test_board

    root = Path(context.paths.root)
    db = library.connect(song_db.path_of(context.paths.config_dir))
    try:
        items = llm_trial.problems(db, words=WORDS, splits=0)["words"]
        if not items:
            return t("e19_no_words")
        test_board.running(CODE, phase=t("e21_phase"))
        if cancelled():
            return t("e21_stopped")
        found = judge(items, db)
    finally:
        db.close()
        test_board.done(CODE)
    place = root / "nakijken" / "llm"
    place.mkdir(parents=True, exist_ok=True)
    (place / "e21.json").write_text(json.dumps(found, indent=1),
                                    encoding="utf-8")
    text = t("e21_done").format(
        asked=found["asked"], near=found["near_right"],
        align=found["align_right"], repeat=found["repeat_right"],
        had_repeat=found["had_repeat"],
        counterpart=found["counterpart_right"],
        had_counterpart=found["had_counterpart"],
        combo=found["combo_right"], blind=found["combo_blind_right"])
    logger.info(t("log_e21_done"), text)
    return text
