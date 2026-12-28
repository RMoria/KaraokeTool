"""v1.0.293: C.21 - lyrics of the carnival songs looked for by what was
heard, after C.19.

The owner, 16 December: of the songs C.19 heard sung, 64 % had lyrics of
another song (found by artist and title); "Na C.19 doen. Liedjes worden
ook vaak opnieuw door andere artiesten uitgebracht", and lyrics of another
artist may count where they fit - only the language model hears that they
may not be right.

* Which songs: the timings of C.19 with enough heard (:data:`HEARD_LEAST`
  words) whose lyrics were another song's, or who had none.
* How: a few stretches of what Whisper heard where murmel heard the same
  (:func:`stretches`) searched as text (:func:`modules.lyrics_fetch.
  search_by_text`); a hit's lyrics laid on what was heard
  (:func:`modules.carnaval_listen.score`) - the first that is not another
  song's is kept.
* v1.0.327 (25 December: the search by text found nothing for 740
  songs, while of the songs of the same title by another artist 17 of 27
  were what was sung): first the lyrics of a song of that title, whoever
  sings it (:func:`covers`), held against what was heard the same way.
* v1.0.329: before all that our own lyrics (:func:`own_texts`; 25
  December: for 223 of 1238 songs a text of the register had stretches of
  what was heard, 8 of the 17 tried fitted).
* Kept in ``nakijken\\carnaval\\lyrics_heard.json``: ``{stem: {"artist",
  "title", "other_artist"}}``; C.19 takes it as the song's lyrics from
  then on (and lays the song again).
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.21"
FOUND = "lyrics_heard.json"
HEARD_LEAST = 50
STRETCH = 8
TRIES = 3


def found_path(root: Path) -> Path:
    return Path(root) / "nakijken" / "carnaval" / FOUND


def load_found(root: Path) -> dict:
    try:
        found = json.loads(found_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def save_found(root: Path, found: dict) -> None:
    path = found_path(root)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_suffix(".tmp")
        spare.write_text(json.dumps(found, ensure_ascii=False, indent=1),
                         encoding="utf-8")
        spare.replace(path)
    except OSError:
        pass


def stretches(data: dict, count: int = TRIES) -> list[str]:
    """Stretches of :data:`STRETCH` words Whisper heard, from the middle
    of the song outwards, where murmel heard most of them too."""
    from .carnaval_listen import plain

    heard = [str(item[0]) for item in data.get("whisper") or []]
    other = {plain(str(item[0])) for item in data.get("murmel_words") or []}
    if len(heard) < STRETCH:
        return []
    starts = list(range(0, len(heard) - STRETCH + 1, STRETCH))
    middle = len(starts) // 2
    order = sorted(range(len(starts)), key=lambda at: abs(at - middle))
    out = []
    for start in (starts[at] for at in order):
        words = heard[start:start + STRETCH]
        if other and sum(plain(word) in other for word in words) < \
                STRETCH // 2:
            continue
        out.append(" ".join(words))
        if len(out) >= count:
            break
    return out


def wanted(data: dict) -> bool:
    return int(data.get("heard") or 0) >= HEARD_LEAST and \
        (data.get("lyrics_wrong") or not data.get("lyrics"))


#: So many words in a row the same, so many times, make a text of our own
#: worth laying on a song; the best of them are tried.
OWN_WORDS = 4
OWN_LEAST = 6
OWN_TRIES = 4
#: A stretch that more songs than this have says nothing.
OWN_COMMON = 6


def _stretches_of(words: list[str]) -> set:
    return set(zip(*(words[n:] for n in range(OWN_WORDS))))


def own_texts(songs: dict, rows, cancelled=lambda: False) -> dict:
    """``{stem: [(cache key, site), ...]}``: the lyrics in ``rows``
    (``(cache key, site, text)`` of the register) that hold most of what
    was heard in ``songs`` (``{stem: words}``), the best first."""
    from . import carnaval_listen, lyrics_fetch

    where: dict = {}
    for stem, words in songs.items():
        for stretch in _stretches_of(words):
            where.setdefault(stretch, set()).add(stem)
    where = {stretch: stems for stretch, stems in where.items()
             if len(stems) <= OWN_COMMON}
    best: dict = {}
    for number, (key, site, text) in enumerate(rows):
        if number % 1000 == 0 and cancelled():
            break
        counts: dict = {}
        words = lyrics_fetch.normal_words(text or "")
        if len(words) > carnaval_listen.LYRICS_MOST:
            continue                    # a book, not a song
        for stretch in _stretches_of(words):
            for stem in where.get(stretch, ()):
                counts[stem] = counts.get(stem, 0) + 1
        for stem, count in counts.items():
            if count >= OWN_LEAST:
                found = best.setdefault(stem, [])
                found.append((count, key, site))
                found.sort(reverse=True)
                del found[OWN_TRIES:]
    return {stem: [(key, site) for _count, key, site in found]
            for stem, found in best.items()}


def _kept_texts():
    """Every site's text in the register."""
    from . import song_store

    db = song_store.connect()
    if db is None:
        return
    for key, source, data in db.execute(
            "SELECT cache_key, source, data FROM lyrics WHERE source LIKE "
            "'%.txt'"):
        try:
            yield key, source, song_store._text(data)
        except Exception:  # noqa: BLE001 - one text
            continue


