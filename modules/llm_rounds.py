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
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.16"
TITLES = "titles_cleaned.json"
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


def language_items(db) -> list[dict]:
    from . import song_language

    items = []
    for key, title, name in db.execute(
            "SELECT s.key, s.title, a.name FROM song s LEFT JOIN artist a ON "
            "a.key = s.artist_key WHERE s.language_from = ?",
            (song_language.UNSURE,)).fetchall():
        text, _where = song_language._text_of_song(db, key)
        words = _WORD.findall(text)
        if len(words) >= 8:
            items.append({"id": key, "artist": name or key, "title": title,
                          "text": " ".join(words[:40])})
    return items


def artist_items(db, config_dir: Path) -> list[dict]:
    from . import library

    aliases = library.load_aliases(config_dir)
    _sure, maybe = library.typos(db, library.never_one(config_dir), aliases)
    names = dict(db.execute("SELECT key, name FROM artist"))
    return [{"id": f"{small}|{big}", "a": names.get(small, small),
             "b": names.get(big, big)} for small, big in sorted(maybe.items())]


def open_task(context) -> dict:
    """Where the open words are: on the share, and (v1.0.253) as the
    computer of the storage has them, for when that one runs the model."""
    from . import open_words, storage_host, video_trial

    folder = str(open_words.home(Path(video_trial.videos_folder(
        context)).parent))
    task = {"folder": folder, "most": OPEN_MOST}
    found = storage_host.settings(Path(context.paths.config_dir))
    if found:
        task.update(local=storage_host.to_local(folder, found["share"],
                                                found["local"]),
                    storage_host=str(found.get("host") or ""))
    return task


def apply(db, config_dir: Path, result: dict, items: dict) -> dict:
    """What came back, carried out. The counts."""
    from . import library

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
            code = re.sub(r"[^a-z]", "", str(code).lower())[:2]
            if len(code) == 2:
                counts["languages"] += db.execute(
                    "UPDATE song SET language=?, language_from='llm' WHERE "
                    "key=? AND (language IS NULL OR language='')",
                    (code, key)).rowcount
    if result.get("titles_answers"):
        _save_titles(config_dir, titles)
    pairs = {item["id"]: item for item in items.get("artists") or []}
    lines = []
    for key, reply in (result.get("artists_answers") or {}).items():
        item = pairs.get(key)
        if not item:
            continue
        if str(reply).strip().lower().startswith(("yes", "ja")):
            lines.append(f"ja | {item['a']} = {item['b']}")
            counts["artists"] += 1
        else:
            counts["artists_no"] += 1
    if lines:
        path = Path(config_dir) / library.TYPOS_REVIEWED
        old = path.read_text(encoding="utf-8-sig") if path.exists() else ""
        path.write_text((old.rstrip("\n") + "\n" if old else "") +
                        f"# {t('c16_by_model')} {time.strftime('%Y-%m-%d')}"
                        "\n" + "\n".join(lines) + "\n", encoding="utf-8")
        library._ALIASES.clear()
        library.rekey(db, library.load_aliases(config_dir))
    return counts


def run(context, report, cancelled) -> str:
    from . import download_route, library, llm_trial, song_db

    config_dir = Path(context.paths.config_dir)
    db = library.connect(song_db.path_of(config_dir))
    try:
        items = {"titles": title_items(db, load_titles(config_dir)),
                 "language": language_items(db),
                 "artists": artist_items(db, config_dir)}
    finally:
        db.close()
    rounds = dict(items, open_words=open_task(context))
    expect, ahead = estimate(config_dir)
    began = time.time()
    answer = llm_trial.send(
        context, cancelled, CODE, {"model": llm_trial.MODEL,
                                   "rounds": rounds},
        t("c16_running").format(host=t("llm_a_card"),
                                titles=len(items["titles"]),
                                languages=len(items["language"]),
                                artists=len(items["artists"])) + ahead,
        expect_s=expect)
    if isinstance(answer, str):
        return answer.replace("E.18", CODE)
    found = (download_route._result(answer) if answer else {}) or {}
    result = found.get("result") or {}
    if not answer:
        return t("e17_not_taken").format(host=llm_trial.chosen["host"])
    if result.get("error"):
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
    keep_speed(config_dir, time.time() - began,
               int(result.get("open_files") or 0),
               int(result.get("open_left") or 0))
    # v1.0.244 (the owner, 8 December: for now it goes on on Pav until all
    # that is open is done): while open words are left, Pav stays kept and
    # C.16 goes in line again
    if result.get("open_left") and not cancelled():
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


#: v1.0.257: what the last rounds took (``config``), for the time left.
SPEED_FILE = "c16_rounds.json"
SPEED_KEEP = 10


def keep_speed(config_dir: Path, seconds: float, files: int,
               left: int) -> None:
    """A round that came back: how long it took, how many files with open
    words it did and how many are left."""
    path = Path(config_dir) / SPEED_FILE
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        rows = []
    if not isinstance(rows, list):
        rows = []
    rows.append({"at": time.time(), "s": round(float(seconds)),
                 "files": int(files), "left": int(left)})
    try:
        path.write_text(json.dumps(rows[-SPEED_KEEP:]), encoding="utf-8")
    except OSError:
        pass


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


def watch(window) -> None:
    """Every minute: is it time for the night's C.16?"""
    from PySide6.QtCore import QTimer

    from . import work_queue

    context = window._context

    def look() -> None:
        try:
            due(context.paths.config_dir,
                work_queue.queue_for(context).root)
        except Exception:  # noqa: BLE001 - a look, never the window
            logger.exception(t("log_c16_watch_failed"))

    timer = QTimer(window)
    timer.timeout.connect(look)
    timer.start(60_000)
    window._c16_timer = timer
