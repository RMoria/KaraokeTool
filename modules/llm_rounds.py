"""v1.0.243: C.16 - the language model's rounds for the program.

The owner, 7 December, after E.20 ("Gogo" on the proposal): what the 7B
model on Pav does well is used, with a guard where it can err:

* **titles** (E.20: 94/100, the program's own rule 74): a song's title with
  karaoke words, disc numbers, "in the style of ..." is cleaned. Taken
  only when every word of the answer is in the title as it was (E.20 made
  "Heart Of House" into "Heart of Glass" once); the song goes under its
  clean title (merged when that song is there) and new files of the same
  name follow (``config\\titles_cleaned.json``, read by
  :func:`modules.library.put`);
* **language** (E.20: 95/100, langdetect 88): the songs M.8 left in doubt
  (``language_from='unsure'``) get the model's language
  (``language_from='llm'``, kept by :func:`modules.library.settle`);
* **misspelt artists** (E.20: a "yes" right in 179 of 181): the pairs not
  looked over yet; "yes" goes into
  ``config\\artiest_tikfouten_nagekeken.txt`` as "ja" and is carried out,
  "no" stays on the list for Claude;
* **open words** (E.18: chosen right in 121/150 with lyrics, 106 without):
  one vote beside the other reviewers (``nakijken_taak\\answers_llm``) -
  alone it never makes a word sure, and it teaches no rule.

Pav is kept for it alone, as for E.18 (:func:`modules.llm_trial.send`).

v1.0.244 (the owner, 8 December: "laat het hoofdprogramma het starten.
Rond 02:00 uur is goed"): the program puts C.16 in line once a night,
between :data:`NIGHT_FROM` and :data:`NIGHT_TO` o'clock (:func:`due`,
looked at every minute by :func:`watch`).
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.16"
#: v1.0.364 (the owner, 30 December: C.16 off on Pav, its tasks to the
#: processors of the others): in ``held_tests.json`` it keeps C.16 off the
#: card; C.16C goes on.
CARD_HOLD = "C.16.card"
TITLES = "titles_cleaned.json"
#: v1.0.351: the pairs of artists that are two, as the model said.
ASKED = "c16_artists_asked.json"
#: Words of a song, from all of it, that go along with a language question.
WORDS_MOST = 300
#: Titles that may hold what is no part of the title.
NOISY = re.compile(
    r"karaoke|in the style|style of|made popular|made famous|popularized|"
    r"minus one|instrumental|backing track|vocal version|"
    r"\b[a-z]{1,5} ?\d{2,}[\w-]*\b|\b\d{4,}\b|#", re.I)
#: Open words a round at most (E.18: 1.1 s a word). v1.0.251 (8 December:
#: a round of 10,000 ran past the three hours a script may take on a
#: helper and was ended while it worked): 4,000, about 75 minutes with the
#: model fetched - C.16 goes in line again while words are open.
OPEN_MOST = 4000
_WORD = re.compile(r"[^\W_]+")
NIGHT_FROM = 2
NIGHT_TO = 6
NIGHT_STATE = "c16_night.json"


def _words(text: str) -> list[str]:
    return [word.lower() for word in _WORD.findall(str(text))]


#: v1.0.246 (8 December: 113 of 188 titles cleaned were not only
#: karaoke words gone - "19-2000" became "19", "Stars On 45" "Stars",
#: "He Loves Me All The Way" "He Loves Me"): what may go from a title.
NOISE_WORDS = frozenset((
    "karaoke", "karaok", "version", "instrumental", "vocal", "vocals",
    "lead", "backing", "track", "minus", "one", "style", "in", "the", "of",
    "made", "popular", "famous", "popularized", "by", "from", "zoom",
    "with", "lyrics", "no", "hq", "explicit", "implied", "sing2piano",
    "pianokaraoke", "mlv"))
#: Makers' codes of three letters (two or fewer are taken as codes).
MAKER_CODES = frozenset(("stw", "phm", "sbi", "sgb", "zzk", "dkk", "atoy"))
#: At least one of these goes with it: the rest is no title then.
STRONG = ("karaoke", "karaok", "sing2piano", "pianokaraoke", "instrumental",
          "popularized", "zoom", "mlv")


def only_noise(removed: list[str], artist: str = "") -> bool:
    """Every word taken away is karaoke noise: a karaoke word, a short
    maker's code (``cb``, ``sc``, ``z``) or one of the artist's; never a
    number; and a sure karaoke word among them."""
    if not removed:
        return False
    if not any(any(mark in word for mark in STRONG) for word in removed):
        return False
    words = set(_words(artist))
    for word in removed:
        if word.isdigit():
            return False
        if word in NOISE_WORDS or word in words or "karaoke" in word:
            continue
        if (len(word) <= 2 and word.isalpha()) or word in MAKER_CODES:
            continue                        # a maker's code (cb, sc, z)
        if any(ch.isdigit() for ch in word) and any(ch.isalpha()
                                                    for ch in word):
            continue                        # a disc number (sc8125)
        return False
    return True


def clean_title(given: str, answer: str, artist: str = "") -> str:
    """The model's title when it may be taken: not empty, every word of it
    in what was given, and only karaoke noise taken away
    (:func:`only_noise`); else ``""``."""
    answer = str(answer or "").strip().strip('"').strip()
    words = _words(answer)
    given_words = _words(given)
    if not words or words == given_words:
        return ""
    if not set(words) <= set(given_words):
        return ""
    removed = list(given_words)
    for word in words:
        if word in removed:
            removed.remove(word)
    # the number after a disc's code (SC8125-04) is part of the code
    for before, word in zip(given_words, given_words[1:]):
        if word.isdigit() and word in removed and \
                any(ch.isdigit() for ch in before) and \
                any(ch.isalpha() for ch in before) and before in removed:
            removed.remove(word)
    # the first word stays ("Karaoke Queen"), a disc number aside
    first = given_words[0]
    if words[0] != first and not (any(ch.isdigit() for ch in first) and
                                  any(ch.isalpha() for ch in first)):
        return ""
    return answer if only_noise(removed, artist) else ""


def prune_titles(config_dir: Path) -> set:
    """v1.0.246: the cleaned titles that do not pass :func:`clean_title`
    any more out of ``titles_cleaned.json`` (asked: kept as they were);
    the song keys they had made."""
    from . import library

    titles = load_titles(config_dir)
    wrong = set()
    for key, clean in list(titles.items()):
        artist, _sep, given = key.partition(" - ")
        if _words(clean) == _words(given):
            continue
        if not clean_title(given, clean, artist):
            wrong.add(f"{artist} - {library.norm(clean)}")
            titles[key] = given
    if wrong:
        _save_titles(config_dir, titles)
    return wrong


def load_titles(config_dir: Path) -> dict:
    try:
        found = json.loads((Path(config_dir) / TITLES).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _save_titles(config_dir: Path, titles: dict) -> None:
    path = Path(config_dir) / TITLES
    spare = path.with_suffix(".tmp")
    spare.write_text(json.dumps(titles, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    spare.replace(path)


def title_items(db, titles: dict) -> list[dict]:
    rows = db.execute("SELECT s.key, s.title, a.name FROM song s LEFT JOIN "
                      "artist a ON a.key = s.artist_key").fetchall()
    return [{"id": key, "artist": name or key.partition(" - ")[0],
             "given": title}
            for key, title, name in rows
            if title and NOISY.search(title) and key not in titles]


def language_items(db, adverts=None) -> list[dict]:
    """v1.0.351 (the owner: the language over the whole song, there are
    songs in two languages and songs full of sounds): every line once,
    without the maker's advertising."""
    from . import song_language

    items = []
    for key, title, name in db.execute(
            "SELECT s.key, s.title, a.name FROM song s LEFT JOIN artist a ON "
            "a.key = s.artist_key WHERE s.language_from = ?",
            (song_language.UNSURE,)).fetchall():
        lines, _where = song_language.lines_of_song(db, key)
        words = song_language.words_of(lines, adverts or ())
        if len(words) >= 8:
            items.append({"id": key, "artist": name or key, "title": title,
                          "text": " ".join(song_language.spread(
                              words, WORDS_MOST))})
    return items


