"""K.6 - the karaoke videos at 100 % read again with PARSeq (v1.0.153).

The owner, 17 November, after C.10 (the CDs at 100 % with PARSeq): "Niet
alleen voor cdg doen. Ook de karafun en overige video's". Every video in
``karafun_read`` that still has its picture goes to the helpers once: for
every line of its timing one picture, taken after the line appears and
before it is sung, is read by rapid (the newest) and by PARSeq on rapid's
lines (:class:`modules.video_lyrics.ParseqVideoOcr`). The program holds
both against the words of the line: both readers say the word, one does,
neither (a doubt; a strong one when the two read the same other word), or
the line was not found. Nothing moves and no timing changes:
``karafun_read/parseq_k6.csv`` (a row per video) and
``parseq_k6_doubts.json`` (the doubtful words).
"""
from __future__ import annotations

import csv
import difflib
import json
import logging
import os
import queue as queues
import shutil
import threading
import time
from pathlib import Path

from . import local_copy
from .translations import t

logger = logging.getLogger(__name__)

CODE = "K.6"
JOB_KIND = "video_parseq"
FIRST, SECOND = "parseq", "rapid3"
OVERVIEW = "parseq_k6.csv"
DOUBTS = "parseq_k6_doubts.json"
#: v1.0.167 (F): the lines found in a stretch without one.
MISSED = "parseq_k6_missed.json"
COLUMNS = ("file", "lines", "words", "both_right", "parseq_right",
           "rapid_right", "neither", "neither_alike", "not_found",
           # v1.0.167: the colour measured (D), lines found in a stretch
           # without one (F), lines cut in their letters (C)
           "wipe_lines", "wipe_words", "wipe_close", "wipe_tried",
           "wipe_timed", "extra_lines", "glyph_tried", "glyph_lines",
           "glyph_right", "glyph_read")
#: v1.0.167 (E): the readings of a reader - the picture, the strip at
#: twice the size (B) and the strip once sung.
SUFFIXES = ("", "_2x", "_sung")
#: Rounds out at once (v1.0.202: the video read where it lies, so only
#: a small file each; a copy each only for a video on the laptop).
AHEAD = 200
#: A reading is a line's when its words fit the line's this well.
FITS = 0.5


def _plain(text) -> str:
    from . import video_lyrics

    return video_lyrics._letters(str(text or ""))


#: v1.0.155 (the owner, the golden set: the line was not always in the
#: picture, a little too early or too late): the moments to look at a
#: line, the first that shows it counts.
LOOK_AFTER_S = (0.4, 1.2)
#: v1.0.167 (the owner, golden set 31: the line should at least be
#: partly white in the picture; letter E): first the line while it is still
#: white - halfway between appearing and its first word - and once more
#: when it is sung, just after its last word.
WHITE_LEAST_S = 0.3
SUNG_AFTER_S = 0.3
#: v1.0.167 (D): lines of a video at 100 % whose colour is measured too,
#: to see how well the measure agrees with their word timing.
WIPE_SAMPLE = 3
#: v1.0.167 (F): a stretch this long without a line is looked at again,
#: a picture a second, for a line the reading missed; at most so many.
GAP_S = 5.0
GAPS_MOST = 6


def white_moment(line: dict) -> float | None:
    """The moment the line stands there still white (letter E)."""
    words = [w for w in line.get("words") or [] if w.get("start") is not None]
    appear = line.get("appear")
    if not words or appear is None:
        return None
    appear, first = float(appear), float(words[0]["start"])
    gap = first - appear
    if gap < WHITE_LEAST_S:
        return round(appear + max(0.05, gap / 2), 2)
    return round(min(appear + gap / 2, first - 0.15), 2)


def sung_moment(line: dict) -> float | None:
    """Just after the last word, while the line is still there."""
    words = [w for w in line.get("words") or [] if w.get("start") is not None]
    if not words:
        return None
    last = float(words[-1].get("end") or words[-1]["start"])
    vanish = float(line.get("vanish") or last + 1)
    moment = last + SUNG_AFTER_S
    return round(moment, 2) if moment < vanish - 0.05 else None


