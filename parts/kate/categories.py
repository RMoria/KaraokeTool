"""The kinds of songs a guest can look through (v1.0.360).

The owner, 29 December: "see to categories in Kate's list too, such as film
and series (so Disney and Glee there), live, and whatever else can be told
apart". The register knows no genre; what a song is comes from its artist
(many are a film or a musical: "Grease", "Frozen", "TV Theme"), its title,
the names of its files - "(live at Wembley)", "[SF Disney Karaoke]" - and
the lists of the year. The words are in ``categories.json``; a song may be
of more than one kind, so the site gets them as bits of one number.
"""
from __future__ import annotations

import csv
import json
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

#: The Top 2000 and the 100% NL Top 1000 with the file each song has here.
LISTS = "toplijsten.csv"


def plain(text: str) -> str:
    text = unicodedata.normalize("NFD", str(text or "").lower()
                                 .replace("&", " and "))
    text = "".join(sign for sign in text if not unicodedata.combining(sign))
    return " ".join(re.sub(r"[^a-z0-9@]+", " ", text).split())


@lru_cache(maxsize=1)
def _rules() -> list[tuple[int, frozenset, dict, frozenset]]:
    found = json.loads(Path(__file__).with_suffix(".json").read_text(
        encoding="utf-8"))
    return [(one["bit"], frozenset(one.get("artists") or ()),
             {name: re.compile(one[name], re.I) for name in
              ("artist", "title", "file", "first", "place") if name in one},
             frozenset(one.get("not") or ()))
            for one in found.values()]


def bits_of(name: str) -> int:
    return int(json.loads(Path(__file__).with_suffix(".json").read_text(
        encoding="utf-8"))[name]["bit"])


def kinds(artist: str, title: str, names=(), places=(), first: str = "",
          language: str = "") -> int:
    """The kinds of a song: ``names`` of its files, ``places`` they are in,
    ``first`` the one that is sung from (a live recording is one only when
    that is what plays)."""
    who, what = plain(artist), plain(title)
    bare = who.removeprefix("the ").removeprefix("de ")
    out = 0
    for bit, artists, found, never in _rules():
        if language in never:
            continue            # the "carnaval" of Peru is another one
        if bare in artists or \
                "artist" in found and found["artist"].search(who) or \
                "title" in found and found["title"].search(what) or \
                "file" in found and any(
                    found["file"].search(name) for name in names) or \
                "first" in found and found["first"].search(first) or \
                "place" in found and any(
                    found["place"].search(place) for place in places):
            out |= bit
    return out


def lists(config_dir: Path) -> dict[str, int]:
    """``{file name: bits}`` of the songs in the lists of the year."""
    out: dict[str, int] = {}
    marks = (bits_of("top2000"), bits_of("nl1000"))
    try:
        with (Path(config_dir) / LISTS).open(encoding="utf-8-sig",
                                             newline="") as handle:
            rows = csv.reader(handle, delimiter=";")
            next(rows, None)
            for row in rows:
                if len(row) > 5 and row[5]:
                    out[row[5].lower()] = out.get(row[5].lower(), 0) | sum(
                        mark for mark, place in zip(marks, row) if place)
    except (OSError, csv.Error):
        pass
    return out