def artist_items(db, config_dir: Path) -> list[dict]:
    from . import library

    aliases = library.load_aliases(config_dir)
    _sure, maybe = library.typos(db, library.never_one(config_dir), aliases)
    names = dict(db.execute("SELECT key, name FROM artist"))
    asked = _asked(config_dir)
    return [{"id": f"{small}|{big}", "a": names.get(small, small),
             "b": names.get(big, big)}
            for small, big in sorted(maybe.items())
            if f"{small}|{big}" not in asked]


def _asked(config_dir: Path) -> list:
    """v1.0.351: the pairs of artists the model said no to."""
    try:
        found = json.loads((Path(config_dir) / ASKED).read_text(
            encoding="utf-8"))
        return found if isinstance(found, list) else []
    except (OSError, ValueError):
        return []


def subversion(root: Path) -> str:
    """v1.0.269: "C.16.<n>" - the way the model is asked now."""
    try:
        found = re.search(r"^MARKED = (\d+)", (Path(root) / "tools" /
                          "llm_host.py").read_text(encoding="utf-8"), re.M)
    except OSError:
        found = None
    return f"{CODE}.{found.group(1)}" if found else CODE


#: v1.0.321: beside the open words while a song has priority: the run on
#: the card ends after the file it is at.
PRIORITY_FILE = "_voorrang.json"


def priority_mark(context, hours: float) -> None:
    """v1.0.321: :data:`PRIORITY_FILE` for ``hours`` (0: gone)."""
    path = Path(open_task(context)["folder"]) / PRIORITY_FILE
    try:
        if hours <= 0:
            path.unlink(missing_ok=True)
            return
        spare = path.with_suffix(".tmp")
        spare.write_text(json.dumps({"until": time.time() + hours * 3600}),
                         encoding="utf-8")
        spare.replace(path)
    except OSError:
        pass                    # K.16 then waits for the run to end