def covers(title: str, fetch) -> list[tuple[str, str, list[str]]]:
    """``("", title, lines)``: the lyrics the sites have under the title,
    of whatever artist."""
    if not title:
        return []
    try:
        found = fetch("", title)
    except Exception:  # noqa: BLE001 - then the search by text
        return []
    lines = list(getattr(found, "lines", None) or [])
    return [("", title, lines)] if lines else []


def look_up(stem: str, data: dict, search=None, fetch=None,
            own=()) -> dict | None:
    """The lyrics that fit what was heard, or None."""
    from . import carnaval_listen, carnaval_mp3, cdg_survey, lyrics_fetch

    search = search or lyrics_fetch.search_by_text
    fetch = fetch or lyrics_fetch.fetch_one
    own_artist, own_title = carnaval_mp3.clean_name(stem)

    def fits(lines: list[str]) -> bool:
        lyric = [word for line in lines for word in str(line).split()]
        return bool(lyric) and not carnaval_listen.score(
            lyric, data.get("whisper") or [], data.get("murmel_words"),
            data.get("others"))[1]

    from . import song_store

    for key, source in own:
        text = song_store.lyrics_get(key, source) or ""
        if fits(text.splitlines()):
            return {"title": key.replace("-", " "), "key": key,
                    "source": source, "artist": "",
                    "other_artist": key != lyrics_fetch.cache_key(
                        own_artist, own_title),
                    "at": time.strftime("%Y-%m-%d %H:%M")}
    for artist, title, lines in covers(own_title, fetch):
        if fits(lines):
            return {"artist": artist, "title": title, "other_artist": True,
                    "at": time.strftime("%Y-%m-%d %H:%M")}
    tried = set()
    for text in stretches(data):
        for artist, title in search(text):
            if (artist, title) in tried:
                continue
            tried.add((artist, title))
            try:
                found = fetch(artist, title)
            except Exception:  # noqa: BLE001 - one hit
                continue
            if fits(list(getattr(found, "lines", None) or [])):
                return {"artist": artist, "title": title,
                        "other_artist": cdg_survey.other_name(own_artist,
                                                              artist),
                        "at": time.strftime("%Y-%m-%d %H:%M")}
    return None


def lyric_for(root: Path, stem: str) -> list[str] | None:
    """The lyrics C.21 found for ``stem`` (C.19 takes them), else None."""
    from . import lyrics_fetch

    entry = load_found(root).get(stem)
    if not isinstance(entry, dict) or not entry.get("title"):
        return None
    if entry.get("key"):
        from . import song_store

        text = song_store.lyrics_get(entry["key"], entry["source"])
        return text.split() if text else None
    found = lyrics_fetch.load_cached(entry["artist"], entry["title"])
    if found is None:
        return None
    return [word for line in found.lines for word in str(line).split()]


def run(context, report, cancelled) -> str:
    root = Path(context.paths.root)
    timing = root / "nakijken" / "carnaval" / "timing"
    found = load_found(root)
    todo = []
    from . import heard_store

    for path in heard_store.paths(timing):
        kept = found.get(path.stem)
        if isinstance(kept, dict) and (kept.get("title") or
                                       kept.get("own")):
            continue
        data = heard_store.read(path)
        if data is None:
            continue
        if wanted(data):
            todo.append((path.stem, data))
    counts = {"looked": 0, "found": 0, "other": 0}
    from .carnaval_listen import plain

    own = own_texts({stem: [plain(str(word[0])) for word in
                            data.get("whisper") or []]
                     for stem, data in todo}, _kept_texts(), cancelled) \
        if todo else {}
    for number, (stem, data) in enumerate(todo):
        if cancelled():
            break
        report(0, f"{CODE} {stem}", number, len(todo))
        counts["looked"] += 1
        hit = look_up(stem, data, own=own.get(stem, ()))
        found[stem] = hit or {"none": time.strftime("%Y-%m-%d"),
                              "own": True}
        if hit:
            counts["found"] += 1
            counts["other"] += bool(hit["other_artist"])
        if number % 20 == 0:
            save_found(root, found)
    save_found(root, found)
    # C.19 lays the songs again with these lyrics
    if counts["found"] and not cancelled():
        from . import portions, work_queue

        portions.again(work_queue.queue_for(context).root, "C.19")
    return t("c21_done").format(total=len(todo), **counts)
