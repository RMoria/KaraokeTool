"""v1.0.290: dialect in a song - the word list less of a judge.

The owner, 15 December: "Bij de carnaval liedjes zal veel dialect zitten.
Ik zie ze ook bij V.1 (Twee pinten - Zo Zedde Ge Da) langskomen met
dialect. Dan wordt het lastiger om woorden uit een woordenlijst te halen."

* :func:`is_dialect`: a Dutch text with many words of Flemish, Brabant and
  Limburg speech (:data:`STRONG`: ge, gij, da, zedde, nie, ich, vastelaovend
  ...) - at least :data:`LEAST` of them and :data:`SHARE` of its words.
* :func:`lexicon`: the word list of the language, and for a dialect text
  the dialect words besides (:data:`SEED` and what was learned), so a word
  of the song is confirmed instead of left open; a text in standard Dutch
  keeps the plain list (``da`` for ``dat`` stays a reading error there).
* :func:`learn`: the words of the lyrics of a dialect song that no word
  list knows, counted per song (``models/dictionaries/nl_dialect.json``);
  one that comes back in :data:`SONGS` songs is a dialect word from then on.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

#: Words of Flemish, Brabant and Limburg speech that standard Dutch does
#: not use so (or hardly).
STRONG = frozenset((
    "ge", "gij", "da", "zedde", "zijde", "hedde", "kunde", "moete", "nie",
    "ni", "ich", "dich", "mich", "uch", "ós", "os", "geer", "veer",
    "vastelaovend", "vasteloavend", "oilsjt", "ewa", "wadde", "dees", "ozze",
    "gaon", "staon", "gedaon", "mè", "dè", "wè", "efkes", "ekes", "kèrrel",
    "menneke", "goj", "gullie", "julder", "zulder", "hunder", "ekik",
    "allez", "seffens", "zijt", "dae", "plezant", "unne", "nen"))
LEAST = 3
SHARE = 0.03
#: The dialect words known from the start.
SEED = STRONG
SONGS = 2
FILE = "nl_dialect.json"

_lock = threading.Lock()
_cache: dict = {}


def tokens(text: str) -> list[str]:
    return [word.lower() for word in re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?",
                                                str(text))]


def is_dialect(text: str) -> bool:
    words = tokens(text)
    if not words:
        return False
    strong = sum(1 for word in words if word in STRONG)
    return strong >= LEAST and strong / len(words) >= SHARE


def _place() -> Path:
    from . import language_packs

    return language_packs.words_folder() / FILE


def _load() -> dict:
    try:
        found = json.loads(_place().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def words() -> frozenset:
    """The dialect words: the seed and what came back in enough songs."""
    with _lock:
        if "words" not in _cache:
            learned = {word for word, songs in _load().items()
                       if isinstance(songs, list) and len(songs) >= SONGS}
            _cache["words"] = frozenset(SEED | learned)
        return _cache["words"]


def learn(text: str, song: str) -> int:
    """The unknown words of a dialect song's lyrics counted for ``song``;
    how many words became dialect words by it."""
    from . import language_packs

    if not song or not is_dialect(text):
        return 0
    known = language_packs.words("nl") | language_packs.words("en")
    new = {word for word in tokens(text) if len(word) >= 2 and
           word not in known and word not in SEED}
    if not new:
        return 0
    with _lock:
        counts = _load()
        grown = 0
        for word in new:
            songs = counts.setdefault(word, [])
            if song not in songs:
                songs.append(song)
                grown += len(songs) == SONGS
        try:
            place = _place()
            place.parent.mkdir(parents=True, exist_ok=True)
            spare = place.with_suffix(".tmp")
            spare.write_text(json.dumps(counts, ensure_ascii=False),
                             encoding="utf-8")
            spare.replace(place)
        except OSError:
            return 0
        _cache.pop("words", None)
    return grown


def lexicon(language: str, text: str) -> frozenset:
    """The word list for a text: with the dialect words when it is one."""
    from . import language_packs

    plain = language_packs.words(language) if language else frozenset()
    if language in ("nl", "") and is_dialect(text):
        return plain | words()
    return plain
