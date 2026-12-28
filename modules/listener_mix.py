"""v1.0.327: which listener, or which listeners together, can be trusted to
come to the lyrics that were found (E.25).

The owner, 25 December: "Daar moet gekeken worden of een luisteraar of een
combinatie betrouwbaar bij de gedownloade songtekst kan komen".

A round keeps per word of the lyrics whether its listener heard it there
(:func:`marks`, "1" or "0"), for the song's own lyrics and for those of
another song. Every combination of one, two or three listeners is then
measured at home without listening again (:func:`combinations`):

* ``heard``: the share of the lyrics one of them heard;
* ``both``: the share at least two of them heard;
* ``other``: the share of another song's lyrics one of them "heard" - what
  is found by chance;
* ``limit``, ``right``: the share from which lyrics count as the song's
  own, and how often that is right over the own and the other lyrics.
"""
from __future__ import annotations

import itertools
from typing import Mapping, Sequence

MOST_TOGETHER = 3
#: Fewer songs heard by all of a combination say nothing.
SONGS_LEAST = 5


def marks(lyric: Sequence[str], words: Sequence[Mapping]) -> str:
    """Per word of the lyrics "1" when it was heard on its place."""
    from .carnaval_listen import laid

    if not lyric:
        return ""
    heard = [[str(word.get("word", word.get("text", ""))),
              float(word.get("start") or 0.0)] for word in words or ()]
    if not heard:
        return "0" * len(lyric)
    return "".join("0" if start is None else "1"
                   for start in laid(list(lyric), heard))


def share(rows: Sequence[str], least: int = 1) -> float:
    """The share of the words that ``least`` of the listeners heard."""
    length = min((len(row) for row in rows), default=0)
    if not length:
        return 0.0
    return sum(1 for at in range(length)
               if sum(row[at] == "1" for row in rows) >= least) / length


def best_limit(own: Sequence[float], other: Sequence[float]
               ) -> tuple[float, float]:
    """``(limit, right)``: the share that parts the own lyrics from those
    of another song best, and how often it is right (both counted alike)."""
    if not own or not other:
        return 0.0, 0.0
    tried = []
    for step in range(1, 100):
        limit = step / 100
        right = (sum(x >= limit for x in own) / len(own) +
                 sum(x < limit for x in other) / len(other)) / 2
        tried.append((right, limit))
    top = max(right for right, _limit in tried)
    limits = [limit for right, limit in tried if right == top]
    return limits[len(limits) // 2], top


def combinations(songs: Mapping[str, Mapping[str, Mapping]]) -> list[dict]:
    """Every combination over the songs all of its listeners heard, best
    first. ``songs``: ``{song: {system: {"on", "on_other"}}}``."""
    systems = sorted({system for found in songs.values()
                      for system in found})
    out = []
    for size in range(1, MOST_TOGETHER + 1):
        for group in itertools.combinations(systems, size):
            own, both, other = [], [], []
            for found in songs.values():
                if not all((found.get(s) or {}).get("on") for s in group):
                    continue
                rows = [found[s]["on"] for s in group]
                own.append(share(rows))
                both.append(share(rows, 2) if size > 1 else 0.0)
                strange = [found[s].get("on_other") or "" for s in group]
                if all(strange):
                    other.append(share(strange))
            if len(own) < SONGS_LEAST:
                continue
            limit, right = best_limit(own, other)
            out.append({"systems": group, "songs": len(own),
                        "heard": sum(own) / len(own),
                        "both": sum(both) / len(both),
                        "other": sum(other) / len(other) if other else 0.0,
                        "limit": limit, "right": right,
                        "full": sum(x >= 0.9 for x in own)})
    return sorted(out, key=lambda row: (-round(row["right"], 3),
                                        -row["heard"], len(row["systems"])))
