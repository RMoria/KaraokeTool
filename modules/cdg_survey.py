"""C.3: the karaoke CDs read and held against the lyrics (v1.0.66; C.2,
a sample of them, went in v1.0.130).

Before any video is made of the discs (``tools/cdg_video.py``), the
owner wants to know how well they are read: C.2 reads a sample (every
"(Duet)", every disc of C.1 and the rest drawn at random, to
:data:`SAMPLE` discs), C.3 all of them. Every disc is one round on the
helpers - only the ``.cdg`` goes along, the music is not needed - and
what comes back is kept in ``cdg_text`` beside the discs
(:mod:`modules.cdg_text`), so a disc is read once. Here the lyrics are
fetched (from the cache when they were fetched before) and compared, the
overview is written and the report says how the share of matching words
is spread, so a minimum can be chosen before anything is rendered.

No project is made or touched, and no text reaches the logs or the
report.
"""
from __future__ import annotations

import collections
import json
import logging
import queue as queues
import re
import shutil
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Sequence

from .translations import t
from . import temp_tidy

logger = logging.getLogger(__name__)

CODE_ALL = "C.3"
JOB_KIND = "cdg_read"
#: Copies of discs made ahead of the helpers, at most.
#: v1.0.188 (the owner, 30 November: more ready for the helpers - ten
#: computers at home and the web helpers drew from 60): as K.1.
AHEAD = 200
#: v1.0.195: the readings waiting to be learned at most; more are let go
#: (the last pass learns them).
LEARN_BEHIND_MAX = 200
#: v1.0.187: a disc whose copy takes longer than this (s) is said.
COPY_SLOW_S = 30.0
#: v1.0.170: lyrics asked at once, and said every so many.
FETCH_AT_ONCE = 4
#: v1.0.185 (the owner: the helpers stood idle while the program fetched
#: the lyrics, 500 in 45 minutes): the lyrics fetched by the helpers, so
#: many songs a round.
LYRICS_KIND = "lyrics_fetch"
LYRICS_A_ROUND = 20
FETCH_SAY_EVERY = 25
#: The share-of-words buckets of the report (lower bounds).
BUCKETS = (95, 90, 80, 60, 0)


# ---------------------------------------------------------------------------
# Which discs
# ---------------------------------------------------------------------------

def is_duet(disc: Path) -> bool:
    name = Path(disc).stem.lower()
    return bool(re.search(r"\(duet\)| & | ft\.? | feat\.? | vs\.? ", name))


def disc_number(disc: Path) -> int | None:
    found = re.match(r"(?i)sf(\d+)", Path(disc).stem)
    return int(found.group(1)) if found else None


# ---------------------------------------------------------------------------
# The round
# ---------------------------------------------------------------------------

def run_round(job: dict, queue, stop) -> dict:
    """Read one disc; the answer is the reading."""
    from . import cdg
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    if payload.get("languages"):
        # v1.0.75: the languages the discs turned out to have, here too
        from . import language_packs

        program = cdg.tesseract()
        if program:
            language_packs.ensure_tessdata(payload["languages"], program)
    with fetched(queue.root, job["id"], [payload["cdg"]],
                 mirror=payload.get("mirror")) as (path,):
        try:
            song = cdg.read_song(Path(path))
        except cdg.CdgError as exc:
            return {"failed": str(exc)}
    if stop is not None and stop():
        return {"cancelled": True}
    if not song.get("reader"):
        return {"failed": t("err_cdg_no_ocr")}
    return {"song": song, "seconds": round(time.monotonic() - began, 1)}


# ---------------------------------------------------------------------------
# The test
# ---------------------------------------------------------------------------

#: v1.0.247: a reading that could not be kept is tried again this often
#: (s), this many at a time.
UNSAVED_AGAIN_S = 300.0
UNSAVED_AT_ONCE = 500


def run_all(context, report, cancelled) -> str:
    return run(context, report, cancelled)