def card_asked(context, now: float | None = None) -> bool:
    """v1.0.335: another asked for the card (:func:`priority_mark`)."""
    path = Path(open_task(context)["folder"]) / PRIORITY_FILE
    try:
        until = json.loads(path.read_text(encoding="utf-8")).get("until")
        return float(until or 0) > (time.time() if now is None else now)
    except (OSError, ValueError, AttributeError, TypeError):
        return False


#: v1.0.317: how long every other round waits for a song; v1.0.320: said
#: again while the one that asks runs, so that a program that falls over
#: holds the helpers up for twenty minutes, not hours.
KEPT_H = 1.0 / 3.0
KEPT_AGAIN_S = 180.0


class Kept:
    """Something said again every :data:`KEPT_AGAIN_S` while it holds,
    and taken back at the end (``say(hours)``, 0: over)."""

    def __init__(self, say) -> None:
        self.say, self.over = say, threading.Event()
        self.thread = threading.Thread(target=self._again, daemon=True,
                                       name="kept_said")

    def _again(self) -> None:
        while not self.over.wait(KEPT_AGAIN_S):
            try:
                self.say(KEPT_H)
            except OSError:
                pass

    def __enter__(self):
        self.say(KEPT_H)
        self.thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.over.set()
        self.thread.join(timeout=10.0)
        self.say(0)


def open_task(context) -> dict:
    """Where the open words are: on the share, and (v1.0.253) as the
    computer of the storage has them, for when that one runs the model."""
    from . import open_words, storage_host, video_trial

    folder = str(open_words.home(Path(video_trial.videos_folder(
        context)).parent))
    task = {"folder": folder, "most": OPEN_MOST, "priority": PRIORITY_FILE}
    found = storage_host.settings(Path(context.paths.config_dir))
    if found:
        task.update(local=storage_host.to_local(folder, found["share"],
                                                found["local"]),
                    storage_host=str(found.get("host") or ""))
    return task


def apply(db, config_dir: Path, result: dict, items: dict) -> dict:
    """What came back, carried out. The counts."""
    from . import library, song_language

    counts = {"titles": 0, "languages": 0, "artists": 0, "artists_no": 0}
    now = time.time()
    titles = load_titles(config_dir)
    given = {item["id"]: item for item in items.get("titles") or []}
    with db:
        for key, answer in (result.get("titles_answers") or {}).items():
            item = given.get(key)
            if not item:
                continue
            clean = clean_title(item["given"], answer, item["artist"])
            titles[key] = clean or item["given"]    # asked: not again
            if not clean or not db.execute("SELECT 1 FROM song WHERE key=?",
                                           (key,)).fetchone():
                continue
            artist_key = key.partition(" - ")[0]
            new = f"{artist_key} - {library.norm(clean)}"
            if new != key:
                library._move_song(db, key, new, artist_key,
                                   item["artist"], clean, now)
            else:
                db.execute("UPDATE song SET title=? WHERE key=?",
                           (clean, key))
            counts["titles"] += 1
        for key, code in (result.get("language_answers") or {}).items():
            # v1.0.351: a language there is, or none (asked again when the
            # song's files change)
            code = song_language.code_of(code)
            done = db.execute(
                "UPDATE song SET language=?, language_from=? WHERE "
                "key=? AND (language IS NULL OR language='')",
                (code, "llm" if code else song_language.NOT_TOLD,
                 key)).rowcount
            counts["languages"] += done if code else 0
    if result.get("titles_answers"):
        _save_titles(config_dir, titles)
    pairs = {item["id"]: item for item in items.get("artists") or []}
    lines, no = [], []
    for key, reply in (result.get("artists_answers") or {}).items():
        item = pairs.get(key)
        if not item:
            continue
        if str(reply).strip().lower().startswith(("yes", "ja")):
            lines.append(f"ja | {item['a']} = {item['b']}")
            counts["artists"] += 1
        else:
            counts["artists_no"] += 1
            no.append(key)
    if no:
        (Path(config_dir) / ASKED).write_text(json.dumps(sorted(
            set(_asked(config_dir)) | set(no)), ensure_ascii=False),
            encoding="utf-8")
    if lines:
        path = Path(config_dir) / library.TYPOS_REVIEWED
        old = path.read_text(encoding="utf-8-sig") if path.exists() else ""
        path.write_text((old.rstrip("\n") + "\n" if old else "") +
                        f"# {t('c16_by_model')} {time.strftime('%Y-%m-%d')}"
                        "\n" + "\n".join(lines) + "\n", encoding="utf-8")
        library._ALIASES.clear()
        library.rekey(db, library.load_aliases(config_dir))
    return counts


#: v1.0.313 (K.16: a song with priority goes before everything): the
#: list of such songs, and how long C.16 leaves the card to them at most.
PRIORITY_LIST = "voorrang.txt"
PRIORITY_WAIT_S = 3 * 3600.0