def moments(lines: list, wipe=0) -> list[dict]:
    """``[{"n", "at": [moments], "words", "sung"?, "wipe"?}]``: for every
    line with words the moments to look - while it is still white, just
    after it appears, a little later, halfway and just before it goes;
    the round takes the first picture that shows the line. ``wipe``:
    ``"line"`` measures the colour of the lines timed by their line, a
    number that many lines with word timing (to compare)."""
    from . import video_wipe

    out, sampled = [], 0
    for number, line in enumerate(lines or []):
        words = [_plain(w.get("text")) for w in line.get("words") or []]
        words = [w for w in words if w]
        appear = line.get("appear")
        if not words or appear is None:
            continue
        appear = float(appear)
        vanish = float(line.get("vanish") or line.get("end") or appear + 4)
        white = white_moment(line)
        looks = ([white] if white is not None else []) + \
            [appear + after for after in LOOK_AFTER_S] + \
            [(appear + vanish) / 2, vanish - 0.4]
        item = {"n": number, "words": words,
                "at": [round(m, 2) for m in looks
                       if appear <= m <= max(vanish, appear + 0.5)]}
        sung = sung_moment(line)
        if sung is not None:
            item["sung"] = sung
        if wipe == "line" and line.get("timing") == "line" or \
                isinstance(wipe, int) and not isinstance(wipe, bool) and \
                sampled < wipe and not line.get("timing") and \
                len(words) >= 3:
            span = video_wipe.window(line)
            if span is not None:
                item["wipe"] = list(span)
                sampled += int(wipe != "line")
        out.append(item)
    return out


#: v1.0.203: of a video at 100 % so many lines are read (spread over the
#: song; those whose colour is measured among them).
LINES_AT_100 = 8


def sample(looks: list[dict], most: int = LINES_AT_100) -> list[dict]:
    """At most ``most`` of the lines to look at: those whose colour is
    measured, then spread evenly over the rest."""
    if len(looks) <= most:
        return looks
    wiped = [item for item in looks if item.get("wipe")][:most]
    others = [item for item in looks if not item.get("wipe")]
    room = most - len(wiped)
    step = len(others) / room if room else 0
    chosen = wiped + [others[int(k * step)] for k in range(room)]
    return sorted(chosen, key=lambda item: item["n"])


def gaps(lines: list) -> list[list[float]]:
    """Stretches of :data:`GAP_S` or more without a line (letter F)."""
    spans = sorted((float(line["appear"]), float(line.get("vanish") or
                                                 line["appear"] + 4))
                   for line in lines or []
                   if line.get("words") and line.get("appear") is not None)
    out, reach = [], None
    for appear, vanish in spans:
        if reach is not None and appear - reach >= GAP_S:
            out.append([round(reach + 0.5, 2), round(appear - 0.5, 2)])
        reach = vanish if reach is None else max(reach, vanish)
    return out[:GAPS_MOST]


def _fit(words: list[str], texts: list[str]) -> float:
    best = 0.0
    for text in texts:
        theirs = [_plain(w) for w in str(text).split() if _plain(w)]
        best = max(best, difflib.SequenceMatcher(None, words, theirs).ratio())
    return best


#: The border round a strip read at twice the size.
PAD = 40


def _box_of(words: list[str], lines) -> tuple | None:
    """The box of the reading that fits the line best."""
    best, box = 0.0, None
    for reading in lines:
        theirs = [_plain(w) for w in str(reading.text).split() if _plain(w)]
        ratio = difflib.SequenceMatcher(None, words, theirs).ratio()
        if ratio > best:
            best, box = ratio, reading.box
    return box if best >= FITS else None


def _crop(box, size: tuple[int, int], twice: tuple[int, int]) -> tuple:
    """The line's strip at twice the size (letter B), a little wider."""
    scale = twice[0] / size[0]
    x0, y0, x1, y1 = (int(round(v * scale)) for v in box)
    return (max(0, x0 - 12), max(0, y0 - 8), min(twice[0], x1 + 12),
            min(twice[1], y1 + 8))