def run(context, report, cancelled,
        chosen: Sequence[Path] | None = None, code: str = "",
        fonts: bool = True, more=None, last_pass: bool = True,
        on_kept=None, on_failed=None) -> str:
    """v1.0.182: ``more()`` gives the next discs to read (the next
    portion, C.11) while the last of these go out - the line never runs
    dry between portions; the last pass is done once, after all.
    v1.0.190: ``last_pass`` False - only the reading (C.11 has a last
    pass of its own, over every disc of the collection read). v1.0.198:
    ``on_kept(disc)`` / ``on_failed(disc)`` - a reading kept, or not got
    (C.11 ticks it off in its register)."""
    from . import __version__, cdg, cdg_glyphs, cdg_text, cdg_truth
    from . import language_packs, lyrics_fetch, test_panel
    from . import video_on_original as vo
    from . import video_trial, work_queue
    from .separation_trial import _clear_files, local_capabilities

    code = code or CODE_ALL
    slug = code.lower().replace(".", "")
    folder = video_trial.videos_folder(context)
    discs_folder = Path(folder) / cdg_truth.CD_FOLDER
    discs = cdg_truth.cd_files(folder)
    if not discs:
        return t("cdg_truth_no_discs").format(folder=discs_folder)
    if chosen is not None:
        discs = sorted(chosen)               # v1.0.75: C.5, one per font
    # v1.0.140 (C.3 of 14 November: the lowest were discs "(No Graphics)",
    # 0 words read and every line missing - they show no text): left out,
    # and said
    blank = [disc for disc in discs if NO_GRAPHICS.search(disc.name)]
    discs = [disc for disc in discs if disc not in blank]
    queue = work_queue.queue_for(context).ensure()
    # v1.0.115 (the owner, 4 November: C.3 and K.1 have to live through
    # updates and closing without losing much time): an open run goes on with the code it began with, like every test -
    # the reading and the last pass each their own run. (From v1.0.73 a
    # run of older code was given up: after the update of 4 November the
    # last pass began anew beside the rounds of the old one.)
    version = work_queue.run_version(queue, code, __version__,
                                     test_panel.REMEASURE, kinds={JOB_KIND})
    to_read = []
    kept = 0
    for disc in discs:
        # a disc read before is not read again - unless "measure again"
        # (v1.0.81: from the head of the kept file only)
        found = False if test_panel.REMEASURE else cdg_text.is_kept(
            discs_folder, disc, cdg.READER_VERSION)
        if found:
            kept += 1
        else:
            to_read.append(disc)
    # v1.0.172 (the owner: big tasks in portions of about 500 files): the
    # reading in portions, the last pass once, after the last portion
    portion_name, more_left = code, 0
    if chosen is None:
        from . import portions

        to_read, portion_name, more_left = portions.take(queue.root, code,
                                                         to_read)
    by_name = {disc.name: disc for disc in discs}
    table_file = cdg_glyphs.table_path(cdg_text.folder_of(discs_folder))
    table = cdg_glyphs.Table.load(table_file)
    # v1.0.75: the languages the discs have; the text reader gets them
    spoken = load_languages(discs_folder)
    wanted = language_packs.needed(Counter(spoken.values()))
    if wanted and cdg.tesseract():
        language_packs.ensure_tessdata(wanted, cdg.tesseract())

    # the lyrics, fetched beside the reading
    lyrics: dict[str, object] = {}

    def fetch_one(disc: Path) -> None:
        # v1.0.70: looked up without "(Remix)", "(Clean Version)"...
        artist, title = cdg_truth.search_names(disc)
        try:
            lyrics[disc.name] = lyrics_fetch.fetch_reference(artist, title)
        except Exception:  # noqa: BLE001 - one song, not the test
            lyrics[disc.name] = None

    to_fetch: "queues.Queue" = queues.Queue()
    to_fetch.put(list(discs))
    # v1.0.185: the lyrics not kept yet as rounds for the helpers (when
    # there are rounds at all; else fetched here, as before)
    lyric_jobs: "queues.Queue" = queues.Queue()
    fetch_done = threading.Event()
    by_round: dict[str, list] = {}
    # v1.0.187 (the owner: the helpers may help fetch the lyrics as
    # well): rounds also when nothing is to be read and only lyrics are
    # missing
    rounds_on = bool(to_read) or any(
        not lyrics_fetch.is_cached(*cdg_truth.search_names(disc)) and
        not lyrics_fetch.nothing_lately(*cdg_truth.search_names(disc))
        for disc in discs)
    # v1.0.187 (30 November: the handing out stood still for ten minutes
    # while the answers of eight lyrics rounds were kept): those answers
    # are kept by a thread of their own, the line goes on
    lyric_answers: "queues.Queue" = queues.Queue()

    def take_lyrics() -> None:
        while True:
            item = lyric_answers.get()
            if item is None:
                return
            job_id, result = item
            try:
                keep_lyrics(result)
                names = result.get("names") or {}
                for disc in by_round.pop(job_id, ()):
                    # from the cache now, under the name it was found by;
                    # never asked here again (that held the line up)
                    artist, title = names.get(disc.name) or \
                        cdg_truth.search_names(disc)
                    lyrics[disc.name] = lyrics_fetch.load_cached(artist,
                                                                 title)
            except Exception:  # noqa: BLE001 - one round, not the test
                logger.exception(t("log_cdg_lyrics_keep_failed"), job_id)

    lyrics_taker = threading.Thread(target=take_lyrics, daemon=True)
    lyrics_taker.start()

    def fetch_all() -> None:
        # v1.0.182: portion after portion, until there are no more
        try:
            while True:
                some = to_fetch.get()
                if some is None or cancelled():
                    return
                fetch_some(some)
        finally:
            fetch_done.set()

    def lyrics_out(new: list) -> None:
        from . import lyrics_sites

        try:
            sources = list(lyrics_sites.active_sources() or [])
        except Exception:  # noqa: BLE001 - the helper takes its own
            sources = []
        logger.info(t("log_cdg_lyrics_rounds"), code, len(new),
                    -(-len(new) // LYRICS_A_ROUND))
        for start in range(0, len(new), LYRICS_A_ROUND):
            part = new[start:start + LYRICS_A_ROUND]
            songs = [[disc.name, *cdg_truth.search_names(disc)]
                     for disc in part]
            job_id = work_queue.job_id(
                f"lyrics|{code}|{version}|{part[0].name}|{len(part)}")
            by_round[job_id] = part
            lyric_jobs.put({"id": job_id, "kind": LYRICS_KIND,
                            "class": "lyrics", "needs": [],
                            "label": f"{code} {t('lyrics_round')} "
                                     f"{part[0].stem}"[:60],
                            "payload": {"songs": songs, "sources": sources}})

    def fetch_some(some) -> None:
        # v1.0.170 (the owner, 25 November: C.3 took long to finish - 13
        # hours fetching the lyrics of the new discs one by one, saying
        # nothing): those kept are taken at once, the others
        # asked FETCH_AT_ONCE at a time, the first, and said as it goes
        from concurrent.futures import ThreadPoolExecutor

        new = []
        for disc in some:
            if cancelled():
                return
            artist, title = cdg_truth.search_names(disc)
            if lyrics_fetch.load_cached(artist, title) is not None:
                fetch_one(disc)
            elif lyrics_fetch.nothing_lately(artist, title):
                # v1.0.258: no site had it lately - not out again
                lyrics[disc.name] = None
            else:
                new.append(disc)
        if not new:
            return
        if rounds_on:
            lyrics_out(new)
            return
        logger.info(t("log_cdg_lyrics_to_fetch"), code, len(new))
        done = [0]

        def one(disc: Path) -> None:
            if cancelled():
                return
            fetch_one(disc)
            done[0] += 1
            if done[0] % FETCH_SAY_EVERY == 0 or done[0] == len(new):
                logger.info(t("log_cdg_lyrics_fetched"), code, done[0],
                            len(new))

        with ThreadPoolExecutor(FETCH_AT_ONCE) as pool:
            list(pool.map(one, new))

    made: "queues.Queue" = queues.Queue(maxsize=AHEAD)
    from .media_mirror import Mirror

    mirror = Mirror.for_context(context)

    def next_portion() -> bool:
        """v1.0.182: the next portion, put behind this one."""
        if more is None or cancelled():
            return False
        # v1.0.194: how the reading goes, at every portion
        why = Counter(str(text)[:60] for text in failed.values())
        logger.info(t("log_cdg_portion_state"), code, len(rows), len(failed),
                    "; ".join(f"{text} ({count})" for text, count
                              in why.most_common(3)) or "-")
        found = [disc for disc in more() if disc.name not in by_name]
        if not found:
            return False
        discs.extend(found)
        by_name.update({disc.name: disc for disc in found})
        to_read.extend(found)
        steps.grow(len(found))
        to_fetch.put(found)
        return True

    def copy_all() -> None:
        number = 0
        while number < len(to_read) or next_portion():
            disc = to_read[number]
            number += 1
            if cancelled():
                break
            # v1.0.80: per test - C.3 and C.6 read the same disc at the
            # same time on 22 October, under one name: when one was done
            # with it, its copy went while the other still needed it
            job_id = work_queue.job_id(f"cdg|{code}|{version}|{disc.name}")
            place = queue.files / "cdg" / slug / job_id
            try:
                place.mkdir(parents=True, exist_ok=True)
                target = place / "disc.cdg"
                began = time.monotonic()
                if not target.exists() or \
                        target.stat().st_size != disc.stat().st_size:
                    shutil.copyfile(disc, target)
                took = time.monotonic() - began
                if took > COPY_SLOW_S:
                    logger.warning(t("log_cdg_copy_slow"), disc.name,
                                   round(took))
            except OSError:
                logger.exception(t("log_cdg_copy_failed"), disc.name)
                continue
            made.put({"id": job_id, "kind": JOB_KIND, "class": "cdg:read",
                      "needs": ["ocr"],
                      "label": disc.stem[:60],
                      "payload": mirror.tag(
                          {"cdg": target.relative_to(queue.root).as_posix(),
                           "name": disc.name, "languages": wanted},
                          "cdg", disc)})
        to_fetch.put(None)
        made.put(None)

    done_copying = [False]

    # v1.0.70 (the owner: in smaller portions): never more than AHEAD
    # rounds of this run out at once - C.3 put 5663 out in one go, and
    # copied 9.6 GB of discs for them
    portion = {"out": 0, "in": 0}

    def feed() -> list | None:
        out = []
        while portion["out"] + len(out) - portion["in"] < AHEAD:
            try:
                out.append(lyric_jobs.get_nowait())     # v1.0.185
                continue
            except queues.Empty:
                pass
            if done_copying[0]:
                break
            try:
                job = made.get_nowait()
            except queues.Empty:
                break
            if job is None:
                done_copying[0] = True
                break
            out.append(job)
        portion["out"] += len(out)
        # v1.0.131: copied all - the feeding is over (see K.1); v1.0.185:
        # and every lyrics round out
        if done_copying[0] and fetch_done.is_set() and \
                lyric_jobs.empty() and not out:
            return None
        return out

    steps = test_panel.Steps(report, code, len(to_read),
                             forecast=work_queue.forecaster(queue, version))
    failed: dict[str, str] = {}
    rows: dict[str, dict] = {}

    # v1.0.247 (8 December 01:48-09:17: the storage did not answer and
    # 7,357 discs read by the helpers were lost - what is in memory must
    # not get lost): a reading that cannot be kept waits here
    # and is kept as soon as the storage answers again
    unsaved = queue.root / "unsaved" / str(code or "C.3").replace(".", "_")
    tried = [0.0]

    def park(name: str, song: dict) -> None:
        try:
            unsaved.mkdir(parents=True, exist_ok=True)
            target = unsaved / (re.sub(r'[\\/:*?"<>|]', "_", name) +
                                ".json")
            target.write_text(json.dumps({"name": name, "song": song},
                                         ensure_ascii=False),
                              encoding="utf-8")
        except OSError:
            logger.exception(t("log_cdg_copy_failed"), name)

    def keep_parked() -> None:
        if time.monotonic() - tried[0] < UNSAVED_AGAIN_S:
            return
        tried[0] = time.monotonic()
        try:
            waiting = sorted(unsaved.glob("*.json"))[:UNSAVED_AT_ONCE]
        except OSError:
            return
        kept_now = 0
        for path in waiting:
            try:
                item = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            disc = by_name.get(item.get("name"))
            if disc is None:
                continue
            if went_on(disc):
                path.unlink(missing_ok=True)
                continue
            try:
                rows[disc.name] = keep_reading(discs_folder, disc,
                                               item["song"])
            except Exception:  # noqa: BLE001 - the storage still away
                break
            path.unlink(missing_ok=True)
            kept_now += 1
            if on_kept is not None:
                on_kept(disc)
            to_learn.put((disc.name, disc, item["song"]))
        if kept_now:
            logger.info(t("log_cdg_unsaved_kept"), code, kept_now)

    def on_answer(answer: dict) -> None:
        portion["in"] += 1
        keep_parked()
        job = answer["job"]
        if job.get("kind") == LYRICS_KIND:
            lyric_answers.put((job["id"], dict(answer.get("result") or {})))
            return
        name = job["payload"]["name"]
        result = dict(answer.get("result") or {})
        shutil.rmtree(queue.root / Path(job["payload"]["cdg"]).parent,
                      ignore_errors=True)
        steps.tick(kind=job.get("class"))
        report(0, f"{job.get('label', '')}  ({answer.get('worker', '')})")
        disc = by_name.get(name)
        if disc is None:
            return
        if not result.get("song"):
            failed[name] = str(result.get("failed") or t("vo_no_round"))
            if on_failed is not None:
                on_failed(disc)
            return
        # v1.0.73: kept at once - a stop or a crash loses nothing read.
        # v1.0.195 (the owner, 1 December: what is in memory must not get
        # lost - the learning ran behind, and a reading was kept only once
        # learned): kept here, at once; learned by a thread of its own
        # (v1.0.189: the learning held the handing out up)
        song = result["song"]
        if went_on(disc):
            logger.info(t("log_cdg_went_on"), name)
            return
        try:
            # v1.0.81 (the owner: the program should hand out more and do
            # less itself): only what was read is kept here - the rest
            # (filling, confirming, comparing) is done once in the final
            # pass
            rows[name] = keep_reading(discs_folder, disc, song)
        except Exception:  # noqa: BLE001 - one disc, not the test
            logger.exception(t("log_cdg_copy_failed"), name)
            park(name, song)
            return
        if on_kept is not None:
            on_kept(disc)
        to_learn.put((name, disc, song))

    to_learn: "queues.Queue" = queues.Queue()
    behind_said = [0.0]

    def learn_all() -> None:
        learned_here = 0
        while True:
            item = to_learn.get()
            if item is None:
                return
            name, disc, song = item
            # v1.0.195: learning that runs too far behind lets discs go
            # (the last pass learns them); on a stop nothing is learned
            behind = to_learn.qsize()
            if cancelled() or behind > LEARN_BEHIND_MAX:
                if behind > LEARN_BEHIND_MAX and \
                        time.monotonic() - behind_said[0] > 600:
                    behind_said[0] = time.monotonic()
                    logger.info(t("log_cdg_learning_behind"), code, behind)
                continue
            try:
                learn(table, disc, song, lyrics.get(name))
            except Exception:  # noqa: BLE001 - one disc, not the test
                logger.exception(t("log_cdg_copy_failed"), name)
                continue
            learned_here += 1
            if learned_here % ROUNDS_SAVE_EVERY == 0:
                # (v1.0.190: the languages not - nothing new of them while
                # reading, and an interim pass beside it writes them)
                _keep_table(table, table_file)
                try:
                    cdg_text.write_overview(discs_folder,
                                            list(dict(rows).values()))
                except (OSError, RuntimeError):
                    pass

    learner = threading.Thread(target=learn_all, daemon=True)
    learner.start()

    fetcher = threading.Thread(target=fetch_all, daemon=True)
    copier = threading.Thread(target=copy_all, daemon=True)
    fetcher.start()
    copier.start()
    handlers = {JOB_KIND: run_round, LYRICS_KIND: run_lyrics_round}
    try:
        if rounds_on:
            work_queue.run_jobs(
                queue, [], version, handlers, on_answer, cancelled,
                local_accept=work_queue.accept_for(local_capabilities(),
                                                   handlers),
                can=sorted(local_capabilities()), test=code, feed=feed,
                feed_kinds=[JOB_KIND, LYRICS_KIND],
                useful=lambda answer: answer["job"].get("kind") ==
                LYRICS_KIND or bool(
                    (answer.get("result") or {}).get("song")))
    finally:
        lyric_answers.put(None)
        lyrics_taker.join()
        to_learn.put(None)
        learner.join()
        while copier.is_alive():           # let a waiting put go on
            try:
                made.get_nowait()
            except queues.Empty:
                pass
            copier.join(timeout=0.2)
        _keep_table(table, table_file)
    if not last_pass:
        to_fetch.put(None)
        fetcher.join()
        _clear_files(queue, f"cdg/{slug}")
        return t("c11_read_only").format(read=len(rows), failed=len(failed))
    if more_left and not cancelled():
        from . import portions

        _clear_files(queue, f"cdg/{slug}")
        portions.again(queue.root, code)
        return t("portion_report").format(name=portion_name,
                                          done=len(to_read), left=more_left)
    to_fetch.put(None)
    # v1.0.82: what follows is done here alone - no rounds here meanwhile
    with work_queue.finishing_here(code):
        fetcher.join()
        _clear_files(queue, f"cdg/{slug}")
        from . import counterparts

        out_rows = final_pass(discs_folder, discs, table, lyrics, failed,
                              report, cancelled, queue=queue,
                              version=version, code=code,
                              first=counterparts.first_discs(context))
        for row in out_rows:
            if row.get("language"):
                spoken[row["file"]] = row["language"]
        save_languages(discs_folder, spoken)
        _keep_table(table, table_file)
        from . import cdg_done, cdg_fonts

        slug = code.lower().replace(".", "")
        place = cdg_fonts.control_folder(discs_folder)
        # v1.0.77: the words to check, and the discs read completely out
        review_name = cdg_done.REVIEW if chosen is None else \
            f"nakijken_{slug}.csv"
        to_check = cdg_done.write_review(discs_folder, out_rows,
                                         place / review_name)
        if chosen is not None:
            overview = place / f"{slug}.csv"
            overview.parent.mkdir(parents=True, exist_ok=True)
            _write_rows(overview, out_rows)
            text = report_text(code, out_rows, overview, kept=kept)
            # v1.0.169: C.11 (the collection) is no test of the fonts
            if fonts:
                text += cdg_fonts.after(discs_folder, discs, table,
                                        out_rows, cancelled)
        else:
            overview = cdg_text.write_overview(discs_folder, out_rows)
            try:
                (vo.data_dir(queue).parent / f"cdg_{code}.json").write_text(
                    json.dumps(out_rows, indent=1), encoding="utf-8")
            except OSError:
                pass
            text = report_text(code, out_rows, overview, kept=kept)
        moved = cdg_done.move_complete(discs_folder, out_rows)
        if blank:
            text += "\n\n" + t("cdg_no_graphics").format(count=len(blank))
        return text + "\n\n" + t("cdg_done_report").format(
            moved=len(moved), folder=cdg_done.read_folder(discs_folder),
            check=to_check, review=place / review_name)


def run_lyrics_round(job: dict, queue, stop) -> dict:
    """v1.0.185: on a helper - the lyrics of some songs fetched into a
    folder of its own; the files go back to the program's cache."""

    from . import lyrics_fetch, round_say, site_pace

    site_pace.use(getattr(queue, "root", None))
    lyrics_fetch.WAITS[:] = [lambda site, wait: round_say.tell(
        "round_lyrics_wait", site=site, s=round(wait))]
    # v1.0.353 (the owner: one that looks for lyrics per location)
    with site_pace.Seat() as mine:
        return _lyrics_round(job, stop) if mine else {"release": True}


def _lyrics_round(job: dict, stop) -> dict:
    from . import lyrics_by_words, lyrics_fetch, round_say, site_pace

    payload = job["payload"]
    sources = tuple(payload.get("sources") or ()) or None
    names: dict[str, list] = {}
    had: list = []
    with temp_tidy.work_dir("kt_lyrics_") as folder:
        cache = Path(folder)
        for number, (name, artist, title, *more) in enumerate(
                payload["songs"]):
            if stop():
                break
            # v1.0.329 (25 December: a round that waited for the sites was
            # taken for one that hangs): a sign of life per song
            # v1.0.352 (the owner: "song 7/20" said nothing)
            round_say.tell("round_lyrics_song", number=number + 1,
                           total=len(payload["songs"]), artist=artist,
                           title=title, found=len(names))
            try:
                # v1.0.353: a collection sings nothing: by the words read
                found = lyrics_by_words.on_sites(
                    artist, title, more[0], cache, sources, had) \
                    if more and more[0] else lyrics_fetch.fetch_reference(
                        artist, title, cache=cache, sources=sources)
            except Exception:  # noqa: BLE001 - one song, not the round
                continue
            if found is not None and getattr(found, "lines", None):
                # under what name the song was found (it may be another
                # way of asking)
                names[name] = [found.artist, found.title]
                round_say.tell("round_lyrics_found",
                               sites=", ".join(getattr(
                                   found, "sources", None) or ()) or "-")
            else:
                round_say.tell("round_lyrics_none")
        found = {}
        for song in cache.iterdir():
            if not song.is_dir():
                continue
            found[song.name] = {}
            for part in song.iterdir():
                if part.is_file():
                    try:
                        found[song.name][part.name] = part.read_text(
                            encoding="utf-8")
                    except (OSError, UnicodeDecodeError):
                        continue
    # v1.0.268: how the sites answered on this computer
    mine = lyrics_fetch.site_health().get(lyrics_fetch._host()) or {}
    return {"folders": found, "names": names, "pace": site_pace.report(),
            "sites": {lyrics_fetch._host(): mine} if mine else {}}


def keep_lyrics(result: dict, cache: Path | None = None,
                drop: bool = False) -> int:
    """What a lyrics round fetched, in the program's cache (a song kept
    already is left as it is; v1.0.327: but for what is surer now,
    ``drop``: and doubtful lyrics no site stands for any more go). Returns
    how many songs."""
    from . import lyrics_fetch, song_store

    cache = Path(cache or lyrics_fetch.CACHE_DIR)
    lyrics_fetch.merge_health(result.get("sites") or {}, cache)
    from . import site_pace

    site_pace.merge(result.get("pace") or {})
    kept = 0
    for name, files in (result.get("folders") or {}).items():
        if not isinstance(files, dict) or "/" in name or "\\" in name or \
                name in (".", ".."):
            continue
        # v1.0.219: in the register on the program's computer
        box = lyrics_fetch.Box(cache / name, cache == Path(
            lyrics_fetch.CACHE_DIR) and song_store.here())
        if box.exists("reference.json") and \
                not lyrics_fetch.replace_doubtful(box, files, drop):
            continue
        try:
            for file_name, text in files.items():
                if "/" in file_name or "\\" in file_name:
                    continue
                box.write(file_name, str(text))
            kept += 1
        except OSError:
            continue
    return kept


def final_pass(discs_folder: Path, discs: Sequence[Path], table, lyrics,
               failed: dict, report, cancelled, queue=None, version: str = "",
               code: str = "", first: set | frozenset = frozenset(),
               learn_first: bool = True, prepared: dict | None = None
               ) -> list[dict]:
    """Every disc once more with all that was learned: a glyph certain
    now was not yet when the first discs came in. v1.0.75: first every
    disc teaches what it could not teach when it was read - its lyrics
    (fetched later than the reading, for most) and its title screen -
    then every disc is read from the glyphs and kept. v1.0.83: the second
    part as rounds for the helpers (``queue``), the learning with the
    count of where it is. v1.0.190: ``learn_first`` False - the table as
    it was learned while reading (the interim pass of C.11), nothing
    learned or kept of it here. v1.0.194: ``prepared`` - ``{"ready":
    [names], "complete": {name: numbers}}``, the look over the readings
    done by the computer of the storage (with ``learn_first`` False)."""
    from . import cdg_glyphs, cdg_text, cdg_truth

    from . import test_panel

    report(0, t("cdg_survey_learning").format(count=len(discs)))
    # v1.0.104: what earlier runs found out in general about unknown pieces
    from . import unknown_pieces

    try:
        applied = unknown_pieces.apply_general(
            table, cdg_text.folder_of(discs_folder))
        if applied:
            logger.info(t("log_unknown_general"), applied)
        logger.info(t("log_unknown_report"), ", ".join(
            unknown_pieces.report(cdg_text.folder_of(discs_folder))))
    except Exception:  # noqa: BLE001 - an analysis help
        pass
    ready = []
    complete: dict[str, dict] = {}
    to_learn: list = []
    # v1.0.115 (4 November: after the update the last pass learned again
    # for a quarter of an hour before it went on): a pass that learned
    # already and is carried on does not learn again - the table kept it
    progress = FinalProgress(discs_folder, code)
    learned = progress.learned() or not learn_first
    if learned and learn_first:
        logger.info(t("log_cdg_final_learned_kept"))
    # v1.0.120: the words read on the discs counted again from what the
    # discs hold now, once per disc - every pass added every disc's words
    # again, so a misreading seen on one disc soon counted as a known word
    if learn_first:
        table.forget_words()
    began = time.monotonic()
    if prepared is not None and not learn_first:
        by_name = {disc.name: disc for disc in discs}
        complete.update({name: dict(numbers) for name, numbers in
                         (prepared.get("complete") or {}).items()
                         if name in by_name})
        ready = [by_name[name] for name in prepared.get("ready") or ()
                 if name in by_name]
    for number, disc in enumerate(discs if prepared is None or learn_first
                                  else ()):
        if cancelled():
            break
        kept_song = cdg_text.load(discs_folder, disc)
        if kept_song and kept_song.get("song"):
            if learn_first:
                table.remember_words(kept_song["song"])
            # v1.0.91 (the owner: look again only where letters were not
            # recognised; the whole set once more can be asked with
            # "measure again"): a disc finished completely before keeps
            # its result and is not finished again
            numbers = kept_song.get("compare") or {}
            if numbers.get("complete") == "yes" and \
                    not test_panel.REMEASURE:
                complete[disc.name] = dict(numbers)
            else:
                ready.append(disc)
            # v1.0.103: learned in a process of its own, after this look
            # (the window hung for hours while C.3 learned in the program)
            if learned:
                pass
            elif LEARN_APART:
                to_learn.append((disc, lyrics.get(disc.name)))
            else:
                try:
                    learn(table, disc, kept_song["song"],
                          lyrics.get(disc.name))
                except Exception:  # noqa: BLE001 - one disc, not the test
                    logger.exception(t("log_cdg_copy_failed"), disc.name)
        if number % 50 == 0 and not learned:
            report(0, _where(t("cdg_survey_learning_at"), number,
                             len(discs), began))
            from . import test_board

            spent = time.monotonic() - began
            test_board.running(
                code or "C.3", number, len(discs),
                spent / number * (len(discs) - number) if number else None,
                phase=t("board_learning"))
        elif number % 200 == 0 and not learn_first:
            from . import test_board

            test_board.running(code or "C.3", number, len(discs),
                               phase=t("board_looking"))
        # v1.0.98 (the owner, 28-29 October: the window hung, no progress
        # in the log, 14 hours of learning begun anew after a stop): the
        # window gets its turn after every disc, the log the progress and
        # the table what it learned every LEARN_SAVE_EVERY discs
        time.sleep(LEARN_YIELD_S)
        if number and number % LEARN_SAVE_EVERY == 0 and not learned:
            logger.info(t("log_cdg_learning_at"), number, len(discs),
                        round((time.monotonic() - began) / number, 2))
            _keep_table(table, cdg_glyphs.table_path(
                cdg_text.folder_of(discs_folder)))
    if to_learn:
        learn_apart(table, discs_folder, to_learn, report, cancelled, code)
    if not learned and not cancelled():         # (learn_first only)
        _keep_table(table, cdg_glyphs.table_path(
            cdg_text.folder_of(discs_folder)))
        progress.mark_learned()
    report(0, t("cdg_survey_final").format(count=len(discs)))
    # v1.0.85 (the owner: "Tests zo maken dat ze tussendoor te stoppen
    # zijn"): what an interrupted last pass finished is not done again
    rows: dict[str, dict] = answered_again(discs_folder, progress.rows())
    for name, numbers in complete.items():
        rows.setdefault(name, numbers)
    if complete:
        logger.info(t("log_cdg_final_complete_kept"), len(complete))
    if rows:
        ready = [disc for disc in ready if disc.name not in rows]
        logger.info(t("log_cdg_final_resumed"), len(rows), len(ready))
    if first:
        # v1.0.93 (the owner: the counterparts of his songs first, to get
        # them right): those discs go in the first rounds
        ready.sort(key=lambda disc: disc.name not in first)

    def keep(disc, song, numbers, row, reader) -> None:
        with_task(discs_folder, disc, song, numbers, row)
        rows[disc.name] = keep_finished(discs_folder, disc, song, numbers,
                                        row, reader)
        progress.add(disc.name, rows[disc.name])

    if queue is not None and ready and not cancelled():
        finish_on_helpers(discs_folder, ready, table, queue, version, code,
                          report, cancelled, keep)
    else:
        began = time.monotonic()
        for number, disc in enumerate(ready):
            if cancelled():
                break
            kept_song = cdg_text.load(discs_folder, disc)
            if not kept_song or not kept_song.get("song"):
                continue
            try:
                reader = kept_song.get("reader_version") or ""
                numbers, row = finish_song(
                    disc.name, kept_song["song"], table,
                    lyrics.get(disc.name), reader, search=True)
                keep(disc, kept_song["song"], numbers, row, reader)
            except Exception:  # noqa: BLE001 - one disc, not the test
                logger.exception(t("log_cdg_copy_failed"), disc.name)
            if number % 20 == 0:
                report(0, _where(t("cdg_survey_final_where"), number,
                                 len(ready), began))
    progress.save()
    if not cancelled():
        progress.done()
    out_rows = []
    for disc in discs:
        artist, title = cdg_truth.disc_names(disc)
        base = {"file": disc.name, "artist": artist, "title": title,
                "duet": "yes" if is_duet(disc) else "",
                "number": disc_number(disc)}
        if disc.name in rows:
            out_rows.append({**rows[disc.name], **base})
        elif disc not in ready:
            base["status"] = "not_read"
            base["why"] = failed.get(disc.name) or t("vo_no_round")
            out_rows.append(base)
    return out_rows


class FinalProgress:
    """v1.0.85: the discs the last pass finished, kept as it goes
    (``cdg_text/final_pass_<code>.json``), so a pass that was stopped -
    by the owner, by an update - goes on where it was."""

    SAVE_EVERY_S = 60.0
    #: An older unfinished pass is not carried on.
    KEEP_DAYS = 14

    def __init__(self, discs_folder: Path, code: str) -> None:
        from . import cdg_text

        slug = (code or "c").lower().replace(".", "")
        self.path = cdg_text.folder_of(discs_folder) / \
            f"final_pass_{slug}.json"
        self._rows: dict = {}
        self._learned = False
        self._began = time.time()
        self._saved = time.monotonic()
        self._dirty = False
        try:
            found = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(found, dict) and time.time() - float(
                    found.get("began", 0)) < self.KEEP_DAYS * 86400:
                self._rows = dict(found.get("rows") or {})
                self._began = float(found["began"])
                self._learned = bool(found.get("learned"))
        except (OSError, ValueError, TypeError, KeyError):
            pass

    def rows(self) -> dict:
        return dict(self._rows)

    def learned(self) -> bool:
        """v1.0.115: did this pass learn already (before a restart)?"""
        from . import test_panel

        return self._learned and not test_panel.REMEASURE

    def mark_learned(self) -> None:
        self._learned = True
        self._dirty = True
        self.save()

    def add(self, name: str, row: dict) -> None:
        self._rows[name] = row
        self._dirty = True
        if time.monotonic() - self._saved >= self.SAVE_EVERY_S:
            self.save()

    def save(self) -> None:
        if not self._dirty:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            spare = self.path.with_name(self.path.name + ".tmp")
            spare.write_text(json.dumps({"began": self._began,
                                         "learned": self._learned,
                                         "rows": self._rows},
                                        ensure_ascii=False, default=str),
                             encoding="utf-8")
            spare.replace(self.path)
            self._dirty = False
            self._saved = time.monotonic()
        except OSError:
            pass

    def done(self) -> None:
        """The pass is complete: the next one starts afresh."""
        try:
            self.path.unlink()
        except OSError:
            pass


def _where(text: str, done: int, total: int, began: float) -> str:
    """v1.0.83 (the owner: "ook een voortgang laten zien en waar het mee
    bezig is"): where the program is, and when it will be done."""
    from . import test_panel

    spent = time.monotonic() - began
    left = spent / done * (total - done) if done else None
    out = text.format(done=done, count=total,
                      share=int(100 * done / total) if total else 100)
    if left is not None:
        out += " - " + t("cdg_survey_left").format(
            left=test_panel.duration_text(left),
            at=test_panel.finish_text(left))
    return out


#: The glyph table and the overview are written after this many discs.
SAVE_EVERY = 20
#: v1.0.98: the learning of the last pass logs its progress and keeps the
#: table after this many discs, and lets the window have its turn after
#: every disc.
LEARN_SAVE_EVERY = 500
LEARN_YIELD_S = 0.005
#: Below this share of matching words the lyrics are another version (or
#: another song): the other sites' texts are tried.
OTHER_SONG = 70.0
#: v1.0.140: discs that show no text (their names say so).
NO_GRAPHICS = re.compile(r"(?i)\(no graphics\)")
#: v1.0.120 (5 November: 185 of 298 songs found by the disc's own lines
#: were another song altogether, used without a check): a song found by
#: text is taken only when the disc fits it this well.
SEARCH_FITS = 50.0
#: ... and a disc fitting its lyrics from this share up to OTHER_SONG is a
#: version of the song (repeats, other verses), not another song.
VERSION_FROM = 60.0


LANGUAGES_FILE = "languages.json"


def _languages_file(discs_folder: Path) -> Path:
    from . import cdg_text

    return cdg_text.folder_of(discs_folder) / LANGUAGES_FILE


def load_languages(discs_folder: Path) -> dict[str, str]:
    """v1.0.75: the language of every disc read: ``{file: code}``
    (v1.0.220: in the register, with the reading of the disc; until M.6
    swept the file of before in, also from it)."""
    from . import cdg_text, song_store

    found: dict[str, str] = {}
    if not song_store.here() or song_store.legacy(song_store.SWEPT_2):
        try:
            data = json.loads(_languages_file(discs_folder).read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if isinstance(data, dict):
            found = {str(k): str(v) for k, v in data.items()}
    found.update(song_store.languages(cdg_text.place_of(discs_folder)))
    return found


def save_languages(discs_folder: Path, spoken: dict[str, str]) -> None:
    from . import cdg_text, song_store

    if song_store.set_languages(cdg_text.place_of(discs_folder), spoken):
        return
    path = _languages_file(discs_folder)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(spoken, indent=1, sort_keys=True),
                        encoding="utf-8")
    except OSError:
        logger.exception(t("log_cdg_copy_failed"), LANGUAGES_FILE)


def _write_rows(path: Path, rows: Sequence[dict]) -> None:
    import csv

    from . import cdg_text

    with Path(path).open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=cdg_text.COLUMNS,
                                delimiter=";", extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in
                             cdg_text.COLUMNS})


