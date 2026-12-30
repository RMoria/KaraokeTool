"""v1.0.350: C.22 - the words still open read by the own reader and
OpenOCR 2.

Measured in E.34 (29 December, 5,451 words of fonts and videos the own
reader never saw): the program's own reader (E.35) and OpenOCR 2 read
95.7 % of the words alike, and 99.96 % of those are right - they err in
other places. So every word still open on a disc or in a video is cut out
once more and read by both. Alike, a real word, and not against the
lyrics: proven. Else what they read is offered beside the rest
(``more`` in the open files), and one reviewer who says the same is enough.

A line of a video is cut where its gaps are widest, and now and then that
is wrong: both read the word beside it then. So the whole line is read, and a word counts
only when its neighbours are what they are known to be (:func:`in_place`).

With every song some words go along of which the reviewers or the lyrics
gave the text already. Nothing is settled until the two are right on
:data:`GOOD` of :data:`GOOD_LEAST` such words (:func:`trusted`). Songs at
100 % are not read again; the songs with the fewest open words go first.
What was read is kept in the register (:data:`PLACE`); the round that
settles what waits takes it from there (:func:`settle`, :func:`more`).
"""
from __future__ import annotations

import json
import logging
import re
import time
from collections import deque
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.22"
JOB_KIND = "two_readers"
PLACE = "two_readers"
#: One more: every open word is read anew.
RULES = 1
#: v1.0.351: one more, and the known words are counted anew.
COUNTED = 2
BY = "two_readers"
#: Right on this share of so many known words, and what they read counts.
GOOD, GOOD_LEAST = 0.99, 1000
#: Known words beside the open ones of a song.
KNOWN_EACH = 4
#: Open words of one song at most; a disc of which more than this share is
#: open is in a font nobody reads.
OPEN_MOST, OPEN_SHARE = 60, 0.5
#: So many of the other sure words of a line have to be read right.
PLACED = 0.7
#: Songs in one round, rounds out at once.
TOGETHER = {"cd": 12, "video": 4}
PORTION = {"cd": 90, "video": 30}
#: The next portion goes out when this few rounds are left, and so many of them
#: on end (then the tests that wait get their turn).
REFILL, PORTIONS = 100, 6
#: Songs handed to the settling round in one look.
MORE_MOST = 2000
STATE, LOOKED = "two_readers.json", "two_readers_looked.json"
#: The list of songs with open words is made once in so long (s).
LIST_KEPT_S = 86400.0
PLACES = {"cd": "karaokecd", "video": "karafun"}


def _plain(text) -> str:
    from . import open_words

    return open_words._plain(str(text or ""))


def _config() -> Path:
    from . import leading_lyrics

    return leading_lyrics._config()


def _read_json(path: Path) -> dict:
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


# -- what the two say ------------------------------------------------------------

def same_word(read: str, lyric: str) -> bool:
    """v1.0.351: the lyrics' word written another way on the screen: an
    apostrophe, "-in'", drawn out ("whe-e-ere"), or a typing error of its
    maker (no word, and close to the lyrics')."""
    from .text_check import close_word, spelled_alike
    from .whole_words import known

    word, wanted = _plain(read), _plain(lyric)
    if not word or not wanted:
        return False
    short = [re.sub(r"(.)\1+", r"\1", re.sub(r"[^\w]", "", one))
             for one in (word, wanted)]
    return word == wanted or short[0] == short[1] or \
        spelled_alike(read, lyric) or \
        not known(word) and close_word(word, wanted)


def said(text: str, lyric: str, one: str, other: str) -> str:
    """The word when both read it alike, it is a real one and the lyrics
    say no other; ``""`` else. v1.0.351 (the owner: then the lyrics are
    the truth, wrong or not; only at a clear typing error in them what was
    read wins): written another way, it is the lyrics' word."""
    from .text_check import close_word, spelled_alike
    from .whole_words import known

    word = _plain(one)
    if not word or word != _plain(other):
        return ""
    if "'" in other and "'" not in one:
        one = other
    if lyric and word != _plain(lyric):
        if known(word) and not known(lyric) and close_word(word, lyric) \
                and not spelled_alike(word, lyric):
            return one.strip()
        if same_word(one, lyric):
            return lyric.strip()
    if word == _plain(text) and "?" not in text:
        return text
    if lyric:
        return one.strip() if word == _plain(lyric) else ""
    return one.strip() if known(word) else ""


