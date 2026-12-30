"""v1.0.223: the numbers of the songs for the web site's own page.

The owner, 4 December: "Pas op de website de index.php aan zodat die
interessante grafieken en statistieken laat zien over de huidige bestanden
(zonder karafun of andere merken te laten zien). Als deze niet direct uit
de database kan lezen, kan er eentje op de server maken" and "die website
laten zien als er geen code wordt meegegeven aan index.php".

The web server cannot read the register (it is on the program's computer,
1.8 GB), so the program puts a small file with counts on the site once an
hour (:func:`collect`, :func:`keep_publishing`: ``kt_data/site_stats.json``)
and ``index.php`` draws it for whoever comes without a key. Counts only:
no file names, no computer names, no makers - the kinds are named by
their quality (:data:`KIND_NAMES`; KaraFun's videos are karaoke videos
like the others), and an "artist" that is a maker is left out
(:data:`MAKER_WORDS`).
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

#: The kinds of the library by their quality, without a maker.
KIND_NAMES = {"100": "100%", "cdg": "CD+G", "karafun": "karaoke-video",
              "video": "karaoke-video", "mp3": "mp3"}
KIND_ORDER = ("100%", "CD+G", "karaoke-video", "mp3")
#: An "artist" with one of these in its name is a maker, not an artist.
MAKER_WORDS = ("karafun", "karaoke", "sunfly", "sound choice",
               "chartbuster", "singsation", "pocket songs", "mr entertainer",
               "nutech", "stingray", "party tyme")
TOP_ARTISTS = 20
DAYS = 30
FILE = "kt_data/site_stats.json"


def _kind(name: str) -> str:
    return KIND_NAMES.get(str(name or ""), "")


def _maker(name: str) -> bool:
    """A maker, or (v1.0.235, the owner: "Children, Standard, Christmas
    ... generieke dingen niet daar weergeven") no artist at all: words of
    ``words_generic_artist`` in the translation table."""
    low = str(name or "").lower()
    return not low.strip() or any(word in low for word in MAKER_WORDS) or \
        generic_artist(name)


def generic_artist(name: str, more: str = "") -> bool:
    from .lyrics_fetch import vocabulary

    low = str(name or "").lower()
    generic = vocabulary("words_generic_artist")
    if not generic:
        return False
    if more:
        generic = f"{more}|{generic}"
    # nothing left but such words: "Traditional Nursery Rhymes"
    rest = re.sub(rf"\b(?:{generic})\b|[^a-z0-9]+", " ", low).split()
    return not rest


def collect(db, workers: list | None = None, board: list | None = None,
            now: float | None = None) -> dict:
    """The counts from the register ``db`` (the library's tables), the
    helpers' lanes (``workers``: their statuses) and the tests on the
    board."""
    from . import __version__, work_queue

    now = time.time() if now is None else now
    out: dict = {"at": int(now), "version": __version__}
    songs = {}
    for best, count in db.execute("SELECT best, COUNT(*) FROM song GROUP BY "
                                  "best"):
        kind = _kind(best)
        if kind:
            songs[kind] = songs.get(kind, 0) + int(count)
    out["songs"] = sum(songs.values())
    out["songs_by_kind"] = [[kind, songs.get(kind, 0)] for kind in
                            KIND_ORDER if songs.get(kind)]
    files = {}
    for kind_name, count in db.execute(
            "SELECT kind, COUNT(*) FROM file WHERE status='present' GROUP BY "
            "kind"):
        kind = _kind(kind_name)
        if kind:
            files[kind] = files.get(kind, 0) + int(count)
    out["files"] = sum(files.values())
    out["files_by_kind"] = [[kind, files.get(kind, 0)] for kind in
                            KIND_ORDER if files.get(kind)]
    out["background_own"] = int(db.execute(
        "SELECT COUNT(*) FROM song WHERE best IN ('100', 'cdg')").fetchone()
        [0])
    out["artists"] = int(db.execute(
        "SELECT COUNT(DISTINCT artist_key) FROM song WHERE artist_key != ''"
        ).fetchone()[0])
    languages = [[str(language or "?"), int(count)] for language, count in
                 db.execute("SELECT language, COUNT(*) FROM song GROUP BY "
                            "language ORDER BY COUNT(*) DESC")]
    known = [row for row in languages if row[0] != "?"]
    out["languages"] = known[:8] + ([["overig", sum(
        row[1] for row in known[8:])]] if len(known) > 8 else [])
    out["language_unknown"] = sum(row[1] for row in languages
                                  if row[0] == "?")
    out["dutch"] = sum(row[1] for row in known if row[0] in ("nl", "Dutch",
                                                             "dutch"))
    top = []
    for name, count in db.execute(
            "SELECT a.name, COUNT(*) FROM song s JOIN artist a ON a.key = "
            "s.artist_key GROUP BY s.artist_key ORDER BY COUNT(*) DESC "
            "LIMIT ?", (TOP_ARTISTS * 6,)):
        if not _maker(name):
            top.append([str(name), int(count)])
        if len(top) == TOP_ARTISTS:
            break
    out["top_artists"] = top
    # to 100 % a day: a disc moved there, or a file that became 100 %
    first_day = time.strftime("%Y-%m-%d", time.localtime(
        now - (DAYS - 1) * 86400))
    days = {}
    for day, count in db.execute(
            "SELECT date(at, 'unixepoch', 'localtime') AS day, COUNT(*) FROM "
            "event WHERE at IS NOT NULL AND (what='moved_100' OR (what="
            "'kind' AND detail LIKE '%> 100')) GROUP BY day"):
        if day and day >= first_day:
            days[str(day)] = int(count)
    out["to_100_days"] = [[time.strftime("%Y-%m-%d", time.localtime(
        now - (DAYS - 1 - n) * 86400)), 0] for n in range(DAYS)]
    for row in out["to_100_days"]:
        row[1] = days.get(row[0], 0)
    out["to_100_total"] = songs.get("100%", 0)
    hosts = {work_queue.host_of(str(status.get("worker") or ""))
             for status in workers or []}
    out["helpers"] = len(hosts - {""})
    out["lanes"] = len(workers or [])
    out["busy_lanes"] = sum(1 for status in workers or []
                            if status.get("state") == "working")
    out["tests"] = [{"code": str(entry.get("code") or ""),
                     "done": int(entry.get("done") or 0),
                     "total": int(entry.get("total") or 0)}
                    for entry in board or []
                    if entry.get("state") == "running"
                    and entry.get("total")]
    return out


def gather(context) -> dict | None:
    """:func:`collect` for the program (``None`` without a register)."""
    from . import library, song_db, test_board, work_queue

    path = song_db.path_of(context.paths.config_dir)
    if not Path(path).exists():
        return None
    db = library.connect(path)
    try:
        try:
            workers = work_queue.queue_for(context).ensure().active_workers()
        except Exception:  # noqa: BLE001 - the counts of the songs still
            workers = []
        return collect(db, workers, test_board.snapshot())
    finally:
        db.close()


#: How often the numbers go to the site.
EVERY_S = 3600.0
_STARTED: dict = {}


def publish(context) -> bool:
    """:func:`gather` as :data:`FILE` on the web site (its private part
    through the registry of the parts, the relay's settings): at home straight on the storage the site uses,
    else through the site. Whether it went (no site, no register: not)."""
    from . import plugins, run_code

    relay = plugins.registry().relay        # the private part, when there
    if relay is None:
        return False

    root = run_code.program_root()
    config = relay.program_config(root)
    if config is None:
        return False
    data = gather(context)
    if data is None:
        return False
    blob = json.dumps(data, ensure_ascii=False).encode("utf-8")
    folder = relay.storage_folder(config)
    storage = relay.Storage(folder) if folder else None
    if storage is not None and not relay.away(config) and \
            storage.reachable():
        storage.put_bytes(FILE, blob)
    else:
        relay.Client(config["url"], config["key"]).put_bytes(FILE, blob)
    return True


def keep_publishing(context, every_s: float = EVERY_S):
    """Beside the window: :func:`publish` now and every ``every_s``."""
    import logging
    import threading

    if _STARTED.get("thread") is not None:
        return None

    def work() -> None:
        while True:
            try:
                publish(context)
            except Exception as exc:  # noqa: BLE001 - a page, never the run
                logging.getLogger(__name__).debug("site stats: %s", exc)
            time.sleep(every_s)

    thread = threading.Thread(target=work, daemon=True, name="site_stats")
    _STARTED["thread"] = thread
    thread.start()
    return thread