#: v1.0.103: C.3's learning in a process of its own (switched on by the
#: window, like the program's own rounds).
LEARN_APART = False


def learn_apart(table, discs_folder: Path, items, report, cancelled,
                code: str = "") -> int:
    """The learning of ``items`` (``(disc, lyrics)``) in a process of its
    own (:mod:`modules.cdg_learn_child`); the table comes back from the
    file it keeps. Returns how many discs it went through."""
    import sys

    from . import cdg_glyphs, cdg_text, proc, test_board
    from .video_check import reference_data

    folder = cdg_text.folder_of(discs_folder)
    table_file = cdg_glyphs.table_path(folder)
    _keep_table(table, table_file)
    job_file = folder / "learn_job.json"
    job_file.write_text(json.dumps({
        "table": str(table_file), "discs_folder": str(discs_folder),
        "items": [{"disc": Path(disc).name,
                   "lyrics": reference_data(reference)}
                  for disc, reference in items]}, ensure_ascii=False),
        encoding="utf-8")
    from .run_code import program_root

    process = proc.start([sys.executable, "-m", "modules.cdg_learn_child",
                          str(job_file)], cwd=str(program_root()))
    began, done = time.monotonic(), 0
    try:
        for line in process.stdout or ():
            if cancelled():
                proc.kill_tree(process)
                break
            parts = line.split()
            if len(parts) == 2 and all(p.isdigit() for p in parts):
                done, total = int(parts[0]), int(parts[1])
                if done % 50 == 0 or done == total:
                    spent = time.monotonic() - began
                    test_board.running(code or "C.3", done, total,
                                       spent / done * (total - done),
                                       phase=t("board_learning"))
                    report(0, _where(t("cdg_survey_learning_at"), done,
                                     total, began))
                if done % LEARN_SAVE_EVERY == 0:
                    logger.info(t("log_cdg_learning_at"), done, total,
                                round((time.monotonic() - began) / done, 2))
            elif line.strip():
                logger.warning(line.strip()[:300])
        process.wait()
    finally:
        proc.finished(process)
    fresh = cdg_glyphs.Table.load(table_file)
    table.__dict__.update(fresh.__dict__)
    job_file.unlink(missing_ok=True)
    return done