def trusted() -> bool:
    """Were the two right often enough on the known words?"""
    state = _read_json(_config() / STATE)
    if state.get("counted") != COUNTED:
        return False
    alike = int(state.get("alike") or 0)
    return alike >= GOOD_LEAST and \
        int(state.get("right") or 0) >= GOOD * alike


def settle(name: str, lines, is_open, ids: list[list[str]]) -> int:
    """The open words of a reading the two have alike; how many. What they
    read otherwise goes along with the word (``readers``). ``ids``: those
    of the words of every line."""
    from . import song_store

    lines = [(line["words"], its) for line, its in zip(lines or [], ids)
             if line.get("words")]
    if not any(is_open(word) for words, _ids in lines for word in words) \
            or not trusted():
        return 0
    found = (song_store.get(PLACE, name) or {}).get("words") or {}
    done = 0
    for words, its in lines if found else ():
        for word, word_id in zip(words, its):
            pair = found.get(word_id)
            if not pair or not is_open(word):
                continue
            text = str(word.get("text") or "")
            new = said(text, str(word.get("differs") or
                                 word.get("short_of") or ""), *pair)
            if not new:
                word["readers"] = [one for one in pair if _plain(one)]
                continue
            if new != text:
                # (a disc in capitals only is kept in small letters, and a
                # "?" stands for a letter nobody knows)
                if "x0" in word:
                    new = new.rstrip("?")
                    new = new.lower() if len(new) > 1 and new.isupper() \
                        else new
                word["read"], word["text"] = text, new
            word.update(confirmed=BY, filled=BY)
            if "syllables" in word:
                word["syllables"] = [{"text": word["text"],
                                      "start": word.get("start"),
                                      "end": word.get("end")}]
            for key in ("differs", "short_of", "ocr_differs", "why",
                        "readers"):
                word.pop(key, None)
            done += 1
    return done


def more(kind: str, had=()) -> list[str]:
    """The songs (stems) read since the last look."""
    from . import song_store

    db = song_store.connect()
    if db is None or not trusted():
        return []
    path = _config() / LOOKED
    state = _read_json(path)
    rows = db.execute(
        "SELECT name, at FROM reading WHERE place = ? AND at > ? AND "
        "name LIKE ? ORDER BY at LIMIT ?",
        (PLACE, state.get(kind) or 0, "%.cdg" if kind == "cd" else "%.mp4",
         MORE_MOST)).fetchall()
    if not rows:
        return []
    state[kind] = rows[-1][1]
    try:
        path.write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        return []
    had = set(had)
    return [stem for stem in dict.fromkeys(Path(name).stem
                                           for name, _at in rows)
            if stem not in had]


# -- which words -------------------------------------------------------------------

def disc_words(data: dict) -> tuple[list[dict], list[dict]]:
    """``(open, known)`` words of a disc's reading."""
    from . import open_words
    from .cdg_glyphs import counts_as_read
    from .word_set import HARD

    lyrics = bool((data.get("compare") or {}).get("reference"))
    still, known, count = [], [], 0
    for line in (data.get("song") or {}).get("lines") or []:
        for word in line.get("words") or []:
            count += 1
            if "x0" not in word or line.get("start") is None:
                continue
            row = {"id": open_words.cd_word_id(line, word),
                   "start": round(float(line["start"]), 3),
                   "x0": int(word["x0"]), "x1": int(word["x1"])}
            if not (counts_as_read(word) and
                    (lyrics or open_words.proven(word))):
                still.append(row)
            else:
                _known(known, row, word, HARD)
    if len(still) > OPEN_SHARE * max(1, count):
        return [], []
    return still, known


def video_words(data: dict) -> tuple[list[dict], list[dict]]:
    """``(open, known)`` words of a video's finish."""
    from . import open_words, word_set

    still, known = [], []
    ids = open_words.video_ids(data.get("lines"))
    for number, line in enumerate(data.get("lines") or []):
        words, at = line.get("words") or [], word_set.white_at(line)
        if at is None:
            continue
        for index, word in enumerate(words):
            row = {"id": ids[number][index], "at": at,
                   "box": [int(value) for value in line["box"]],
                   "count": len(words), "index": index, "line": number,
                   "text": str(word.get("text") or ""),
                   "sure": bool(word.get("confirmed"))}
            if not word.get("confirmed"):
                still.append(row)
            else:
                _known(known, row, word, word_set.HARD)
    return still, known


def _known(known: list, row: dict, word: dict, hard) -> None:
    from .whole_words import known as known_word

    text = str(word.get("text") or "")
    by = str(word.get("confirmed") or "")
    # (some "known" words are wrong themselves: "coullld")
    if known_word(text) and " " not in text and "?" not in text and \
            (by in hard or by == "lyrics" and not word.get("filled")):
        known.append(dict(row, truth=text, hard=by in hard,
                          first=str(word.get("read") or "")))