def priority_waits(config_dir: Path) -> bool:
    """A song with priority waits in ``config\\voorrang.txt``."""
    try:
        text = (Path(config_dir) / PRIORITY_LIST).read_text(
            encoding="utf-8-sig")
    except OSError:
        return False
    return any(line.strip() and not line.lstrip().startswith("#")
               for line in text.splitlines())


def task_before(queue) -> tuple | None:
    """``(model, groups, items)`` of a task of before a restart that is
    being done; one that only waits (with the code of before) is taken
    back and asked anew."""
    from . import llm_trial

    job = llm_trial.open_job(queue, CODE)
    if not job:
        return None
    if (queue.jobs / f"{job.get('id')}.json").exists():
        try:
            (queue.jobs / f"{job['id']}.json").unlink()
        except OSError:                 # taken meanwhile: its answer comes
            pass
        else:
            return None
    data = ((job.get("payload") or {}).get("args") or {}).get("data") or {}
    rounds = data.get("rounds") or {}
    if not data.get("model"):
        return None
    return (str(data["model"]),
            list((rounds.get("open_words") or {}).get("groups") or []),
            {key: list(rounds.get(key) or [])
             for key in ("titles", "language", "artists")})


def card_held(config_dir: Path) -> bool:
    from . import test_hold

    return CARD_HOLD in test_hold.held(config_dir)


def run(context, report, cancelled) -> str:
    from . import download_route, library, llm_trial, song_db, \
        song_language, test_board

    config_dir = Path(context.paths.config_dir)
    if card_held(config_dir):
        return t("c16_card_held")
    began = time.monotonic()
    while (priority_waits(config_dir) or card_asked(context)) and \
            not cancelled() and \
            time.monotonic() - began < PRIORITY_WAIT_S:
        test_board.running(CODE, phase=t("c16_priority_waits"))
        time.sleep(30)
    db = library.connect(song_db.path_of(config_dir))
    try:
        items = {"titles": title_items(db, load_titles(config_dir)),
                 "language": language_items(
                     db, song_language.kept_adverts(config_dir)),
                 "artists": artist_items(db, config_dir)}
    finally:
        db.close()
    from . import work_queue as _queue

    queue = _queue.queue_for(context).ensure()
    model, groups = next_run(config_dir)
    # v1.0.331 (25 December: after a restart the answer of 35B was counted
    # as one of 9B): a task still out says itself what was asked
    before = task_before(queue)
    if before:
        model, groups, items = before
    elif model == "q35-35b":
        # the small questions are for the small models; 35B's hours go to
        # the words only it answers (v1.0.351: unless no small model comes)
        items = {key: found[:SMALL_MOST] if len(groups) > 1 else []
                 for key, found in items.items()}
    # v1.0.308: a real number of words (about two hours), the model and
    # what is still open, for the helper's window
    most = run_words(config_dir, model)
    rounds = dict(items, open_words=dict(
        open_task(context), groups=groups, seconds=SAFETY_S, most=most,
        whole=True,
        label=run_label(model, groups), left=left_of(config_dir, groups)))
    expect, ahead = estimate(config_dir)
    expect = min(expect or RUN_S, RUN_S) if expect else RUN_S
    if model == "q35-35b":
        host = llm_trial.chosen.get("host") or llm_trial.choose_host(queue)
        if host:
            if not before:
                _tasks_first(queue, host, cancelled)
            queue.alone(host, ALONE_H)
    logger.info(t("log_c16_run_model"), model, ", ".join(groups))
    _quiet(keep_card_host, context)
    try:
        answer = llm_trial.send(
            context, cancelled, CODE, {"model": model, "rounds": rounds},
            subversion(Path(context.paths.root)) + ": " +
            run_label(model, groups) + " - " +
            t("c16_running").format(host=t("llm_a_card"),
                                    titles=len(items["titles"]),
                                    languages=len(items["language"]),
                                    artists=len(items["artists"])) + ahead,
            expect_s=expect)
    finally:
        if model == "q35-35b":
            queue.alone("")
    if isinstance(answer, str) or not answer:
        # v1.0.293 (17 December: "Pav nam het script niet aan" at 02:08 -
        # Pav had C.19's rounds - and C.16 stood still for nine hours,
        # while it must go on): not done, so in line again
        text = answer.replace("E.18", CODE) if isinstance(answer, str) \
            else t("e17_not_taken").format(host=llm_trial.chosen["host"])
        if not cancelled():
            from . import portions, work_queue

            portions.again(work_queue.queue_for(context).ensure().root, CODE)
        return text
    found = download_route._result(answer) or {}
    # v1.0.331 (25 December: 35B was stopped after three hours, its answer
    # was empty and stood as "0 words, 0 files left"): no answer is an error
    result = found.get("result") or {"error": t("c16_no_answer").format(
        why=str(found.get("said") or "").strip()[-200:] or "-")}
    seconds = float((answer.get("result") or {}).get("seconds") or 0)
    after_run(config_dir, model, groups, result, seconds=seconds, most=most)
    if result.get("moved"):
        logger.info(t("log_c16_made_room"), ", ".join(result["moved"]))
    if result.get("model_at"):
        logger.info(t("log_c16_model_at"), model, result["model_at"],
                    result.get("start_s"), result.get("open_words"),
                    round(seconds / 60))
    if result.get("damaged"):
        logger.warning(t("log_c16_damaged"), ", ".join(result["damaged"]))
    if result.get("open_garbled"):
        logger.warning(t("log_c16_garbled"), result["open_garbled"],
                       result.get("open_words"), result.get("model_again"))
    if result.get("error"):
        # v1.0.302: C.16 goes on (another model next time)
        if not cancelled():
            from . import portions

            portions.again(queue.root, CODE)
        return t("e18_failed").format(why=result.get("error")).replace(
            "E.18", CODE)
    db = library.connect(song_db.path_of(config_dir))
    try:
        counts = apply(db, config_dir, result, items)
    finally:
        db.close()
    # v1.0.260: the answers taken at once (or at the next start)
    from . import cdg_watch

    cdg_watch.ask_settle(config_dir, CODE)
    keep_speed(config_dir, seconds,
               int(result.get("open_files") or 0),
               int(result.get("open_left") or 0), model=model,
               groups=groups, words=int(result.get("open_words") or 0))
    # v1.0.244 (the owner, 8 December: for now it goes on on Pav until all
    # that is open is done): while open words are left, Pav stays kept and
    # C.16 goes in line again
    # v1.0.302: a run answers some groups only - C.16 goes on while any
    # group has words (the turn tries each in time)
    goes_on = result.get("priority") or result.get("model_gone") or \
        result.get("open_left") or result.get("open_error") or \
        (not nothing_now(config_dir) if groups
         else still_open(context, result))
    if not goes_on:
        rest(config_dir)
    elif not cancelled():
        from . import portions, work_queue

        queue = work_queue.queue_for(context).ensure()
        llm_trial._hold(queue, llm_trial.KEEP_H, CODE)
        portions.again(queue.root, CODE)
    text = t("c16_done").format(
        titles=counts["titles"], asked=len(items["titles"]),
        languages=counts["languages"], doubt=len(items["language"]),
        artists=counts["artists"], artists_no=counts["artists_no"],
        files=result.get("open_files", 0),
        words=result.get("open_words", 0),
        chosen=result.get("open_chosen", 0),
        left=result.get("open_left", 0))
    logger.info(t("log_c16_done"), text)
    return text


