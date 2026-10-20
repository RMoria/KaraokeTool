"""A karaoke maker's song list, to tell artist and title of a video (v1.0.45).

The big karaoke makers publish the list of their songs (KaraFun: close to
90,000, as a spreadsheet on its site, for home and private use). Put such
a list as a ``.csv`` file with "catalog" in its name in the videos folder,
and a video whose project is not known gets the artist and the title of
the song in the list its file name fits - the lyrics are then looked up
under the right names, and the maker of the song is known.

Nothing is fetched: the owner downloads the list. The columns are found
by their names (title / artist, in English or Dutch); comma, semicolon and
tab all do.
"""
from __future__ import annotations

import csv
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

#: A video name fits a song of the list from this score (0-100) on.
FITS = 90.0
#: ... and clearly better than the next song.
MARGIN = 3.0
#: A song is found by its words held in a name from this many words on.
MIN_WORDS = 2


def _columns(key: str) -> tuple[str, ...]:
    """Column names of a list, in every language (the translation table)."""
    from .translations import TRANSLATIONS

    found: list[str] = []
    for table in TRANSLATIONS.values():
        for word in str(table.get(key, "")).split("|"):
            if word.strip() and word.strip() not in found:
                found.append(word.strip())
    return tuple(found)


_loaded: dict[Path, tuple[float, "Catalog"]] = {}


@dataclass
class Catalog:
    name: str
    songs: list[tuple[str, str]] = field(default_factory=list)
    _keys: list[str] = field(default_factory=list, repr=False)
    _rare: dict | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        self._keys = [_key(f"{artist} {title}") for artist, title in
                      self.songs]

    def __len__(self) -> int:
        return len(self.songs)

    def lookup(self, name: str) -> tuple[str, str, float] | None:
        """``(artist, title, score)`` of the song ``name`` (a video's file
        name without the general words) fits, or ``None``: the name and
        the song alike as a whole, or (v1.0.46) every word of the song's
        artist and title in the name ("Sweet Caroline Neil Diamond
        KaraFun") - the song with the most words, when no other with as
        many is in it too."""
        return self._alike(name) or self._held(name)

    def _alike(self, name: str) -> tuple[str, str, float] | None:
        from rapidfuzz import fuzz, process

        key = _key(name)
        if not key or not self.songs:
            return None
        found = process.extract(key, self._keys, scorer=fuzz.token_sort_ratio,
                                limit=2)
        if not found or found[0][1] < FITS:
            return None
        if len(found) > 1 and found[0][1] - found[1][1] < MARGIN and \
                self._keys[found[1][2]] != self._keys[found[0][2]]:
            return None
        artist, title = self.songs[found[0][2]]
        return artist, title, float(found[0][1])

    def _index(self) -> dict[str, list[int]]:
        """Every song under the rarest word of its artist and title."""
        if self._rare is None:
            from collections import Counter

            counts = Counter(w for key in self._keys for w in set(key.split()))
            self._rare = {}
            for number, key in enumerate(self._keys):
                words = key.split()
                if len(words) >= MIN_WORDS:
                    rare = min(words, key=lambda w: (counts[w], w))
                    self._rare.setdefault(rare, []).append(number)
        return self._rare

    def _held(self, name: str) -> tuple[str, str, float] | None:
        words = set(_key(name).split())
        if not words or not self.songs:
            return None
        index = self._index()
        held = {n for word in words for n in index.get(word, ())
                if set(self._keys[n].split()) <= words}
        if not held:
            return None
        most = max(len(self._keys[n].split()) for n in held)
        best = {self._keys[n] for n in held
                if len(self._keys[n].split()) == most}
        if len(best) > 1:
            return None
        number = next(n for n in held if self._keys[n] in best)
        artist, title = self.songs[number]
        return artist, title, round(100.0 * most / len(words), 1)


def _key(text: str) -> str:
    from .lyrics_fetch import normal_words

    # v1.0.47: a file name loses its apostrophes ("nexistais" for
    # "n'existais"): the list's names lose them too
    return " ".join(normal_words(re.sub(r"['\u2019\u00b4`]", "", text)))


def _column(header: list[str], names: tuple[str, ...]) -> int | None:
    lowered = [re.sub(r"[^a-z]", "", h.lower()) for h in header]
    for wanted in names:
        for number, column in enumerate(lowered):
            if column == wanted:
                return number
    for wanted in names:
        for number, column in enumerate(lowered):
            if wanted in column:
                return number
    return None


def load(path: Path) -> Catalog | None:
    """The songs of a list; ``None`` when it has no title and artist."""
    try:
        raw = Path(path).read_bytes()
    except OSError as exc:
        logger.warning(t("log_catalog_unreadable"), path, exc)
        return None
    for encoding in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    lines = text.splitlines()
    if not lines:
        return None
    first = lines[0]
    delimiter = max((";", ",", "\t"), key=first.count)
    rows = csv.reader(lines, delimiter=delimiter)
    header = next(rows, [])
    title_at = _column(header, _columns("words_catalog_title"))
    artist_at = _column(header, _columns("words_catalog_artist"))
    if title_at is None or artist_at is None:
        logger.warning(t("log_catalog_no_columns"), path)
        return None
    songs = []
    for row in rows:
        if len(row) > max(title_at, artist_at):
            title, artist = row[title_at].strip(), row[artist_at].strip()
            if title and artist:
                songs.append((artist, title))
    logger.info(t("log_catalog_loaded"), Path(path).name, len(songs))
    return Catalog(Path(path).name, songs)


def files(folder: Path) -> list[Path]:
    try:
        return sorted(p for p in Path(folder).glob("*.csv")
                      if "catalog" in p.name.lower())
    except OSError:
        return []


def for_folder(folder: Path) -> Catalog | None:
    """All lists in a videos folder as one (kept while the files stay)."""
    found = files(folder)
    if not found:
        return None
    songs: list[tuple[str, str]] = []
    names = []
    for path in found:
        try:
            stamp = path.stat().st_mtime
        except OSError:
            continue
        kept = _loaded.get(path)
        if kept is None or kept[0] != stamp:
            catalog = load(path)
            if catalog is None:
                continue
            _loaded[path] = (stamp, catalog)
            kept = _loaded[path]
        songs += kept[1].songs
        names.append(path.name)
    return Catalog(", ".join(names), songs) if songs else None
