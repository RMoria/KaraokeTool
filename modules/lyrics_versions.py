"""v1.0.254: every site's text of a song, and how far each site can be
trusted.

The owner, 8 December: "Als een songtekst op meerdere sites voorkomt,
allemaal downloaden en bewaren. Bij twijfelwoorden ook de eventuele andere
gedownloade songteksten gebruiken. Houdt bij welke de meest betrouwbare
zijn en start het nakijken met de meest betrouwbare. Alle helpers kunnen
helpen hiermee."

* **C.17** - the songs whose text was not yet asked of every site that is
  on (``reference.json``'s ``asked``) go to the helpers in lyrics rounds
  (light: every helper, the web helpers and the program's own computer),
  only the sites missing asked; what comes back is put beside what was
  there (:func:`merge`) and the text of the song chosen again over all
  versions.
* **The weight of a site** (:func:`measure`, M.12 once a month and at the
  start of C.17): how much of the text of the discs at 100 % its texts
  hold (``config\\site_weights.json``); the choice between versions
  (:func:`modules.lyrics_fetch.consensus`) leans on it, the most trusted
  site first.
* A word in doubt that another site's text has on its place counts as
  read (:func:`modules.cdg_survey.mark_short_words`).
"""
from __future__ import annotations

import json
import logging
import re
import time
import zlib
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.17"
WEIGHTS = "site_weights.json"
MEASURE_CODE = "M.12"
MEASURE_AGAIN_S = 30 * 86400.0
#: Discs at 100 % measured per run.
MEASURE_DISCS = 1500
PORTION = 500
A_ROUND = 20
_WORD = re.compile(r"[^\W\d_]+")


def _words(blob) -> list[str]:
    from . import song_language

    return [w.lower() for w in _WORD.findall(song_language.text_of(blob))]


def measure(db, discs: int = MEASURE_DISCS) -> dict:
    """``{site: share}``: of the discs at 100 %, the mean share of the
    disc's words (in their order) a site's text holds."""
    import difflib

    scores: dict = {}
    seen = set()
    for blob, key in db.execute(
            "SELECT r.data, f.song_key FROM reading r JOIN file f ON f.name "
            "= r.name COLLATE NOCASE WHERE r.place IN ('karaokecd_read', "
            "'karafun_read') AND r.data IS NOT NULL LIMIT ?",
            (discs,)).fetchall():
        if key in seen:
            continue
        seen.add(key)
        truth = _words(blob)[:250]
        if len(truth) < 40:
            continue
        for source, data in db.execute(
                "SELECT source, data FROM lyrics WHERE song_key=? AND data "
                "IS NOT NULL AND source LIKE '%.txt'", (key,)):
            words = _words(data)[:400]
            if len(words) < 20:
                continue
            matcher = difflib.SequenceMatcher(None, truth, words,
                                              autojunk=False)
            same = sum(block.size for block in matcher.get_matching_blocks())
            scores.setdefault(source[:-4], []).append(same / len(truth))
    return {site: round(sum(values) / len(values), 3)
            for site, values in scores.items() if len(values) >= 20}


def weights_path(config_dir: Path) -> Path:
    return Path(config_dir) / WEIGHTS


def keep_measured(context, force: bool = False) -> dict:
    """M.12: the weights measured again when older than a month."""
    from . import library, song_db, test_board

    path = weights_path(context.paths.config_dir)
    try:
        if not force and time.time() - path.stat().st_mtime < \
                MEASURE_AGAIN_S:
            return {}
    except OSError:
        pass
    test_board.running(MEASURE_CODE, phase=t("m12_phase"))
    db = library.connect(song_db.path_of(context.paths.config_dir))
    try:
        found = measure(db)
    finally:
        db.close()
        test_board.done(MEASURE_CODE)
    if found:
        path.write_text(json.dumps({"measured": time.strftime(
            "%Y-%m-%d"), "sites": found}, indent=1), encoding="utf-8")
        logger.info(t("log_m12_done"), ", ".join(
            f"{site} {share}" for site, share in
            sorted(found.items(), key=lambda item: -item[1])))
    return found


def wanted(db, active: list[str]) -> list[tuple]:
    """``(box name, artist, title, sites not asked)`` of every song whose
    text was not asked of every site that is on."""
    from . import lyrics_fetch

    out = []
    for cache_key, blob in db.execute(
            "SELECT cache_key, data FROM lyrics WHERE source = "
            "'reference.json' AND data IS NOT NULL"):
        try:
            data = json.loads(zlib.decompress(blob).decode("utf-8"))
        except (zlib.error, ValueError, UnicodeDecodeError, TypeError):
            continue
        asked = set(data.get("asked") or lyrics_fetch._ASKED_BEFORE)
        missing = [site for site in active if site not in asked]
        if missing and data.get("artist") and data.get("title"):
            out.append((cache_key, data["artist"], data["title"],
                        tuple(missing)))
    return out


