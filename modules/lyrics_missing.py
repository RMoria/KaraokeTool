"""v1.0.232: C.15 - the lyrics of the songs that have none yet.

The owner, 4 December, asked how the lyrics from the internet were doing:
12,904 songs with a disc or video read had none - "The Beach Boys - God
Only Knows" among them. Not because nobody has them: only the discs C.3
reads (``karaokecd``) were ever looked up; those of the collection
(``cd_collectie``) and the other places never.

C.15 takes every song in the register without any lyrics - those with a
reading first - and has the helpers look them up, :data:`A_ROUND` a
round, in portions of :data:`PORTION` songs (the rounds of C.3:
:func:`modules.cdg_survey.run_lyrics_round`); what comes back goes into
the register as C.3's does (:func:`modules.cdg_survey.keep_lyrics`),
written out whole. A song already looked up under its name is not asked
again.
"""
from __future__ import annotations

import logging
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.15"
#: v1.0.329: the loose carnival songs are C.18's.
OTHERS = "NOT (f.kind = 'mp3' AND f.place LIKE 'carnaval_%')"
PORTION = 500
A_ROUND = 20


def wanted(db) -> list[tuple[str, str]]:
    """``(song key, a file name of it)`` of the songs without lyrics; a
    song with a reading first."""
    rows = db.execute(
        "SELECT s.key, MIN(f.name), MAX(EXISTS (SELECT 1 FROM reading r "
        "WHERE r.name = f.name COLLATE NOCASE)) FROM song s JOIN file f ON "
        f"f.song_key = s.key AND f.status = 'present' AND {OTHERS} "
        "WHERE NOT EXISTS "
        "(SELECT 1 FROM lyrics l WHERE l.song_key = s.key) GROUP BY s.key"
    ).fetchall()
    rows.sort(key=lambda row: (-int(row[2] or 0), row[0]))
    return [(str(row[0]), str(row[1])) for row in rows if row[1]]


def due(failed: dict) -> bool:
    """A site that could not be asked may be asked now, and answers."""
    import time

    from . import lyrics_fetch, site_pace

    return any(time.time() - float(at) >= lyrics_fetch.NOTHING_DAYS * 86400
               and site_pace.works(site) for site, at in failed.items())


def single(db) -> list[tuple[str, str]]:
    """v1.0.327 (the owner, 25 December: "Laat aanvullen voor meerdere
    sites"): ``(song key, a file name of it)`` of the songs whose lyrics
    came of one site before the hits were held against the name of the
    song; those with a file not at 100 % first."""
    import json

    from . import song_store

    keys = []
    for key, data in db.execute("SELECT song_key, data FROM lyrics WHERE "
                                "source='reference.json' AND song_key != ''"):
        try:
            found = json.loads(song_store._text(data))
        except (TypeError, ValueError):
            continue
        if len(found.get("sources") or []) != 1:
            continue
        # v1.0.328: or a site that was at rest then answers now
        if not found.get("checked") or due(found.get("failed") or {}):
            keys.append(str(key))
    out = []
    for key in keys:
        row = db.execute(
            "SELECT MIN(f.name), MAX(f.kind = '100') FROM file f WHERE "
            f"f.song_key = ? AND f.status = 'present' AND {OTHERS}",
            (key,)).fetchone()
        if row and row[0]:
            # "Artist - Title.timing.json" of a song at 100 %
            out.append((int(row[1] or 0), key, str(row[0]).replace(
                ".timing.json", ".json")))
    return [(key, name) for _done, key, name in sorted(out)]


def run(context, report, cancelled) -> str:
    from . import (__version__, cdg_survey, cdg_truth, library,
                   lyrics_fetch, lyrics_sites, song_db, test_board,
                   work_queue)

    db = library.connect(song_db.path_of(context.paths.config_dir))
    try:
        songs = wanted(db)
        again = single(db)
    finally:
        db.close()
    asked = []
    for _key, name in songs:
        artist, title = cdg_truth.search_names(Path(name))
        # v1.0.258: nor a song no site had lately
        if artist and title and not lyrics_fetch.is_cached(artist, title) \
                and not lyrics_fetch.nothing_lately(artist, title):
            asked.append([name, artist, title])
    for _key, name in again:
        artist, title = cdg_truth.search_names(Path(name))
        found = lyrics_fetch.load_cached(artist, title) \
            if artist and title else None
        if found is not None and len(found.sources) == 1 and (
                not found.checked or due(found.failed)):
            asked.append([name, artist, title])
    if not asked:
        return t("c15_none").format(songs=len(songs))
    try:
        sources = list(lyrics_sites.active_sources() or [])
    except Exception:  # noqa: BLE001 - the helper takes its own
        sources = []
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__, False,
                                     kinds={cdg_survey.LYRICS_KIND})
    counts = {"rounds": 0, "answered": 0, "kept": 0}
    total = -(-len(asked) // A_ROUND)
    rounds = []
    for start in range(0, len(asked), A_ROUND):
        part = asked[start:start + A_ROUND]
        rounds.append({
            "id": work_queue.job_id(f"lyrics|{CODE}|{version}|{part[0][0]}|"
                                    f"{len(part)}"),
            "kind": cdg_survey.LYRICS_KIND, "class": "lyrics", "needs": [],
            "label": f"{CODE} {t('lyrics_round')} {part[0][0]}"[:60],
            "payload": {"songs": part, "sources": sources}})
    portion = PORTION // A_ROUND
    given = {"at": portion}

    def feed() -> list | None:
        if given["at"] >= len(rounds):
            return None
        some = rounds[given["at"]:given["at"] + portion]
        given["at"] += len(some)
        return some

    def on_answer(answer: dict) -> None:
        counts["answered"] += 1
        result = (answer.get("result") or {}).get("result") or \
            answer.get("result") or {}
        try:
            counts["kept"] += cdg_survey.keep_lyrics(result)
        except Exception:  # noqa: BLE001 - one round, not the test
            logger.exception(t("log_cdg_lyrics_keep_failed"),
                             (answer.get("job") or {}).get("id"))
        test_board.running(CODE, done=counts["answered"], total=total,
                           phase=t("c15_phase"))

    logger.info(t("log_c15_start"), len(songs), len(asked), total)
    test_board.running(CODE, done=0, total=total, phase=t("c15_phase"))
    work_queue.run_jobs(queue, rounds[:portion], version,
                        {cdg_survey.LYRICS_KIND: cdg_survey.run_lyrics_round},
                        on_answer, cancelled, test=CODE, feed=feed,
                        feed_kinds=[cdg_survey.LYRICS_KIND])
    return t("c15_done").format(songs=len(asked), rounds=counts["answered"],
                                kept=counts["kept"])