def _keep_table(table, path: Path) -> None:
    try:
        table.save(path)
    except OSError:
        logger.exception(t("log_cdg_copy_failed"), Path(path).name)


def learn(table, disc: Path, song: dict, reference) -> int:
    """The votes of one disc: the reader's words, and those the lyrics
    corrected (on a copy - the song itself keeps its reading)."""
    import copy

    from . import cdg_text

    from . import cdg_truth

    # v1.0.152: the reviewers' answers first (each word once)
    answered = table.learn_answers(disc.name, song)
    # v1.0.99: a disc that taught all it can is not compared again
    has_lyrics = reference is not None and bool(getattr(reference, "lines",
                                                        None))
    if table.fully_learned(disc.name, str(song.get("reader", "")),
                           has_lyrics, bool(song.get("intro"))):
        return answered
    trial = copy.deepcopy(song)
    if reference is not None and getattr(reference, "lines", None):
        found = cdg_text.compare(trial, list(reference.lines))
        # v1.0.120 (8 November: 776 discs fitting their lyrics far less than
        # on 5 November, the table having learned since): a disc whose
        # lyrics are another song's (or another version) teaches nothing -
        # its corrections would teach the glyphs the wrong letters
        if float(found.get("match_share", 0)) < OTHER_SONG:
            return answered
    voted = answered + table.learn(
        disc.name, trial, stamp=str(song.get("reader", "")),
        names=cdg_truth.disc_names(disc))
    # v1.0.95: a glyph that stands for other letters than the lyrics need
    if reference is not None and getattr(reference, "lines", None):
        from . import language_packs

        words = [w for line in reference.lines for w in str(line).split()]
        language = song.get("language") or ""
        from . import dialect

        voted += table.learn_near(
            disc.name, song, words, dialect.lexicon(language, " ".join(words)),
            stamp=str(song.get("reader", "")))
    return voted


def best_lyrics(song: dict, reference, search: bool = False
                ) -> tuple[list[str] | None, str]:
    """The text of the lyrics to hold the disc against, and the site:
    the one the sites agreed on, unless the disc fits another site's
    text better while it fits the agreed one less than
    :data:`OTHER_SONG`."""
    import copy

    from . import cdg_text, lyrics_fetch

    if reference is None or not getattr(reference, "lines", None):
        return None, ""
    chosen = list(reference.lines)
    first = cdg_text.compare(copy.deepcopy(song), chosen)
    if float(first.get("match_share", 0)) >= OTHER_SONG:
        return chosen, ""
    best, site = float(first.get("match_share", 0)), ""
    try:
        versions = lyrics_fetch.site_versions(reference)
    except OSError:
        versions = {}
    for name, lines in sorted(versions.items()):
        share = float(cdg_text.compare(copy.deepcopy(song), lines)
                      .get("match_share", 0))
        if share > best + 1.0:
            best, chosen, site = share, list(lines), name
    if best < OTHER_SONG and search:
        # v1.0.75: the song looked for by what the disc says
        for artist, title in lyrics_fetch.search_by_text(exact_text(song)):
            try:
                found = lyrics_fetch.fetch_reference(artist, title)
            except Exception:  # noqa: BLE001 - one candidate
                continue
            if found is None or not found.lines:
                continue
            share = float(cdg_text.compare(copy.deepcopy(song),
                                           list(found.lines))
                          .get("match_share", 0))
            if share > best + 1.0 and share >= SEARCH_FITS:
                best, chosen = share, list(found.lines)
                site = f"search: {artist} - {title}"[:120]
    return chosen, site


