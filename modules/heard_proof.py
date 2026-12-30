"""v1.0.344: a word heard twice, as proof for a word read.

A word of a disc or video of which the reading is open, while the same
song was heard as an mp3 (C.19): two listeners or more that heard one of
the words offered, right beside the same neighbour in the line, settle it.
Measured on 28 December on the 67 songs that are both read and heard: of
66 words the reviewers settled this rule said 37, all 37 right; of 1,236
words where the reading and the lyrics differ it chose the program's word
1,194 times (96.6 %), and in nearly all others the word that stood on the
screen too ("je" where a site has "jij").

:func:`more` names the songs heard since the last look, for the round that
settles what waits (:mod:`modules.leading_lyrics` beside it).
"""
from __future__ import annotations

import json
import logging
import time
from collections import Counter
from pathlib import Path
from typing import Sequence

logger = logging.getLogger(__name__)

#: A listener that heard less than this heard no song.
WORDS_LEAST = 20
LISTENERS_LEAST = 2
MOST = 200
BY = "heard"


def _plain(text) -> str:
    from . import open_words

    return open_words._plain(str(text or ""))


def heard(name: str) -> list[list[str]]:
    """What every listener heard of the song in this file (its name with
    suffix), or ``[]``."""
    from . import heard_store, song_store

    db = song_store.connect()
    if db is None:
        return []
    row = db.execute(
        "SELECT song_key FROM file WHERE name = ? AND song_key <> '' "
        "LIMIT 1", (name,)).fetchone()
    if row is None:
        return []
    for (other,) in db.execute(
            "SELECT name FROM file WHERE song_key = ? AND kind = 'mp3'",
            (row[0],)).fetchall():
        data = song_store.get(heard_store.PLACE, Path(other).stem + ".json")
        if isinstance(data, dict):
            rows = [data.get("whisper"), data.get("murmel_words"),
                    *(data.get("others") or {}).values()]
            found = [[_plain(item[0]) for item in one] for one in rows
                     if one and len(one) >= WORDS_LEAST]
            if len(found) >= LISTENERS_LEAST:
                return found
    return []


def said(listeners: Sequence[Sequence[str]], before: str, after: str,
         offered: Sequence[str]) -> str:
    """The word of ``offered`` (plain) two listeners or more heard beside
    the same neighbour, when none heard another of them there."""
    wanted = {word for word in map(_plain, offered) if word}
    votes: Counter = Counter()
    for words in listeners:
        found = {word for at, word in enumerate(words) if word in wanted and (
            before and at and words[at - 1] == before or
            after and at + 1 < len(words) and words[at + 1] == after)}
        votes.update(found)
    if len(votes) != 1:
        return ""
    word, count = votes.popitem()
    return word if count >= LISTENERS_LEAST else ""


def settle(name: str, lines: Sequence[dict], is_open, offered) -> int:
    """The open words of a reading that were heard twice; how many.
    ``is_open(word)``, ``offered(line, word)``: the reader's own."""
    lines = [line for line in lines or [] if line.get("words")]
    if not any(is_open(word) for line in lines for word in line["words"]):
        return 0
    listeners = heard(name)
    if not listeners:
        return 0
    done = 0
    for line in lines:
        words = line["words"]
        plain = [_plain(word.get("text")) for word in words]
        for at, word in enumerate(words):
            if not is_open(word):
                continue
            choices = offered(line, word)
            found = said(listeners, plain[at - 1] if at else "",
                         plain[at + 1] if at + 1 < len(words) else "",
                         choices)
            if not found:
                continue
            if found != plain[at]:
                word["read"] = word.get("text", "")
                word["text"] = next(str(one) for one in choices
                                    if _plain(one) == found)
            word.update(confirmed=BY, filled=BY)
            if "syllables" in word:
                word["syllables"] = [{"text": word["text"],
                                      "start": word.get("start"),
                                      "end": word.get("end")}]
            for key in ("differs", "short_of", "ocr_differs", "why"):
                word.pop(key, None)
            done += 1
    return done


def more(config_dir: Path, kinds: Sequence[str], names, had=()) -> list[str]:
    """The discs or videos (stems, out of ``names``) of songs heard since
    the last look."""
    from . import heard_store, song_store

    db = song_store.connect()
    if db is None:
        return []
    path = Path(config_dir) / "heard_proof.json"
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    key = "|".join(kinds)
    marks = ",".join("?" * len(kinds))
    began = time.time()
    rows = db.execute(
        "SELECT DISTINCT mine.name, heard.at FROM reading AS heard "
        "JOIN file AS mp3 ON mp3.name = substr(heard.name, 1, "
        "length(heard.name) - 5) || '.mp3' "
        "JOIN file AS mine ON mine.song_key = mp3.song_key "
        f"WHERE heard.place = ? AND heard.at > ? AND mp3.song_key <> '' "
        f"AND mine.status = 'present' AND mine.kind IN ({marks}) "
        "ORDER BY heard.at LIMIT ?",
        (heard_store.PLACE, state.get(key) or 0, *kinds, MOST)).fetchall()
    state[key] = rows[-1][1] if len(rows) == MOST else \
        max([began] + [row[1] for row in rows if isinstance(row[1], float)])
    try:
        path.write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        return []
    known, had = set(names), set(had)
    out = [Path(name).stem for name, _at in rows if name in known]
    return [stem for stem in dict.fromkeys(out) if stem not in had]
