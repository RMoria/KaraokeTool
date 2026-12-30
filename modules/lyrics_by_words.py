"""v1.0.353: lyrics for a name no site can know, by the words read.

The owner, 29 December: "I often see 'medley' that is not found. That is a
combination of songs of that artist, but not clear which" and "things like
children's songs / minidisco: look more for an artist ('Jeroen Schipper
i.s.m. 123ZING - Banaan' for 'BANAAN - kinderliedjes')".

* :func:`medley`: the lines read of a medley laid on the lyrics the register
  has of that artist; every run of lines that fits one song is that song's
  text.
* :func:`own_song`: the same title by a real artist in the register, when the
  words read are in its lyrics.
* :func:`fits`: whether lyrics hold the words read (the title alone says
  little: "Halloween" of a musical is no children's song).
"""
from __future__ import annotations

import json
import re
from typing import Sequence

_MEDLEY = re.compile(r"(?i)\b(?:medley|megamix|potpourri|potpourrie)\b")
#: So many lines on end of one song make a part of a medley.
RUN_LEAST = 3
#: Two lines alike (0-100), and lines of the medley between two that fit.
LINE_ALIKE, GAP = 78.0, 2
#: The share of the lines read that must have found their song.
COVERED = 0.5
#: The share of the pairs of words read that lyrics must hold, and how many
#: words say something.
WORDS_FIT, WORDS_LEAST = 0.6, 12
#: The words a round gets of a song.
GIVEN = 60
#: v1.0.354: the lines of a medley looked up as one piece; lyrics that hold
#: less than this of the words read are another song's, and more is all.
PIECE, HARDLY, WHOLE = 6, 0.3, 0.8


def is_medley(title: str) -> bool:
    return bool(_MEDLEY.search(str(title)))


def parts(title: str) -> list[str]:
    """The songs a medley names itself: "(Medley) Waterloo+Dancing Queen"."""
    text = re.sub(r"\[[^\]]*\]|[()]", " ", _MEDLEY.sub(" ", str(title)))
    found = [" ".join(part.split()).strip(" -")
             for part in re.split(r"\+|\s/\s", text)]
    found = [part for part in found if len(part) > 3]
    return found if len(found) > 1 else []


def no_artist(name: str) -> bool:
    """A collection ("Kinderliedjes", "Minidisco"; v1.0.359: "1940s
    Standards", "Irish Karaoke", "TV Theme"), nobody who sings."""
    from .lyrics_fetch import vocabulary
    from .site_stats import generic_artist

    # "2000s": a time; a name of a song only ("Radio") is asked elsewhere
    text = re.sub(r"\b(?:18|19|20)\d0s\b", " ", str(name or ""))
    return bool(str(name or "").strip()) and generic_artist(
        text, vocabulary("words_general_name"))


def real_names(artist: str, title: str) -> tuple[str, str]:
    """``("BANAAN", "Kinderliedjes")`` as ``("Kinderliedjes", "BANAAN")``."""
    from .site_stats import generic_artist

    # (the narrow list: "Radio" or "Jazz" is a title as well)
    if title and generic_artist(title) and not no_artist(artist) and artist:
        return title, artist
    return artist, title


def _plain(text: str) -> str:
    from .lyrics_fetch import normal_words

    return " ".join(normal_words(text))


def read_lines(db, name: str) -> list[str]:
    """The lines read of a disc or video (its best filled reading)."""
    from . import song_store

    best: list[str] = []
    for (blob,) in db.execute("SELECT data FROM reading WHERE name=? COLLATE "
                              "NOCASE AND data IS NOT NULL", (name,)):
        data = song_store.unpack(blob)
        if not isinstance(data, dict):
            continue
        song = data.get("song") if isinstance(data.get("song"), dict) \
            else data
        lines = []
        for line in song.get("lines") or []:
            if not isinstance(line, dict) or \
                    line.get("kind") == "instruction":
                continue
            text = " ".join(str(word.get("text") or "")
                            for word in line.get("words") or []
                            if isinstance(word, dict))
            lines.append(text or str(line.get("text") or ""))
        lines = [line for line in lines if _plain(line)]
        if len(lines) > len(best):
            best = lines
    return best


def _lyrics_of(db, value: str) -> dict[str, list[str]]:
    from . import song_store

    out = {}
    for key, blob in db.execute(
            "SELECT song_key, data FROM lyrics WHERE source='reference.json' "
            "AND song_key LIKE ?", (value,)):
        try:
            found = json.loads(song_store._text(blob) or "")
            if found.get("sources") != ["medley"]:
                out[str(key)] = [str(line) for line in found["lines"]]
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return out


def compose(read: Sequence[str], songs: dict[str, list[str]]
            ) -> tuple[list[str], list[str]]:
    """The text of a medley from the ``songs`` its lines are of, and which
    those are; nothing when too few lines found one."""
    from rapidfuzz import fuzz, process

    rows = [_plain(line) for line in read]
    texts = {key: [_plain(line) for line in lines]
             for key, lines in songs.items()}
    where: dict[str, dict[int, int]] = {}
    for key, lines in texts.items():
        choices = {number: line for number, line in enumerate(lines) if line}
        for number, row in enumerate(rows):
            if len(row) < 4 or not choices:
                continue
            hit = process.extractOne(row, choices, scorer=fuzz.ratio,
                                     score_cutoff=LINE_ALIKE)
            if hit:
                where.setdefault(key, {})[number] = hit[2]
    out: list[str] = []
    names: list[str] = []
    at = covered = 0
    while at < len(rows):
        best = (0, at, "")
        for key, found in where.items():
            last, count, number = at - 1, 0, at
            while number < len(rows) and number - last <= GAP + 1:
                if number in found:
                    last, count = number, count + 1
                number += 1
            if count > best[0] and at in found:
                best = (count, last, key)
        count, last, key = best
        if count < RUN_LEAST:
            at += 1
            continue
        lines = [where[key][number] for number in range(at, last + 1)
                 if number in where[key]]
        low, high = min(lines), max(lines)
        # a chorus sung first: only as much text as was read, about
        if high - low > 2 * (last - at + 1) + 4:
            out += [songs[key][number] for number in lines]
        else:
            out += [line for line in songs[key][low:high + 1] if line]
        names.append(key)
        covered += last - at + 1
        at = last + 1
    return (out, names) if rows and covered >= COVERED * len(rows) else \
        ([], [])


