"""v1.0.337: E.33 - the songs heard, timed per line, word and syllable.

C.19 kept per word of a song when the first listener that heard it said it
came. Now every song heard gets its lines, words and syllables with their
times (:mod:`modules.song_timing`), from the listeners together and from
who timed the song before: USDB (per syllable) and LRCLIB (per word or
line).

C.19 does this for every song it hears (:func:`give`). E.33 lets the
helpers lay the lyrics on the voice with two forced aligners
(:func:`run_round`, 75 seconds a song on a processor) - they place the
words nobody heard -, does all songs anew, learns the lag of every listener from the songs somebody else
timed (``config/timing_lags.json``), says in
``nakijken/timing/e33.md`` how near the times lie, per level, and puts the
lines into the ``.timing.json`` of the songs already in ``carnaval_read``.
"""
from __future__ import annotations

import csv
import functools
import hashlib
import json
import logging
import statistics
import time
from pathlib import Path
from typing import Sequence

from . import song_timing
from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.33"
LAGS_FILE = "timing_lags.json"
#: One more when the way of timing changes: every song anew.
RULES = 1
#: A source of lines whose words lie on this share of ours says where our
#: lines begin.
LINES_FIT = 0.6
#: A lag is learned from at least so many words, in so many songs.
LAG_WORDS, LAG_SONGS = 200, 10
#: ... and only of songs of which so much lies on the other's times.
LAG_SHARE = 0.85
JOB_KIND = "timing_lay"
JOB_CLASS = "carn:lay"
#: A line is looked for this long before and after where its words are
#: expected.
BEFORE_S, AFTER_S = 1.0, 1.8
#: v1.0.338 (a medley of ten minutes held 9.8 GB): no line is looked for in
#: more than this; a longer one goes in pieces, first where it pauses.
WINDOW_S, PAUSE_S = 18.0, 2.5
#: The memory a computer needs for a song of which the voice is kept.
LAY_RAM = "ram10"
#: So many songs somebody timed per word are laid too, to measure by; the
#: others among them need no aligner.
MEASURED = 60
#: Tried so many times, and so many rounds put ready at a time.
TRIES, PORTION = 2, 40


def heard_of(data: dict) -> dict[str, list]:
    """``{listener: [[word, start, ...], ...]}`` of a song heard."""
    found = {"whisper": data.get("whisper"),
             "murmel": data.get("murmel_words"),
             **(data.get("others") or {})}
    return {name: rows for name, rows in found.items() if rows}


def lags(config_dir: Path) -> dict:
    """The lag of every listener: as learned, else as measured on 26
    December (:data:`modules.song_timing.LAGS`)."""
    try:
        found = json.loads((Path(config_dir) / LAGS_FILE).read_text(
            encoding="utf-8"))["lags"]
        return {**song_timing.LAGS, **{
            str(name): (float(pair[0]), float(pair[1]))
            for name, pair in found.items()}}
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return dict(song_timing.LAGS)


# -- who timed it before -------------------------------------------------

def _rows(lines) -> list[dict]:
    """``[{"start", "words": [(word, start, [start of each syllable])]}]``
    of the lines of a ``.timing.json`` or ``.usdb.json``."""
    out = []
    for line in lines or []:
        words = [(str(w["text"]), float(w["start"]),
                  [(str(s["text"]).strip(), float(s["start"]))
                   for s in w.get("syllables") or []
                   if s.get("text") and s.get("start") is not None])
                 for w in line.get("words") or []
                 if w.get("text") and w.get("start") is not None]
        if words:
            out.append({"start": words[0][1], "words": words})
    return out


def _of_file(path: Path) -> list[dict]:
    try:
        return _rows(json.loads(Path(path).read_text(
            encoding="utf-8")).get("lines"))
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def timed_before(mp3: Path) -> list[dict]:
    """``[{"name", "whole", "lines"}]``, the most exact first (``whole``:
    with a time per word)."""
    from . import synced_lyrics

    out = []
    # (the very recording: K.15 fetched the video USDB names)
    usdb = _of_file(Path(mp3).with_suffix(".usdb.json"))
    if usdb:
        out.append({"name": "usdb", "whole": True, "lines": usdb})
    artist, _, title = Path(mp3).stem.partition(" - ")
    synced = synced_lyrics.load(artist, title) if title else None
    if synced is not None:
        whole = synced.has_words
        lines = [{"start": line.start, "words":
                  [(word, start, []) for word, start in line.words]
                  if whole else [(word, None, []) for word in
                                 line.text.split()]}
                 for line in synced.lines if line.text.strip()]
        out.append({"name": "lrclib" if whole else "lrclib_lines",
                    "whole": whole, "lines": lines})
    return sorted(out, key=lambda item: not item["whole"])