def run_round(job: dict, queue, stop) -> dict:
    import numpy as np

    from . import video_glyphs, video_wipe, video_lyrics
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    # v1.0.200: the learned letters, when the run sent them
    table = {}
    if payload.get("glyphs"):
        try:
            table = json.loads((queue.root / payload["glyphs"]).read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            table = {}
    trust = video_glyphs.trusted(table)
    try:
        rapid = video_lyrics.make_ocr(SECOND)
        parseq = video_lyrics.make_ocr(FIRST)
    except video_lyrics.OcrUnavailable as exc:
        return {"failed": str(exc), "release": True}
    read: dict = {}
    extra: list = []
    with fetched(queue.root, job["id"], [payload["video"]],
                 mirror=payload.get("mirror")) as (path,):
        try:
            _duration, width, height = video_lyrics.video_info(Path(path))
        except video_lyrics.VideoLyricsError as exc:
            return {"failed": str(exc)}
        size = (video_lyrics.FRAME_WIDTH,
                video_lyrics.frame_height(width, height))
        twice = (2 * video_lyrics.FRAME_WIDTH, video_lyrics.frame_height(
            width, height, 2 * video_lyrics.FRAME_WIDTH))

        def both(picture, into: dict, suffix: str) -> list:
            lines = rapid(picture)
            into[SECOND + suffix] = [reading.text for reading in lines]
            into[FIRST + suffix] = [reading.text for reading in
                                    parseq.refine(picture, lines)]
            return lines

        def strip(moment: float, crop: tuple):
            frames = video_lyrics.read_frames(Path(path), float(moment), 0.1,
                                              10, twice, crop)
            # a border round the strip: rapid finds no text in a strip
            # cut tight (four videos: 44 of 115 words, with it 65 of 76
            # against 62 in the whole picture)
            return np.pad(frames[0][1], ((PAD, PAD), (PAD, PAD), (0, 0))) \
                if frames else None

        for item in payload["moments"]:
            if stop is not None and stop():
                return {"cancelled": True}
            best = None
            for moment in item["at"]:
                frames = video_lyrics.read_frames(Path(path), float(moment),
                                                  0.1, 10, size)
                if not frames:
                    continue
                lines = rapid(frames[0][1])
                fit = _fit(item["words"], [r.text for r in lines])
                if best is None or fit > best[0]:
                    best = (fit, frames[0][1], lines, float(moment))
                if fit >= FITS:
                    break
            if best is None:
                continue
            _fit_found, picture, lines, moment = best
            got = {SECOND: [reading.text for reading in lines],
                   FIRST: [reading.text for reading in
                           parseq.refine(picture, lines)]}
            read[str(item["n"])] = got
            box = _box_of(item["words"], lines)
            if box is None:
                continue
            crop = _crop(box, size, twice)
            # v1.0.167 (B): the strip of the line read at twice the size
            band = strip(moment, crop)
            if band is not None:
                found = both(band, got, "_2x")
                # (C) a line read as it stands: its letters are samples
                as_read = next((reading.text for reading in found
                                if [_plain(w) for w in reading.text.split()]
                                == item["words"]), None)
                if as_read is not None:
                    # v1.0.200: as it stands on the screen (its case), and
                    # what the table makes of it, measured
                    cut = video_glyphs.samples(band, as_read)
                    got["glyphs_tried"] = 1
                    if cut:
                        got["glyphs"] = cut
                    if table:
                        got["glyph_check"] = video_glyphs.check_line(
                            table, band, as_read)
                if trust:
                    # a third reader, once it proved itself
                    words = video_glyphs.read(table, band) or []
                    got["glyph_read"] = [_plain(word) for word, sure
                                         in words if sure and _plain(word)]
            # (E) once more when it is sung
            if item.get("sung") is not None:
                band = strip(item["sung"], crop)
                if band is not None:
                    both(band, got, "_sung")
            # (D) the colour that runs through the line
            if item.get("wipe"):
                begin, end = (float(v) for v in item["wipe"])
                frames = video_lyrics.read_frames(
                    Path(path), begin, end - begin, video_wipe.FPS, twice,
                    crop)
                got["wipe"] = video_wipe.word_times(
                    video_wipe.curve(frames), item["words"])
        # (F) the stretches without a line looked at again
        seen = set()
        for begin, end in payload.get("gaps") or []:
            if stop is not None and stop():
                return {"cancelled": True}
            for moment, picture in video_lyrics.read_frames(
                    Path(path), float(begin), float(end) - float(begin), 1,
                    size):
                for reading in rapid(picture):
                    plain = " ".join(_plain(w) for w in reading.text.split()
                                     if _plain(w))
                    if len(plain.split()) >= 2 and plain not in seen and \
                            reading.confidence >= 0.8:
                        seen.add(plain)
                        extra.append({"at": round(moment, 1),
                                      "text": reading.text})
    return {"read": read, "extra": extra,
            "seconds": round(time.monotonic() - began, 1)}


def matched(words: list[str], texts: list[str]) -> list[str | None]:
    """Per word of the line what a reader read in its place: the reading
    that fits the line best, word for word where the two agree or replace
    as many words; ``None`` where nothing stands."""
    from .text_check import spelled_alike

    best, fit = [], 0.0
    for text in texts:
        theirs = [_plain(w) for w in str(text).split() if _plain(w)]
        # v1.0.158: another spelling of a word of the line is that word
        theirs = [next((w for w in words if w != word and
                        spelled_alike(word, w)), word) for word in theirs]
        ratio = difflib.SequenceMatcher(None, words, theirs).ratio()
        if ratio > fit:
            best, fit = theirs, ratio
    out: list[str | None] = [None] * len(words)
    if fit < FITS:
        return out
    matcher = difflib.SequenceMatcher(None, words, best, autojunk=False)
    for op, a0, a1, b0, b1 in matcher.get_opcodes():
        if op in ("equal", "replace") and a1 - a0 == b1 - b0:
            for k in range(a1 - a0):
                out[a0 + k] = best[b0 + k]
    return out


def choices(words: list[str], got: dict, reader: str
            ) -> tuple[list, list]:
    """Per word what ``reader`` read in its place over its readings
    (letter E: a vote): the word when a reading has it, else what most
    readings have; and how many readings had the word."""
    from collections import Counter

    found = [matched(words, got.get(reader + suffix) or [])
             for suffix in SUFFIXES if got.get(reader + suffix)]
    out, agree = [], []
    for place, word in enumerate(words):
        seen = [one[place] for one in found if one[place] is not None]
        agree.append(seen.count(word))
        out.append(word if word in seen else
                   Counter(seen).most_common(1)[0][0] if seen else None)
    return out, agree


def judge(lines: list, read: dict) -> tuple[dict, list]:
    from . import video_wipe

    row = {key: 0 for key in COLUMNS[1:]}
    doubts = []
    for key, got in read.items():
        line = lines[int(key)] if int(key) < len(lines) else {}
        words = [_plain(w.get("text")) for w in line.get("words") or []]
        words = [w for w in words if w]
        if not words:
            continue
        row["lines"] += 1
        row["glyph_tried"] += int(got.get("glyphs_tried") or 0)
        row["glyph_lines"] += int(bool(got.get("glyphs")))
        checked = got.get("glyph_check") or [0, 0]
        row["glyph_right"] += int(checked[0])
        row["glyph_read"] += int(checked[1])
        wipe = got.get("wipe")
        if "wipe" in got and line.get("timing") == "line":
            row["wipe_tried"] += 1
            row["wipe_timed"] += int(isinstance(wipe, dict))
        if isinstance(wipe, dict) and not line.get("timing"):
            timed = [w.get("start") for w in line.get("words") or []
                     if _plain(w.get("text"))]
            row["wipe_lines"] += 1
            row["wipe_words"] += len(wipe.get("starts") or [])
            row["wipe_close"] += video_wipe.close(wipe.get("starts") or [],
                                                    timed)
        first, _ = choices(words, got, FIRST)
        second, _ = choices(words, got, SECOND)
        for place, word in enumerate(words):
            row["words"] += 1
            one, two = first[place], second[place]
            if one is None and two is None:
                row["not_found"] += 1
            elif one == word and two == word:
                row["both_right"] += 1
            elif one == word:
                row["parseq_right"] += 1
            elif two == word:
                row["rapid_right"] += 1
            else:
                row["neither"] += 1
                alike = one is not None and one == two
                row["neither_alike"] += int(alike)
                doubts.append({"line": int(key), "word": place,
                               "text": word, "parseq": one or "",
                               "rapid": two or "", "alike": alike})
    return row, doubts


def known_words(lines: list) -> list[list[str]]:
    return [[_plain(w.get("text")) for w in line.get("words") or []
             if _plain(w.get("text"))] for line in lines or []]


def missed(lines: list, extra: list, known: list | None = None) -> list:
    """The lines read in a stretch without one that are no line of the
    video (letter F). v1.0.217: ``known`` - the words of every line, from
    the plan of the run."""
    known = known if known is not None else known_words(lines)
    out = []
    for item in extra or []:
        if not isinstance(item, dict):
            continue
        words = [_plain(w) for w in str(item.get("text")).split()
                 if _plain(w)]
        if words and max((difflib.SequenceMatcher(None, words, one).ratio()
                          for one in known), default=0.0) < 0.6:
            out.append({"at": item.get("at"), "text": item.get("text")})
    return out


def _register_keys(context) -> list[str] | None:
    """v1.0.201: the videos K.1 has in the register and not at 100 %
    (``None`` when the register has no KaraFun videos yet)."""
    from . import song_db

    path = song_db.path_of(context.paths.config_dir)
    if not path.exists():
        return None
    db = song_db.connect(path)
    try:
        if not song_db.names(db, song_db.KARAFUN):
            return None
        return song_db.names(db, song_db.KARAFUN, "complete!='yes'")
    finally:
        db.close()


def rest_videos(queue, videos_folder: Path, cancelled=lambda: False,
                context=None) -> dict:
    """v1.0.165: the KaraFun videos K.1 finished but not at 100 % that have
    a word other than the lyrics: ``{key: {"video", "lines", "wanted"}}``
    - ``wanted`` the numbers of the lines with such a word.

    v1.0.201 (the owner, 2 December: K.6 waited minutes without a sign
    while the laptop listed the storage): the videos from the register
    (K.1 ticks them off), nothing listed; the listing by the computer of
    the storage only while the register has none."""
    from . import karafun_check, test_board, video_trial

    keys = _register_keys(context) if context is not None else None
    if keys is None:
        keys = [video_trial.video_key(videos_folder, video)
                for video in karafun_check.karafun_videos(
                    videos_folder, context=context, code=CODE,
                    cancelled=cancelled)]
    out = {}
    for number, key in enumerate(keys, 1):
        if cancelled():
            break
        if number % 500 == 0:
            test_board.running(CODE, done=number, total=len(keys),
                               phase=t("k6_register"))
        video = Path(videos_folder) / key
        found = karafun_check.finish_of(queue, key)    # v1.0.219
        if found is None:
            continue
        if (found.get("numbers") or {}).get("complete") == "yes":
            continue
        lines = found.get("lines") or []
        # v1.0.167 (D): and the lines timed by their line, for the colour
        wanted = {number for number, line in enumerate(lines)
                  if any(word.get("differs")
                         for word in line.get("words") or [])
                  or line.get("timing") == "line"}
        if wanted:
            out[key] = {"video": video, "lines": lines, "wanted": wanted}
    return out


#: v1.0.167 (D): under this key of the readers' file the measured word
#: times of the lines timed by their line, ``{appear: {"starts", "end"}}``.
WIPE = "wipe"


def keep_readers(queue, key: str, lines: list, read: dict) -> None:
    """What the readers read as it stands, for K.1
    (:func:`modules.karafun_check.kept_readers`): ``{line appear (0.1 s):
    [plain words]}``."""
    from . import karafun_check

    seen: dict = {}
    for number, got in read.items():
        line = lines[int(number)] if int(number) < len(lines) else {}
        words = [_plain(w.get("text")) for w in line.get("words") or []]
        words = [w for w in words if w]
        if not words:
            continue
        # v1.0.167 (E): with more readings than the two of before, a word
        # counts when two readings have it
        counts = [0] * len(words)
        readings = 0
        for reader in (FIRST, SECOND):
            readings += sum(1 for suffix in SUFFIXES
                            if got.get(reader + suffix))
            _found, agree = choices(words, got, reader)
            counts = [a + b for a, b in zip(counts, agree)]
        least = 1 if readings <= 2 else 2
        agree = {word for word, count in zip(words, counts)
                 if count >= least}
        # v1.0.200: the learned letters, once trusted, as a reader of
        # their own
        agree |= {word for word in words
                  if word in set(got.get("glyph_read") or ())}
        # v1.0.168: the time the reading saw the line come (the colour
        # may have put it right since)
        at = f"{float(line.get('read_appear', line.get('appear')) or 0):.1f}"
        if agree:
            seen[at] = sorted(agree)
        wipe = got.get("wipe")
        if isinstance(wipe, dict) and line.get("timing") == "line" and \
                len(wipe.get("starts") or []) == len(words):
            seen.setdefault(WIPE, {})[at] = wipe
    # v1.0.168: what K.10 put there (the lines by their colours) stays
    colour = karafun_check.kept_readers(queue, key).get("colour")
    if colour:
        seen["colour"] = colour
    try:
        karafun_check.keep_readers(queue, key, seen)     # v1.0.220
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)