def piece_name(title: str, number: int) -> str:
    return f"{title} ({number})"


def pieces(read: Sequence[str], lines: Sequence[str]):
    """``(number, words)`` of every :data:`PIECE` lines read that the text
    ``lines`` does not hold yet."""
    from .lyrics_fetch import normal_words

    for number in range(0, len(read), PIECE):
        words = normal_words(" ".join(read[number:number + PIECE]))
        if len(words) >= WORDS_LEAST and not fits(lines, words):
            yield number, words[:GIVEN]


def medley(db, artist: str, title: str, name: str, read: Sequence[str]
           ) -> tuple[list, list]:
    """:func:`compose` for a medley of the register: the songs of its
    artist, or of the one its title names ("Tom Jones Medley"), and those
    its pieces turned out to be."""
    from . import library, lyrics_fetch

    named = re.sub(r"\b(?:the|official|part|\d+)\b|#\w*", " ",
                   _MEDLEY.sub(" ", title), flags=re.IGNORECASE)
    songs: dict = {}
    for who in {library.artist_norm(artist), library.artist_norm(named)}:
        if who.strip():
            songs.update(_lyrics_of(db, f"{who} - %"))
    for number in range(0, len(read), PIECE):
        found = lyrics_fetch.load_cached(artist, piece_name(title, number))
        if found is not None:
            songs[f"{found.artist} - {found.title}"] = found.lines
    return compose(read, {key: lines for key, lines in songs.items()
                          if not is_medley(key)})


def fits(lines: Sequence[str], words: Sequence[str]) -> bool:
    """Do these lyrics hold the ``words`` read? By the pairs of words, each
    once: a chorus sung and read three times stands there once."""
    return len(words) >= WORDS_LEAST and share(lines, words) >= WORDS_FIT


def share(lines: Sequence[str], words: Sequence[str]) -> float:
    """The share of the pairs of ``words`` that these lyrics hold."""
    from .lyrics_fetch import normal_words

    words = list(words)
    text = normal_words(" ".join(lines))
    there, read = set(zip(text, text[1:])), set(zip(words, words[1:]))
    return len(read & there) / max(1, len(read))


def own_song(db, title: str, words: Sequence[str]
             ) -> tuple[str, str] | None:
    """Artist and title of the song of the register this one is."""
    from . import library

    # (a singer first; else the same text under another collection)
    for key, lines in sorted(
            _lyrics_of(db, f"% - {library.norm(title)}").items(),
            key=lambda item: no_artist(item[0].partition(" - ")[0])):
        if not fits(lines, words):
            continue
        row = db.execute("SELECT name FROM file WHERE song_key=? AND "
                         "status='present' LIMIT 1", (key,)).fetchone()
        if row:
            from .lyrics_fetch import is_cached
            from .lyrics_missing import names

            found = names(str(row[0]))
            for one in (found, real_names(*found)):
                if all(one) and is_cached(*one):
                    return one
    return None


def keep_medley(artist: str, title: str, lines: list[str],
                songs: list[str]) -> None:
    from . import lyrics_fetch, lyrics_sites

    kept = lyrics_fetch.box(artist, title)
    found = lyrics_fetch.Reference(artist, title, lines, ["medley"])
    found.asked = list(lyrics_sites.active_sources() or [])
    found.checked = True
    found.chosen_by = " + ".join(songs)[:300]
    kept.write("medley.txt", "\n".join(lines))
    kept.write("reference.json", json.dumps(found.as_dict(),
                                            ensure_ascii=False, indent=1))
    kept.remove("nothing.json")


def drop(artist: str, title: str) -> None:
    """The lyrics of another song, away from this name."""
    from . import lyrics_fetch

    kept = lyrics_fetch.box(artist, title)
    for name in ("reference.json", lyrics_fetch.ALIAS):
        kept.remove(name)


def keep_alias(kept, artist: str, title: str) -> None:
    from . import lyrics_fetch

    kept.write(lyrics_fetch.ALIAS, json.dumps(
        {"artist": artist, "title": title}, ensure_ascii=False))
    kept.remove("nothing.json")


def on_sites(artist: str, title: str, words: Sequence[str], cache,
             sources=None, had: list | None = None):
    """On a helper: the song by the words read, then by its title; only one
    whose lyrics hold those words. ``had``: what this round found (the next
    piece of a medley is often of the same song)."""
    from . import lyrics_fetch

    for found in had or ():
        if fits(found.lines, words):
            keep_alias(lyrics_fetch.box(artist, title, cache), found.artist,
                       found.title)
            return found
    tried: list = []
    # (a piece of a medley has no title of its own)
    for text in (" ".join(words[:12]), "" if is_medley(title) else title):
        for other in lyrics_fetch.search_by_text(text):
            if other in tried or len(tried) >= 4:
                continue
            tried.append(other)
            found = lyrics_fetch.fetch_one(*other, cache=cache,
                                           sources=sources)
            if found is not None and fits(found.lines, words):
                keep_alias(lyrics_fetch.box(artist, title, cache),
                           found.artist, found.title)
                if had is not None:
                    had.append(found)
                return found
    return None