def chosen(still: list, known: list) -> list[dict]:
    """The words of one song that go along: the open ones, and some known
    ones - what the reviewers chose first."""
    known = sorted(known, key=lambda row: (not row["hard"], row["id"]))
    return still[:OPEN_MOST] + known[:KNOWN_EACH]


def with_lines(data: dict, rows: list[dict]) -> list[dict]:
    """``rows`` of a video and the other words of their lines
    (``beside``)."""
    from . import open_words

    lines, had = data.get("lines") or [], {row["id"] for row in rows}
    ids = open_words.video_ids(lines)
    out = list(rows)
    for number in dict.fromkeys(row["line"] for row in rows):
        first = next(row for row in rows if row["line"] == number)
        for index, word in enumerate(lines[number]["words"]):
            word_id = ids[number][index]
            if word_id not in had:
                out.append({
                    "id": word_id, "at": first["at"], "box": first["box"],
                    "count": first["count"], "index": index, "line": number,
                    "text": str(word.get("text") or ""), "beside": True,
                    "sure": bool(word.get("confirmed"))})
    return out


def in_place(words: list[dict], found: dict) -> dict:
    """What was read of the words of a video that surely lie where they
    were cut: the sure words beside each are read as they are known, and
    most of the sure ones of its line."""
    lines: dict = {}
    for word in words:
        lines.setdefault(word["line"], {})[word["index"]] = word

    def fits(word: dict) -> bool:
        return _plain(word["text"]) in {
            _plain(one) for one in found.get(word["id"]) or ()}

    out = {}
    for line in lines.values():
        for index, word in line.items():
            if word.get("beside") or word["id"] not in found:
                continue
            sure = [other for at, other in line.items()
                    if at != index and other["sure"]]
            near = [line[at] for at in (index - 1, index + 1)
                    if at in line and line[at]["sure"]]
            right = sum(map(fits, sure))
            if word["count"] == 1 or right and all(map(fits, near)) and \
                    right >= PLACED * len(sure):
                out[word["id"]] = found[word["id"]]
    return out


def words_of(kind: str, name: str) -> list[dict]:
    from . import song_store

    data = song_store.get(PLACES[kind], name)
    if not isinstance(data, dict):
        return []
    still, known = (disc_words if kind == "cd" else video_words)(data)
    if not still:
        return []
    rows = chosen(still, known)
    return rows if kind == "cd" else with_lines(data, rows)


def songs(context, cancelled) -> list[tuple[int, str, str]]:
    """``[(open words, kind, name)]``, the fewest first; made once a day."""
    from . import song_store, test_board

    path = _config() / "two_readers_songs.json"
    kept = _read_json(path)
    if kept.get("rules") == RULES and \
            time.time() - float(kept.get("at") or 0) < LIST_KEPT_S:
        return [tuple(row) for row in kept["songs"]]
    out = []
    names = [(kind, name) for kind, place in PLACES.items()
             for name in sorted(song_store.names(place))]
    for number, (kind, name) in enumerate(names):
        if cancelled():
            return []
        if not number % 500:
            test_board.running(CODE, done=number, total=len(names),
                               phase=t("c22_phase_look"))
        data = song_store.get(PLACES[kind], name)
        if isinstance(data, dict):
            still = (disc_words if kind == "cd" else video_words)(data)[0]
            if still:
                out.append((len(still), kind, name))
    out.sort()
    path.write_text(json.dumps({"rules": RULES, "at": time.time(),
                                "songs": out}, ensure_ascii=False),
                    encoding="utf-8")
    return out


# -- on a helper -------------------------------------------------------------------

def _model_here(source: Path, stamp: str) -> Path:
    """The own reader on this computer: copied once, the one of before
    away."""
    import os
    import shutil

    from . import local_copy

    if not local_copy.is_remote(source):
        return Path(source)
    folder = local_copy.base()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"own_parseq_{stamp}.onnx"
    if not target.is_file():
        spare = target.with_suffix(f".{os.getpid()}.tmp")
        shutil.copyfile(source, spare)
        spare.replace(target)
        for old in folder.glob("own_parseq_*.onnx"):
            if old != target:
                try:
                    old.unlink()
                except OSError:         # (another round reads with it)
                    continue
    return target


