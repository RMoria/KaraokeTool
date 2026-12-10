"""v1.0.259: M.13 - the lyrics kept under the song's name without the
maker's mark.

9 December: of the 9,740 songs no lyrics site had, 7,808 had been asked
with the maker's mark in the title ("Neil Diamond - Shilo [SC Karaoke]"
asked as "Shilo SC Karaoke"); 51,057 texts that were found anyway stood
under such a name. :func:`modules.cdg_truth.search_names` leaves the
mark out now. Once (:data:`RULES`), over every file in the register: what
was kept under the old name moves to the new one - a found text with its
site texts; a "nothing found" of the old name is dropped, so the song is
asked again by its right name. A name that has a found text already is
left alone. A song kept under no name of its own while another way to
ask for it is kept gets that name written down (``alias.json``). On the
board as M.13.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.13"
RULES = 1
STATE = "lyrics_keys.json"
NOTHING = "nothing.json"
REFERENCE = "reference.json"


def old_names(name: str) -> tuple[str, str]:
    """How the lyrics were looked up before v1.0.259 (the mark kept)."""
    from . import cdg_truth
    from .library import in_order

    artist, title = cdg_truth.disc_names(Path(name))
    artist = in_order(artist)
    return (cdg_truth._VERSION_TAGS.sub("", artist).strip(" -"),
            cdg_truth._VERSION_TAGS.sub("", title).strip(" -"))


def key_of(artist: str, title: str) -> str:
    from . import lyrics_fetch

    return lyrics_fetch.cache_key(artist, title)


def moves(names) -> dict[str, str]:
    """``{old key: new key}`` of the names whose key changed."""
    from . import cdg_truth

    out = {}
    for name in names:
        old = key_of(*old_names(name))
        new = key_of(*cdg_truth.search_names(Path(name)))
        if old != new:
            out.setdefault(old, new)
    return out


def apply(db, changed: dict[str, str]) -> dict:
    """Move the rows of the old keys (in one transaction)."""
    counts = {"moved": 0, "again": 0, "kept": 0}

    def sources(key: str) -> set:
        return {row[0] for row in db.execute(
            "SELECT source FROM lyrics WHERE cache_key=?", (key,))}

    # the old keys with a found text first: one of several marks of a
    # song (SC, SF...) gives the new name its text
    ordered = sorted(changed.items(),
                     key=lambda item: REFERENCE not in sources(item[0]))
    with db:
        for old, new in ordered:
            have = sources(old)
            if not have:
                continue
            if REFERENCE in have and REFERENCE not in sources(new):
                db.execute("DELETE FROM lyrics WHERE cache_key=?", (new,))
                db.execute("UPDATE lyrics SET cache_key=? WHERE "
                           "cache_key=? AND source<>?", (new, old, NOTHING))
                db.execute("DELETE FROM lyrics WHERE cache_key=?", (old,))
                counts["moved"] += 1
            elif REFERENCE not in have:
                db.execute("DELETE FROM lyrics WHERE cache_key=? AND "
                           "source=?", (old, NOTHING))
                counts["again"] += 1
            else:
                counts["kept"] += 1
    return counts


def found_other_way(db, names) -> int:
    """v1.0.259: a song kept under no name of its own while one of the
    other ways to ask for it (:func:`modules.lyrics_fetch.search_variants`)
    is kept: that name written down for it (``alias.json``), so it is not
    asked again. Returns how many."""
    import time

    from . import cdg_truth, lyrics_fetch, song_store

    have = {row[0] for row in db.execute(
        "SELECT cache_key FROM lyrics WHERE source IN (?, ?)",
        (REFERENCE, lyrics_fetch.ALIAS))}
    written = 0
    seen = set()
    with db:
        for name in names:
            artist, title = cdg_truth.search_names(Path(name))
            key = key_of(artist, title)
            if key in have or key in seen:
                continue
            seen.add(key)
            for other_artist, other_title in lyrics_fetch.search_variants(
                    artist, title):
                if key_of(other_artist, other_title) not in have:
                    continue
                db.execute(
                    "INSERT OR REPLACE INTO lyrics (cache_key, source, "
                    "data, fetched_at) VALUES (?,?,?,?)",
                    (key, lyrics_fetch.ALIAS, song_store.pack(
                        {"artist": other_artist, "title": other_title}),
                     time.time()))
                db.execute("DELETE FROM lyrics WHERE cache_key=? AND "
                           "source=?", (key, NOTHING))
                written += 1
                break
    return written


def _done(config_dir: Path) -> bool:
    try:
        return int(json.loads((Path(config_dir) / STATE).read_text(
            encoding="utf-8")).get("rules") or 0) >= RULES
    except (OSError, ValueError, AttributeError):
        return False


def run(context, db_path: Path | None = None, force: bool = False) -> dict:
    from . import library, song_db, test_board

    config_dir = Path(context.paths.config_dir)
    counts = {"moved": 0, "again": 0, "kept": 0}
    if not force and _done(config_dir):
        return counts
    path = db_path or song_db.path_of(config_dir)
    if not Path(path).exists():
        return counts
    test_board.running(CODE, phase=t("m13_phase"))
    db = library.connect(path)
    try:
        names = [row[0] for row in db.execute(
            "SELECT DISTINCT name FROM file WHERE name IS NOT NULL")]
        counts = apply(db, moves(names))
        counts["other_way"] = found_other_way(db, names)
    finally:
        db.close()
        test_board.done(CODE)
    try:
        (config_dir / STATE).write_text(json.dumps(
            {"rules": RULES, **counts}), encoding="utf-8")
    except OSError:
        pass
    logger.info(t("log_m13_done"), counts["moved"], counts["again"],
                counts["kept"], counts.get("other_way", 0))
    return counts