#: v1.0.302 (the owner, 18 December: the Qwen combination, in batches so
#: a model is not loaded on the card again and again; runs of two hours
#: on Pav, 9B : 35B = 4 : 1; 35B only with
#: nothing beside it): the runs on the card, in turn - the model and the
#: groups of words it answers (E.29: no lyrics 35B, read = lyrics 9B, they
#: differ 7B - those go to the processors, C.16C).
PLAN = [("q35-9b", ["same"])] * 4 + [("q35-35b", ["none"])]
#: When a run's groups had nothing left, or 35B could not run: instead.
FALLBACK = {"q35-9b": ("7b", ["differ"]), "q35-35b": ("q35-9b", ["none"])}
RUN_S = 2 * 3600
#: v1.0.308: a run stops at its number of words (about :data:`RUN_S` of
#: work); this only against a run that hangs.
#: v1.0.331: counted from the begin of the script and shorter than what a
#: script gets (three hours) - else it is stopped before it can say what
#: it did.
SAFETY_S = 2.75 * 3600
#: v1.0.308: the words of a model's first run (no pace known yet).
DEFAULT_WORDS = 2000
LEAST_WORDS = 100
#: A group that had nothing left is tried again after this long.
EMPTY_AGAIN_S = 6 * 3600
#: 35B on Pav: the computer does nothing else meanwhile (hours).
ALONE_H = 3.0
CYCLE = "c16_cycle.json"
#: v1.0.306 (the owner, 22 December: more 35B while 9B has little to
#: do, let 9B's words collect first): a 9B run that ran out of
#: words early (under this share of :data:`RUN_S`) lets its group collect
#: for :data:`COLLECT_S`; meanwhile the card runs 35B.
SHORT_SHARE = 0.75
COLLECT_S = 6 * 3600
#: v1.0.351: a 9B run of fewer than :data:`LEAST_WORDS` words: 35B asks
#: that group's words too for a day (its model is there already).
ALONG_S = 24 * 3600
#: Titles, languages and artists that go along with 35B then, of each.
SMALL_MOST = 200
#: So many runs in a row without words of a model: it rests.
GONE_MOST = 2