def report_text(rows: dict, failed: int) -> str:
    total = {key: sum(int(row.get(key) or 0) for row in rows.values())
             for key in COLUMNS[1:]}
    return "\n".join([
        "## " + t("k6_title"), "",
        t("k6_intro").format(videos=len(rows), lines=total["lines"],
                             words=total["words"], failed=failed), "",
        t("c10_cols"), "| --- | ---: |",
        f"| {t('c10_both')} | {total['both_right']} |",
        f"| {t('c10_parseq')} | {total['parseq_right']} |",
        f"| {t('c10_rapid')} | {total['rapid_right']} |",
        f"| {t('c10_neither')} | {total['neither']} |",
        f"| {t('c10_neither_alike')} | {total['neither_alike']} |",
        f"| {t('k6_not_found')} | {total['not_found']} |", "",
        t("k6_videos").format(doubt=sum(1 for row in rows.values()
                                        if row.get("neither_alike"))), "",
        t("k6_legend")])


#: v1.0.217 (the owner, 3 December: why go through the whole list at
#: every start - it should be in the database, with only the rest left):
#: what a run of K.6 reads is planned once and kept
#: (``plan_<version>.json``); what came back is kept a row per video
#: (``rows_<version>.jsonl``). A start again reads both - nothing is
#: listed or read over.
PLAN = "plan_{version}.json"
ROWS = "rows_{version}.jsonl"