#: v1.0.124: line states in which the lyrics hold the line as it is.
FOUND_LINES = ("match", "repeat")
#: ... and in which they do not hold it at all.
OTHER_LINES = ("extra", "unchecked")


def mark_line_evidence(song: dict) -> None:
    """v1.0.124 (the owner: C.3 better for the rest; 1769 discs had three
    open words or fewer): a word read exactly from known glyphs in a line
    the lyrics hold is confirmed by that line (the disc spells it its own
    way); a "word" of unknown signs only, without a letter, in a line the
    lyrics do not hold is a sign on the screen (a note, a marker), not a
    sung word."""
    for line in song.get("lines") or []:
        status = line.get("status")
        for word in line.get("words") or []:
            text = str(word.get("text", ""))
            if status in FOUND_LINES and word.get("exact") and \
                    not word.get("confirmed"):
                word["confirmed"] = "line"
            elif status in OTHER_LINES and "?" in text and \
                    not any(ch.isalnum() for ch in text):
                word["sign"] = True


#: v1.0.125: the lyrics' word is taken for a word short of it
#: (:func:`modules.text_check.short_of`) when the word's width fits its
#: letters better than the read letters (the letters stand in the
#: picture).
SHORT_WIDTH_FITS = 0.85


def mark_short_words(song: dict, lyric_lines: Sequence[str],
                     table=None, versions: Sequence | None = None) -> dict:
    """v1.0.125 (the check of 9 November: "te", "litle", "dow" counted as
    read - another disc or a word list had them): a word that stands where
    the lyrics have another word (:func:`modules.text_check.differing`)
    is not confirmed by anything but the lyrics. Short of the lyrics' word
    by a letter or two, it is the lyrics' word when its width says the
    letters are there; else it is open (``short_of``, ``differs``)."""
    from . import text_check

    words = [word for line in song.get("lines") or []
             for word in line.get("words") or []]
    glyphs_of = {id(word): [glyph for glyph in line.get("glyphs") or []
                            if "x0" in word and glyph[1] >= word["x0"]
                            and glyph[2] <= word["x1"]]
                 for line in song.get("lines") or []
                 for word in line.get("words") or []}
    library = None
    lyric = [text_check.plain(w) for line in lyric_lines or ()
             for w in str(line).split()]
    found = {"short_taken": 0, "short_open": 0, "differs": 0,
             "short_split": 0, "other_site": 0}
    if not words or not lyric:
        return found
    plains = [text_check.plain(word.get("text", "")).replace("'", "")
              for word in words]
    # v1.0.254 (the owner, 8 December: when a song's text is on several
    # sites, use the others for the words in doubt too): a word another
    # site's text has on its place is the screen and a site agreeing
    elsewhere = set()
    for version in versions or ():
        other = [text_check.plain(w) for line in version
                 for w in str(line).split()]
        if other:
            elsewhere |= text_check.alike(plains, other)
    sizes = [(w["x1"] - w["x0"]) / len(p) for w, p in zip(words, plains)
             if w.get("confirmed") == "lyrics" and w.get("exact")
             and "x0" in w and "x1" in w and len(p) >= 3]
    char_w = sorted(sizes)[len(sizes) // 2] if len(sizes) >= 5 else None
    for index, right in text_check.differing(plains, lyric):
        word, plain = words[index], plains[index]
        if word.get("confirmed") in (None, "lyrics"):
            continue
        if index in elsewhere:
            word["confirmed"] = "lyrics"
            word["other_site"] = right
            found["other_site"] += 1
            continue
        if not text_check.short_of(plain, right):
            word.pop("confirmed", None)
            word["differs"] = right
            found["differs"] += 1
            continue
        # v1.0.130: the letters that melted together read apart
        split = False
        if table is not None and glyphs_of.get(id(word)):
            from . import cdg_glyphs

            if library is None:
                library = cdg_glyphs.letter_library(table, song)
            split = cdg_glyphs.word_by_split(
                table, glyphs_of[id(word)], library,
                right.replace("'", ""))
        width = (word.get("x1", 0) - word.get("x0", 0))
        if split or (char_w and width and abs(
                width / len(right) - char_w) < SHORT_WIDTH_FITS * abs(
                    width / len(plain) - char_w)):
            text = word["text"]
            lead = re.match(r"^\W*", text).group(0)
            tail = re.search(r"\W*$", text).group(0)
            core = _cased(right, text.strip(lead + tail) or right)
            word.update(read=text, text=lead + core + tail,
                        filled="lyrics", confirmed="lyrics")
            word["syllables"] = [{"text": word["text"],
                                  "start": word.get("start"),
                                  "end": word.get("end")}]
            found["short_split" if split else "short_taken"] += 1
        else:
            word.pop("confirmed", None)
            word["short_of"] = right
            found["short_open"] += 1
    return found


#: v1.0.130: the reader's word holds a neighbour of the disc's word when
#: it is this many times as wide.
SECOND_WIDER = 1.3


def mark_second_reading(song: dict) -> int:
    """v1.0.130 (the owner: 100 % has to be reliable): a word the lyrics
    do not confirm - only a word list, other discs or its line - counts
    only when the text reader read the same letters at its place (the
    reader's words are kept per line, ``ocr``); where the reader read
    something else the word is open (``ocr_differs``). No reading of the
    reader at its place: left as it is. Returns how many."""
    from . import text_check

    def plain(text: str) -> str:
        return text_check.plain(str(text)).replace("'", "")

    opened = 0
    for line in song.get("lines") or []:
        seen = [word for word in line.get("ocr") or [] if "x0" in word]
        if not seen:
            continue
        for word in line.get("words") or []:
            if word.get("confirmed") in (None, "lyrics", "sound") or \
                    "x0" not in word or not plain(word.get("text", "")):
                continue
            theirs = [other for other in seen if min(
                word["x1"], other["x1"]) - max(word["x0"], other["x0"]) > 0]
            if not theirs:
                continue
            mine = plain(word["text"])
            width = max(1, word["x1"] - word["x0"])
            read = "".join(plain(other.get("read", other.get("text", "")))
                           for other in theirs)
            # the reader's word may hold a neighbour too (read without the
            # space): then it is wider than this word
            wider = any(other["x1"] - other["x0"] >= SECOND_WIDER * width
                        for other in theirs)
            if mine != read and not (wider and mine in read):
                word.pop("confirmed", None)
                word["ocr_differs"] = True
                opened += 1
            else:
                word["second"] = True       # v1.0.145: read alike twice
    return opened


def _cased(word: str, like: str) -> str:
    if like.isupper() and len(like) > 1:
        return word.upper()
    if like[:1].isupper():
        return word[:1].upper() + word[1:]
    return word


def no_graphics(disc) -> bool:
    """v1.0.120: a disc "(No Graphics)" shows no text - it is never read
    to 100 %, and says so."""
    return "no graphics" in Path(disc).name.lower()


def lyrics_for(artist: str, title: str, song: dict, search: bool):
    """v1.0.113 (the owner: CDs to 100 %; 2302 of 6478 discs had no
    lyrics): the lyrics by the disc's names; else with artist and title
    the other way round (a disc named "Title - Artist"); else, in the last
    pass, looked for by the lines the disc read exactly."""
    from . import lyrics_fetch

    def fetched(a: str, b: str):
        try:
            found = lyrics_fetch.fetch_reference(a, b)
        except Exception:  # noqa: BLE001 - one try
            return None
        return found if found is not None and found.lines else None

    found = fetched(artist, title)
    if found is None and artist and title:
        found = fetched(title, artist)
    if found is None and search:
        import copy

        from . import cdg_text

        for other_artist, other_title in lyrics_fetch.search_by_text(
                exact_text(song)):
            found = fetched(other_artist, other_title)
            # v1.0.120: only when the disc fits it - no lyrics is better
            # than another song's
            if found is not None and float(cdg_text.compare(
                    copy.deepcopy(song), list(found.lines)).get(
                    "match_share", 0)) >= SEARCH_FITS:
                # v1.0.293: they count where they fit; the language
                # model hears they are another artist's performance
                if other_name(artist, other_artist):
                    song["lyrics_other"] = f"{other_artist} - {other_title}"
                break
            found = None
    return found


def other_name(artist: str, other: str) -> bool:
    """v1.0.293: lyrics of another artist than the song's own."""
    from . import library

    return bool(other) and library.norm(artist) != library.norm(other)


def exact_text(song: dict, lines: int = 2) -> str:
    """The first lines of a disc that were read exactly - to look the
    song up by."""
    found = []
    for line in song["lines"]:
        words = line.get("words") or []
        if words and all(word.get("exact") for word in words) and \
                line.get("kind") != "instruction" and len(words) >= 3:
            found.append(" ".join(word["text"] for word in words))
        if len(found) >= lines:
            break
    return " ".join(found)


#: v1.0.81: the table and the overview kept after this many discs read
#: (the table is 6 MB).
ROUNDS_SAVE_EVERY = 100


def went_on(disc: Path) -> bool:
    """v1.0.364 (30 December: eight discs C.22 finished while C.12 read
    them, each kept trying to be kept, and all after it waited): the disc
    is not here any more and the register knows where it went."""
    from . import library

    return not Path(disc).is_file() and library.now(disc) != Path(disc)


def keep_reading(discs_folder: Path, disc: Path, song: dict) -> dict:
    """v1.0.81: a disc as read, kept at once (a stop or a crash loses
    nothing read); its row says so. :func:`finish` comes in the final
    pass."""
    from . import cdg_text, cdg_truth

    artist, title = cdg_truth.disc_names(disc)
    row = {"file": disc.name, "artist": artist, "title": title,
           "status": "read"}
    cdg_text.save(discs_folder, disc, song, {"status": "read"},
                  song.get("reader") or "", artist, title)
    return row


def finish(discs_folder: Path, disc: Path, song: dict, table, reference,
           reader: str, search: bool = False) -> dict:
    """One disc read from its glyphs, held against the lyrics and kept;
    its row of the overview."""
    numbers, row = finish_song(Path(disc).name, song, table, reference,
                               reader, search)
    return keep_finished(discs_folder, disc, song, numbers, row, reader)


def finish_song(name: str, song: dict, table, reference, reader: str,
                search: bool = False) -> tuple[dict, dict]:
    """v1.0.83: :func:`finish` without keeping - here or on a helper
    (:func:`run_finish_round`): the numbers and the row of one disc."""
    from . import cdg_text, cdg_truth

    from . import language_packs

    disc = Path(name)
    vocabulary = []
    if reference is not None and getattr(reference, "lines", None):
        for line in reference.lines:
            vocabulary += str(line).split()
    # v1.0.75: the disc's language, and its word list (fetched once)
    language = language_packs.detect(language_packs.song_text(song) + " " +
                                     " ".join(vocabulary))
    song["language"] = language
    # v1.0.290 (the owner: dialect makes the word list a poor judge): a
    # dialect song confirms its dialect words too, and teaches them
    from . import dialect

    text_now = language_packs.song_text(song) + " " + " ".join(vocabulary)
    lexicon = dialect.lexicon(language, text_now)
    if vocabulary:
        dialect.learn(" ".join(vocabulary), str(name))
    glyph_numbers = table.apply(song, vocabulary, lexicon)
    lines, site = best_lyrics(song, reference, search)
    clean = cdg_truth.is_clean(disc)
    numbers = cdg_text.compare(song, lines, clean=clean)
    # v1.0.158 (the owner, the golden set): i/l/I taken for one another,
    # and capitals by the rules of a sentence
    known = {str(w).lower() for w in lexicon} | {
        cdg_text._core(str(w))[1].lower() for line in lines or []
        for w in str(line).split()}
    numbers["look_alike"] = cdg_text.fix_look_alike(song, known)
    cdg_text.sentence_case(song, lines)
    mark_line_evidence(song)
    # v1.0.254: the other sites' versions of the text speak too
    versions = [list(v) for v in (getattr(reference, "versions", None)
                                  or {}).values() if v and list(v) != lines]
    short = mark_short_words(song, lines, table, versions)
    short["ocr_differs"] = mark_second_reading(song)
    numbers.update(glyph_numbers)
    total = glyph_numbers.get("glyph_words") or 0
    numbers["exact_share"] = round(
        100.0 * glyph_numbers.get("exact_words", 0) / total, 1) \
        if total else 0.0
    numbers["font"] = song.get("font", "")
    numbers["language"] = language
    numbers.update(short)
    # v1.0.77: read completely; v1.0.78: every word read (exact or
    # filled) and confirmed by the lyrics or a word list
    # v1.0.98: counted after the comparison - words taken from their place
    # in the lyrics and text that is not sung count as read
    from .cdg_glyphs import counts_as_read

    done = min(total, sum(1 for line in song.get("lines") or []
                          for word in line.get("words") or []
                          if counts_as_read(word))) \
        if song.get("lines") else glyph_numbers.get("checked_words", 0)
    numbers["checked_words"] = done
    numbers["done_share"] = round(100.0 * done / total, 1) if total else 0.0
    # v1.0.125 (the owner: "100% moet betrouwbaar zijn"): only against
    # lyrics - a word list alone is no proof
    numbers["complete"] = "yes" if total and done == total and \
        numbers.get("reference") else ""
    if numbers.get("reference") and \
            float(numbers.get("match_share", 0)) < OTHER_SONG:
        numbers["status"] = "version" if float(numbers.get(
            "match_share", 0)) >= VERSION_FROM else "other_song"
    if no_graphics(disc):
        numbers["status"] = "no_text"   # v1.0.120: nothing on the screen
    numbers["lyrics_site"] = site
    artist, title = cdg_truth.disc_names(disc)
    row = {"file": disc.name, "artist": artist, "title": title,
           "duet": "yes" if is_duet(disc) else "",
           "number": disc_number(disc), "clean": "yes" if clean else ""}
    row.update(numbers)
    row["singers"] = ",".join(sorted((song.get("singers") or {})))
    row["reader"] = song.get("reader", "") or reader
    return numbers, row


#: v1.0.164: the readings of C.10, kept once per process (path, mtime).
_READERS: dict = {}


def readers_seen(discs_folder: Path) -> tuple[set, dict]:
    """v1.0.164: what C.10 found - the discs it read again (names) and per
    disc the ids of the words neither PARSeq nor rapid read as the disc
    has them."""
    from . import cdg_done

    read = cdg_done.read_folder(discs_folder)
    csv_path, doubt_path = read / "parseq_c10.csv", \
        read / "parseq_c10_doubts.json"
    try:
        key = (str(read), doubt_path.stat().st_mtime, csv_path.stat().st_mtime)
    except OSError:
        return set(), {}
    if _READERS.get("key") != key:
        import csv as _csv

        try:
            with csv_path.open(encoding="utf-8-sig") as handle:
                names = {row["file"] for row in
                         _csv.DictReader(handle, delimiter=";")}
            doubts = json.loads(doubt_path.read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError):
            return set(), {}
        _READERS.update(key=key, names=names, doubts={
            name: {str(item.get("id")) for item in items}
            for name, items in doubts.items()})
    return _READERS["names"], _READERS["doubts"]


def readers_confirm(discs_folder: Path, name: str, song: dict) -> int:
    """v1.0.164 (C.9 of 24 November sent 3951 discs back; in 81 % of their
    words "other than the lyrics" PARSeq or rapid read the disc's word):
    an exact word of a disc C.10 read again, that one of the two readers
    read as the disc has it, is read - the lyrics have another word there,
    the disc says this one. Returns how many words it took."""
    from . import open_words
    from .cdg_glyphs import counts_as_read

    names, doubts = readers_seen(discs_folder)
    if name not in names:
        return 0
    unsure = doubts.get(name, set())
    taken = 0
    for line in song.get("lines") or []:
        for word in line.get("words") or []:
            if counts_as_read(word) or not word.get("exact") or \
                    "?" in str(word.get("text") or ""):
                continue
            if open_words.cd_word_id(line, word) in unsure:
                continue
            for key in ("differs", "ocr_differs", "short_of"):
                word.pop(key, None)
            word["confirmed"] = "readers"
            taken += 1
    return taken


def with_task(discs_folder: Path, disc: Path, song: dict, numbers: dict,
              row: dict) -> int:
    """v1.0.130 (the owner: what is left after the splitting goes to the
    scheduled task): the task's answers for this disc taken
    (:func:`modules.open_words.cd_settle`), the numbers counted again, and
    what is still open written for the task. v1.0.145: a disc without
    lyrics is complete when every word is proven
    (:func:`modules.open_words.proven`). Returns the words the task
    settled."""
    from . import open_words
    from .cdg_glyphs import counts_as_read

    tools = Path(discs_folder).parent.parent
    name = Path(disc).stem
    found = open_words.answers(tools, open_words.CD, name)
    # v1.0.327: the text two sites agree on first
    from . import leading_lyrics

    settled = leading_lyrics.settle_disc(song, numbers, Path(disc))
    # v1.0.344: and what two listeners heard in the same song
    from . import heard_proof

    settled += heard_proof.settle(
        Path(disc).name, song.get("lines") or [],
        lambda word: not counts_as_read(word), open_words.cd_offered)
    # v1.0.350: and what the own reader and OpenOCR 2 read alike
    from . import two_readers

    settled += two_readers.settle(
        Path(disc).name, song.get("lines"),
        lambda word: not counts_as_read(word) or
        not (numbers.get("reference") or open_words.proven(word)),
        [[open_words.cd_word_id(line, word) for word in
          line.get("words") or []] for line in song.get("lines") or []])
    settled += open_words.cd_settle(song, found,
                                    open_words.learned(tools))
    # v1.0.164: and what PARSeq and rapid read as the disc has it
    settled += readers_confirm(discs_folder, Path(disc).name, song)
    numbers["readers_done"] = True
    lyrics = bool(numbers.get("reference"))
    if settled:
        total = int(numbers.get("glyph_words") or 0)
        done = min(total, sum(1 for line in song.get("lines") or []
                              for word in line.get("words") or []
                              if counts_as_read(word)))
        # v1.0.145: without lyrics every word has to be proven
        sure = lyrics or all(open_words.proven(word)
                             for line in song.get("lines") or []
                             for word in line.get("words") or [])
        numbers.update(
            checked_words=done, task_words=settled,
            done_share=round(100.0 * done / total, 1) if total else 0.0,
            complete="yes" if total and done == total and sure else "")
        for key in ("checked_words", "task_words", "done_share", "complete"):
            row[key] = numbers[key]
    words = open_words.cd_open(song, lyrics)
    # v1.0.316: a disc whose open words are no text goes to no reviewer
    gone = open_words.unreadable(words)
    open_words.keep_unreadable(tools, name, words if gone else [])
    if gone:
        row["unreadable"] = "yes"
    open_words.write_open(tools, open_words.CD, name,
                          [] if gone else words,
                          str(song.get("lyrics_other") or ""))
    return settled


def _readers_done(kept: dict | None) -> bool:
    """Whether a reading took what the readers saw (v1.0.219: the reading
    itself, from the register)."""
    try:
        return bool(kept.get("compare", {}).get("readers_done"))
    except AttributeError:
        return True


#: v1.0.316: what was taken is written down after this many discs.
SETTLE_KEEP_EVERY = 100
#: v1.0.317: how far it is, in the log, after this many discs.
SETTLE_SAY_EVERY = 1000


#: The pause after each disc settled: the window goes first.
SETTLE_REST_S = 0.02


def disc_of(discs_folder: Path, file_name: str,
            elsewhere: Sequence[Path] = ()) -> Path | None:
    """v1.0.317 (24 December: the answers to 90,050 discs of the CD
    collection were never taken - the disc was looked for beside the
    karaoke discs only): the disc itself, beside the discs, in the other
    folders given (the collection), else where the library has it."""
    for folder in (discs_folder, *elsewhere):
        if folder is None:
            continue
        path = Path(folder) / file_name
        try:
            if path.is_file():
                return path
        except OSError:
            continue
    try:
        from . import song_store

        db = song_store.connect()
        row = db.execute(
            "SELECT path FROM file WHERE name=? AND kind='cdg' AND "
            "status='present' LIMIT 1", (file_name,)).fetchone() \
            if db is not None else None
    except Exception:  # noqa: BLE001 - the library is a help
        row = None
    if row and row[0]:
        path = Path(str(row[0]))
        try:
            if path.is_file():
                return path
        except OSError:
            return None
    return None


def places_there(folders: Sequence[Path]) -> list[Path]:
    out = []
    for folder in folders:
        try:
            if folder is not None and Path(folder).is_dir():
                out.append(Path(folder))
        except OSError:
            pass
    return out


#: v1.0.321 (the owner, 24 December: the server started again for its
#: updates - five minutes later once more, four times, as elsewhere).
STORAGE_AGAIN_S = 300.0
STORAGE_TRIES = 4


def storage_back(places: Sequence[Path], cancelled=lambda: False,
                 sleep=time.sleep) -> bool:
    """Waits for the storage: every :data:`STORAGE_AGAIN_S` a look,
    :data:`STORAGE_TRIES` times."""
    for number in range(STORAGE_TRIES):
        logger.info(t("log_storage_waits"), number + 1, STORAGE_TRIES)
        until = time.monotonic() + STORAGE_AGAIN_S
        while time.monotonic() < until:
            if cancelled():
                return False
            sleep(5.0)
        if len(places_there(places)) == len(places):
            return True
    return False


def settle_answers(discs_folder: Path, cancelled=lambda: False,
                   skip=frozenset(), elsewhere: Sequence[Path] = (),
                   say=None, waiting: list | None = None) -> dict:
    """v1.0.149 (the owner, 17 November: "Zorg dat het opschiet"): the
    answers that came after a disc's last pass taken at once, from its
    kept reading - nothing read again. What is complete now goes to
    ``karaokecd_read``. The discs there wait for C.9. Returns ``{"discs",
    "words", "complete", "moved"}``."""
    from . import cdg_done, cdg_text, open_words

    tools = Path(discs_folder).parent.parent
    out = {"discs": 0, "words": 0, "complete": 0, "moved": 0,
           "unreadable": 0, "no_disc": 0, "no_reading": 0}
    seen = 0
    complete = []
    # v1.0.319: as the computer of the storage found them, when it did
    scanned = waiting is not None
    if waiting is None:
        waiting = open_words.waiting_answers(tools, open_words.CD)
    # v1.0.316: what was taken is written down as it goes - a stop
    # (C.9) no longer means all of it again
    ledger = open_words.settled_ledger(tools)
    taken: list = []
    # v1.0.164: the discs C.10 read again whose reading did not take what
    # the readers saw yet
    names, _doubts = readers_seen(discs_folder)
    # v1.0.321 (24 December: the storage was out of reach for five minutes
    # and some 6000 discs were passed as not found): gone meanwhile - what
    # is left waits for the next look
    places = places_there((discs_folder, *elsewhere))

    def storage_gone() -> bool:
        return len(places_there(places)) < len(places)
    if names:
        had = set(waiting)
        waiting = list(waiting) + [
            Path(name).stem for name in sorted(names)
            if (Path(discs_folder) / name).is_file()
            and Path(name).stem not in had
            and not _readers_done(cdg_text.raw(
                discs_folder, Path(discs_folder) / name))]
    # v1.0.327: and discs whose lyrics two sites agree on, a part each time
    from . import leading_lyrics

    by_sites = leading_lyrics.waiting_discs(discs_folder, waiting)
    # v1.0.344: and discs of songs heard since
    from . import heard_proof, song_store

    by_sites += heard_proof.more(
        leading_lyrics._config(), ("cdg",), song_store.names(
            cdg_text.place_of(discs_folder)), [*waiting, *by_sites])
    from . import two_readers

    by_sites += two_readers.more("cd", [*waiting, *by_sites])
    out["by_sites"] = out["complete_collection"] = 0
    waiting, by_sites = list(waiting) + by_sites, set(by_sites)
    todo = collections.deque(waiting)
    while todo:
        name = todo.popleft()
        if cancelled():
            break
        # v1.0.353 (29 December: thousands of discs to settle since C.22's
        # words count, and the window stood still for 5 s now and then)
        time.sleep(SETTLE_REST_S)
        if len(taken) >= SETTLE_KEEP_EVERY:
            ledger = open_words.mark_settled(tools, open_words.CD, taken,
                                             ledger)
            taken = []
        # v1.0.260: a disc a round holds now is left for its pass
        lower = str(name).lower()
        if skip and any(lower.startswith(held) for held in skip):
            continue
        if say is not None and seen and seen % SETTLE_SAY_EVERY == 0:
            say(seen, len(waiting), out)
        seen += 1
        # v1.0.219: the reading from the register
        data = cdg_text.raw(discs_folder, Path(discs_folder) /
                            (name + ".cdg"))
        if not isinstance(data, dict) or not data.get("file"):
            if storage_gone():
                if storage_back(places, cancelled):
                    todo.appendleft(name)
                    seen -= 1
                    continue
                out["storage_gone"] = len(waiting) - seen + 1
                break
            out["no_reading"] += 1
            taken.append(name)
            continue
        # v1.0.317: the disc where it is (the collection too); one not
        # found is not written down as taken - it is tried again
        disc = disc_of(discs_folder, str(data["file"]), elsewhere)
        if disc is None:
            if storage_gone():
                if storage_back(places, cancelled):
                    todo.appendleft(name)
                    seen -= 1
                    continue
                out["storage_gone"] = len(waiting) - seen + 1
                break
            out["no_disc"] += 1
            continue
        taken.append(name)
        song, numbers = data.get("song"), data.get("compare")
        if not isinstance(song, dict) or not isinstance(numbers, dict):
            continue
        marked = bool(numbers.get("readers_done"))
        was = numbers.get("complete") == "yes" and \
            disc.parent != Path(discs_folder)
        row: dict = {}
        settled = with_task(discs_folder, disc, song, numbers, row)
        out["unreadable"] += row.get("unreadable") == "yes"
        if not settled and storage_gone():
            taken.pop()
            if storage_back(places, cancelled):
                todo.appendleft(name)
                seen -= 1
                continue
            out["storage_gone"] = len(waiting) - seen + 1
            break
        if not settled and marked:
            continue
        try:
            cdg_text.save(discs_folder, disc, song, numbers,
                          str(data.get("reader_version") or ""),
                          str(data.get("artist") or ""),
                          str(data.get("title") or ""))
        except OSError as exc:
            logger.warning(t("log_cdg_done_failed"), disc.name, exc)
            continue
        out["discs"] += 1
        out["words"] += settled
        out["by_sites"] += int(numbers.get("sites_words") or 0) \
            if name in by_sites else 0
        if numbers.get("complete") == "yes" and not was:
            if disc.parent == Path(discs_folder):
                complete.append({"file": disc.name, "complete": "yes"})
            else:
                # v1.0.329: those of the collection stay where they are
                out["complete_collection"] += 1
    if taken:
        open_words.mark_settled(tools, open_words.CD, taken, ledger)
    out["complete"] = len(complete)
    if complete and storage_gone():
        storage_back(places, cancelled)
    if complete:
        out["moved"] = len(cdg_done.move_complete(discs_folder, complete))
    if waiting and not scanned:
        # what the second reviewers take next, without what was settled
        # (v1.0.194: beside the work, at most once an hour)
        open_words.second_order_later(tools)
    return out


def answered_again(discs_folder: Path, rows: dict) -> dict:
    """v1.0.149: the rows of a pass that goes on, without the discs that
    got answers after they were done - those are done again."""
    from . import open_words

    tools = Path(discs_folder).parent.parent
    again = set(open_words.waiting_answers(tools, open_words.CD))
    return {name: row for name, row in rows.items()
            if Path(name).stem not in again}


def keep_finished(discs_folder: Path, disc: Path, song: dict, numbers: dict,
                  row: dict, reader: str) -> dict:
    """v1.0.83: a finished disc kept; its row."""
    from . import cdg_text, unknown_pieces

    # v1.0.104: the unknown pieces of this reading to the ledger (they
    # do not stay in the song)
    try:
        unknown_pieces.keep(cdg_text.folder_of(discs_folder), "C.3",
                            Path(disc).name, unknown_pieces.collect(song))
    except Exception:  # noqa: BLE001 - an analysis help, never the disc
        song.pop("unknown_pieces", None)
    row = dict(row)
    row["own_text"] = "yes" if cdg_text.save(
        discs_folder, disc, song, numbers, reader, row.get("artist", ""),
        row.get("title", "")) == "own" else ""
    return row


# ---------------------------------------------------------------------------
# v1.0.83: the final pass on the helpers
# ---------------------------------------------------------------------------

#: The rounds of the final pass: this many discs each (the table is
#: loaded once per round).
FINISH_KIND = "cdg_finish"
FINISH_BATCH = 20


def run_finish_round(job: dict, queue, stop) -> dict:
    """A batch of discs finished with the table of the final pass (the
    owner: "het hoofdprogramma meer doen in het verdelen en minder zelf
    doen"): each disc read from its glyphs, its lyrics fetched here,
    filled, confirmed and compared; written beside the queue for the
    program to keep."""
    import time

    from . import cdg_glyphs, cdg_truth, site_pace

    site_pace.use(getattr(queue, "root", None))
    began = time.monotonic()
    payload = job["payload"]
    table = cdg_glyphs.Table.load(queue.root / payload["table"])
    out = queue.out_dir(job["id"])
    out.mkdir(parents=True, exist_ok=True)
    done = []
    for number, item in enumerate(payload["discs"]):
        if stop is not None and stop():
            return {"cancelled": True}
        try:
            kept = json.loads((queue.root / item["file"]).read_text(
                encoding="utf-8"))
            song = kept["song"]
            artist, title = cdg_truth.search_names(Path(item["name"]))
            reference = lyrics_for(artist, title, song,
                                   bool(payload.get("search")))
            reader = kept.get("reader_version") or ""
            numbers, row = finish_song(item["name"], song, table, reference,
                                       reader, bool(payload.get("search")))
            (out / f"{number}.json").write_text(json.dumps(
                {"name": item["name"], "song": song, "numbers": numbers,
                 "row": row, "reader": reader}, ensure_ascii=False),
                encoding="utf-8")
            done.append(f"{number}.json")
        except Exception as exc:  # noqa: BLE001 - one disc, not the round
            # v1.0.290: the round's files gone (its pass was withdrawn):
            # once said, the rest is not tried (20 messages on Pav)
            if not out.is_dir() or not (queue.root / item["file"]).parent \
                    .is_dir():
                logger.warning(t("log_cdg_finish_gone"), job["id"])
                return {"failed": t("log_cdg_finish_gone") % job["id"],
                        "seconds": round(time.monotonic() - began, 1)}
            logger.warning(t("log_cdg_finish_failed"), item.get("name"),
                           str(exc)[:200])
    if payload["discs"] and not done:
        # v1.0.86: nothing finished (the readings did not come along, say):
        # a failure, so the round is done again elsewhere instead of its
        # discs going missing from the pass
        return {"failed": t("cdg_finish_nothing"),
                "seconds": round(time.monotonic() - began, 1)}
    return {"files": done, "seconds": round(time.monotonic() - began, 1)}


def withdraw_finish_rounds(queue, base: Path, keep=frozenset()) -> int:
    """v1.0.88: the rounds of an earlier last pass that still wait leave
    the line, and their files go - except those of rounds a worker is on
    now (their answers are not used, their files stay until then)."""
    from . import work_queue

    withdrawn = 0
    try:
        mine = Path(base).resolve().relative_to(
            Path(queue.root).resolve()).as_posix() + "/"
    except ValueError:
        mine = ""
    for path in sorted(queue.jobs.glob("*.json")):
        job = work_queue._read_json(path)
        # v1.0.125: only the rounds of this test's pass (C.3 and C.9 may
        # finish side by side)
        folder = str((job.get("payload") or {}).get("folder") or "") \
            if isinstance(job, dict) else ""
        if isinstance(job, dict) and job.get("kind") == FINISH_KIND and \
                path.stem not in keep and (
                    not mine or not folder or folder.startswith(mine)):
            try:
                path.unlink()
                withdrawn += 1
            except OSError:
                pass
    busy = set()
    for path in list(queue.claimed.glob("*.json")) + \
            [queue.jobs / f"{jid}.json" for jid in keep]:
        job = work_queue._read_json(path)
        # v1.0.290 (15 December: Pav's round of the pass of 14:24 lost its
        # files while it worked on it): a claim keeps its round under
        # "job"
        if isinstance(job, dict) and isinstance(job.get("job"), dict):
            job = job["job"]
        if isinstance(job, dict) and job.get("kind") == FINISH_KIND:
            folder = str((job.get("payload") or {}).get("folder") or "")
            table = str((job.get("payload") or {}).get("table") or "")
            for value in (folder, table):
                if value:
                    busy.add((queue.root / value).resolve())
    if base.is_dir():
        for entry in base.iterdir():
            entry_path = entry.resolve()
            if any(entry_path == used or entry_path in used.parents
                   for used in busy):
                continue
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                try:
                    entry.unlink()
                except OSError:
                    pass
    return withdrawn


def rounds_out(queue, run: str) -> list[dict]:
    """v1.0.115: the rounds of the last pass of this run that are still
    out (waiting or being worked on), as jobs to be its own again."""
    import re

    from . import work_queue

    out = []
    if not run:
        return out
    for folder in (queue.jobs, queue.claimed):
        for path in sorted(folder.glob("*.json")):
            job = work_queue._read_json(path)
            if isinstance(job, dict) and job.get("kind") == FINISH_KIND \
                    and str(job.get("run")) == run and \
                    (job.get("payload") or {}).get("discs"):
                job = {key: value for key, value in job.items()
                       if key not in ("token", "tries", "hangs")}
                job["label"] = re.sub(r"^#\d+\s+", "",
                                      str(job.get("label", "")))
                out.append(job)
    return out


def finish_on_helpers(discs_folder: Path, ready: Sequence[Path], table,
                      queue, version: str, code: str, report, cancelled,
                      keep, sources: dict | None = None) -> None:
    """v1.0.83: the finishing of ``ready`` (discs with a reading) as
    rounds of :data:`FINISH_BATCH` discs; ``keep(disc, song, numbers, row,
    reader)`` for every disc that comes back. This program takes such a
    round only when no helper waits that could."""
    from . import cdg_glyphs, cdg_text, test_panel, work_queue
    from .separation_trial import local_capabilities

    from . import __version__, run_code

    slug = code.lower().replace(".", "")
    # v1.0.115: the last pass is a run of its own; an open one goes on with
    # the code it began with, and its rounds still out stay out
    version = work_queue.run_version(queue, code, __version__,
                                     test_panel.REMEASURE,
                                     kinds={FINISH_KIND})
    try:
        record = run_code.open_run(queue.root, code, kinds={FINISH_KIND})
    except OSError:
        record = None
    carried = rounds_out(queue, str(record.get("run") or "")) \
        if record else []
    by_name = {disc.name: disc for disc in ready}
    if carried:
        out_names = {item["name"] for job in carried
                     for item in job["payload"]["discs"]}
        ready = [disc for disc in ready if disc.name not in out_names]
        logger.info(t("log_cdg_final_rounds_kept"), len(carried))
    # v1.0.88: a folder per pass - a new pass (after a restart or an
    # update) emptied the shared one while the rounds of the pass before
    # still waited in line, and every helper that took one found nothing
    # (26 October: 531 such rounds)
    base = queue.files / "cdg_finish" / slug
    withdrawn = withdraw_finish_rounds(queue, base,
                                       keep={job["id"] for job in carried})
    if withdrawn:
        logger.info(t("log_cdg_finish_withdrawn"), withdrawn)
    place = base / time.strftime("%Y%m%d_%H%M%S")
    shutil.rmtree(place, ignore_errors=True)
    place.mkdir(parents=True, exist_ok=True)
    _keep_table(table, place / cdg_glyphs.TABLE)
    labels = cdg_glyphs.load_labels(cdg_text.folder_of(discs_folder))
    if labels:
        cdg_glyphs.save_labels(place, labels)
    jobs = list(carried)
    for start in range(0, len(ready), FINISH_BATCH):
        part = ready[start:start + FINISH_BATCH]
        key = work_queue.job_id(f"cdgfinish|{code}|{version}|{start}|"
                                f"{part[0].name}")
        folder = place / key
        folder.mkdir(parents=True, exist_ok=True)
        items = []
        for number, disc in enumerate(part):
            # v1.0.125: C.9 has the readings beside the discs at 100 %
            # (v1.0.219: ``sources`` names their folder; the reading from
            # the register goes along with the round)
            data = cdg_text.raw((sources or {}).get(disc.name) or
                                discs_folder, disc)
            if not data:
                continue
            try:
                (folder / f"{number}.json").write_text(json.dumps(
                    data, ensure_ascii=False), encoding="utf-8")
            except OSError:
                continue
            items.append({"name": disc.name, "file": (folder / f"{number}"
                          ".json").relative_to(queue.root).as_posix()})
        jobs.append({"id": key, "kind": FINISH_KIND, "class": "cdg:finish",
                     "needs": [],
                     "label": f"{code} {start + 1}-{start + len(part)}",
                     "payload": {"table": (place / cdg_glyphs.TABLE)
                                 .relative_to(queue.root).as_posix(),
                                 # v1.0.86: the folder with the readings,
                                 # so it travels to every helper
                                 "folder": folder.relative_to(
                                     queue.root).as_posix(),
                                 # and the characters checked by hand
                                 "labels": (place / cdg_glyphs.LABELS)
                                 .relative_to(queue.root).as_posix(),
                                 "discs": items, "search": True}})
    steps = test_panel.Steps(report, code, len(jobs),
                             forecast=work_queue.forecaster(queue, version))

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        result = answer.get("result") or {}
        out = queue.out_dir(job["id"])
        for name in result.get("files") or ():
            try:
                found = json.loads((out / name).read_text(encoding="utf-8"))
                disc = by_name.get(found["name"])
                if disc is not None:
                    keep(disc, found["song"], found["numbers"], found["row"],
                         found.get("reader") or "")
            except (OSError, ValueError, KeyError):
                continue
        shutil.rmtree(out, ignore_errors=True)
        steps.tick(kind=job.get("class"))
        report(0, t("cdg_survey_final_at").format(
            done=min(len(ready), steps_done[0] * FINISH_BATCH),
            count=len(ready)))
        steps_done[0] += 1

    steps_done = [1]
    handlers = {FINISH_KIND: run_finish_round}
    # v1.0.89: only handing out - this program takes rounds of the other
    # tests meanwhile
    with work_queue.handing_out():
        work_queue.run_jobs(
            queue, jobs, version, handlers, on_answer, cancelled,
            local_accept=work_queue.accept_for(local_capabilities(),
                                               handlers),
            can=sorted(local_capabilities()), test=code, helpers_only=True)
    if not cancelled():
        # v1.0.115: the pass is over - its folders go, those of rounds it
        # carried on from before the restart too
        shutil.rmtree(base, ignore_errors=True)
    elif not any(queue.jobs.glob("*.json")):
        shutil.rmtree(place, ignore_errors=True)
        try:
            base.rmdir()                 # gone when nothing else is in it
        except OSError:
            pass


# ---------------------------------------------------------------------------
# The report
# ---------------------------------------------------------------------------

def bucket(share: float) -> int:
    for low in BUCKETS:
        if share >= low:
            return low
    return 0


def spread(rows: Sequence[dict]) -> dict[int, int]:
    out = {low: 0 for low in BUCKETS}
    for row in rows:
        if row.get("reference"):
            out[bucket(float(row.get("match_share", 0)))] += 1
    return out


def _spread_row(label: str, rows: Sequence[dict]) -> str:
    found = spread(rows)
    checked = sum(found.values())
    cells = [f"{found[low]} ({100 * found[low] / checked:.0f}%)"
             if checked else "-" for low in BUCKETS]
    unchecked = sum(1 for row in rows if row.get("status") == "no_reference")
    return f"| {label} | {checked} | " + " | ".join(cells) \
        + f" | {unchecked} |"


#: v1.0.73: the exact-share buckets (lower bounds).
EXACT_BUCKETS = (100, 99, 95, 90, 0)


def exact_spread(rows: Sequence[dict]) -> dict[int, int]:
    out = {low: 0 for low in EXACT_BUCKETS}
    for row in rows:
        if row.get("glyph_words"):
            share = float(row.get("exact_share", 0))
            out[next(low for low in EXACT_BUCKETS if share >= low)] += 1
    return out


def _exact_row(label: str, rows: Sequence[dict]) -> str:
    found = exact_spread(rows)
    counted = sum(found.values())
    cells = [f"{found[low]} ({100 * found[low] / counted:.0f}%)"
             if counted else "-" for low in EXACT_BUCKETS]
    return f"| {label} | {counted} | " + " | ".join(cells) + " |"


def report_text(code: str, rows: Sequence[dict], overview: Path,
                kept: int = 0) -> str:
    read = [row for row in rows if row.get("status") != "not_read"]
    old = [row for row in read if (row.get("number") or 999) < 100]
    new = [row for row in read if (row.get("number") or 999) >= 100]
    duets = [row for row in read if row.get("duet")]
    out = ["## " + t("cdg_survey_title").format(code=code), "",
           t("cdg_survey_intro").format(
               discs=len(rows), read=len(read),
               failed=len(rows) - len(read), overview=overview), "",
           t("cdg_survey_cols"),
           "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
           _spread_row(t("cdg_survey_all"), read),
           _spread_row(t("cdg_survey_duets"), duets),
           _spread_row(t("cdg_survey_old"), old),
           _spread_row(t("cdg_survey_new"), new)]
    # v1.0.73: read exactly from the glyphs, measured against the disc
    words = sum(int(row.get("glyph_words", 0) or 0) for row in read)
    if words:
        exact = sum(int(row.get("exact_words", 0) or 0) for row in read)
        out += ["", t("cdg_survey_exact").format(
            exact=exact, words=words, share=100.0 * exact / words,
            kept=kept), "", t("cdg_survey_exact_cols"),
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
            _exact_row(t("cdg_survey_all"), read),
            _exact_row(t("cdg_survey_duets"), duets),
            _exact_row(t("cdg_survey_old"), old),
            _exact_row(t("cdg_survey_new"), new)]
    other = [row for row in read if row.get("status") == "other_song"]
    switched = [row for row in read if row.get("lyrics_site")]
    if other or switched:
        out += ["", t("cdg_survey_other").format(other=len(other),
                                                  switched=len(switched))]
    counted = [row for row in read if row.get("reference")]
    if counted:
        total = {key: sum(int(row.get(key, 0) or 0) for row in counted)
                 for key in ("lines", "match", "repeat", "close", "extra",
                             "missing", "corrected", "doubtful", "words")}
        out += ["", t("cdg_survey_totals").format(**total)]
        worst = sorted(counted, key=lambda row: row.get("match_share", 0))
        out += ["", t("cdg_survey_worst"), "",
                t("cdg_survey_worst_cols"),
                "| --- | ---: | ---: | ---: | ---: |"]
        for row in worst[:15]:
            out.append(f"| {row['file'][:60]} | {row['match_share']:.0f}% "
                       f"| {row.get('extra', 0)} | {row.get('missing', 0)}"
                       f"/{row.get('reference_lines', 0)} "
                       f"| {row.get('doubtful', 0)} |")
    failed = [row for row in rows if row.get("status") == "not_read"]
    if failed:
        out += ["", t("cdg_survey_failed").format(count=len(failed))]
        for row in failed[:10]:
            out.append(f"- {row['file'][:60]}: {str(row.get('why'))[:120]}")
    out += ["", t("cdg_survey_legend")]
    return "\n".join(out)