def run_round(job: dict, queue, stop) -> dict:
    """On a helper: the words of some songs cut out and read by both:
    ``{"songs": [{id: [own, other]} or None (the song is gone)]}``."""
    import io

    import numpy as np
    from PIL import Image

    from . import disk, round_say, temp_tidy, word_set
    from .local_copy import fetched

    payload = job["payload"]
    songs_read: list = []
    images, places = [], []
    failed = ""
    for number, item in enumerate(payload["items"]):
        if stop is not None and stop():
            return {"cancelled": True}
        songs_read.append({})
        round_say.tell("round_c22_cut", number=number + 1,
                       total=len(payload["items"]),
                       song=Path(item["name"]).stem, words=len(item["words"]))
        try:
            with fetched(queue.root, f"{job['id']}_{number}",
                         [item["path"]]) as (path,):
                cut = word_set.cut_disc(Path(path).read_bytes(),
                                        item["words"]) \
                    if item["kind"] == "cd" else \
                    word_set.cut_video(Path(path), item["words"])
        except FileNotFoundError:
            songs_read[-1] = None
            continue
        except Exception as exc:  # noqa: BLE001 - one song, not the rest
            failed = f"{type(exc).__name__}: {exc}"[:200]
            continue
        for word, picture in cut:
            with Image.open(io.BytesIO(picture)) as image:
                images.append(np.asarray(image.convert("RGB")))
            places.append((number, word["id"]))
    if not images:
        return {"failed": failed} if failed else {"songs": songs_read}
    try:
        own = word_set._here_reader("own", _model_here(
            Path(queue.root) / payload["model"], payload["stamp"]))
        round_say.tell("round_c22_own", words=len(images))
        mine = [own(image) for image in images]
        round_say.tell("round_c22_other", words=len(images))
        with temp_tidy.work_dir("kt_c22_") as work:
            other = word_set._open_reader("ar", images, Path(work))
    except disk.NotEnoughRoom as exc:           # another computer does it
        return {"failed": str(exc), "release": True, "no_room": True}
    except Exception as exc:  # noqa: BLE001 - said in the log
        return {"failed": f"{type(exc).__name__}: {exc}"[:300]}
    if len(other.get("texts") or ()) != len(images):
        return {"failed": str(other.get("failed") or "?")[:300]}
    for (number, word_id), one, two in zip(places, mine, other["texts"]):
        songs_read[number][word_id] = [str(one).strip(), str(two).strip()]
    return {"songs": [
        in_place(item["words"], found) if found and item["kind"] != "cd"
        else found for item, found in zip(payload["items"], songs_read)]}


# -- the test ----------------------------------------------------------------------

def tally(state: dict, words: list[dict], found: dict) -> None:
    """The known words of a song counted: how many the two read alike, and
    how many of those are right."""
    from .whole_words import known

    if state.get("counted") != COUNTED:
        state.clear()
        state["counted"] = COUNTED
    for word in words:
        pair = found.get(word["id"])
        if not pair or word.get("beside"):
            continue
        state["read"] = int(state.get("read") or 0) + 1
        if "truth" not in word:
            state["open"] = int(state.get("open") or 0) + 1
            continue
        state["known"] = int(state.get("known") or 0) + 1
        if not _plain(pair[0]) or _plain(pair[0]) != _plain(pair[1]):
            continue
        # v1.0.351: counted is what would be settled. No word is not; and
        # what the first reader read too stands on the screen, the lyrics
        # only have another word there
        right = same_word(pair[0], word["truth"])
        if not right and (not known(pair[0]) or
                          _plain(pair[0]) == _plain(word.get("first"))):
            state["aside"] = int(state.get("aside") or 0) + 1
            continue
        for key in ("alike", "hard_alike") if word["hard"] else ("alike",):
            state[key] = int(state.get(key) or 0) + 1
            wins = key.replace("alike", "right")
            state[wins] = int(state.get(wins) or 0) + right
        if not right:
            state["wrong"] = (state.get("wrong") or [])[-39:] + [
                [word["truth"], *pair]]


def report_text(state: dict, done: int, total: int) -> str:
    alike, hard = int(state.get("alike") or 0), \
        int(state.get("hard_alike") or 0)
    out = [f"# {t('c22_title')}", "", t("c22_report").format(
        done=done, total=total, open=int(state.get("open") or 0),
        known=int(state.get("known") or 0), alike=alike,
        right=f"{100 * int(state.get('right') or 0) / max(1, alike):.2f}",
        hard=hard, hard_right="{:.2f}".format(
            100 * int(state.get("hard_right") or 0) / max(1, hard))),
        "", t("c22_on") if trusted() else t("c22_off").format(
            share=round(100 * GOOD), least=GOOD_LEAST)]
    if state.get("wrong"):
        out += ["", t("c22_wrong"), "", "| | | |", "|---|---|---|"]
        out += [f"| {' | '.join(str(one) for one in row)} |"
                for row in state["wrong"]]
    return "\n".join(out) + "\n"