@functools.lru_cache(maxsize=1024)
def _same_words(mine: tuple, theirs: tuple) -> tuple:
    """Per word of ours the number of theirs that is the same (kept: a
    song is looked at in every pass of E.33)."""
    from . import lyric_align
    from .carnaval_listen import WORD_CLOSE

    return tuple(
        None if to is None or not mine[at] or lyric_align.word_cost(
            mine[at], theirs[to]) > WORD_CLOSE else to
        for at, to in enumerate(lyric_align.align(list(mine), list(theirs))))


def on_ours(words: Sequence[str], lines: Sequence[dict]) -> tuple:
    """``(rows, firsts, pieces, share)``: the other's words, lines and
    syllables by the number of our word, and which share of ours has
    one."""
    mine = [song_timing.plain(word) for word in words]
    theirs = [(song_timing.plain(word), start, number, not n, parts)
              for number, line in enumerate(lines)
              for n, (word, start, parts) in enumerate(line["words"])]
    theirs = [item for item in theirs if item[0]]
    if not mine or not theirs:
        return [], [], {}, 0.0
    rows, firsts, pieces = [], [], {}
    for at, to in enumerate(_same_words(
            tuple(mine), tuple(item[0] for item in theirs))):
        if to is None:
            continue
        same, start, number, first, parts = theirs[to]
        rows.append((at, start))
        if len(parts) > 1 and same == mine[at]:
            pieces[at] = parts
        if first:
            firsts.append((at, lines[number]["start"]))
    return rows, firsts, pieces, len(rows) / len(mine)


def in_lines(words: Sequence[str], begins: Sequence[int]
             ) -> list[list[str]]:
    """The words in lines, from the numbers where they begin."""
    marks = sorted({0, *begins})
    return [list(words[a:b]) for a, b in
            zip(marks, marks[1:] + [len(words)])]


def divided(words: Sequence[str], starts: Sequence[float | None]
            ) -> list[list[str]]:
    from . import sure_words

    full = song_timing.filled(words, starts)
    if not full:
        return [list(words)]
    return [[str(item[0]) for item in line] for line in
            sure_words.lines_of([[word, start] for word, start in
                                 zip(words, full) if str(word).strip()])]


# -- one song ------------------------------------------------------------

