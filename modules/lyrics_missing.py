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
import re
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.15"
#: v1.0.329: the loose carnival songs are C.18's; v1.0.342: those of the one
#: folder it does (28 December: of ``carnaval_2027``, 2,011 songs, none was
#: ever looked up - this test left them to C.18, which never had them).
OTHERS = "NOT (f.kind = 'mp3' AND f.place = 'carnaval_mp3')"
PORTION = 500
A_ROUND = 20


def names(name: str) -> tuple[str, str]:
    """Artist and title to look a song up by, from the name of its file;
    v1.0.342: "Artist - Title.timing.json" is no song "Title.timing"."""
    from . import cdg_truth

    return cdg_truth.search_names(Path(re.sub(
        r"(?i)\.(?:timing|usdb)(?=\.json$)", "", str(name))))


def linked(db) -> int:
    """v1.0.342 (28 December: 24,775 songs had lyrics that hung on a name
    of before - "david bowie - fame cb karaoke" - so that what looks by
    the song, the language and the language model's rounds, never saw
    them): lyrics of no song any more go to the song whose name they are
    kept by. Returns how many songs got theirs."""
    from . import lyrics_fetch

    loose = {str(row[0]) for row in db.execute(
        "SELECT DISTINCT l.cache_key FROM lyrics l WHERE l.source = "
        "'reference.json' AND NOT EXISTS (SELECT 1 FROM song s WHERE s.key "
        "= l.song_key)")}
    if not loose:
        return 0
    found: dict[str, str] = {}
    for key, name in db.execute(
            "SELECT f.song_key, f.name FROM file f JOIN song s ON s.key = "
            "f.song_key WHERE f.status = 'present' AND NOT EXISTS (SELECT 1 "
            "FROM lyrics l WHERE l.song_key = f.song_key)"):
        artist, title = names(name)
        if not artist or not title:
            continue
        for one, other in ((artist, title), (title, artist)):
            kept = lyrics_fetch.cache_key(one, other)
            if kept in loose:
                found.setdefault(kept, str(key))
                break
    rows = [(key, kept) for kept, key in found.items()]
    for start in range(0, len(rows), 500):      # others write too
        with db:
            db.executemany("UPDATE lyrics SET song_key=? WHERE cache_key=?",
                           rows[start:start + 500])
    return len(set(found.values()))