def _k1_stamp(context) -> str:
    """When K.1 last put its finishes in the register: a plan made before
    is made anew."""
    from . import song_db

    path = song_db.path_of(context.paths.config_dir)
    if not path.exists():
        return ""
    db = song_db.connect(path)
    try:
        return song_db.meta(db, "k1_registered")
    finally:
        db.close()


def plan(queue, version: str, videos_folder: Path, context,
         cancelled=lambda: False) -> dict:
    """The videos not at 100 % and what to read of them: ``{key:
    {"video", "wanted", "lines", "gaps", "known"}}`` - ``lines`` only the
    wanted ones (the others ``{}``), ``gaps`` and ``known`` of the whole
    video. Made once a run (and again when K.1 registered anew)."""
    path = queue.files / "k6" / PLAN.format(version=version)
    stamp = _k1_stamp(context)
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
        if kept.get("k1") == stamp:
            return {key: dict(item, video=Path(videos_folder) / key,
                              wanted=set(item["wanted"]))
                    for key, item in kept["rest"].items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        pass
    found = rest_videos(queue, videos_folder, cancelled, context)
    out = {}
    for key, item in found.items():
        lines = item["lines"]
        out[key] = {"video": item["video"], "wanted": item["wanted"],
                    "lines": [line if number in item["wanted"] else {}
                              for number, line in enumerate(lines)],
                    "gaps": gaps(lines), "known": known_words(lines)}
    if not cancelled():
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"k1": stamp, "rest": {
                key: {**{k: v for k, v in item.items() if k != "video"},
                      "wanted": sorted(item["wanted"])}
                for key, item in out.items()}}), encoding="utf-8")
        except OSError:
            pass
    return out


