"""v1.0.302: learning from what was heard (C.19 and the like).

The owner, 18 December: "Er gaat nu veel door de transcriptie, houdt ook
hallucinatie woorden per taal en alle andere dingen bij en vul ze aan.
Zorg dat er geleerd wordt van alle data". Every song C.19 heard well
(its lyrics lie on what was heard for at least :data:`FIT`) is used:

* **hallucinations** - words Whisper heard that are not in the song's
  lyrics, in many songs (:data:`LEAST_SONGS`), and (almost) never in any
  song's lyrics (:data:`MOST_IN_LYRICS`): added to the program's own list
  (:data:`modules.cluster.HALLUCINATIONS`), so they are left out where
  that list is used;
* **misheard words** - a heard word on the place of another lyrics word
  (one for one, in order), in several songs: kept per language as
  ``heard -> lyrics`` with how often (a hint for later; shown in the log);
* **dialect words** - the lyrics of the songs go to the dialect list
  (:func:`modules.dialect.learn`), which keeps what is not in the word
  lists.

Kept in ``config\\heard_learned_<language>.json``; learned anew from all
songs each time (nothing is added twice).
"""
from __future__ import annotations

import difflib
import json
import logging
import time
from collections import Counter
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

FILE = "heard_learned_{language}.json"
FIT = 0.6
LEAST_SONGS = 20
#: A hallucination is in at most this share of the songs it was heard in
#: as a word of the lyrics.
MOST_IN_LYRICS = 0.05
SHORTEST = 3
#: ... and stood in place of a lyrics word in at most this share of them.
MOST_REPLACED = 0.2
PAIR_SONGS = 3
_LEARNED: dict = {}


def plain(word: str) -> str:
    from .cluster import normalize_for_filter

    return normalize_for_filter(str(word or ""))


def _songs(timing: Path):
    from .carnaval_listen import share

    from . import heard_store

    for path in heard_store.paths(timing):
        data = heard_store.read(path)
        if not isinstance(data, dict) or not data.get("lyrics") or \
                data.get("lyrics_wrong"):
            continue
        words = data.get("words") or []
        if share(words) < FIT:
            continue
        lyric = [plain(word[0]) for word in words if word and word[0]]
        heard = [plain(word[0]) for word in data.get("whisper") or []
                 if word and word[0]]
        yield path.stem, [w for w in lyric if w], [w for w in heard if w]


def learn(timing: Path) -> dict:
    """Everything learned from the songs in ``timing`` (C.19's folder)."""
    unmatched: Counter = Counter()
    in_lyrics: Counter = Counter()
    pairs: Counter = Counter()
    replaced: Counter = Counter()
    songs = 0
    for _name, lyric, heard in _songs(timing):
        songs += 1
        lyric_set = set(lyric)
        for word in set(heard):
            if word in lyric_set:
                in_lyrics[word] += 1
            else:
                unmatched[word] += 1
        matcher = difflib.SequenceMatcher(a=heard, b=lyric, autojunk=False)
        seen = set()
        for kind, a0, a1, b0, b1 in matcher.get_opcodes():
            if kind == "replace" and a1 - a0 == b1 - b0:
                for k in range(a1 - a0):
                    pair = (heard[a0 + k], lyric[b0 + k])
                    if pair not in seen:
                        seen.add(pair)
                        pairs[pair] += 1
        # a word heard on the place of a lyrics word is misheard, not
        # made up
        for word in {a for a, _b in seen}:
            replaced[word] += 1
    hallucinations = {
        word: count for word, count in unmatched.items()
        if count >= LEAST_SONGS and len(word) >= SHORTEST and
        in_lyrics[word] <= MOST_IN_LYRICS * count and
        replaced[word] <= MOST_REPLACED * count}
    misheard = {f"{a}|{b}": n for (a, b), n in pairs.most_common()
                if n >= PAIR_SONGS}
    return {"songs": songs, "hallucinations": hallucinations,
            "misheard": misheard, "at": time.strftime("%Y-%m-%d %H:%M")}


def save(config_dir: Path, found: dict, language: str = "nl") -> Path:
    path = Path(config_dir) / FILE.format(language=language)
    spare = path.with_name(path.name + ".tmp")
    spare.write_text(json.dumps(found, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    spare.replace(path)
    _LEARNED.clear()
    return path


def learn_dialect(timing: Path) -> int:
    """The lyrics of the songs heard well, to the dialect list."""
    from . import dialect

    grown = 0
    for name, lyric, _heard in _songs(timing):
        try:
            grown += dialect.learn(" ".join(lyric), name)
        except Exception:  # noqa: BLE001 - one song
            continue
    return grown


def update(context, language: str = "nl") -> dict:
    """Learned anew from C.19's songs, kept, and said in the log."""
    timing = Path(context.paths.root) / "nakijken" / "carnaval" / "timing"
    found = learn(timing)
    try:
        save(Path(context.paths.config_dir), found, language)
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)
    found["dialect"] = learn_dialect(timing)
    logger.info(t("log_heard_learned"), found["songs"],
                len(found["hallucinations"]), len(found["misheard"]),
                found["dialect"])
    return found


def learned_hallucinations(config_dir: Path | None = None) -> frozenset:
    """The hallucinations learned (every language), read once."""
    if "all" in _LEARNED:
        return _LEARNED["all"]
    if config_dir is None:
        config_dir = Path(__file__).resolve().parents[1] / "config"
    words: set = set()
    try:
        for path in Path(config_dir).glob(FILE.format(language="*")):
            try:
                found = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            words |= set((found or {}).get("hallucinations") or {})
    except OSError:
        pass
    _LEARNED["all"] = frozenset(words)
    return _LEARNED["all"]