def run(context, report, cancelled) -> str:
    from . import __version__, library, song_db, song_store, test_board, \
        word_set, work_queue

    queue = work_queue.queue_for(context).ensure()
    model = word_set.place(queue) / word_set.OWN_MODEL
    if not model.is_file():
        return t("c22_no_model")
    version = work_queue.run_version(queue, CODE, __version__, False,
                                     kinds={JOB_KIND})
    todo = songs(context, cancelled)
    read_before = song_store.names(PLACE)
    waiting = {kind: deque(name for _count, its, name in todo if its == kind
                           and name not in read_before) for kind in PLACES}
    total = len(todo)
    left = [sum(map(len, waiting.values()))]
    out = [0]                           # rounds handed out, not back yet
    db = library.connect(song_db.path_of(context.paths.config_dir))
    try:
        paths = {str(name).lower(): path for name, path in db.execute(
            "SELECT name, path FROM file WHERE kind IN ('cdg', 'karafun', "
            "'video') AND status = 'present'")}
    finally:
        db.close()
    state_file = _config() / STATE
    state = _read_json(state_file)
    stamp = str(round(model.stat().st_mtime))

    def on_answer(answer: dict) -> None:
        found = (answer.get("result") or {}).get("songs")
        items = answer["job"]["payload"]["items"]
        left[0] -= len(items)
        out[0] -= 1
        test_board.running(CODE, done=total - left[0], total=total,
                           phase=t("c22_phase_read"))
        if found is None:
            logger.warning(t("log_c22_failed"), answer["job"]["label"],
                           (answer.get("result") or {}).get("failed"))
            return
        for item, words in zip(items, found):
            song_store.put(PLACE, item["name"], {
                "rules": RULES, "words": words or {}}, CODE)
            tally(state, item["words"], words or {})
        was = trusted()
        state_file.write_text(json.dumps(state, ensure_ascii=False),
                              encoding="utf-8")
        if trusted() and not was:
            logger.info(t("log_c22_on"), state["right"], state["alike"])

    def some() -> list:
        """The next portion of rounds."""
        jobs = []
        for kind, line in waiting.items():
            for _round in range(PORTION[kind]):
                items = []
                while line and len(items) < TOGETHER[kind]:
                    name = line.popleft()
                    path = paths.get(name.lower())
                    words = words_of(kind, name) if path else []
                    if not words:
                        left[0] -= 1
                        continue
                    items.append({"kind": kind, "name": name, "path": path,
                                  "words": words})
                if not items:
                    break
                jobs.append({
                    "id": work_queue.job_id(
                        f"{CODE}|{version}|{RULES}|{items[0]['name']}"),
                    "kind": JOB_KIND, "class": f"c22:{kind}",
                    "needs": ["ocr", "ocr3", "parseq"] +
                    (["ffmpeg"] if kind == "video" else []),
                    "label": f"{CODE} {items[0]['name']}"[:60],
                    "payload": {"items": items, "stamp": stamp,
                                "model": word_set.relative(queue, model),
                                "uses": ["own_parseq", "OpenOCR 2"] +
                                (["ffmpeg"] if kind == "video" else [])}})
        return jobs

    while any(waiting.values()) and not cancelled():
        jobs = some()
        if not jobs:
            continue
        out[0], given = len(jobs), [1]

        def feed(given=given) -> list | None:
            """v1.0.354 (the owner: MiniPC3 and BarWin10 with nothing to
            do): the next portion while this one still goes on - the last
            slow round of a portion held every computer up, and the slower
            ones were left out of its last hundred."""
            if given[0] >= PORTIONS or not any(waiting.values()):
                return None
            if out[0] > REFILL:
                return []
            given[0] += 1
            more_jobs = some()
            out[0] += len(more_jobs)
            return more_jobs

        work_queue.run_jobs(queue, jobs, version, {JOB_KIND: run_round},
                            on_answer, cancelled, test=CODE,
                            try_first=False, feed=feed,
                            feed_kinds=[JOB_KIND])
    text = report_text(state, total - left[0], total)
    target = Path(context.paths.root) / "nakijken" / "ocr" / "c22.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return text