def kept_rows(queue, version: str) -> dict:
    """What came back of this run before: ``{name: {...}}``."""
    out = {}
    try:
        with (queue.files / "k6" / ROWS.format(version=version)).open(
                encoding="utf-8") as handle:
            for line in handle:
                try:
                    item = json.loads(line)
                    out[item["name"]] = item
                except (ValueError, KeyError, TypeError):
                    continue
    except OSError:
        pass
    return out


def keep_row(queue, version: str, item: dict) -> None:
    try:
        path = queue.files / "k6" / ROWS.format(version=version)
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")
    except OSError:
        pass


def run(context, report, cancelled) -> str:
    from . import __version__, karafun_check, test_panel, video_trial
    from . import work_queue
    from .separation_trial import local_capabilities

    videos_folder = video_trial.videos_folder(context)
    folder = karafun_check.read_folder(videos_folder)
    # one look at the folder (v1.0.217: not a question per video)
    try:
        names = {entry.name for entry in os.scandir(folder)}
    except OSError:
        names = set()
    videos = sorted(folder / name for name in names
                    if Path(name).suffix.lower() in
                    video_trial.VIDEO_SUFFIXES
                    and Path(name).stem + ".timing.json" in names)
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    # v1.0.165 (the owner: "Laat K.6 dan ook over de rest lopen"): the
    # videos K.1 has not at 100 %, only the lines with a word other than
    # the lyrics - what the readers read there decides that word
    # (v1.0.217: planned once a run, kept)
    rest = plan(queue, version, videos_folder, context, cancelled)
    done_before = kept_rows(queue, version)
    from . import test_board

    test_board.running(CODE, done=len(done_before),
                       total=len(videos) + len(rest), phase="")
    if not videos and not rest:
        return t("k6_none")
    local = local_capabilities()
    from .media_mirror import Mirror

    mirror = Mirror.for_context(context)
    made: "queues.Queue" = queues.Queue(maxsize=AHEAD)
    # v1.0.200: the learned letters go along with the rounds, to be
    # measured (and, once trusted, to read)
    from . import video_glyphs

    glyph_place = karafun_check.readers_dir(queue).parent
    glyph_copy = None
    table = video_glyphs.load(glyph_place)
    if video_glyphs.fonts(table):
        glyph_copy = queue.files / "k6" / f"glyphs_{version}.json"
        try:
            glyph_copy.parent.mkdir(parents=True, exist_ok=True)
            glyph_copy.write_text(json.dumps(table), encoding="utf-8")
        except OSError:
            glyph_copy = None
    by_name = {video.name: video for video in videos}
    by_name.update({key: item["video"] for key, item in rest.items()})

    def lines_of(video: Path, name: str = "") -> list:
        if name in rest:
            return rest[name]["lines"]
        try:
            return json.loads((folder / (video.stem + ".timing.json"))
                              .read_text(encoding="utf-8")).get("lines") or []
        except (OSError, ValueError, AttributeError):
            return []

    def copy_all() -> None:
        # v1.0.203 (the owner, 3 December: K.6 goes too slowly): first the
        # videos not at 100 % yet - what K.6 finds there brings them on -
        # then those at 100 %, a sample of their lines (to measure and to
        # learn the letters from)
        for name, video in [
                (key, item["video"]) for key, item in sorted(rest.items())
                ] + [(v.name, v) for v in videos]:
            if cancelled():
                break
            key = work_queue.job_id(f"k6|{version}|{name}")
            if name in done_before:
                # v1.0.217: back before - its answer is taken over, the
                # video is not read again for it
                made.put({"id": key, "kind": JOB_KIND, "class": "k6:read",
                          "needs": ["ffmpeg", "ocr", "ocr3", "parseq"],
                          "label": video.stem[:60],
                          "payload": {"name": name, "video": str(video),
                                      "moments": []}})
                continue
            lines = lines_of(video, name)
            looks = moments(lines, "line" if name in rest else WIPE_SAMPLE)
            if name in rest:
                looks = [item for item in looks
                         if item["n"] in rest[name]["wanted"]]
            else:
                looks = sample(looks)
            if not looks:
                continue
            # the stretches without a line only where a line may be
            # missing (a video at 100 % has them all)
            payload = {"name": name, "moments": looks,
                       "gaps": rest[name]["gaps"] if name in rest else [],
                       **({"glyphs": glyph_copy.relative_to(
                           queue.root).as_posix()} if glyph_copy else {})}
            if local_copy.is_remote(video):
                # v1.0.202 (the owner, 2 December: why a copy first?): a
                # video on the storage is read there by the helper - no
                # copy through the laptop
                payload["video"] = str(video)
            else:
                place = queue.files / "k6" / key
                try:
                    place.mkdir(parents=True, exist_ok=True)
                    target = place / ("video" + video.suffix.lower())
                    shutil.copyfile(video, target)
                except OSError:
                    logger.exception(t("log_cdg_copy_failed"), video.name)
                    continue
                payload = mirror.tag(dict(payload, video=target.relative_to(
                    queue.root).as_posix()), "video", video)
            made.put({"id": key, "kind": JOB_KIND, "class": "k6:read",
                      "needs": ["ffmpeg", "ocr", "ocr3", "parseq"],
                      "label": video.stem[:60], "payload": payload})
        made.put(None)

    portion = {"out": 0, "in": 0, "done": False}

    def feed() -> list | None:
        out = []
        while portion["out"] + len(out) - portion["in"] < AHEAD:
            try:
                job = made.get_nowait()
            except queues.Empty:
                break
            if job is None:
                portion["done"] = True
                break
            out.append(job)
        portion["out"] += len(out)
        if portion["done"] and not out:
            return None
        return out

    steps = test_panel.Steps(report, CODE, len(videos) + len(rest),
                             forecast=work_queue.forecaster(queue, version))
    rows: dict[str, dict] = {}
    rest_rows: dict[str, dict] = {}
    doubts: dict[str, list] = {}
    missing: dict[str, list] = {}
    failed = [0]
    letters = [0]
    from . import video_glyphs

    def on_answer(answer: dict) -> None:
        portion["in"] += 1
        job = answer["job"]
        name = job["payload"]["name"]
        # only the copy in the work folder goes (v1.0.202: a video read
        # where it lies on the storage is never touched)
        copy = Path(job["payload"]["video"])
        if not copy.is_absolute() and not local_copy.is_remote(copy) and \
                copy.parts[:1] == ("files",):
            shutil.rmtree(queue.root / copy.parent, ignore_errors=True)
        steps.tick(kind=job.get("class"))
        before = done_before.get(name)
        if answer.get("replayed") and before is not None:
            # v1.0.217: what it gave then, without reading it again
            if before.get("rest"):
                rest_rows[name] = before["row"]
            else:
                rows[name] = before["row"]
                if before.get("doubts"):
                    doubts[name] = before["doubts"]
            if before.get("lost"):
                missing[name] = before["lost"]
            return
        result = dict(answer.get("result") or {})
        video = by_name.get(name)
        # v1.0.164 (23 November: K.6 fell over on an answer of another
        # form): an answer that is not of this test counts as failed
        if video is None or not isinstance(result.get("read"), dict):
            failed[0] += 1
            return
        row, found = judge(lines_of(video, name), result["read"])
        lost = missed(lines_of(video, name), result.get("extra") or [],
                      rest[name]["known"] if name in rest else None)
        row["extra_lines"] = len(lost)
        if lost:
            missing[name] = lost
        letters[0] += video_glyphs.learn(
            glyph_place,
            [pair for got in result["read"].values()
             if isinstance(got, dict) for pair in got.get("glyphs") or []])
        checks = [got["glyph_check"] for got in result["read"].values()
                  if isinstance(got, dict) and got.get("glyph_check")]
        if checks:
            video_glyphs.measure(glyph_place, checks)
        if name in rest:
            keep_readers(queue, name, lines_of(video, name), result["read"])
            rest_rows[name] = dict(row, file=name)
            keep_row(queue, version, {"name": name, "rest": True,
                                      "row": rest_rows[name], "lost": lost})
            return
        rows[name] = dict(row, file=name)
        if found:
            doubts[name] = found
        keep_row(queue, version, {"name": name, "row": rows[name],
                                  "doubts": found, "lost": lost})

    copier = threading.Thread(target=copy_all, daemon=True)
    copier.start()
    handlers = {JOB_KIND: run_round}
    try:
        work_queue.run_jobs(queue, [], version, handlers, on_answer,
                            cancelled,
                            local_accept=work_queue.accept_for(local,
                                                               handlers),
                            can=sorted(local), test=CODE, feed=feed,
                            feed_kinds=[JOB_KIND])
    finally:
        while copier.is_alive():
            try:
                made.get_nowait()
            except queues.Empty:
                pass
            copier.join(timeout=0.2)
    try:
        with (folder / OVERVIEW).open("w", encoding="utf-8-sig",
                                      newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(COLUMNS)
            for row in sorted(rows.values(), key=lambda r: (
                    -int(r.get("neither_alike") or 0), r["file"])):
                writer.writerow([row.get(key, "") for key in COLUMNS])
        (folder / DOUBTS).write_text(json.dumps(doubts, ensure_ascii=False,
                                                indent=1), encoding="utf-8")
        (folder / MISSED).write_text(json.dumps(missing, ensure_ascii=False,
                                                indent=1), encoding="utf-8")
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)
    return report_text(rows, failed[0]) + "\n\n" + t("k6_rest").format(
        videos=len(rest_rows), words=sum(int(r.get("words") or 0)
                                         for r in rest_rows.values()),
        seen=sum(int(r.get("both_right") or 0) + int(r.get("parseq_right")
                                                     or 0)
                 + int(r.get("rapid_right") or 0)
                 for r in rest_rows.values())) + "\n\n" + more_text(
        list(rows.values()) + list(rest_rows.values()), letters[0],
        karafun_check.readers_dir(queue).parent)