def merge(result: dict, cache: Path | None = None,
          active: list[str] | None = None) -> int:
    """What a round of C.17 fetched beside what a song had: the new sites'
    texts kept, the song's text chosen again over all of them; ``asked``
    the sites asked before and now. How many songs got a new text."""
    from . import lyrics_fetch, song_store

    cache = Path(cache or lyrics_fetch.CACHE_DIR)
    lyrics_fetch.merge_health(result.get("sites") or {}, cache)
    grown = 0
    for name, files in (result.get("folders") or {}).items():
        if not isinstance(files, dict) or "/" in name or "\\" in name or \
                name in (".", ".."):
            continue
        box = lyrics_fetch.Box(cache / name, cache == Path(
            lyrics_fetch.CACHE_DIR) and song_store.here())
        try:
            old = json.loads(box.read("reference.json") or "{}")
            new = json.loads(files.get("reference.json") or "{}")
        except ValueError:
            continue
        artist = old.get("artist") or new.get("artist") or ""
        title = old.get("title") or new.get("title") or ""
        added = False
        for file_name, text in files.items():
            if file_name == "reference.json" or "/" in file_name or \
                    "\\" in file_name or file_name == "nothing.json":
                continue
            if box.read(file_name) is None:
                box.write(file_name, str(text))
                added = True
        asked = list(dict.fromkeys(list(old.get("asked") or
                                        lyrics_fetch._ASKED_BEFORE) +
                                   list(new.get("asked") or [])))
        if not added:
            if old:
                old["asked"] = asked
                box.write("reference.json", json.dumps(
                    old, ensure_ascii=False, indent=1))
            continue
        names = list(dict.fromkeys(list(old.get("sources") or []) +
                                   list(old.get("dropped") or []) +
                                   list(active or []) + asked))
        texts = lyrics_fetch._site_texts(box, names, artist, title)
        reference = lyrics_fetch.consensus(texts, artist, title)
        if reference is None:
            continue
        reference.asked = asked
        box.write("reference.json", json.dumps(
            reference.as_dict(), ensure_ascii=False, indent=1))
        grown += 1
    return grown


def run(context, report, cancelled) -> str:
    from . import (__version__, cdg_survey, library, lyrics_fetch,
                   lyrics_sites, song_db,
                   test_board, work_queue)

    keep_measured(context)
    try:
        active = list(lyrics_sites.active_sources() or [])
    except Exception:  # noqa: BLE001 - no settings: nothing to ask
        active = []
    db = library.connect(song_db.path_of(context.paths.config_dir))
    try:
        songs = wanted(db, active)
    finally:
        db.close()
    if not songs:
        return t("c17_none")
    groups: dict = {}
    for name, artist, title, missing in songs:
        groups.setdefault(missing, []).append([name, artist, title])
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__, False,
                                     kinds={cdg_survey.LYRICS_KIND})
    rounds = []
    for missing, part_songs in groups.items():
        for start in range(0, len(part_songs), A_ROUND):
            part = part_songs[start:start + A_ROUND]
            rounds.append({
                "id": work_queue.job_id(f"lyrics|{CODE}|{version}|"
                                        f"{part[0][0]}|{len(part)}"),
                "kind": cdg_survey.LYRICS_KIND, "class": "lyrics",
                "needs": [],
                "label": f"{CODE} {t('lyrics_round')} {part[0][1]}"[:60],
                "payload": {"songs": part, "sources": list(missing)}})
    counts = {"answered": 0, "grown": 0}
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
            counts["grown"] += merge(result, active=active)
        except Exception:  # noqa: BLE001 - one round, not the test
            logger.exception(t("log_cdg_lyrics_keep_failed"),
                             (answer.get("job") or {}).get("id"))
        test_board.running(CODE, done=counts["answered"], total=len(rounds),
                           phase=t("c17_phase"))

    logger.info(t("log_c17_start"), len(songs), len(rounds))
    test_board.running(CODE, done=0, total=len(rounds), phase=t("c17_phase"))
    work_queue.run_jobs(queue, rounds[:portion], version,
                        {cdg_survey.LYRICS_KIND: cdg_survey.run_lyrics_round},
                        on_answer, cancelled, test=CODE, feed=feed,
                        feed_kinds=[cdg_survey.LYRICS_KIND])
    # v1.0.271: how the lyrics sites answered, per computer
    lyrics_fetch.health_sheet(Path(context.paths.root) / "nakijken" /
                              "songteksten" / "sites.csv")
    return t("c17_done").format(songs=len(songs), rounds=counts["answered"],
                                grown=counts["grown"])