def _cycle(config_dir: Path) -> dict:
    import json

    try:
        found = json.loads((Path(config_dir) / CYCLE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        found = {}
    return found if isinstance(found, dict) else {}


def _save_cycle(config_dir: Path, state: dict) -> None:
    import json

    try:
        (Path(config_dir) / CYCLE).write_text(json.dumps(state),
                                              encoding="utf-8")
    except OSError:
        pass


def _blocked(state: dict, model: str, groups, now: float) -> bool:
    """Had these groups nothing left lately, or could the model not run?"""
    empty = state.get("empty") or {}
    return any(now - float(empty.get(g) or 0) < EMPTY_AGAIN_S
               for g in groups) or \
        now - float(state.get("no_" + model.rpartition("-")[2]) or 0) < \
        EMPTY_AGAIN_S


def next_run(config_dir: Path, now: float | None = None) -> tuple:
    """``(model, groups)`` of the next run on the card."""
    now = time.time() if now is None else now
    state = _cycle(config_dir)
    model, groups = PLAN[int(state.get("n") or 0) % len(PLAN)]
    collecting = state.get("collect") or {}
    # v1.0.351: too few words to load a model for go along with 35B
    along = [g for g, moment in (state.get("along") or {}).items()
             if now - float(moment or 0) < ALONG_S]
    if model == "q35-9b" and any(
            now - float(collecting.get(g) or 0) < COLLECT_S or g in along or
            _blocked(state, model, groups, now) for g in groups):
        model, groups = PLAN[-1]
    tried = set()
    while (model, tuple(groups)) not in tried and \
            _blocked(state, model, groups, now):
        tried.add((model, tuple(groups)))
        if model not in FALLBACK:
            break
        model, groups = FALLBACK[model]
    if model == "q35-35b":
        groups = list(groups) + [g for g in along if g not in groups]
    return model, list(groups)


def nothing_now(config_dir: Path, now: float | None = None) -> bool:
    """v1.0.351 (the owner, 29 December: C.16 begins on Pav for a few
    words; then Pav had better do something else): all that is left is too
    little to load a model for."""
    now = time.time() if now is None else now
    model, groups = next_run(config_dir, now)
    return _blocked(_cycle(config_dir), model, groups, now)


def rest(config_dir: Path, now: float | None = None) -> None:
    state = _cycle(config_dir)
    state["rest"] = time.time() if now is None else now
    _save_cycle(config_dir, state)
    logger.info(t("log_c16_rest"), LEAST_WORDS, round(EMPTY_AGAIN_S / 3600))


def rested(config_dir: Path, now: float | None = None) -> bool:
    """Is C.16's rest over? (Said once.)"""
    now = time.time() if now is None else now
    state = _cycle(config_dir)
    if not state.get("rest") or now - float(state["rest"]) < EMPTY_AGAIN_S:
        return False
    del state["rest"]
    _save_cycle(config_dir, state)
    return True


#: v1.0.355 (29 December: with 35B in its memory Pav took 27 minutes for a
#: list of three, and K.1, M.18 and E.17 waited behind it): the small tasks
#: of that computer first, at most this long.
TASKS_FIRST_S = 45 * 60.0


def _tasks_first(queue, host: str, cancelled, pause=time.sleep) -> None:
    from . import test_board, work_queue

    until = time.monotonic() + TASKS_FIRST_S
    while not cancelled() and time.monotonic() < until and \
            work_queue.own_tasks_of(queue, host):
        test_board.running(CODE, phase=t("c16_tasks_first").format(
            host=host))
        pause(20)


def after_run(config_dir: Path, model: str, groups: list, result: dict,
              now: float | None = None,
              seconds: float | None = None,
              most: int | None = None) -> None:
    """The turn moves on; groups with nothing left, and 35B that could
    not run, are noted; v1.0.306: a 9B run that ended early lets its
    groups collect (``seconds``: how long it ran)."""
    now = time.time() if now is None else now
    state = _cycle(config_dir)
    state["n"] = int(state.get("n") or 0) + 1
    collecting = dict(state.get("collect") or {})
    # v1.0.308: a run ends at its number of words (``most``) - it ran
    # out when it asked fewer; before, by its time
    short = int(result.get("open_words") or 0) < SHORT_SHARE * most \
        if most else seconds is not None and seconds < SHORT_SHARE * RUN_S
    # v1.0.321: ended for a song of priority - no sign of few words
    words = int(result.get("open_words") or 0)
    few = most is not None and words < LEAST_WORDS and \
        not int(result.get("open_left") or 0)
    if result.get("model_gone") and few or result.get("error"):
        # v1.0.351 (28 December: a damaged model gave no words, its turn
        # stayed and 35B stood still for 15 hours): twice, and another
        # model goes on
        state["gone"] = int(state.get("gone") or 0) + 1
        if state["gone"] >= GONE_MOST:
            state["no_" + model.rpartition("-")[2]] = now
            state["gone"] = 0
    else:
        state["gone"] = 0
    if result.get("too_slow"):
        state["no_35b" if model == "q35-35b" else "slow"] = now
        _save_cycle(config_dir, state)
        return
    if result.get("priority") or result.get("model_gone"):
        state["n"] -= 1
        _save_cycle(config_dir, state)
        return
    if model == "q35-9b" and short and not result.get("error"):
        for group in groups:
            collecting[group] = now
        if few:
            state["along"] = dict(state.get("along") or {},
                                  **{group: now for group in groups})
    state["collect"] = {group: moment for group, moment in
                        collecting.items() if now - moment < COLLECT_S}
    empty = dict(state.get("empty") or {})
    none = not words
    if result.get("error") or (none and model == "q35-35b" and
                               (most is None or result.get("open_left"))):
        # v1.0.329 (25 December: 35B did 0 words in three hours - its
        # disk was too slow - and the group counted as empty for six): a
        # large model without a word was too slow, the next one goes on
        if model == "q35-35b":
            state["no_35b"] = now
    elif (none or few and model != "q35-9b") and \
            not result.get("open_error") and \
            not int(result.get("open_left") or 0):
        for group in groups:
            empty[group] = now
    else:
        for group in groups:
            empty.pop(group, None)
    state["empty"] = empty
    _save_cycle(config_dir, state)


def still_open(context, result: dict) -> int:
    """v1.0.290 (the owner, 15 December: C.16 stopped by itself at 21:49
    - "0 asked in 0 files, 0 open" - while it must go on for now; the
    storage's USB drives drop out now and then and a listing came back
    empty): when a round says nothing is left, the program counts itself
    the open files without an answer of the model; more than none (or the
    folder not to be read): C.16 goes on."""
    from . import open_words

    if result.get("open_left") or result.get("open_error"):
        return 1
    folder = Path(open_task(context)["folder"])
    try:
        opened = {path.name for path in (folder / open_words.OPEN).glob(
            "*.json")}
        answered = {path.name for path in
                    (folder / open_words.LLM_ANSWERS).glob("*.json")}
    except OSError:
        return 1
    if not opened:
        # an empty folder is the storage away, not the work done
        return 0 if (folder / open_words.OPEN).is_dir() else 1
    return len(opened - answered)


#: v1.0.257: what the last rounds took (``config``), for the time left.
SPEED_FILE = "c16_rounds.json"
SPEED_KEEP = 10


def keep_speed(config_dir: Path, seconds: float, files: int,
               left: int, model: str = "", groups=(),
               words: int = 0) -> None:
    """A round that came back: how long it took, how many files with open
    words it did and how many are left; v1.0.308: the model, its groups
    and how many words it asked."""
    path = Path(config_dir) / SPEED_FILE
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rows = []
    if not isinstance(rows, list):
        rows = []
    row = {"at": time.time(), "s": round(float(seconds)),
           "files": int(files), "left": int(left)}
    if model:
        row.update(model=model, groups=list(groups), words=int(words))
    rows.append(row)
    try:
        path.write_text(json.dumps(rows[-SPEED_KEEP:]), encoding="utf-8")
    except OSError:
        pass


def _rows(config_dir: Path) -> list[dict]:
    try:
        rows = json.loads((Path(config_dir) / SPEED_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [row for row in rows if isinstance(row, dict)] \
        if isinstance(rows, list) else []


def run_words(config_dir: Path, model: str) -> int:
    """v1.0.308 (the owner, 22 December: a real number - what the model
    does in about two hours, a few more to finish whole files): the
    words of a run, at the pace of this model's last runs."""
    rows = [row for row in _rows(config_dir) if row.get("model") == model
            and int(row.get("words") or 0) > 0 and row.get("s", 0) > 600]
    if not rows:
        return DEFAULT_WORDS
    rows = rows[-5:]
    pace = sum(int(r["words"]) for r in rows) / sum(float(r["s"])
                                                     for r in rows)
    return max(LEAST_WORDS, int(round(pace * RUN_S, -1)))


def left_of(config_dir: Path, groups) -> int | None:
    """v1.0.308: the files still open for these groups, as the last run
    of them said (``None``: not known yet)."""
    for row in reversed(_rows(config_dir)):
        if row.get("groups") == list(groups):
            return int(row.get("left") or 0)
    return None


def run_label(model: str, groups) -> str:
    """v1.0.308: the model and its words, for the helper's window."""
    from .llm_combo import GROUP_TEXT
    from .llm_trial import SHORT

    names = ", ".join(t(GROUP_TEXT[group]).lower() for group in groups
                      if group in GROUP_TEXT)
    name = SHORT.get(model, model)
    return f"{name} ({names})" if names else name


def estimate(config_dir: Path, now: float | None = None
             ) -> tuple[float | None, str]:
    """``(seconds this round takes, text)``: the middle of the last
    rounds, and when all files with open words are done at that pace (v1.0.257, the
    owner: a time when the task is ready). ``(None, "")`` before the
    first round came back."""
    import statistics

    try:
        rows = json.loads((Path(config_dir) / SPEED_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return None, ""
    rows = [row for row in rows if isinstance(row, dict)
            and row.get("s", 0) > 60]
    if not rows:
        return None, ""
    now = time.time() if now is None else now
    seconds = float(statistics.median(row["s"] for row in rows[-5:]))
    text = t("c16_eta").format(end=time.strftime(
        "%H:%M", time.localtime(now + seconds)))
    files = [row.get("files", 0) for row in rows[-5:] if row.get("files")]
    left = int(rows[-1].get("left") or 0)
    if files and left:
        per = statistics.median(files)
        rounds = -(-left // max(1, int(per)))
        text += t("c16_eta_all").format(
            files=left, rounds=rounds, end=time.strftime(
                "%d-%m %H:%M", time.localtime(now + seconds * (rounds + 1))))
    return seconds, text


def keep_card_host(context) -> bool:
    """v1.0.293: while C.16 has open words (and is not held or all
    stopped), the computer with the card for it takes only C.16's
    rounds; its extra lanes go on with other work."""
    from . import llm_trial, test_board, test_hold, work_queue

    config_dir = Path(context.paths.config_dir)
    queue = work_queue.queue_for(context).ensure()
    kept = queue.reserved()
    # v1.0.300 (18 December: C.16 ended at 12:48 and Pav, kept for it,
    # did nothing for three hours): kept only while C.16 runs; a keep of
    # C.16 that runs no more is let go
    # v1.0.331 (25 December, 22:23: a run that said "0 left" - it was
    # stopped - let Pav go while C.16 ran; two listeners of 12 GB began
    # beside the language model and Pav stood still): it runs, so it is kept
    if CODE in test_hold.held(config_dir) or work_queue.stopping_all() \
            or not test_board.is_running(CODE):
        if kept and str(kept.get("code") or "") == CODE:
            llm_trial._hold(queue, 0, CODE)
            logger.info(t("log_c16_card_free"))
        return False
    if kept and str(kept.get("code") or "") not in ("", CODE):
        return False            # another test (E.18, E.23) has it now
    host = str((kept or {}).get("host") or llm_trial.chosen.get("host") or
               llm_trial.choose_host(queue) or "")
    if not host:
        return False
    llm_trial._hold(queue, llm_trial.KEEP_H, CODE, host)
    return True


def tell_refused(context) -> None:
    """v1.0.332: what the helpers would not do for lack of memory or disk,
    in the log."""
    from . import round_room, work_queue

    for host, cls, why in round_room.tell(
            work_queue.queue_for(context).root):
        logger.warning(t("log_helper_refused"), host, cls, why)


def due(config_dir: Path, queue_root: Path, now: float | None = None
        ) -> bool:
    """Put C.16 in line now (night, not yet today)? Then it is."""
    from . import portions

    now = time.time() if now is None else now
    moment = time.localtime(now)
    if not NIGHT_FROM <= moment.tm_hour < NIGHT_TO:
        return False
    today = time.strftime("%Y-%m-%d", moment)
    path = Path(config_dir) / NIGHT_STATE
    try:
        if json.loads(path.read_text(encoding="utf-8")).get("last") == today:
            return False
    except (OSError, ValueError, AttributeError):
        pass
    if not portions.again(queue_root, CODE):
        return False
    try:
        path.write_text(json.dumps({"last": today}), encoding="utf-8")
    except OSError:
        pass
    logger.info(t("log_c16_night"))
    return True


def _quiet(work, *args) -> None:
    try:
        work(*args)
    except Exception:  # noqa: BLE001 - a look, never the window
        logger.debug(t("log_c16_watch_failed"), exc_info=True)


def watch(window) -> None:
    """Every minute: is it time for the night's C.16?"""
    from PySide6.QtCore import QTimer

    from . import portions, work_queue

    context = window._context

    ticks = {"n": 0}

    def look() -> None:
        try:
            if not card_held(context.paths.config_dir):
                due(context.paths.config_dir,
                    work_queue.queue_for(context).root)
            if not card_held(context.paths.config_dir) and rested(context.paths.config_dir):
                portions.again(work_queue.queue_for(context).root, CODE)
        except Exception:  # noqa: BLE001 - a look, never the window
            logger.exception(t("log_c16_watch_failed"))
        # v1.0.268: the batches on the processor, every few minutes
        ticks["n"] += 1
        if ticks["n"] % 5 == 0:
            from . import llm_cpu

            # v1.0.292: C.16 on the processors first, then a better
            # karaoke version on the computers left free
            def both() -> None:
                from . import karaoke_better

                # v1.0.293: the card's computer kept for C.16 while it
                # has open words (C.19's rounds on Pav's card kept C.16
                # out for nine hours)
                _quiet(keep_card_host, context)
                _quiet(tell_refused, context)
                _quiet(llm_cpu.feed, context)
                _quiet(karaoke_better.feed, context)

            threading.Thread(target=both, daemon=True,
                             name="llm-cpu-feed").start()

    timer = QTimer(window)
    timer.timeout.connect(look)
    timer.start(60_000)
    window._c16_timer = timer