def more_text(rows: list, learned: int, place: Path) -> str:
    """v1.0.167: what the new ways gave (D, F, C)."""
    from . import video_glyphs

    total = {key: sum(int(row.get(key) or 0) for row in rows)
             for key in COLUMNS[9:]}
    table = video_glyphs.load(place)
    return t("k6_more").format(
        wipe_lines=total["wipe_lines"], wipe_words=total["wipe_words"],
        wipe_close=total["wipe_close"], tried_line=total["wipe_tried"],
        timed_line=total["wipe_timed"], extra=total["extra_lines"],
        videos=sum(1 for row in rows if row.get("extra_lines")),
        tried=total["glyph_tried"], cut=total["glyph_lines"],
        learned=learned, letters=sum(
            1 for name, letters in table.items()
            if name != video_glyphs.MEASURE and isinstance(letters, dict)
            for entry in letters.values()
            if int(entry.get("n") or 0) >= video_glyphs.ENOUGH)) + \
        "\n\n" + t("k6_glyphs").format(
            fonts=video_glyphs.fonts(table),
            right=total["glyph_right"], read=total["glyph_read"],
            share=round(100.0 * total["glyph_right"] / total["glyph_read"],
                        1) if total["glyph_read"] else 0,
            state=t("k6_glyphs_trusted") if video_glyphs.trusted(table)
            else t("k6_glyphs_not_yet").format(
                words=video_glyphs.TRUSTED_WORDS,
                share=round(100 * video_glyphs.TRUSTED)))