def wanted(db) -> list[tuple[str, str]]:
    """``(song key, a file name of it)`` of the songs without lyrics; the
    new carnival songs first (v1.0.342), then those with a reading."""
    rows = db.execute(
        "SELECT s.key, MIN(f.name), 2 * MAX(f.kind = 'mp3') + MAX(EXISTS "
        "(SELECT 1 FROM reading r "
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
            out.append((int(row[1] or 0), key, str(row[0])))
    return [(key, name) for _done, key, name in sorted(out)]


#: v1.0.353 (the owner, 29 December: the looking for lyrics begins at the A
#: again after every update): the songs asked lately, whatever came of it.
ASKED = "c15_asked.json"
#: A song of which a site was away then is asked again after this long.
LATER_S = 86400.0


#: v1.0.357 (the owner, 29 December: "in doubt whether it is instrumental,
#: the program first looks whether lyrics of it exist. No lyrics is do not"):
#: songs that wait for their lyrics - ``[[artist, title]]``, K.7's list -
#: are looked up before all others.
FIRST = "lyrics_first.json"
#: Fewer words than this are the name of a tune, not lyrics.
WORDS_LEAST = 8


def ask_first(config_dir, songs: list) -> None:
    """Keep ``songs`` as those to look up first; written when it changed."""
    import json

    path = Path(config_dir) / FIRST
    text = json.dumps([list(song) for song in songs], ensure_ascii=False)
    try:
        if not path.is_file() or path.read_text(encoding="utf-8") != text:
            spare = path.with_suffix(".tmp")
            spare.write_text(text, encoding="utf-8")
            spare.replace(path)
    except OSError:
        logger.warning(t("log_report_write_failed"), FIRST)


def _first(config_dir) -> list[tuple[str, str]]:
    import json

    try:
        return [(str(artist), str(title)) for artist, title in json.loads(
            (Path(config_dir) / FIRST).read_text(encoding="utf-8"))]
    except (OSError, ValueError, TypeError):
        return []


def has_lyrics(artist: str, title: str, done: dict) -> bool | None:
    """Whether the song has lyrics; ``None``: nobody looked yet."""
    from . import lyrics_fetch

    found = lyrics_fetch.load_cached(artist, title)
    if found is not None:
        words = [word for word in found.words() if word != "instrumental"]
        return len(words) >= WORDS_LEAST
    if f"{artist} - {title}" in done or \
            lyrics_fetch.nothing_lately(artist, title):
        return False
    return None


def _old(at, seconds: float) -> bool:
    return time.time() - float(at or 0) >= seconds


def asked_lately(config_dir) -> dict:
    """``{file name: when}``, those of :data:`lyrics_fetch.NOTHING_DAYS`."""
    import json

    from . import lyrics_fetch

    try:
        found = json.loads((Path(config_dir) / ASKED).read_text(
            encoding="utf-8"))
        return {name: at for name, at in found.items()
                if not _old(at, lyrics_fetch.NOTHING_DAYS * 86400)}
    except (OSError, ValueError, AttributeError):
        return {}


def _keep_asked(config_dir, done: dict) -> None:
    import json

    path = Path(config_dir) / ASKED
    try:
        spare = path.with_suffix(".tmp")
        spare.write_text(json.dumps(done, ensure_ascii=False),
                         encoding="utf-8")
        spare.replace(path)
    except OSError:
        logger.warning(t("log_report_write_failed"), ASKED)


def medleys(db, done: dict) -> tuple[set, list]:
    """v1.0.354: every medley of the register: no site is asked for it by
    its name. With a reading: the lyrics it has are held against the words
    read (of 208, 201 had those of another song), those put together
    (:func:`modules.lyrics_by_words.medley`) take their place when they fit
    better, and what fits hardly goes. Returns the names, and the pieces of
    text whose song is to be looked for ``[name, artist, title, words]``."""
    from . import lyrics_by_words as by, lyrics_fetch

    out, asked, made, gone = set(), [], 0, 0
    for name, _key in db.execute(
            "SELECT MIN(name), song_key FROM file WHERE status='present' AND "
            "(name LIKE '%medley%' OR name LIKE '%megamix%' OR name LIKE "
            "'%potpourri%') GROUP BY song_key").fetchall():
        artist, title = by.real_names(*names(str(name)))
        if not artist or not title or not by.is_medley(title):
            continue
        out.add(name)
        mark = f"{name}#"
        at = float(done.get(mark) or 0)
        # looked at again only when a piece of it was looked up since
        if at and not any(float(when) > at for key, when in done.items()
                          if key.startswith(mark) and key != mark):
            continue
        read = by.read_lines(db, name)
        done[mark] = time.time()
        if len(read) < 2 * by.RUN_LEAST:
            asked += [[f"{mark}{part}", artist, part]
                      for part in by.parts(title)
                      if f"{mark}{part}" not in done]
            continue
        words = lyrics_fetch.normal_words(" ".join(read))
        has = lyrics_fetch.load_cached(artist, title)
        now = by.share(has.lines, words) if has is not None else 0.0
        lines, of = by.medley(db, artist, title, name, read)
        fit = by.share(lines, words)
        if lines and fit > now + 0.02:
            by.keep_medley(artist, title, lines, of)
            made += 1
        elif has is not None and now < by.HARDLY:
            by.drop(artist, title)
            gone += 1
        if max(fit, now) < by.WHOLE:
            asked += [[f"{mark}{number}", artist, by.piece_name(title, number),
                       piece] for number, piece in by.pieces(read, lines)
                      if f"{mark}{number}" not in done]
    logger.info(t("log_c15_medleys"), len(out), made, gone, len(asked))
    return out, asked


def collections(db, done: dict) -> list[tuple[str, str]]:
    """v1.0.359 (the owner, 29 December: "see whether you meet more general
    terms such as Christmas or Standards, and whether it can be traced to a
    song we have, or an artist found"): of 2,087 such songs some 800 had
    the lyrics of another song by that title - with nobody who sings, a
    site gives the first it has. The lyrics are held against the words
    read, once: what hardly fits goes, and those songs are looked for by
    their words. Returns them, as :func:`wanted` does."""
    from . import lyrics_by_words as by, lyrics_fetch

    out, right, sung = [], 0, 0
    for key, name in db.execute(
            "SELECT song_key, MIN(name) FROM file WHERE status='present' AND "
            f"song_key IN (SELECT song_key FROM lyrics) AND name IN (SELECT "
            "name FROM reading) GROUP BY song_key").fetchall():
        artist, title = by.real_names(*names(str(name)))
        mark = f"{name}#words"
        if not artist or not title or mark in done or \
                by.is_medley(title) or not by.no_artist(artist):
            continue
        read = lyrics_fetch.normal_words(" ".join(by.read_lines(db, name)))
        has = lyrics_fetch.load_cached(artist, title)
        if has is None or len(read) < by.WORDS_LEAST:
            continue
        done[mark] = time.time()
        fit = by.share(has.lines, read)
        if fit >= by.WORDS_FIT:
            right += 1
            continue
        other = by.own_song(db, title, read)
        if other and other != (has.artist, has.title):
            by.drop(artist, title)
            by.keep_alias(lyrics_fetch.box(artist, title), *other)
            sung += 1
        elif fit < by.HARDLY:
            by.drop(artist, title)
            done.pop(name, None)            # asked again, by its words
            out.append((str(key), str(name)))
    if right or sung or out:
        logger.info(t("log_c15_collections"), right, sung, len(out))
    return out


def _by_words(db, songs: list, words: dict) -> set:
    """v1.0.353: the songs of ``songs`` whose lyrics are here by the words
    read: "Kinderliedjes" with the song by its singer; ``words`` gets what
    was read of the others without a singer."""
    from . import lyrics_by_words, lyrics_fetch

    out, found = set(), 0
    for _key, name in songs:
        artist, title = lyrics_by_words.real_names(*names(name))
        if not artist or not title or lyrics_fetch.is_cached(artist, title):
            continue
        if lyrics_by_words.no_artist(artist):
            read = lyrics_fetch.normal_words(" ".join(
                lyrics_by_words.read_lines(db, name)))
            other = lyrics_by_words.own_song(db, title, read)
            if other:
                lyrics_by_words.keep_alias(
                    lyrics_fetch.box(artist, title), *other)
                out.add(name)
                found += 1
            else:
                words[name] = read[:lyrics_by_words.GIVEN]
    if found:
        logger.info(t("log_c15_words"), found)
    return out


def run(context, report, cancelled) -> str:
    from . import (__version__, cdg_survey, library, lyrics_by_words,
                   lyrics_fetch, lyrics_sites, song_db, test_board,
                   work_queue)

    db = library.connect(song_db.path_of(context.paths.config_dir))
    try:
        got = linked(db)
        words: dict = {}
        by_words: set = set()
        pieces: list = []
        done = asked_lately(context.paths.config_dir)
        if got:
            logger.info(t("log_c15_linked"), got)
        songs = wanted(db)
        try:
            here = {name for _key, name in songs}
            songs += [song for song in collections(db, done)
                      if song[1] not in here]
            by_words = _by_words(db, songs, words)
            of_medleys, pieces = medleys(db, done)
            by_words |= of_medleys
            _keep_asked(context.paths.config_dir, done)
        except Exception:  # noqa: BLE001 - a help, not the test
            logger.exception(t("log_c15_words_failed"))
        again = single(db)
    finally:
        db.close()
    asked = [[f"{artist} - {title}", artist, title]
             for artist, title in _first(context.paths.config_dir)
             if has_lyrics(artist, title, done) is None]
    later: list = []
    without = 0
    for _key, name in songs:
        artist, title = lyrics_by_words.real_names(*names(name))
        # v1.0.342: found under another name is not without
        if artist and title and lyrics_fetch.is_cached(artist, title):
            continue
        if artist and title and name in by_words:
            continue
        without += 1
        # v1.0.258: nor a song no site had lately
        if artist and title and name not in done and \
                not lyrics_fetch.nothing_lately(artist, title):
            asked.append([name, artist, title, words.get(name) or []])
    for _key, name in again:
        artist, title = names(name)
        found = lyrics_fetch.load_cached(artist, title) \
            if artist and title and name not in by_words else None
        if found is None or len(found.sources) != 1:
            continue
        # v1.0.353: a site that was away is asked after all the others
        if name in done or found.checked:
            if due(found.failed) and _old(done.get(name), LATER_S):
                later.append([name, artist, title])
        else:
            asked.append([name, artist, title])
    asked += pieces + later
    if not asked:
        return t("c15_none").format(songs=without)
    try:
        sources = list(lyrics_sites.active_sources() or [])
    except Exception:  # noqa: BLE001 - the helper takes its own
        sources = []
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__, False,
                                     kinds={cdg_survey.LYRICS_KIND})
    counts = {"rounds": 0, "answered": 0, "kept": 0}
    # (v1.0.353: with what was asked before, so the board goes on)
    before = len(done) // A_ROUND
    total = before - (-len(asked) // A_ROUND)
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
        songs_of = ((answer.get("job") or {}).get("payload") or {}).get(
            "songs") or []
        if not result.get("failed") and "folders" in result:
            done.update({song[0]: time.time() for song in songs_of})
            _keep_asked(context.paths.config_dir, done)
        test_board.running(CODE, done=before + counts["answered"],
                           total=total,
                           phase=t("c15_phase"))

    logger.info(t("log_c15_start"), without, len(asked), len(rounds))
    test_board.running(CODE, done=before, total=total, phase=t("c15_phase"))
    work_queue.run_jobs(queue, rounds[:portion], version,
                        {cdg_survey.LYRICS_KIND: cdg_survey.run_lyrics_round},
                        on_answer, cancelled, test=CODE, feed=feed,
                        feed_kinds=[cdg_survey.LYRICS_KIND])
    return t("c15_done").format(songs=min(
        len(asked), counts["answered"] * A_ROUND), rounds=counts["answered"],
                                kept=counts["kept"])