def stamp(data: dict, learned: dict) -> str:
    """Changes when the words, what was heard or a lag did."""
    return f"{RULES}:" + hashlib.sha1(json.dumps(
        [data.get("scored"), sorted(aligned_of(data)), [row[0] for row in data.get("words") or []],
         sorted((name, [round(x, 2) for x in pair])
                for name, pair in learned.items())],
        ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def aligned_of(data: dict) -> dict[str, list]:
    """What the forced aligners gave each word - of these very words."""
    laid = data.get("laid") or {}
    words = [str(row[0]) for row in data.get("words") or []
             if str(row[0]).strip()]
    if laid.get("of") != of_words(words):
        return {}
    return {name: laid[name] for name in song_timing.ALIGNERS
            if len(laid.get(name) or []) == len(words)}


def of_words(words: Sequence[str]) -> str:
    return hashlib.sha1("\n".join(words).encode("utf-8")).hexdigest()[:12]


def laid_on(data: dict) -> tuple[list[str], dict[str, list]]:
    """The song's words, and per listener when it said each of them."""
    words = [str(row[0]) for row in data.get("words") or []
             if str(row[0]).strip()]
    mine = tuple(song_timing.plain(word) for word in words)
    out = {}
    for name, rows in heard_of(data).items():
        same = _same_words(mine, tuple(song_timing.plain(row[0])
                                       for row in rows))
        out[name] = [None if to is None else rows[to][1] for to in same]
    return words, out


def time_song(data: dict, before: Sequence[dict], learned: dict) -> dict:
    """:func:`modules.song_timing.timed` of a song heard."""
    words, starts = laid_on(data)
    if not words:
        return {}
    begins: list[int] = []
    others = []
    best = LINES_FIT
    for item in before:
        rows, firsts, pieces, share = on_ours(words, item["lines"])
        others.append({"name": item["name"], "lines": firsts,
                       "pieces": pieces,
                       "words": rows if item["whole"] else []})
        if share >= best and len(firsts) > 1:
            begins, best = [at for at, _start in firsts], share
    lines = in_lines(words, begins) if begins else divided(
        words, song_timing.by_listeners(starts, [False] * len(words),
                                        learned))
    return song_timing.timed(lines, starts, others, learned,
                             aligned_of(data))


def give(mp3: Path, data: dict, learned: dict) -> bool:
    """The times into a song's record, when something changed; what was
    heard stays as it is."""
    now = stamp(data, learned)
    if data.get("timed_as") == now:
        return False
    made = time_song(data, timed_before(mp3), learned)
    data["timed_as"] = now
    data["lines"] = made.get("lines") or []
    data["timed_from"] = made.get("from") or {}
    data["placed"] = made.get("placed") or 0.0
    return True


# -- all songs -----------------------------------------------------------

def learn(songs: Sequence[tuple[dict, Sequence[dict]]], learned: dict
          ) -> dict:
    """``{listener: (within a line, first of a line, words, songs)}``: how
    late each listener is on the songs somebody else timed per word,
    against Whisper within a line (whose own lag stays: a song's shift
    hides it)."""
    late: dict = {}
    for data, before in songs:
        words, starts = laid_on(data)
        for item in before:
            if not item["whole"]:
                continue
            rows, firsts, _pieces, _share = on_ours(words, item["lines"])
            begins = {at for at, _start in firsts}
            heard = song_timing.by_listeners(
                starts, [at in begins for at in range(len(words))], learned)
            fitted = song_timing.fit([(start, heard[at]) for at, start in
                                      rows if heard[at] is not None])
            if not song_timing.trusted(fitted) or \
                    fitted["share"] < LAG_SHARE:
                continue
            for name, said in starts.items():
                found: tuple[list, list] = ([], [])
                for at, start in rows:
                    if said[at] is not None:
                        rest = said[at] - song_timing.moved(fitted, start)
                        if abs(rest) < 1.5:
                            found[at in begins].append(rest)
                kept = late.setdefault(name, ([], [], []))
                kept[0].extend(found[0])
                kept[1].extend(found[1])
                kept[2].append(1)
            break
    out = {}
    zero = song_timing.LAGS["whisper"][0]
    base = statistics.median(late["whisper"][0]) - zero \
        if late.get("whisper") and late["whisper"][0] else 0.0
    for name, (within, first, count) in late.items():
        if len(within) >= LAG_WORDS and len(first) >= LAG_WORDS // 4 and \
                len(count) >= LAG_SONGS:
            out[name] = (round(statistics.median(within) - base, 3),
                         round(statistics.median(first) - base, 3),
                         len(within), len(count))
    return out


LEVELS = {"line": "e33_line", "word": "e33_word",
          "syllable": "e33_syllable"}
WAYS = {"before": "e33_before", "now": "e33_now"}
#: Whose times a song has, as the report says it.
SOURCES = {"listeners": "e33_by_listeners", "usdb": "e33_by_usdb",
           "lrclib": "e33_by_lrclib", "lrclib_lines": "e33_by_lrclib_lines"}


def held_against(data: dict, before: Sequence[dict], learned: dict
                 ) -> dict[str, dict[str, tuple[list, list]]]:
    """A song somebody timed per word, timed without him: per way (as
    before 1.0.337, by the listeners) and level ``(ours, his)``."""
    item = next((x for x in before if x["whole"]), None)
    if item is None:
        return {}
    words, starts = laid_on(data)
    rows, firsts, pieces, share = on_ours(words, item["lines"])
    if share < LINES_FIT:
        return {}
    begins = [at for at, _start in firsts]
    lines = in_lines(words, begins)
    made = song_timing.timed(lines, starts, (), learned, aligned_of(data))
    if not made:
        return {}
    now = [w for line in made["lines"] for w in line["words"]]
    heard = song_timing.by_listeners(
        starts, [n == 0 for line in lines for n in range(len(line))],
        learned)
    fitted = song_timing.fit([(start, heard[at]) for at, start in rows
                              if heard[at] is not None])
    if not song_timing.trusted(fitted) or fitted["share"] < LAG_SHARE:
        return {}
    old = [next((row[at] for row in starts.values()
                 if row[at] is not None), None) for at in range(len(words))]
    his = dict((at, song_timing.moved(fitted, start)) for at, start in rows)
    out: dict = {way: {level: ([], []) for level in LEVELS}
                 for way in WAYS}
    for at, moment in his.items():
        level = "line" if at in begins else "word"
        for way, value in (("before", old[at]),
                           ("now", now[at]["start"])):
            if old[at] is not None and value is not None:
                out[way][level][0].append(value)
                out[way][level][1].append(moment)
    for at, parts in pieces.items():
        mine = now[at]["syllables"]
        if len(mine) != len(parts) or old[at] is None:
            continue
        length = now[at]["end"] - now[at]["start"]
        for n in range(1, len(parts)):
            moment = song_timing.moved(fitted, parts[n][1])
            for way, value in (
                    ("before", old[at] + length * n / len(parts)),
                    ("now", mine[n]["start"])):
                out[way]["syllable"][0].append(value)
                out[way]["syllable"][1].append(moment)
    return out


def asked(mp3: Path, data: dict, learned: dict) -> dict | None:
    """What a helper needs to lay a song: its lines, and between which
    moments each is looked for."""
    from . import cdg_vocals

    made = time_song(dict(data, laid=None), timed_before(mp3), learned)
    lines = made.get("lines") or []
    if not lines:
        return None
    rows = [piece for line in lines for piece in in_pieces(line["words"])]
    text = [[word["text"] for word in row] for row in rows]
    return {"name": mp3.name, "mp3": str(mp3), "lines": text,
            "near": [[round(max(0.0, row[0]["start"] - BEFORE_S), 2),
                      round(row[-1]["start"] + AFTER_S, 2)]
                     for row in rows],
            "of": of_words([word for line in text for word in line]),
            "language": cdg_vocals.lyrics_language(
                [" ".join(line) for line in text]) or "nl"}


def in_pieces(words: list[dict]) -> list[list[dict]]:
    """The words of a line, cut where it pauses or gets too long."""
    out: list[list[dict]] = []
    for word in words:
        if not out or word["start"] - out[-1][-1]["start"] > PAUSE_S or \
                word["start"] - out[-1][0]["start"] > WINDOW_S:
            out.append([])
        out[-1].append(word)
    return out


def lay(voice: Path, lines: Sequence[Sequence[str]],
        near: Sequence[Sequence[float]], language: str) -> dict:
    """``{aligner: [[start, score] | None per word]}``."""
    from . import mms_align, word_alignment
    from .whisper import Segment

    audio = word_alignment._load_mono_16k(voice)
    if audio is None:
        raise RuntimeError(t("e33_no_sound"))
    length = len(audio) / mms_align.RATE
    spans = [(min(low, max(0.0, length - 0.5)), min(high, length), line)
             for (low, high), line in zip(near, lines)]
    out: dict[str, list] = {name: [] for name in song_timing.ALIGNERS}
    if mms_align.is_available():
        for (_low, _high, line), found in zip(
                spans, mms_align.align(audio, spans)):
            out["mms"] += in_place(line, [
                (row[0], row[1], row[3]) for row in found])
        mms_align.release()             # (the next model takes as much)
    segments = tuple(Segment(index=n, text=" ".join(line), start=low,
                             end=high, words=())
                     for n, (low, high, line) in enumerate(spans))
    refined = word_alignment.refine(voice, segments, language) \
        if word_alignment.is_available() else segments
    if refined is not segments:
        # (one line may come back in pieces: all its words in order)
        out["whisperx"] = in_place(
            [word for line in lines for word in line],
            [(word.text, word.start, word.confidence)
             for segment in refined for word in segment.words])
    return {name: rows for name, rows in out.items() if rows}


def in_place(words: Sequence[str], found: Sequence[tuple]) -> list:
    """Each found ``(word, start, score)`` at its word, in order."""
    out: list = [None] * len(words)
    at = 0
    for text, start, score in found:
        here = next((i for i in range(at, min(at + 6, len(words)))
                     if song_timing.plain(words[i]) ==
                     song_timing.plain(text)), None)
        if here is not None:
            out[here] = [round(float(start), 3), round(float(score), 2)]
            at = here + 1
    return out


def run_round(job: dict, queue, stop) -> dict:
    """On a helper: the lyrics of one song laid on its voice."""
    from . import carnaval_listen, disk, ffmpeg, separation, temp_tidy
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            temp_tidy.work_dir("kt_e33_") as work:
        folder, work = Path(folder), Path(work)
        kept = folder / carnaval_listen.VOICE_FILE
        try:
            if kept.is_file():
                voice = ffmpeg.convert_to_wav(kept, work / "voice.wav")
            else:
                original = next(iter(sorted(folder.glob("original.*"))),
                                None)
                if original is None:
                    return {"failed": t("e9_no_original")}
                voice = Path(separation.separate_way(
                    ffmpeg.convert_to_wav(original, work / "original.wav"),
                    work / "sep", separation.Way())["vocals"])
            if stop is not None and stop():
                return {"cancelled": True}
            rows = lay(voice, payload["lines"], payload["near"],
                       str(payload.get("language") or "nl"))
        except disk.NotEnoughRoom as exc:
            return {"failed": str(exc), "release": True, "no_room": True}
        except Exception as exc:  # noqa: BLE001 - one song, said back
            return {"failed": f"{type(exc).__name__}: {exc}"[:200]}
    return {"laid": rows, "seconds": round(time.monotonic() - began, 1)}


def to_lay(songs: Sequence[tuple[Path, Path]], cancelled) -> list[tuple]:
    """``[(path, mp3)]`` of the songs with lyrics no aligner did yet: first
    those to measure by, then those nobody timed."""
    first, then = [], []
    for path, mp3 in songs:
        if cancelled():
            break
        data = _read(path)
        if not data or not data.get("words") or not mp3.is_file() or \
                aligned_of(data) or \
                int(data.get("lay_tries") or 0) >= TRIES:
            continue
        whole = data.get("timed_from") or {}
        if "usdb" in whole or "lrclib" in whole:
            first.append((path, mp3))
        elif data.get("lyrics"):
            then.append((path, mp3))
    return first[:MEASURED] + then


def _read(path: Path) -> dict | None:
    from . import heard_store

    return heard_store.read(path)


def _changed(path: Path, change) -> dict | None:
    """The song's record as it is now, ``change`` made to it, kept (C.19
    writes into the same)."""
    from . import heard_store

    data = heard_store.read(path)
    if not data or not data.get("words"):
        return None
    return data if change(data) and heard_store.write(path, data) else None


def _lay_all(context, songs: list[tuple[Path, Path]], learned: dict,
             cancelled) -> int:
    """The rounds on the helpers; how many songs were laid."""
    from . import __version__, carnaval_listen, proc, test_board, work_queue

    wanted = to_lay(songs, cancelled)
    if not wanted or cancelled():
        return 0
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__, False,
                                     kinds={JOB_KIND})
    given = {"at": 0, "done": 0, "laid": 0}
    where = {}

    def prepared(path: Path, mp3: Path) -> dict | None:
        import shutil

        data = _read(path)
        payload = asked(mp3, data, learned) if data else None
        if payload is None:
            return None
        place = queue.files / "carnaval" / work_queue.job_id(mp3.name)
        try:
            voice = carnaval_listen.voice_place(mp3)
            if voice.is_file():
                place.mkdir(parents=True, exist_ok=True)
                target = place / carnaval_listen.VOICE_FILE
                if not target.exists():
                    shutil.copyfile(voice, target)
            else:
                carnaval_listen.song_folder(queue, mp3)
        except OSError:
            return None
        kept = (place / carnaval_listen.VOICE_FILE).is_file()
        payload["folder"] = Path("..").joinpath(place.relative_to(
            queue.root.parent)).as_posix()
        where[mp3.name] = (path, mp3)
        return {"id": work_queue.job_id(
                    f"{CODE}|{version}|{mp3.name}|{payload['of']}"),
                "kind": JOB_KIND, "class": JOB_CLASS,
                "needs": ["ffmpeg", "demucs", "whisperx",
                          LAY_RAM if kept else
                          proc.at_least(queue.ram_need("carn:listen"))],
                "label": f"{CODE} {mp3.stem}"[:60], "payload": payload}

    def feed() -> list | None:
        while given["at"] < len(wanted):
            part = wanted[given["at"]:given["at"] + PORTION]
            given["at"] += len(part)
            jobs = [job for job in (prepared(*item) for item in part) if job]
            if jobs:
                return jobs
        return None

    def on_answer(answer: dict) -> None:
        payload = answer["job"]["payload"]
        result = answer.get("result") or {}
        path, mp3 = where.get(payload["name"], (None, None))
        given["done"] += 1
        test_board.running(CODE, done=given["done"], total=len(wanted),
                           phase=t("e33_phase_lay"))
        if path is None or result.get("cancelled"):
            return

        def change(data: dict) -> bool:
            if result.get("laid"):
                data["laid"] = dict(result["laid"], of=payload["of"])
                give(mp3, data, learned)
            elif result.get("no_room"):
                return False
            else:
                data["lay_tries"] = int(data.get("lay_tries") or 0) + 1
            return True

        data = _changed(path, change)
        if data and result.get("laid"):
            given["laid"] += 1
            beside(mp3, data)

    first = feed()
    if first:
        test_board.running(CODE, done=0, total=len(wanted),
                           phase=t("e33_phase_lay"))
        work_queue.run_jobs(queue, first, version, {JOB_KIND: run_round},
                            on_answer, cancelled, test=CODE, feed=feed,
                            feed_kinds=[JOB_KIND])
    return given["laid"]


def _time_all(songs: list[tuple[Path, Path]], learned: dict, cancelled
              ) -> int:
    """Every song its times by what is known now; how many changed."""
    from . import test_board

    new = 0
    for number, (path, mp3) in enumerate(songs):
        if cancelled():
            break
        data = _changed(path, lambda found: give(mp3, found, learned))
        if data:
            new += 1
            beside(mp3, data)
        if not number % 25:
            test_board.running(CODE, done=number, total=len(songs),
                               phase=t("e33_phase_time"))
    return new


def _measured(songs: list[tuple[Path, Path]], learned: dict, cancelled,
              ) -> tuple[list, list]:
    """The songs somebody timed per word, ``(record, who timed it)``: all
    of them, and those the aligners did too."""
    sample, laid = [], []
    for path, mp3 in songs:
        if cancelled():
            break
        data = _read(path)
        if data and data.get("words"):
            before = timed_before(mp3)
            if any(item["whole"] for item in before):
                sample.append((data, before))
                if aligned_of(data):
                    laid.append((data, before))
    return sample, laid


def _totals(sample: list, learned: dict) -> tuple[dict, int]:
    totals: dict = {}
    count = 0
    for data, before in sample:
        rows = held_against(data, before, learned)
        count += bool(rows)
        for way, levels in rows.items():
            for level, (ours, his) in levels.items():
                kept = totals.setdefault((way, level), ([], []))
                kept[0].extend(ours)
                kept[1].extend(his)
    return totals, count


def songs_of(context) -> list[tuple[Path, Path]]:
    """``[(what was heard, the mp3)]`` of every song heard."""
    from . import carnaval_listen, carnaval_mp3, heard_store, library

    timing = Path(context.paths.root) / "nakijken" / "carnaval" / "timing"
    media = carnaval_mp3.media_root(context)
    where = {}
    for name in (carnaval_mp3.FOLDER, carnaval_listen.USDB_FOLDER,
                 library.READ_MP3):
        try:
            for mp3 in carnaval_listen.songs_in(media / name):
                where[mp3.stem] = mp3
        except OSError:
            continue
    return [(path, where.get(path.stem, path.with_suffix(".mp3")))
            for path in heard_store.paths(timing)]


def run(context, report, cancelled) -> str:
    from . import test_board

    place = Path(context.paths.root) / "nakijken" / "timing"
    place.mkdir(parents=True, exist_ok=True)
    config = Path(context.paths.config_dir)
    songs = songs_of(context)
    if not songs:
        return t("e33_nothing")
    try:
        test_board.running(CODE, done=0, total=len(songs),
                           phase=t("e33_phase_learn"))
        learned = lags(config)
        sample, _laid = _measured(songs, learned, cancelled)
        found = learn(sample, learned)
        if found and not cancelled():
            learned = {**learned, **{name: row[:2] for name, row in
                                     found.items()}}
            (config / LAGS_FILE).write_text(json.dumps(
                {"lags": {name: list(row[:2])
                          for name, row in found.items()}}, indent=1),
                encoding="utf-8")
        _time_all(songs, learned, cancelled)
        write_report(place, songs, found, learned, cancelled)
        if not cancelled():
            _lay_all(context, songs, learned, cancelled)
        text = write_report(place, songs, found, learned, cancelled)
    finally:
        test_board.done(CODE)
    return text


def write_report(place: Path, songs: list, found: dict, learned: dict,
                 cancelled) -> str:
    """``e33.csv`` (per song) and ``e33.md``."""
    counts = {"songs": 0, "timed": 0, "laid": 0}
    names: dict[str, int] = {}
    with open(place / "e33.csv", "w", encoding="utf-8-sig",
              newline="") as sheet:
        writer = csv.writer(sheet, delimiter=";")
        writer.writerow(["song", "lines", "words", "placed", "timed_by",
                         "fits", "aligned"])
        for path, _mp3 in songs:
            if cancelled():
                break
            data = _read(path)
            if not data or not data.get("words"):
                continue
            source = data.get("timed_from") or {}
            laid = bool(aligned_of(data))
            counts["songs"] += 1
            counts["timed"] += bool(data.get("lines"))
            counts["laid"] += laid
            for name in source or ("listeners",):
                names[name] = names.get(name, 0) + 1
            writer.writerow([path.stem, len(data.get("lines") or []),
                             len(data["words"]), data.get("placed"),
                             " + ".join(source),
                             max(source.values(), default=""),
                             "yes" if laid else ""])
    sample, laid_too = _measured(songs, learned, cancelled)
    lines = [t("e33_title"), "", t("e33_counts").format(**counts), ""]
    lines += [f"- {t(SOURCES[name])}: {number}" for name, number in
              sorted(names.items(), key=lambda item: -item[1])]
    if found:
        lines += ["", t("e33_lags"), ""]
        lines += [t("e33_lag").format(name=name, within=row[0], first=row[1],
                                      words=row[2], songs=row[3])
                  for name, row in sorted(found.items())]
    for head, rows in (("e33_measured", sample), ("e33_measured_laid",
                                                  laid_too)):
        totals, count = _totals(rows, learned)
        if totals:
            lines += ["", t(head).format(songs=count), "", *_table(totals)]
    text = "\n".join(lines) + "\n"
    (place / "e33.md").write_text(text, encoding="utf-8")
    return text


def _table(totals: dict) -> list[str]:
    lines = [t("e33_head"),
             "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for level in LEVELS:
        for way in WAYS:
            row = song_timing.compare(*totals.get((way, level), ([], [])))
            if row["n"]:
                lines.append(
                    f"| {t(LEVELS[level])} | {t(WAYS[way])} | "
                    f"{row['n']} | {row['median'] * 1000:+.0f} ms | "
                    f"{row['off'] * 1000:.0f} ms | {row['0.1']:.0%} | "
                    f"{row['0.2']:.0%} | {row['0.3']:.0%} |")
    return lines


def beside(mp3: Path, data: dict) -> bool:
    """The lines into the ``.timing.json`` beside a song of
    ``carnaval_read`` (C.19 wrote what was heard into it)."""
    from . import library

    path = Path(mp3).with_name(Path(mp3).stem + ".timing.json")
    if Path(mp3).parent.name != library.READ_MP3 or not data.get("lines"):
        return False
    try:
        if not path.is_file():
            return False
        spare = path.with_name(path.name + ".tmp")
        spare.write_text(json.dumps(data, ensure_ascii=False),
                         encoding="utf-8")
        spare.replace(path)
    except OSError as exc:
        logger.warning(t("log_e33_beside_failed"), path.name, exc)
        return False
    return True
