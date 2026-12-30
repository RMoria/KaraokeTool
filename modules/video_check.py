"""K.1: the KaraFun videos read towards 100 % (v1.0.79).

The owner: "Ook een begin maken van tests om de karafun video's 100% te
krijgen" - the way of the karaoke CDs (:mod:`modules.cdg_done`):

* every KaraFun video (in a ``karafun`` folder of the videos, or made by
  KaraFun by :mod:`modules.video_makers`) is read by the video reader
  (the rounds of 1.5.21, :func:`modules.video_trial.run_round`: a video
  measured before is only judged again);
* every word is held against the song's lyrics and the word list of its
  language (:mod:`modules.text_check`); a word read almost right is put
  right by the lyrics;
* a video is complete when every line of the lyrics was found, every word
  read is confirmed and every word has its time from the colour front;
* ``video_check/nakijken.csv`` lists what is not, and per video
  ``<name>_nakijken_<n>.png`` shows those lines as the video has them,
  with what was read and why under each;
* a complete video gets ``.txt`` and ``.timing.json`` (v1.0.80: and its
  sound unchanged, :func:`keep_sound`) and goes to ``karafun_read``
  beside the videos folder - out of the tests; nothing there is
  overwritten.

The pictures hold the song's text and stay on this computer.
"""
from __future__ import annotations

import collections
import csv
import json
import re
import logging
import queue as queue_module
import shutil
import threading
import os
import time
from pathlib import Path
from typing import Sequence

from . import library
from .translations import t

logger = logging.getLogger(__name__)

CODE = "K.1"
FOLDER = "karafun_check"
READ_FOLDER = "karafun_read"
CHECKED = "checked.json"
LINES_PER_SHEET = 12


def check_folder(videos_folder: Path) -> Path:
    return Path(videos_folder) / FOLDER


def read_folder(videos_folder: Path) -> Path:
    return Path(videos_folder).parent / READ_FOLDER


def is_karafun(key: str, makers: dict | None = None) -> bool:
    """A video (its key in the videos folder) is KaraFun's: in a folder
    named so, or made by KaraFun."""
    parts = [part.lower() for part in Path(key).parts[:-1]]
    return "karafun" in parts or "karafun" in str(
        (makers or {}).get(key, "")).lower()


def listing(videos_folder: str) -> dict:
    """v1.0.201: a task for the computer of the storage - the keys of
    every video in the videos folder (nothing opened)."""
    from . import test_board, video_trial

    test_board.running(CODE, phase=t("k_listing"))
    folder = Path(videos_folder)
    return {"keys": [video_trial.video_key(folder, video)
                     for video in video_trial.list_videos(folder)]}


def _listed(context, videos_folder: Path, code: str, cancelled
            ) -> list[Path]:
    """The videos of the folder, listed by the computer of the storage
    (v1.0.201, the owner 2 December: much read of the storage for
    KaraFun only by Pav); by the program itself when it has none."""
    from . import storage_host, test_board, video_trial

    test_board.running(code, phase=t("k_listing"))
    got = storage_host.ask(context, "k_listing",
                           {"videos_folder": str(videos_folder)},
                           cancelled, code)
    keys = (got or {}).get("keys") if got else None
    if keys is None:
        return video_trial.list_videos(videos_folder)
    folder = Path(videos_folder)
    return [folder / key for key in keys]


def from_library(videos_folder: Path) -> list[Path] | None:
    """v1.0.217: the videos under ``videos_folder`` the library knows."""
    return library.paths_under(videos_folder, ("karafun", "video"))


def karafun_videos(videos_folder: Path, makers: dict | None = None,
                   context=None, code: str = CODE,
                   cancelled=lambda: False) -> list[Path]:
    """The KaraFun videos: in a folder named so, or made by KaraFun
    (v1.0.201: with ``context`` the listing is made by the computer of
    the storage)."""
    from . import video_trial

    out = []
    # v1.0.217 (the owner, 3 December: no scan at the start of a test):
    # the videos from the library (modules.library), which the program
    # keeps up to date; listed only while it has none
    every = from_library(videos_folder)
    if every is None:
        every = _listed(context, videos_folder, code, cancelled) \
            if context is not None else \
            video_trial.list_videos(videos_folder)
    for video in every:
        key = video_trial.video_key(videos_folder, video)
        parts = [part.lower() for part in Path(key).parts[:-1]]
        if is_karafun(key, makers) and FOLDER not in parts:
            out.append(video)
    return out


#: v1.0.269 (the owner, 10 December: read the karaoke videos that are not
#: KaraFun's too): the other karaoke videos, read the same way as V.1;
#: nothing moved yet, the results per maker.
OTHER_CODE = "V.1"
#: Folders of the videos folder that hold no karaoke video to read.
NOT_KARAOKE = ("originelen", FOLDER, "karafun_twins", "_to_delete")


def other_videos(videos_folder: Path, makers: dict | None = None,
                 context=None, cancelled=lambda: False) -> list[Path]:
    """The karaoke videos that are not KaraFun's."""
    from . import video_trial

    every = from_library(videos_folder)
    if every is None:
        every = _listed(context, videos_folder, OTHER_CODE, cancelled) \
            if context is not None else \
            video_trial.list_videos(videos_folder)
    out = []
    for video in every:
        key = video_trial.video_key(videos_folder, video)
        parts = [part.lower() for part in Path(key).parts[:-1]]
        if not is_karafun(key, makers) and not any(
                part in NOT_KARAOKE for part in parts):
            out.append(video)
    return out


def maker_of(key: str, makers: dict | None = None) -> str:
    """The maker of a video: as the makers say, else the mark between
    square brackets in its name ("[Sing King]"), else its folder."""
    import re as _re

    found = str((makers or {}).get(key) or "")
    if found:
        return found
    mark = _re.findall(r"\[([^\]]+)\]", Path(key).stem)
    if mark:
        return mark[-1].strip()
    parts = Path(key).parts[:-1]
    return parts[-1] if parts else "-"


def by_maker(rows: list[dict], makers: dict | None = None) -> list[list]:
    """Per maker: videos, read, at 100 %, words, sure words, share."""
    groups: dict = {}
    for row in rows:
        maker = maker_of(str(row.get("video") or ""), makers)
        group = groups.setdefault(maker, [0, 0, 0, 0, 0])
        group[0] += 1
        group[1] += bool(row.get("words"))
        group[2] += row.get("complete") == "yes"
        group[3] += int(row.get("words") or 0)
        group[4] += int(row.get("confirmed") or 0)
    out = [[maker, *numbers, f"{100 * numbers[4] / numbers[3]:.1f}"
            if numbers[3] else ""] for maker, numbers in groups.items()]
    return sorted(out, key=lambda row: -row[1])


def load_checked(videos_folder: Path) -> dict:
    try:
        data = json.loads((check_folder(videos_folder) / CHECKED)
                          .read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def new_videos(videos_folder: Path, makers: dict | None = None
               ) -> list[Path]:
    """The KaraFun videos K.1 never looked at."""
    from . import video_trial

    checked = load_checked(videos_folder)
    return [video for video in karafun_videos(videos_folder, makers)
            if video_trial.video_key(videos_folder, video) not in checked]


# ---------------------------------------------------------------------------
# One video against its lyrics
# ---------------------------------------------------------------------------

#: v1.0.160: a line without a colour front is the echo of a sung line
#: with the same words only within this many seconds of it.
ECHO_NEAR_S = 6.0
#: v1.0.199: a word confirmed by the readers has at least this many
#: letters (one or two letters are read alike too easily).
READERS_LEAST = 3


def check(read, reference, lexicon=frozenset(), off=(), vote: bool = True,
          readers: dict | None = None, cd: list | None = None) -> dict:
    """A reading (:class:`modules.video_lyrics.VideoLyrics`) held against
    the lyrics: the lines with their words put right, confirmed and
    timed; the numbers; what to check; the words put right. v1.0.112:
    ``off`` - steps of :data:`modules.text_check.STEPS` left out, ``vote``
    - the sites' vote (I4); to measure what each does (1.5.21)."""
    from collections import Counter

    from . import lyrics_fetch, text_check, video_lyrics, video_trial

    # v1.0.107 (I4): the sites vote per word; a word two sites have counts
    # as the lyrics' as well
    if vote:
        reference = lyrics_fetch.voted(reference)
    lyric_lines = [str(line) for line in
                   getattr(reference, "lines", None) or []]
    lyrics = []
    for line in lyric_lines:
        lyrics += line.split()
    lyric_set = {text_check.plain(word) for word in lyrics}
    agreed = Counter()
    for name, version in (getattr(reference, "versions", None) or {}).items():
        agreed.update({text_check.plain(word) for line in version
                       for word in str(line).split()})
    lyric_set |= {word for word, many in agreed.items() if many >= 2 and word}
    counts = Counter(text_check.plain(word) for word in lyrics
                     if text_check.plain(word))
    memory: dict = {}
    hows: Counter = Counter()
    lines, review, pairs = [], [], []
    words_total = confirmed = timed = echoes = line_timed = wipe_timed = 0
    # v1.0.160 (the owner, golden set 31: lines missing at 91, 154, 192
    # and 201 s - a chorus line shown again later without a front was
    # taken for the echo of its first time): an echo stands beside its
    # sung line, not anywhere in the song
    fronts = [(_letters(line.text), line.appear, line.vanish)
              for line in read.lines if line.kind == "front"]
    # v1.0.98 (K.1 of 29 October: 63737 words without a colour front,
    # "Music", "Publishing", the title): what stands on the screen before
    # the first sung line or after the last, and credits, is not sung
    sung = [line for line in read.lines if line.kind == "front"]
    # v1.0.121 (the owner: look whether the colour really changes; some
    # videos have no colour running through, only the timing of their
    # lines): a video in which hardly a line has a colour front is timed
    # by its lines - the moment a line comes is the only timing it has
    shown = [line for line in read.lines if not is_credits(line.text)]
    line_video = bool(shown) and len(sung) < LINE_VIDEO_SHARE * len(shown)
    first = min((line.appear for line in sung), default=None)
    # v1.0.124 (the owner: the coloured words keep to a part of the
    # picture; 50 videos: 23 of 252 lines without a front stood outside
    # it, none of them sung): the part where the lines with a front stand
    region = None if line_video else lyric_region(sung)
    singers = _letters(getattr(reference, "artist", "") or "")
    last = max((line.vanish for line in sung), default=None)
    screens = 0
    for number, line in enumerate(read.lines, 1):
        # v1.0.162 (golden set 57: the last line, sung once more without
        # a colour front seen, was taken for the end screen): a line of
        # the same words as a sung line is no title or credits
        again = bool(_letters(line.text)) and any(
            _letters(line.text) == other for other, _a, _v in fronts)
        if line.kind != "front" and (
                is_credits(line.text) or (first is not None and not again
                                          and (
                    line.vanish <= first + EDGE_S or
                    line.appear >= last - EDGE_S)) or
                outside(line.box, region) or
                is_singer(line.text, singers)):
            screens += 1
            continue
        # v1.0.80: a line seen without a colour front that a sung line
        # (with one) holds as well is the line shown before or after it
        # is sung - 765 of the 1668 such lines of the first K.1
        letters = _letters(line.text)
        if line.kind != "front" and letters and any(
                letters in other and line.appear <= vanish + ECHO_NEAR_S
                and line.vanish >= appear - ECHO_NEAR_S
                for other, appear, vanish in fronts):
            echoes += 1
            continue
        texts = line.text.split() if line.text.split() else \
            [w.text for w in line.words]
        read_times = _word_times(line, texts)
        # v1.0.107 (I2/I3): put right in steps; a word that became several
        # (or several that became others) shares the time they had
        groups = text_check.correct_words(
            texts, lyric_lines, lexicon, memory, counts, off) if lyrics else \
            [(k, k, [w], "") for k, w in enumerate(texts)]
        fixed, times, olds = [], [], []
        for g_first, g_last, new_words, how in groups:
            was = " ".join(texts[g_first:g_last + 1])
            if how:
                hows.update(how.split("+"))
            if g_first == g_last and len(new_words) == 1:
                fixed.append(new_words[0])
                times.append(read_times[g_first])
                olds.append(was)
                if text_check.plain(was) != text_check.plain(new_words[0]):
                    pairs.append((text_check.plain(was),
                                  text_check.plain(new_words[0])))
                continue
            spans = [t for t in read_times[g_first:g_last + 1]
                     if t is not None]
            shares = [max(1, len(_letters(w))) for w in new_words]
            begin = spans[0][0] if spans else None
            end = spans[-1][1] if spans else None
            at = 0
            for word, share in zip(new_words, shares):
                fixed.append(word)
                olds.append(was)
                if begin is None:
                    times.append(None)
                else:
                    a = begin + (end - begin) * at / sum(shares)
                    at += share
                    b = begin + (end - begin) * at / sum(shares)
                    times.append((round(a, 3), round(b, 3), True))
        by_line = by_wipe = False
        if line.kind == "front":
            times = fill_times(fixed, times, line.appear, line.vanish)
        else:
            # v1.0.164 (the owner: a line without colour gets the timing
            # of the line - the whole video only when it has none at
            # all): its words shared over the time the line is shown
            times = line_times(fixed, line.appear, line.vanish)
            by_line = not line_video
            # v1.0.167 (D): the colour K.6 measured running through the
            # line gives its words their own time
            wiped = ((readers or {}).get("wipe") or {}).get(
                f"{float(line.appear):.1f}") if by_line else None
            if isinstance(wiped, dict) and \
                    len(wiped.get("starts") or ()) == len(fixed):
                starts = [float(v) for v in wiped["starts"]]
                ends = starts[1:] + [float(wiped.get("end") or
                                           starts[-1] + 0.5)]
                times = [(round(a, 3), round(max(b, a + 0.05), 3), False)
                         for a, b in zip(starts, ends)]
                by_line, by_wipe = False, True
                wipe_timed += 1
            line_timed += int(by_line)
        out_words = []
        # v1.0.199 (the owner: KaraFun reliably to 100 %): a word K.1 read
        # that another reader (PARSeq or RapidOCR, K.6) read as well at
        # this line is confirmed by the readers - two readers that do not
        # share their faults agree on what the screen shows
        agreed = set(((readers or {}).get(f"{float(line.appear):.1f}")
                      or ())) if isinstance(readers, dict) else set()
        for index, (was, now) in enumerate(zip(olds, fixed)):
            source = text_check.confirmed(now, lyric_set, lexicon)
            if not source and len(text_check.plain(now)) >= READERS_LEAST \
                    and text_check.plain(now) in agreed:
                source = "readers"
            has_time = times[index] is not None
            word = {"text": now}
            if has_time:
                word.update(start=times[index][0], end=times[index][1])
                if times[index][2]:
                    word["estimated"] = True
                if by_line:
                    word["timing"] = "line"
                elif by_wipe:
                    word["timing"] = "wipe"
                timed += 1
            if source:
                word["confirmed"] = source
                confirmed += 1
            if now != was:
                word["read"] = was
            words_total += 1
            why = "" if source and has_time else \
                "unconfirmed" if not source else \
                "no_front" if line.kind != "front" and not line_video \
                else "no_time"
            if why:
                review.append([number, f"{line.appear:.2f}", was, now, why])
            out_words.append(word)
        lines.append({"text": " ".join(fixed), "appear": line.appear,
                      "vanish": line.vanish, "kind": line.kind,
                      "box": list(line.box), "words": out_words,
                      **({"timing": "line"} if by_line else {})})
    # v1.0.125 (the owner, 9 November: "100% moet betrouwbaar zijn" - 890
    # of 933 videos at 100 % had a word where the lyrics have another,
    # "che" for "the" 3274 times): a word that stands where the lyrics
    # have another word is not confirmed, whatever word list knows it
    # v1.0.166 (the owner: the CD versions of the KaraFun songs as a
    # comparison): a word a karaoke CD of the same song read and
    # confirmed at the same place of its line is confirmed by that CD
    if cd:
        confirmed += by_cd(lines, cd)
    flat = [word for line in lines for word in line["words"]]
    where = [line for line in lines for _word in line["words"]]
    differs = text_check.differing(
        [text_check.plain(word["text"]) for word in flat],
        [text_check.plain(word) for word in lyrics]) if lyrics else []
    # v1.0.165 (the owner: K.6 over every video): a word PARSeq or rapid
    # read on the screen as it stands here is the video's word, whatever
    # the lyrics have at its place
    seen = readers or {}
    differs = [(index, right) for index, right in differs
               if text_check.plain(flat[index]["text"]) not in
               seen.get(f"{float(where[index]['appear']):.1f}", ())
               and not flat[index].get("cd")]
    for index, right in differs:
        word = flat[index]
        if word.pop("confirmed", None):
            confirmed -= 1
        word["differs"] = right
        review.append(["-", f"{word.get('start', 0.0):.2f}", word["text"],
                       right, "differs"])
    # v1.0.168 (the owner: the lines by their colours, K.10): the colour
    # gives the lines the time they came and went, and the lines the
    # reading missed that the lyrics hold
    colour = (readers or {}).get("colour")
    colour_counts = {}
    if colour:
        from . import video_colour

        colour_counts = video_colour.apply(lines, colour, lyric_lines)
        for line in lines:
            if line.get("kind") != "colour":
                continue
            for word in line["words"]:
                words_total += 1
                timed += 1
                source = text_check.confirmed(word["text"], lyric_set,
                                              lexicon)
                if source:
                    word["confirmed"] = source
                    confirmed += 1
                else:
                    review.append(["-", f"{word['start']:.2f}", word["text"],
                                   word["text"], "unconfirmed"])
    fixed_read = video_lyrics.VideoLyrics(read.path, read.duration, [
        video_lyrics.LyricLine(line["text"], line["appear"],
                               line["vanish"], line["kind"])
        for line in lines])
    numbers = {"lines_read": len(lines), "words": words_total,
               "confirmed": confirmed, "timed": timed,
               "put_right": len(pairs), "echoes": echoes,
               "screens": screens, "differs": len(differs),
               "line_timed": line_timed, "wipe_timed": wipe_timed,
               **colour_counts,
               "timing": "line" if line_video else "front",
               # v1.0.107: by what the words were put right (I2/I3), and
               # how many words the sites' vote changed (I4)
               "put_right_by": dict(hows),
               "voted": int((getattr(reference, "scores", None) or {})
                            .get("voted_words", 0))}
    if reference is not None and getattr(reference, "lines", None):
        found = video_trial.compare(fixed_read, reference)
        numbers.update(reference_lines=found.reference_lines,
                       covered=found.covered,
                       coverage=round(100 * found.coverage, 1))
        missing = found.reference_lines - found.covered
        if missing:
            review.append(["-", "", "", "", f"lines_missing:{missing}"])
    else:
        numbers.update(reference_lines=0, covered=0, coverage=0.0)
        review.append(["-", "", "", "", "no_lyrics"])
    # v1.0.98 (K.1 of 29 October: 0 of 3659 videos at 100%): the lyrics
    # of a site often hold lines a video does not sing - at most a tenth
    # of them may be missing, as for the karaoke CDs; a video whose song no
    # site has is complete when every word is confirmed (a word list) and
    # timed (the owner: "checked against lyrics or dictionaries")
    reference_lines = numbers["reference_lines"]
    covered_enough = (not reference_lines and words_total) or (
        reference_lines and reference_lines - numbers["covered"]
        <= MISSING_SHARE * reference_lines)
    # v1.0.119 (5 November: 978 videos read, confirmed and timed to the
    # last word failed only because the site had more lines - verses the
    # KaraFun version does not sing): lines of the lyrics the video leaves
    # out are no reason, as long as the video has no room where they could
    # have been (a screen not read)
    # v1.0.164 (24 November: 6360 videos stopped here, median 10 lines of
    # the lyrics not on the video; in the golden set a scan of every two
    # seconds found the screens' lines all in our text): the rule of the
    # room, whatever else is open
    if not covered_enough and reference_lines and words_total:
        numbers["left_out_room"] = left_out_room(lines, reference)
        covered_enough = numbers["left_out_room"] == 0
    # v1.0.130: kept, so the task's answers can make a video complete
    numbers["covered_enough"] = bool(covered_enough)
    # v1.0.125: 100 % only against lyrics - a word list alone is no proof
    numbers["complete"] = "yes" if (
        reference_lines and covered_enough and words_total and
        confirmed == words_total and timed == words_total) else ""
    return {"lines": lines, "numbers": numbers, "review": review,
            "pairs": pairs}


#: v1.0.119: the seconds a line of the lyrics takes on the screen at
#: least: lines left out where the video has this much room per line
#: between the lines around them may be a screen that was not read.
LEFT_OUT_S = 3.0


def left_out_room(lines: list[dict], reference) -> int:
    """v1.0.119: lines of the lyrics the video does not show, left out
    BETWEEN two lines it does show, where the video has the time for
    them (:data:`LEFT_OUT_S` each) - a screen that may not have been
    read. Lines before the first or after the last line shown, and lines
    left out where the video goes straight on, are a shorter version."""
    from . import video_trial

    real = [line for line in getattr(reference, "lines", None) or []
            if line]
    if not real:
        return 0
    shown = []
    for line in lines:
        text = str(line.get("text") or "")
        score, where = video_trial._best(text, real)
        if score < video_trial.LINE_MATCH:
            where = video_trial._piece_of(text, real)
        if where >= 0:
            shown.append((float(line.get("appear") or 0.0),
                          float(line.get("vanish") or 0.0), where))
    shown.sort()
    seen = {where for _a, _v, where in shown}
    room = 0
    for (_a1, end, one), (start, _v2, two) in zip(shown, shown[1:]):
        between = [n for n in range(one + 1, two) if n not in seen]
        if between and start - end >= LEFT_OUT_S * len(between):
            room += len(between)
    return room


#: v1.0.98: a line without a colour front this near the first sung line
#: or the last counts as the screen before or after the song.
EDGE_S = 0.5
#: v1.0.98: the share of the lyrics' lines a complete video may miss.
MISSING_SHARE = 0.1
_CREDITS = re.compile(
    r"(?i)\b(music|publishing|written by|composed|lyrics by|words by|"
    r"karafun|karaoke version|copyright|all rights|records|"
    r"licen[cs]ed|courtesy)\b|©|\(c\)\s*\d{4}")


#: v1.0.99: lyrics of which less of the lines than this (percent) stand
#: on the video belong to another song.
WRONG_LYRICS = 15.0


#: v1.0.121: lyrics of another artist (found by the title or by the
#: video's own lines - a cover, a film's song, a standard) are taken only
#: when this share of their lines stands on the video.
ELSEWHERE_FITS = 50.0
#: v1.0.121: at most this many songs of each search are fetched.
SEARCH_HITS = 2
#: v1.0.121: a fit this good ends the looking.
FITS_WELL = 90.0


def _sung_text(read, lines: int = 2) -> str:
    """The first lines of the video with a colour front and 3 words or
    more - to look the song up by."""
    out = []
    for line in read.lines:
        if line.kind == "front" and len(line.text.split()) >= 3 and \
                not is_credits(line.text):
            out.append(line.text)
        if len(out) >= lines:
            break
    return " ".join(out)


#: v1.0.166: a line of a CD is the video's line when their words agree
#: this much.
CD_LINE_FITS = 0.6


def by_cd(lines: list, cd: list) -> int:
    """v1.0.166: the words of ``lines`` (K.1's) that a CD of the song has at
    their place in its best fitting line, read and confirmed there
    (``cd``: per line ``[[plain word, read], ...]``) - marked ``cd`` and
    confirmed by it when nothing confirmed them. Returns how many were not
    confirmed before."""
    from difflib import SequenceMatcher

    from . import text_check

    cd_lines = [[(str(w), bool(ok)) for w, ok in line] for line in cd
                if line]
    added = 0
    for line in lines:
        words = line.get("words") or []
        plains = [text_check.plain(word.get("text", "")) for word in words]
        best, fit = None, CD_LINE_FITS
        for other in cd_lines:
            ratio = SequenceMatcher(None, plains, [w for w, _ok in other],
                                    autojunk=False).ratio()
            if ratio >= fit:
                best, fit = other, ratio
        if best is None:
            continue
        matcher = SequenceMatcher(None, plains, [w for w, _ok in best],
                                  autojunk=False)
        for op, a0, a1, b0, _b1 in matcher.get_opcodes():
            if op != "equal":
                continue
            for k in range(a1 - a0):
                if not best[b0 + k][1]:
                    continue
                word = words[a0 + k]
                word["cd"] = True
                if not word.get("confirmed"):
                    word["confirmed"] = "cd"
                    added += 1
    return added


def cd_index(videos_folder: Path, wanted: set | None = None,
             timings: bool = True, readings: bool = True,
             out: dict | None = None) -> dict:
    """v1.0.166: the karaoke CDs by song (``counterpart_check``'s key of
    artist and title): ``{key: [line [[plain word, read], ...]]}`` - the
    ones at 100 % (every word read) and the readings of the others (their
    read words). v1.0.219: ``timings`` (files at 100 %, on the storage)
    and ``readings`` (in the register, on the program's computer) apart,
    added to ``out``."""
    from . import cdg_text, cdg_truth, counterpart_check, text_check
    from .cdg_glyphs import counts_as_read

    discs_folder = Path(videos_folder) / cdg_truth.CD_FOLDER
    out = {} if out is None else out

    def needed(stem: str) -> bool:
        # v1.0.199: only the songs asked for (the readings of 90,000 CDs
        # were read for 7,800 videos)
        return wanted is None or counterpart_check._names(stem)[0] in wanted

    def add(stem: str, lines: list) -> None:
        if any(lines):
            out.setdefault(counterpart_check._names(stem)[0], []).extend(
                lines)

    done = read_folder(Path(videos_folder)).parent / "karaokecd_read"
    for path in sorted(done.glob("*.timing.json")) \
            if timings and done.is_dir() else []:
        if not needed(path.name[:-len(".timing.json")]):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        add(path.name[:-len(".timing.json")], [
            [[text_check.plain(w.get("text")), True]
             for w in line.get("words") or [] if text_check.plain(
                 w.get("text"))]
            for line in data.get("lines") or [] if isinstance(line, dict)])
    for stem in sorted(cdg_text.kept_stems(discs_folder)) if readings \
            else []:
        if not needed(stem):
            continue
        song = (cdg_text.raw(discs_folder, discs_folder / (stem + ".cdg"))
                or {}).get("song") or {}
        add(stem, [
            [[text_check.plain(w.get("text")), counts_as_read(w)]
             for w in line.get("words") or [] if text_check.plain(
                 w.get("text"))]
            for line in song.get("lines") or []
            if line.get("kind") != "instruction"])
    return out


def cd_lines(videos_folder: str, stems: list, readings: bool = True
             ) -> dict:
    """v1.0.199 (the owner: what is read much of the storage, by Pav): a
    task for the computer of the storage - :func:`cd_index` of the songs
    of ``stems``."""
    from . import counterpart_check, test_board

    test_board.running(CODE, phase=t("k1_cd_lines"))
    wanted = {counterpart_check._names(stem)[0] for stem in stems}
    return {"cds": cd_index(Path(videos_folder), wanted,
                            readings=readings)}


def readers_dir(queue) -> Path:
    """v1.0.165: what K.6 found the readers read, per video."""
    return finished_dir(queue).parent / "readers"


#: v1.0.220: the places in the register of what K.6's readers read per
#: video and of K.1's judgement per video (by the name of the video).
READERS_PLACE, READS_PLACE = "k6_readers", "k1_read"


def _readers_path(queue, key: str) -> Path:
    """Where K.6's readers were kept as a file before v1.0.220."""
    from . import work_queue

    return readers_dir(queue) / f"{work_queue.job_id(key)}.json"


def kept_readers(queue, key: str) -> dict:
    """``{line appear (0.1 s): [plain words a reader read as they
    stand]}`` of a video, from K.6; empty when K.6 did not read it
    (v1.0.220: in the register)."""
    from . import song_store

    found = song_store.kept(READERS_PLACE, Path(key).name,
                            _readers_path(queue, key))
    return found if isinstance(found, dict) else {}


def keep_readers(queue, key: str, seen: dict) -> None:
    """v1.0.220: what K.6's readers read of a video (and K.10's lines by
    their colours), in the register."""
    from . import song_store

    song_store.keep(READERS_PLACE, Path(key).name, seen,
                    _readers_path(queue, key), "k6")


def _other_lyrics(read, artist: str, title: str, found: dict | None,
                  language_packs, lyrics_fetch, sites=None) -> dict:
    """v1.0.99, v1.0.121 (the owner: songs without lyrics - "kijk of jij
    ze wel kan vinden"; of 400 KaraFun videos without lyrics, 168 had a
    site text that fitted, mostly the one the comparison of the sites had
    dropped, and many others are covers, film songs and standards whose
    lyrics stand under the original artist): the best fitting of, in
    turn, the texts of every site that gave one (``sites``), the other
    ways to ask for the song, the songs a search finds by the title, and
    those it finds by the video's own lines. Without lyrics when none
    fits; ``wrong_lyrics`` when lyrics were there but did not fit."""
    best, how = None, ""

    def judge(other, way: str, least: float) -> bool:
        nonlocal best, how
        if other is None or not getattr(other, "lines", None):
            return False
        text = " ".join(other.lines)
        from . import dialect

        lexicon = dialect.lexicon(language_packs.detect(text), text)
        tried = check(read, other, lexicon)
        coverage = tried["numbers"].get("coverage", 0.0)
        if coverage >= least and (best is None or coverage >
                                  best["numbers"]["coverage"]):
            best, how = tried, way
        return best is not None and \
            best["numbers"]["coverage"] >= FITS_WELL

    for name, lines in sorted((sites or {}).items()):
        if judge(lyrics_fetch.Reference(artist, title, list(lines), [name]),
                 f"site:{name}", WRONG_LYRICS):
            break
    # a site of the song that fits is the song: no searching further
    if best is None:
        tries = [(a, b, "variant", WRONG_LYRICS) for a, b in
                 lyrics_fetch.search_variants(artist, title)]
        singer = lyrics_fetch.performer(artist)
        searches = [(f"{singer} {title}" if singer else title, "title"),
                    (_sung_text(read), "text")]
        done = False
        for other_artist, other_title, way, least in tries:
            try:
                other = lyrics_fetch.fetch_one(other_artist, other_title)
            except Exception:  # noqa: BLE001 - one query
                continue
            judge(other, way, least)
            if best is not None:
                done = True
                break
        for query, way in ([] if done else searches):
            if not query.strip():
                continue
            for other_artist, other_title in lyrics_fetch.search_by_text(
                    query, limit=SEARCH_HITS):
                try:
                    other = lyrics_fetch.fetch_one(other_artist, other_title)
                except Exception:  # noqa: BLE001 - one query
                    continue
                if judge(other, f"{way}: {other_artist} - {other_title}",
                         ELSEWHERE_FITS):
                    done = True
                    break
            if done:
                break
    if best is not None:
        best["numbers"]["lyrics_from"] = how[:120]
        return best
    language = language_packs.detect(" ".join(line.text
                                              for line in read.lines))
    alone = check(read, None, language_packs.words(language))
    if found is not None:
        alone["numbers"]["wrong_lyrics"] = "yes"
    return alone


def fill_times(words: Sequence[str], times: list, appear: float,
               vanish: float) -> list:
    """v1.0.113 (the owner: KaraFun to 100 %; 93 % of the words had a
    time): a word of a sung line without a time of its own gets one
    between the words around it that have one, shared by its letters
    (marked as estimated) - only when the line has at least one word with
    a time; the line's appearing and vanishing bound the ends."""
    known = [k for k, found in enumerate(times) if found is not None]
    if not known or len(known) == len(times):
        return times
    out = list(times)
    k = 0
    while k < len(out):
        if out[k] is not None:
            k += 1
            continue
        end = k
        while end < len(out) and out[end] is None:
            end += 1
        begin = out[k - 1][1] if k > 0 else max(
            float(appear), out[end][0] - 0.4 * (end - k)) \
            if end < len(out) else float(appear)
        stop = out[end][0] if end < len(out) else min(
            float(vanish), begin + 0.4 * (end - k))
        if stop <= begin:
            k = end
            continue
        shares = [max(1, len(_letters(w))) for w in words[k:end]]
        at = begin
        for index, share in zip(range(k, end), shares):
            step = (stop - begin) * share / sum(shares)
            out[index] = (round(at, 3), round(at + step, 3), True)
            at += step
        k = end
    return out


#: v1.0.121: a video whose lines have a colour front less often than
#: this share is timed by its lines.
LINE_VIDEO_SHARE = 0.1


def line_times(words: Sequence[str], appear: float, vanish: float) -> list:
    """v1.0.121: the words of a line in a video without colour fronts,
    timed from the moment the line comes to the moment it goes, shared by
    their letters (estimated)."""
    shares = [max(1, len(_letters(w))) for w in words]
    total, at, out = sum(shares) or 1, float(appear), []
    span = max(0.0, float(vanish) - float(appear))
    for share in shares:
        step = span * share / total
        out.append((round(at, 3), round(at + step, 3), True))
        at += step
    return out


#: v1.0.124: the part of the picture with the sung lines is widened by
#: this share of a line's height; it is known from this many lines with a
#: colour front (of two words or more), the outer 2% left out
REGION_PAD = 0.5
REGION_LEAST = 5
REGION_OUTER = 50


#: v1.0.160: lines whose middles lie this many line heights apart at
#: most belong to one block; a block with this many lines counts.
REGION_BAND_GAP = 2.5
REGION_BAND_LEAST = 2


def lyric_region(sung) -> tuple | None:
    """Where in the picture the lines with a colour front stand (x0, y0,
    x1, y1), widened; ``None`` when too few lines tell."""
    boxes = [tuple(line.box) for line in sung
             if len(tuple(line.box)) == 4 and line.box[3] > line.box[1]
             and len(str(line.text).split()) >= 2]
    if len(boxes) < REGION_LEAST:
        return None
    heights = sorted(b[3] - b[1] for b in boxes)
    pad = REGION_PAD * heights[len(heights) // 2]
    k = len(boxes) // REGION_OUTER
    edge = [sorted(b[i] for b in boxes) for i in range(4)]
    top, bottom = edge[1][k], edge[3][-1 - k]
    # v1.0.160 (the owner: KaraFun puts its lines now in the middle, now
    # at the top - read per block): the height of every block of lines
    # (lines that lie close above one another) with two lines or more,
    # not the middle of all of them, so a block of few lines is not cut off
    bands: list[list] = []
    for box in sorted(boxes, key=lambda b: (b[1] + b[3]) / 2):
        middle = (box[1] + box[3]) / 2
        if bands and middle - bands[-1][-1] <= \
                REGION_BAND_GAP * heights[len(heights) // 2]:
            bands[-1].append(middle)
            bands[-1][0] = (min(bands[-1][0][0], box[1]),
                            max(bands[-1][0][1], box[3]))
        else:
            bands.append([(box[1], box[3]), middle])
    kept = [band[0] for band in bands if len(band) - 1 >= REGION_BAND_LEAST]
    if kept:
        top = min(top, min(low for low, _high in kept))
        bottom = max(bottom, max(high for _low, high in kept))
    return (edge[0][k] - pad, top - pad, edge[2][-1 - k] + pad,
            bottom + pad)


def outside(box, region) -> bool:
    """Does the middle of ``box`` stand outside ``region``?"""
    if region is None or len(tuple(box)) != 4 or box[2] <= box[0]:
        return False
    x = (box[0] + box[2]) / 2
    y = (box[1] + box[3]) / 2
    return not (region[0] <= x <= region[2] and region[1] <= y <= region[3])


def is_singer(text: str, singers: str) -> bool:
    """v1.0.124: a line that is only the name of a singer of the song
    (a duet shows who sings), from the artist of the song."""
    letters = _letters(text)
    return len(letters) >= 4 and bool(singers) and letters in singers


def is_credits(text: str) -> bool:
    """v1.0.98: a line of the credits screen."""
    return bool(_CREDITS.search(str(text)))


def _letters(text: str) -> str:
    import re

    return re.sub(r"[^\w]", "", str(text).lower())


def _word_times(line, texts: list[str]) -> list:
    """The time of every word of a line with a colour front: ``(start,
    end, estimated)`` or ``None``. v1.0.80: when the front gave fewer
    words than the line has (207 lines of the first K.1, mostly one or
    two short), the words it gave are matched by their letters and the
    others get their time from their place between them, by their
    letters (``estimated``)."""
    import difflib

    if line.kind != "front" or not line.words:
        return [None] * len(texts)
    measured = list(line.words)
    out: list = [None] * len(texts)
    matcher = difflib.SequenceMatcher(
        None, [_letters(w.text) for w in measured],
        [_letters(text) for text in texts], autojunk=False)
    for block in matcher.get_matching_blocks():
        for k in range(block.size):
            word = measured[block.a + k]
            out[block.b + k] = (word.start, word.end, False)
    if all(item is not None for item in out):
        return out
    first, last = measured[0].start, measured[-1].end
    index = 0
    while index < len(texts):
        if out[index] is not None:
            index += 1
            continue
        stop = index
        while stop < len(texts) and out[stop] is None:
            stop += 1
        begin = out[index - 1][1] if index > 0 else first
        end = out[stop][0] if stop < len(texts) else last
        if end <= begin:
            end = begin + 0.05 * (stop - index)
        sizes = [max(1, len(_letters(texts[k]))) for k in range(index, stop)]
        total = float(sum(sizes))
        at = begin
        for k, size in zip(range(index, stop), sizes):
            span = (end - begin) * size / total
            out[k] = (round(at, 3), round(at + span, 3), True)
            at += span
        index = stop
    return out


def timing(lines: Sequence[dict]) -> dict:
    """Lines and words with their times, as the CDs have them."""
    out = []
    for line in lines:
        words = [w for w in line["words"] if "start" in w]
        out.append({"start": words[0]["start"] if words else line["appear"],
                    "end": words[-1]["end"] if words else line["vanish"],
                    "appear": line["appear"], "vanish": line["vanish"],
                    "text": line["text"],
                    "words": [{"text": w["text"], "start": w["start"],
                               "end": w["end"]} for w in words]})
    return {"lines": out}


# ---------------------------------------------------------------------------
# Pictures of the lines to check
# ---------------------------------------------------------------------------

def review_sheet(clip: Path, lines: Sequence[dict], target: Path) -> int:
    """The lines with a word to check, cut out of the video at the moment
    they stand there, with what was read under each."""
    from PIL import Image, ImageDraw

    from . import ffmpeg, proc

    wanted = [line for line in lines if any(
        not w.get("confirmed") or "start" not in w for w in line["words"])]
    if not wanted or not Path(clip).exists():
        return 0
    pieces = []
    for line in wanted:
        moment = (float(line["appear"]) + float(line["vanish"])) / 2
        frame = target.with_name(target.stem + "_frame.png")
        try:
            proc.run([ffmpeg._tool("ffmpeg"), "-y", "-v",
                      "error", "-ss", f"{moment:.2f}", "-i", str(clip),
                      "-frames:v", "1", str(frame)], check=True,
                     timeout=60)
            picture = Image.open(frame).convert("RGB")
        except Exception:  # noqa: BLE001 - one line, not the sheet
            continue
        x0, y0, x1, y1 = (line.get("box") or [0, 0, 0, 0])[:4]
        if x1 <= x0 or y1 <= y0:
            x0, y0, x1, y1 = 0, 0, picture.width, picture.height
        crop = picture.crop((max(0, x0 - 8), max(0, y0 - 6),
                             min(picture.width, x1 + 8),
                             min(picture.height, y1 + 6)))
        note = " ".join(
            w["text"] + ("" if w.get("confirmed") else " (?)") +
            ("" if "start" in w else " (-t)") for w in line["words"])
        pieces.append((crop, note))
        try:
            frame.unlink()
        except OSError:
            pass
    count = 0
    for page in range(0, len(pieces), LINES_PER_SHEET):
        part = pieces[page:page + LINES_PER_SHEET]
        width = max(max(c.width for c, _n in part), 600)
        height = sum(c.height + 30 for c, _n in part)
        sheet = Image.new("RGB", (width, height), "white")
        draw = ImageDraw.Draw(sheet)
        y = 0
        for crop, note in part:
            sheet.paste(crop, (0, y))
            draw.text((4, y + crop.height + 4), note, fill=(200, 30, 30))
            y += crop.height + 30
        sheet.save(target.with_name(
            f"{target.stem}_{page // LINES_PER_SHEET + 1}{target.suffix}"))
        count += len(part)
    return count


# ---------------------------------------------------------------------------
# A complete video out of the tests
# ---------------------------------------------------------------------------

#: v1.0.111: the sound of a complete video is taken over unchanged (the
#: owner: no mp3 needed, keep what YouTube gave): its file type by codec.
SOUND_SUFFIX = {"aac": ".m4a", "alac": ".m4a", "opus": ".opus",
                "mp3": ".mp3", "vorbis": ".ogg", "flac": ".flac"}
#: Every sound K.1 keeps or kept (mp3 up to v1.0.110).
SOUND_SUFFIXES = (".mp3", ".m4a", ".opus", ".ogg", ".flac", ".mka")


def sound_of(folder: Path, stem: str) -> Path | None:
    """The kept sound of a finished video, whatever its type."""
    return next((Path(folder) / (stem + ext) for ext in SOUND_SUFFIXES
                 if (Path(folder) / (stem + ext)).exists()), None)


def keep_sound(video: Path, folder: Path, stem: str) -> Path | None:
    """The sound of a video beside its text, unchanged (``-c:a copy``):
    aac as .m4a, opus as .opus (others as their own type, or .mka);
    checked against the video's length. ``None`` when it failed."""
    from . import ffmpeg, proc

    try:
        sound = ffmpeg.probe(Path(video))
    except Exception:  # noqa: BLE001 - no sound, nothing kept
        return None
    suffix = SOUND_SUFFIX.get(str(sound.codec).lower(), ".mka")
    target = Path(folder) / (stem + suffix)
    spare = target.with_name(stem + ".part" + suffix)
    try:
        proc.run([ffmpeg._tool("ffmpeg"), "-y", "-v", "error", "-i",
                  str(video), "-vn", "-map", "0:a:0", "-c:a", "copy",
                  str(spare)], check=True, timeout=1800)
        made = ffmpeg.probe(spare)
        if abs(made.duration - sound.duration) > 1.0:
            raise ValueError(t("err_karafun_sound_length").format(
                made=round(made.duration, 1),
                video=round(sound.duration, 1)))
        spare.replace(target)
        return target
    except Exception as exc:  # noqa: BLE001 - the video stays
        logger.warning(t("log_karafun_sound_failed"), Path(video).name,
                       str(exc)[:200])
        try:
            spare.unlink()
        except OSError:
            pass
        return None


#: v1.0.87: what K.1 finished, per video: its hash, size, picture and
#: sound - the video itself is not kept (the owner: only its sound, and
#: remember the video by its hash and quality).
LEDGER = "read.json"
#: Where a finished video goes (beside the program; never deleted here).
ASIDE = "karafun_read_videos"


def read_ledger(videos_folder: Path) -> dict:
    try:
        found = json.loads((read_folder(videos_folder) / LEDGER).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _write_ledger(videos_folder: Path, ledger: dict) -> None:
    folder = read_folder(videos_folder)
    folder.mkdir(parents=True, exist_ok=True)
    spare = folder / (LEDGER + ".tmp")
    spare.write_text(json.dumps(ledger, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    spare.replace(folder / LEDGER)


def file_hash(path: Path) -> str:
    import hashlib

    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def video_facts(video: Path) -> dict:
    """Size, hash, picture and sound of a video, for the ledger."""
    from . import ffmpeg, proc

    facts = {"name": Path(video).name, "size": Path(video).stat().st_size,
             "sha256": file_hash(video),
             "at": time.strftime("%Y-%m-%d %H:%M")}
    probe = ffmpeg.find_executable("ffprobe")
    if probe is not None:
        try:
            result = proc.run([probe, "-v", "quiet", "-show_entries",
                               "stream=codec_type,codec_name,width,height,"
                               "bit_rate,sample_rate", "-of", "json",
                               str(video)], timeout=120, check=False)
            for stream in json.loads(result.stdout or "{}").get(
                    "streams") or []:
                if stream.get("codec_type") == "video":
                    facts.update({"width": stream.get("width"),
                                  "height": stream.get("height"),
                                  "video_codec": stream.get("codec_name"),
                                  "video_bitrate": stream.get("bit_rate")})
                elif stream.get("codec_type") == "audio":
                    facts.update({"audio_codec": stream.get("codec_name"),
                                  "audio_bitrate": stream.get("bit_rate"),
                                  "sample_rate": stream.get("sample_rate")})
        except (OSError, ValueError):
            pass
    return facts


def known_video(ledger: dict, video: Path) -> bool:
    """Was exactly this video (same size and hash) finished before? The
    hash only for a video of a size the ledger has."""
    try:
        size = Path(video).stat().st_size
    except OSError:
        return False
    same_size = [entry for entry in ledger.values()
                 if isinstance(entry, dict) and entry.get("size") == size]
    if not same_size:
        return False
    try:
        digest = file_hash(video)
    except OSError:
        return False
    return any(entry.get("sha256") == digest for entry in same_size)


def set_aside(videos_folder: Path, video: Path) -> Path | None:
    """The video out of the way: beside the program in ``_to_delete``."""
    aside = library.aside_of(Path(videos_folder).parent) / ASIDE
    try:
        aside.mkdir(parents=True, exist_ok=True)
        target = aside / Path(video).name
        number = 1
        while target.exists():
            number += 1
            target = aside / f"{Path(video).stem} ({number}){Path(video).suffix}"
        library.move(video, target)
        return target
    except OSError as exc:
        logger.warning(t("log_karafun_move_failed"), Path(video).name, exc)
        return None


_TWIN = re.compile(r" \((\d+)\)$")


def twin_base(stem: str) -> str:
    """v1.0.124: the name of a song whose second video was kept beside
    the first ("Artist - Title (2)")."""
    return _TWIN.sub("", str(stem))


def quality(facts: dict) -> tuple:
    """Picture height, then bitrate, then size - the better video."""
    def number(value) -> float:
        try:
            return float(value or 0)
        except (TypeError, ValueError):
            return 0.0

    return (number(facts.get("height")), number(facts.get("video_bitrate")
                                                or facts.get("bitrate")),
            number(facts.get("size")))


#: v1.0.124: where a video of a song goes once another of it is at 100 %.
TWINS = "karafun_twins"


def _twin_aside(videos_folder: Path, video: Path) -> None:
    aside = library.aside_of(Path(videos_folder).parent) / TWINS
    aside.mkdir(parents=True, exist_ok=True)
    target, number = aside / Path(video).name, 1
    while target.exists():
        number += 1
        target = aside / f"{Path(video).stem} ({number}){Path(video).suffix}"
    library.move(video, target)


def settle_twins(home: Path, videos_folder: Path, stem: str,
                 done: dict) -> list[str]:
    """v1.0.124 (the owner: doubles go only once a version is at 100 %;
    a better one must reach 100 % itself before it replaces): the other
    videos of the song in ``karafun`` once ``done`` (its facts) is at
    100 % - a worse one goes to ``_to_delete``, a better one stays,
    marked to take the place when it is at 100 % too. ``home``: the
    folder the finished video stood in."""
    folder = Path(home)
    out = []
    try:
        others = [path for path in folder.glob("*.mp4")
                  if twin_base(path.stem) == stem]
    except OSError:
        return out
    for path in others:
        try:
            facts = video_facts(path)
        except OSError:
            continue
        if quality(facts) > quality(done):
            mark_replace(videos_folder, stem, {"height": facts.get("height"),
                                               "twin": path.name})
            continue
        try:
            _twin_aside(videos_folder, path)
            out.append(path.name)
        except OSError:
            continue
    if out:
        logger.info(t("log_karafun_twins_aside"), stem, len(out))
    return out


def move_complete(videos_folder: Path, video: Path, lines: Sequence[dict]
                  ) -> bool:
    """A video read completely: its sound (unchanged), its text and
    timing in ``karafun_read``; the video is remembered in the ledger and
    goes aside (v1.0.87). v1.0.124: a second video of a song ("... (2)")
    is that song; the other videos of it are settled
    (:func:`settle_twins`)."""
    target = read_folder(videos_folder)
    stem = twin_base(Path(video).stem)
    # v1.0.183 (28 November: 39 times "not moved, not found" - K.1 and K.3
    # finished the same videos at the same time): one test a video; a
    # video another moved already is no fault
    if not Path(video).exists():
        logger.info(t("log_karafun_moved_already"), Path(video).name)
        return False
    lock = _claim(target, stem)
    if lock is None:
        logger.info(t("log_karafun_moved_already"), Path(video).name)
        return False
    try:
        return _move_complete(videos_folder, video, lines, target, stem)
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


#: v1.0.337: a video of another maker counts as read completely when so
#: much of the lyrics (percent) is on it.
OTHER_COVERAGE = 90.0


def keep_beside(video: Path, found: dict) -> bool:
    """v1.0.337 (26 December: 65 videos that are not KaraFun's were read,
    confirmed and timed to the last word, and nothing was done with them):
    the text and timing of such a video beside it - the library then has
    the song at 100 %; the video stays where it is."""
    numbers, video = found.get("numbers") or {}, Path(video)
    if numbers.get("complete") != "yes" or \
            float(numbers.get("coverage") or 0) < OTHER_COVERAGE or \
            not video.is_file():
        return False
    from . import case_rules

    place = video.with_name(video.stem + ".timing.json")
    if place.exists():
        return False
    song = timing(found.get("lines") or [])
    case_rules.fix_song(song, case_rules.load_keep(
        case_rules.PROGRAM_CONFIG))
    try:
        video.with_suffix(".txt").write_text("\n".join(
            line["text"] for line in song["lines"]) + "\n",
            encoding="utf-8")
        place.write_text(json.dumps(song, ensure_ascii=False, indent=1),
                         encoding="utf-8")
        library.touch(video)
    except OSError as exc:
        logger.warning(t("log_karafun_move_failed"), video.name, exc)
        return False
    return True


#: A claim older than this is of a test that fell over.
CLAIM_OLD_S = 3600.0


def _claim(target: Path, stem: str) -> Path | None:
    """``<stem>.moving`` in ``karafun_read``, made only when it is not
    there (or of a test that fell over); ``None``: another test has it."""
    lock = Path(target) / f"{stem}.moving"
    try:
        Path(target).mkdir(parents=True, exist_ok=True)
        try:
            if time.time() - lock.stat().st_mtime > CLAIM_OLD_S:
                lock.unlink()
        except OSError:
            pass
        handle = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.close(handle)
        return lock
    except FileExistsError:
        return None
    except OSError:
        return lock if lock.exists() else None


def _move_complete(videos_folder: Path, video: Path, lines, target: Path,
                   stem: str) -> bool:
    places = [target / f"{stem}.txt", target / f"{stem}.timing.json"]
    if any(place.exists() for place in places) or \
            sound_of(target, stem) is not None:
        # v1.0.111: a better video of a song at 100 % takes its place
        # only now that it is at 100 % itself; v1.0.124: both at 100 % -
        # the better one stays (the rule of the doubles)
        if not replace_old(videos_folder, stem):
            old = read_ledger(videos_folder).get(stem) or {}
            try:
                new = video_facts(video)
            except OSError:
                new = {}
            if not old or not new:
                # what the old one was is not known: both stay
                logger.warning(t("log_karafun_in_the_way"),
                               Path(video).name)
                return False
            if quality(new) > quality(old):
                mark_replace(videos_folder, stem, {"height":
                                                   new.get("height")})
                replace_old(videos_folder, stem)
            else:
                logger.info(t("log_karafun_twin_worse"), Path(video).name)
                try:
                    _twin_aside(videos_folder, Path(video))
                except OSError:
                    logger.warning(t("log_karafun_in_the_way"),
                                   Path(video).name)
                return False
    try:
        target.mkdir(parents=True, exist_ok=True)
        # v1.0.80: the music first; when it fails the video stays
        sound = keep_sound(video, target, stem)
        if sound is None:
            return False
        # v1.0.206: the capitals by the rules (C.14)
        from . import case_rules

        song = timing(lines)
        case_rules.fix_song(song, case_rules.load_keep(
            case_rules.PROGRAM_CONFIG))
        places[0].write_text("\n".join(line["text"] for line in
                                       song["lines"]) + "\n",
                             encoding="utf-8")
        places[1].write_text(json.dumps(song, ensure_ascii=False,
                                        indent=1), encoding="utf-8")
        home = Path(video).parent
        remember_and_keep(videos_folder, video, stem, sound.name)
        library.touch(places[1])
    except OSError as exc:
        logger.warning(t("log_karafun_move_failed"), Path(video).name, exc)
        return False
    settle_twins(home, videos_folder, stem,
                 read_ledger(videos_folder).get(stem) or {})
    return True


#: v1.0.111: songs at 100 % for which a better video came (the weekly
#: download): ``{stem: {"at": ...}}`` in ``karafun_read``.
REPLACE = "replace.json"
#: Where the old set goes when the better one is at 100 %.
REPLACED = "karafun_read_replaced"


def replace_marks(videos_folder: Path) -> dict:
    try:
        found = json.loads((read_folder(videos_folder) / REPLACE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def mark_replace(videos_folder: Path, stem: str, why: dict) -> None:
    """A better video of ``stem`` (at 100 %) is on its way."""
    marks = replace_marks(videos_folder)
    marks[stem] = dict(why, at=time.strftime("%Y-%m-%d %H:%M"))
    folder = read_folder(videos_folder)
    folder.mkdir(parents=True, exist_ok=True)
    spare = folder / (REPLACE + ".tmp")
    spare.write_text(json.dumps(marks, ensure_ascii=False, indent=1),
                     encoding="utf-8")
    spare.replace(folder / REPLACE)


#: v1.0.125: the videos kept beside a song at 100 %.
VIDEO_KEPT = (".mp4", ".mkv", ".webm")


def replace_old(videos_folder: Path, stem: str) -> bool:
    """The old set of a marked song (text, timing, sound) to
    ``_to_delete``, so the better one can take its place. ``False`` for a
    song that is not marked."""
    marks = replace_marks(videos_folder)
    if stem not in marks:
        return False
    folder = read_folder(videos_folder)
    aside = library.aside_of(Path(videos_folder).parent) / REPLACED / \
        time.strftime("%Y%m%d_%H%M%S")
    aside.mkdir(parents=True, exist_ok=True)
    old = [folder / f"{stem}.txt", folder / f"{stem}.timing.json",
           sound_of(folder, stem)] + [
        folder / f"{stem}{suffix}" for suffix in VIDEO_KEPT]
    for path in old:
        if path is not None and path.exists():
            library.move(path, aside / path.name)
    del marks[stem]
    (folder / REPLACE).write_text(json.dumps(marks, ensure_ascii=False,
                                             indent=1), encoding="utf-8")
    logger.info(t("log_karafun_replaced"), stem)
    return True


def remember_and_keep(videos_folder: Path, video: Path,
                      stem: str, sound: str) -> None:
    """The video remembered in the ledger and kept beside its text,
    timing and sound in ``karafun_read`` (v1.0.125, the owner: "Voorlopig
    geen karafun video's meer weghalen als ze naar 100% gaan, maar
    ernaast bewaren"; from v1.0.87 it went to ``_to_delete``)."""
    ledger = read_ledger(videos_folder)
    entry = video_facts(video)
    entry["sound"] = sound
    ledger[stem] = entry
    _write_ledger(videos_folder, ledger)
    target = read_folder(videos_folder) / (stem + Path(video).suffix)
    if Path(video).resolve() == target.resolve():
        return
    if target.exists():
        set_aside(videos_folder, target)
    try:
        library.move(video, target)
    except OSError as exc:
        logger.warning(t("log_karafun_move_failed"), Path(video).name, exc)


# ---------------------------------------------------------------------------
# The test
# ---------------------------------------------------------------------------

COLUMNS = ("video", "artist", "title", "lines_read", "reference_lines",
           "covered", "coverage", "words", "confirmed", "timed", "timing",
           "put_right", "echoes", "complete", "moved", "note")


# ---------------------------------------------------------------------------
# v1.0.99: the finishing - on the helpers, and kept
# ---------------------------------------------------------------------------

#: The owner (30 October): "the finishing over the helpers too" - K.1's
#: finishing of 29-30 October took the program alone 8.5 hours, 11 videos
#: a minute, for every video again. Now rounds of :data:`FINISH_BATCH`
#: videos (light: they wait for the lyrics sites and ffmpeg), and what a
#: video gave is kept in the big store: the same reading of the same song
#: is not finished again (:data:`FINISH_VERSION` names the way it is done).
FINISH_KIND = "karafun_finish"
#: v1.0.116: K.1's reading rounds out at once at most.
AHEAD = 200
FINISH_CLASS = "vid:finish"
FINISH_BATCH = 10
#: v1.0.339: so many of its rounds out at a time.
FINISH_READY = 40
#: v1.0.113: "2" - words of a sung line without a time get one (fill_times).
#: v1.0.121: "3" - a video without colour fronts is timed by its lines.
#: v1.0.125: "4" - 100 % only against lyrics, no word where the lyrics have
#: another (every video finished again).
#: v1.0.130: "5" - ``covered_enough`` kept (the task's answers).
#: v1.0.161: "6" - a chorus line sung again is no echo, words split at an
#: accent joined, the top block of KaraFun counts (v1.0.160; every video
#: finished again).
#: v1.0.162: "7" - the last line sung again without a front is no end
#: screen.
#: v1.0.164: "8" - lines without colour timed by the line; the rule of
#: the room for lines of the lyrics the video leaves out, always.
FINISH_VERSION = "9"
#: v1.0.128: the program version of FINISH_VERSION "4" - a finishing run
#: begun before it is not carried on.
FINISH_SINCE = "1.0.164"


def _clip_path(queue, clip) -> str:
    """The small copy for a round: relative to the work folder, or as it
    is on the storage (v1.0.177)."""
    if not clip or not Path(clip).exists():
        return ""
    try:
        return Path("..").joinpath(Path(clip).relative_to(
            queue.root.parent)).as_posix()
    except ValueError:
        return str(clip)


def finished_dir(queue) -> Path:
    from . import work_queue

    return work_queue.data_root(queue) / "karafun" / "finished"


def fingerprint(read: dict, artist: str, title: str,
                readers: dict | None = None, cd: list | None = None) -> str:
    """What a finished video depends on (v1.0.165: and what K.6's readers
    read, when they did)."""
    import hashlib

    blob = json.dumps({"read": read, "artist": artist, "title": title,
                       "way": FINISH_VERSION,
                       **({"readers": readers} if readers else {}),
                       **({"cd": cd} if cd else {})},
                      sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()


def _kept_path(queue, key: str) -> Path:
    """Where a finish was kept as a file before v1.0.219 (its sheet's
    pages still lie beside it)."""
    from . import work_queue

    return finished_dir(queue) / f"{work_queue.job_id(key)}.json"


#: v1.0.219: the place of K.1's finishes in the register (by the name of
#: their video).
FINISH_PLACE = "karafun"


def finish_of(queue, key: str) -> dict | None:
    """v1.0.219: K.1's finish of the video ``key`` as kept, from the
    register (until M.6 swept the files of before in: from its file once,
    then into the register)."""
    from . import song_store

    found = song_store.get(FINISH_PLACE, Path(key).name)
    if found is None and song_store.legacy():
        path = _kept_path(queue, key)
        try:
            found = json.loads(path.read_text(encoding="utf-8"))
            song_store.put(FINISH_PLACE, Path(key).name, found, "file",
                           at=path.stat().st_mtime)
        except (OSError, ValueError):
            return None
    return found if isinstance(found, dict) else None


def kept_finish(queue, key: str, print_: str) -> dict | None:
    """The finish kept for ``key``, when it was of the same reading."""
    found = finish_of(queue, key)
    if found is None or found.get("fingerprint") != print_ or \
            may_change(found) or new_lyrics(key, found):
        return None
    return found


def lyrics_mark(key: str) -> str:
    """The lyrics the register has for the video now, as a mark (``""``:
    none)."""
    import hashlib

    from . import lyrics_fetch
    from . import video_on_original as vo

    found = lyrics_fetch.load_cached(*vo.names_of(Path(key)))
    lines = getattr(found, "lines", None) or []
    return hashlib.sha1("\n".join(map(str, lines)).encode(
        "utf-8")).hexdigest()[:12] if lines else ""


def new_lyrics(key: str, found: dict) -> bool:
    """v1.0.337 (26 December: 542 videos had no lyrics when they were
    finished and of 1,450 the lyrics did not cover the song; since then
    the sites gave 100,000 texts more): a finish that waits for lyrics is
    done again when the register has others than it was held against."""
    numbers = found.get("numbers") or {}
    if numbers.get("complete") == "yes" or (
            numbers.get("reference_lines") and
            numbers.get("covered_enough")):
        return False
    mark = lyrics_mark(key)
    return bool(mark) and mark != found.get("lyrics_mark")


def may_change(found: dict) -> bool:
    """v1.0.119: a kept finish that the rule of :func:`left_out_room` may
    make complete - read, confirmed and timed to the last word, not
    complete only for the lines of the site - is finished again (only
    those, not every video)."""
    numbers = found.get("numbers") or {}
    words = int(numbers.get("words") or 0)
    return bool(words) and numbers.get("complete") != "yes" and \
        "left_out_room" not in numbers and \
        int(numbers.get("confirmed") or 0) == words and \
        int(numbers.get("timed") or 0) == words and \
        int(numbers.get("reference_lines") or 0) > \
        int(numbers.get("covered") or 0)


#: v1.0.104: names the way a video is judged; a change makes every kept
#: judgement stale.
#: v1.0.121: "2" - fronts found back behind a moving background
#: (:func:`modules.video_lyrics.rescued_curve`); judged again from the
#: kept measurements, the pictures are not read again.
#: v1.0.130: "3" - the reader's learned corrections of words are gone.
READ_VERSION = "3"


def reads_dir(queue) -> Path:
    from . import work_queue

    return work_queue.data_root(queue) / "karafun" / "reads"


def read_print(video: Path, learned: dict) -> str:
    """What the judgement of a video depends on: the file (size, time),
    the way it is judged and what the reader learned is no lyrics."""
    import hashlib

    stat = Path(video).stat()
    blob = json.dumps({"size": stat.st_size, "mtime": int(stat.st_mtime),
                       "way": READ_VERSION,
                       "ignore": sorted(str(text) for text in
                                        learned.get("ignore") or [])},
                      sort_keys=True, ensure_ascii=False)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()


def _read_path(queue, key: str) -> Path:
    from . import work_queue

    return reads_dir(queue) / f"{work_queue.job_id(key)}.json"


def kept_read(queue, key: str, print_: str) -> dict | None:
    """v1.0.104 (the owner: a restart judged all ~5900 videos again): the
    judgement kept for this video, when nothing it depends on changed."""
    from . import song_store

    found = song_store.kept(READS_PLACE, Path(key).name,
                            _read_path(queue, key))       # v1.0.220
    if not isinstance(found, dict):
        return None
    return found.get("result") if found.get("print") == print_ and \
        "read" in (found.get("result") or {}) else None


def keep_read(queue, key: str, print_: str, result: dict) -> None:
    """The judgement of a video kept (v1.0.220: in the register)."""
    from . import song_store

    try:
        song_store.keep(READS_PLACE, Path(key).name,
                        {"print": print_, "result": result},
                        _read_path(queue, key), "k1")
    except OSError:
        pass


def sheet_pages(target: Path) -> list[Path]:
    """The pages :func:`review_sheet` made for ``target`` (it writes
    ``<stem>_1.png``, ``<stem>_2.png``, ... - twelve lines a page).
    v1.0.339 (27 December: taking in ten videos took K.1 a minute): asked
    by their names - the folder of thousands of pages on the storage was
    listed anew for every video."""
    target = Path(target)
    pages = []
    while True:
        path = target.with_name(
            f"{target.stem}_{len(pages) + 1}{target.suffix}")
        if not path.is_file():
            return pages
        pages.append(path)


def video_learning_state(queue) -> dict:
    from . import video_learning

    try:
        return video_learning.load_state(queue)
    except Exception:  # noqa: BLE001 - without it nothing is kept
        return {"ignore": [str(time.time())]}


def kept_pages(queue, key: str) -> list[Path]:
    return sheet_pages(_kept_path(queue, key).with_suffix(".png"))


def place_pages(pages: Sequence[Path], place: Path, key: str) -> None:
    """The pages of a video's sheet beside the K.1 overview, named as the
    program always named them (``<video>_nakijken_<n>.png``)."""
    for number, page in enumerate(pages, 1):
        target = Path(place) / f"{Path(key).stem}_nakijken_{number}.png"
        try:
            shutil.copyfile(page, target)
        except OSError:
            pass


def keep_finish(queue, key: str, found: dict,
                pages: Sequence[Path] = ()) -> None:
    """A finish kept (v1.0.219: in the register; the pages of its sheet,
    pictures, beside the queue as before)."""
    from . import song_store

    path = _kept_path(queue, key)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        for old in kept_pages(queue, key):
            old.unlink(missing_ok=True)
        for number, page in enumerate(pages, 1):
            shutil.copyfile(page, path.with_name(f"{path.stem}_{number}.png"))
        found = dict(found, sheets=len(pages))
        if not song_store.put(FINISH_PLACE, Path(key).name, found, "k1"):
            path.write_text(json.dumps(found, ensure_ascii=False),
                            encoding="utf-8")
    except OSError:
        pass


def reference_data(reference) -> dict | None:
    """v1.0.100: the lyrics as plain data, to go along with a round (the
    program has them in its cache; a helper fetching them anew took 20-30
    seconds a video)."""
    import dataclasses

    return None if reference is None else dataclasses.asdict(reference)


def reference_from(data):
    from . import lyrics_fetch

    if not isinstance(data, dict):
        return None
    try:
        return lyrics_fetch.Reference(**data)
    except TypeError:
        return None


def finish_one(read_dict: dict, artist: str, title: str,
               clip: Path | None, sheet: Path | None,
               lyrics: dict | None = None, given: bool = False,
               sites: dict | None = None,
               readers: dict | None = None,
               cd: list | None = None) -> dict:
    """One video held against its lyrics (``lyrics`` when ``given``, else
    fetched here) and its sheet of words to check; JSON-ready."""
    from . import language_packs, lyrics_fetch, video_lyrics, video_trial

    read = video_lyrics.VideoLyrics.from_dict(read_dict)
    try:
        found_lyrics = reference_from(lyrics) if given else \
            lyrics_fetch.fetch_reference(artist, title)
        reference = lyrics_fetch.choose_version(
            found_lyrics, video_trial.read_words(read_dict), "ocr")
    except Exception:  # noqa: BLE001 - one song, not the test
        reference = None
    text = " ".join(getattr(reference, "lines", None) or [])
    # v1.0.98: no lyrics - the language of what the video shows, so its
    # words are confirmed by the word list
    seen = text or " ".join(line.text for line in read.lines)
    language = language_packs.detect(seen)
    # v1.0.290: dialect (Twee Pinten - Zo Zedde Ge Da): its words count
    from . import dialect

    lexicon = dialect.lexicon(language, seen)
    if text:
        dialect.learn(text, f"{artist} - {title}")
    found = check(read, reference, lexicon, readers=readers, cd=cd)
    # v1.0.99 (K.1, 30 October: 178 videos read well against the lyrics of
    # another song): lyrics of which hardly a line is on the video are
    # another song's; v1.0.121: and without lyrics the song is looked for
    # further too
    if reference is None or found["numbers"].get(
            "coverage", 0.0) < WRONG_LYRICS:
        if sites is None and reference is not None:
            try:
                sites = lyrics_fetch.site_versions(reference)
            except OSError:
                sites = {}
        found = _other_lyrics(read, artist, title,
                              found if reference is not None else None,
                              language_packs, lyrics_fetch, sites)
    if sheet is not None and clip is not None:
        try:
            review_sheet(clip, found["lines"], sheet)
        except Exception:  # noqa: BLE001 - a picture, not the test
            logger.exception(t("log_cdg_sheet_failed"), Path(sheet).name)
    return {"numbers": found["numbers"], "lines": found["lines"],
            "review": found["review"],
            "pairs": [list(pair) for pair in found["pairs"]]}


def run_finish_round(job: dict, queue, stop) -> dict:
    """A batch of videos finished on a helper; each answer beside the
    queue for the program to keep."""
    from . import site_pace
    from .local_copy import fetched

    site_pace.use(getattr(queue, "root", None))
    began = time.monotonic()
    payload = job["payload"]
    out = queue.out_dir(job["id"])
    out.mkdir(parents=True, exist_ok=True)
    done = []
    for number, item in enumerate(payload["videos"]):
        if stop is not None and stop():
            return {"cancelled": True}
        try:
            read = json.loads((queue.root / item["read"]).read_text(
                encoding="utf-8"))
            if item.get("along"):       # v1.0.339: beside the round
                item = {**item, **json.loads((
                    queue.root / item["along"]).read_text(encoding="utf-8"))}
            sheet = out / f"{number}.png"
            clip = item.get("clip") or ""
            given = "lyrics" in item
            direct = (queue.root / clip) if clip else None
            if direct is not None and direct.exists():
                # v1.0.101 (the owner: the laptop of the program was too
                # busy on the network): ffmpeg reads the few frames of
                # the sheet straight from the share instead of a copy of
                # the whole video
                found = finish_one(read, item["artist"], item["title"],
                                   direct, sheet, item.get("lyrics"), given,
                                   item.get("sites"),
                                   readers=item.get("readers"),
                                   cd=item.get("cd"))
            elif clip:
                with fetched(queue.root, f"{job['id']}_{number}",
                             [clip]) as (path,):
                    found = finish_one(read, item["artist"], item["title"],
                                       Path(path), sheet,
                                       item.get("lyrics"), given,
                                       item.get("sites"),
                                   readers=item.get("readers"),
                                   cd=item.get("cd"))
            else:
                found = finish_one(read, item["artist"], item["title"],
                                   None, None, item.get("lyrics"), given,
                                   item.get("sites"),
                                   readers=item.get("readers"),
                                   cd=item.get("cd"))
            found["key"] = item["key"]
            found["pages"] = [page.name for page in sheet_pages(sheet)]
            (out / f"{number}.json").write_text(json.dumps(
                found, ensure_ascii=False), encoding="utf-8")
            done.append(number)
        except Exception as exc:  # noqa: BLE001 - one video, not the round
            logger.warning(t("log_karafun_finish_failed"), item.get("key"),
                           str(exc)[:200])
    if payload["videos"] and not done:
        return {"failed": t("cdg_finish_nothing"),
                "seconds": round(time.monotonic() - began, 1)}
    return {"done": done, "seconds": round(time.monotonic() - began, 1)}


#: v1.0.100: this many lyrics looked up at once for the rounds.
LYRICS_THREADS = 8


def lyrics_along(items: list[dict], cancelled=lambda: False,
                 context=None, progress=None) -> int:
    """The lyrics of every item from this program's cache (and the sites
    for what it lacks), several at once, put in the item to go along with
    its round; returns how many."""
    from . import apart

    # v1.0.104: the lookups in a process of their own (the parsing of the
    # lyrics held the window in the program)
    try:
        # v1.0.118 (5 November: K.1 fell over twice at this step - the
        # process of its own needs the program's paths)
        found = apart.run_function(
            "modules.video_check:_lyrics_job", context,
            # v1.0.163 (the owner: K.1 was finishing and nothing showed
            # it): how far the lookups are, on the board
            (lambda *a: progress(*a)) if progress else (lambda *a: None),
            cancelled, data={"items": [
                {"key": str(number), "artist": item["artist"],
                 "title": item["title"]}
                for number, item in enumerate(items)]}) or {}
    except RuntimeError:
        found = {}
    for number, item in enumerate(items):
        got = found.get(str(number))
        if isinstance(got, dict) and "lyrics" in got:
            item["lyrics"] = got["lyrics"]
            # v1.0.121: the text of every site, also of the ones the
            # comparison dropped - the video chooses
            item["sites"] = got.get("sites") or {}
        else:
            item.pop("lyrics", None)
            item.pop("sites", None)
    return sum(1 for item in items if "lyrics" in item)


def _lyrics_job(data: dict, report, cancelled) -> dict:
    """The lookups themselves (in the child of :func:`lyrics_along`, or
    here): ``{key: lyrics data}`` for what was found."""
    from concurrent.futures import ThreadPoolExecutor

    from . import lyrics_fetch

    def one(item: dict):
        if cancelled():
            return item["key"], False, None
        try:
            reference = lyrics_fetch.fetch_reference(item["artist"],
                                                     item["title"])
            sites = lyrics_fetch.site_versions(reference) \
                if reference is not None else {}
            return item["key"], True, {"lyrics": reference_data(reference),
                                       "sites": sites}
        except Exception:  # noqa: BLE001 - the helper asks then
            return item["key"], False, None

    from concurrent.futures import as_completed

    got = []
    total = len(data["items"])
    with ThreadPoolExecutor(LYRICS_THREADS) as pool:
        for future in as_completed([pool.submit(one, item)
                                    for item in data["items"]]):
            got.append(future.result())
            if len(got) % LYRICS_TELL == 0 or len(got) == total:
                try:
                    report(len(got), total)
                except Exception:  # noqa: BLE001 - a count, never a stop
                    pass
    return {key: value for key, ok, value in got if ok}


#: v1.0.163: the lookups say how far they are every this many.
LYRICS_TELL = 25


def finish_on_helpers(queue, version: str, items: list[dict], report,
                      cancelled, keep, code: str = CODE) -> None:
    """The finishing of ``items`` (``{"key", "read", "artist", "title",
    "clip"}``) as rounds of :data:`FINISH_BATCH` videos; ``keep(key,
    found, sheet)`` for every video that comes back. This program takes
    such rounds too, like any other.

    v1.0.339 (27 December: 300 rounds of 230 KB lay ready at once, every
    loop of the program read them over and over, and eight processes kept
    the answers with all of it in memory - the window stood still for five
    seconds at a time): the lyrics and what the readers saw lie in a file
    beside the round, and :data:`FINISH_READY` rounds are out at a time."""
    from . import test_board, work_queue
    from .separation_trial import local_capabilities

    if not items:
        return
    place = queue.files / "karafun_finish" / time.strftime("%Y%m%d_%H%M%S")
    place.mkdir(parents=True, exist_ok=True)
    counted: set[str] = set()
    given = {"at": 0, "rounds": 0}

    def prepared(start: int) -> dict:
        part = items[start:start + FINISH_BATCH]
        key = work_queue.job_id(f"kffinish|{version}|{start}|"
                                f"{part[0]['key']}")
        folder = place / key
        folder.mkdir(parents=True, exist_ok=True)
        videos = []
        for number, item in enumerate(part):
            path = folder / f"{number}.json"
            path.write_text(json.dumps(item["read"], ensure_ascii=False),
                            encoding="utf-8")
            video = {"key": item["key"], "artist": item["artist"],
                     "title": item["title"],
                     "clip": item.get("clip") or "",
                     "read": path.relative_to(queue.root).as_posix()}
            along = {name: item[name] for name in ("lyrics", "readers", "cd")
                     if name in item and (item[name] or name == "lyrics")}
            if along:
                path = folder / f"{number}_along.json"
                path.write_text(json.dumps(along, ensure_ascii=False),
                                encoding="utf-8")
                video["along"] = path.relative_to(queue.root).as_posix()
            videos.append(video)
        return {"id": key, "kind": FINISH_KIND, "class": FINISH_CLASS,
                "needs": ["ffmpeg"],
                "label": f"{code} {start + 1}-{start + len(part)}",
                "payload": {"folder": folder.relative_to(
                    queue.root).as_posix(), "videos": videos}}

    def feed() -> list | None:
        if given["at"] >= len(items):
            return None
        out = []
        while given["at"] < len(items) and \
                given["rounds"] - len(counted) < FINISH_READY:
            out.append(prepared(given["at"]))
            given["at"] += FINISH_BATCH
            given["rounds"] += 1
        return out

    phase = test_board.Phase(code, t("board_finishing"), len(items), report)

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        result = answer.get("result") or {}
        out = queue.out_dir(job["id"])
        for number in result.get("done") or ():
            try:
                found = json.loads((out / f"{number}.json").read_text(
                    encoding="utf-8"))
                pages = [out / name for name in found.pop("pages", ())
                         if (out / name).exists()]
                keep(found.pop("key"), found, pages)
            except (OSError, ValueError, KeyError):
                continue
        shutil.rmtree(out, ignore_errors=True)
        if job["id"] not in counted:
            counted.add(job["id"])
            phase.tick(len(job["payload"]["videos"]))

    handlers = {FINISH_KIND: run_finish_round}
    with work_queue.handing_out():
        work_queue.run_jobs(
            queue, feed() or [], version, handlers, on_answer, cancelled,
            local_accept=work_queue.accept_for(local_capabilities(),
                                               handlers),
            can=sorted(local_capabilities()), test=code, feed=feed,
            feed_kinds=[FINISH_KIND])
    shutil.rmtree(place, ignore_errors=True)


def run(context, report, cancelled, only: Sequence[str] | None = None,
        code: str = CODE, pick: str = "karafun") -> str:
    """K.1 over the KaraFun videos; v1.0.111: ``only`` the videos with
    these keys (new downloads, under ``code`` - a run of its own beside
    a K.1 over the whole folder, with its own overview)."""
    from . import __version__
    from . import test_panel, video_learning, video_lyrics, video_makers
    from . import video_on_original as vo
    from . import video_trial, work_queue
    from .separation_trial import local_capabilities

    folder = video_trial.videos_folder(context)
    queue = work_queue.queue_for(context).ensure()
    from .media_mirror import Mirror

    mirror = Mirror.for_context(context)
    try:
        makers = video_makers.load(queue)
    except Exception:  # noqa: BLE001 - the makers are a help
        makers = {}
    other = pick == "other"
    videos = other_videos(folder, makers, context, cancelled) if other \
        else karafun_videos(folder, makers, context, code, cancelled)
    # v1.0.87: a video finished before (the same file again) is not read
    # again; it goes aside
    ledger = read_ledger(folder)
    again = [] if other else [video for video in videos
                              if known_video(ledger, video)]
    for video in again:
        set_aside(folder, video)
    if again:
        logger.info(t("log_karafun_known_again"), len(again))
    videos = [video for video in videos if video not in again]
    if only is not None:
        wanted = set(only)
        videos = [video for video in videos
                  if video_trial.video_key(folder, video) in wanted]
    if not videos:
        return t("karafun_check_none").format(folder=folder)
    # v1.0.115 (the owner, 4 November: C.3 and K.1 have to survive an
    # update without losing time): the reading and the finishing are each
    # a run of their own, and an open one goes on with the code it began
    # with (v1.0.101 gave an open finishing run of older code up)
    version = work_queue.run_version(queue, code, __version__,
                                     test_panel.REMEASURE,
                                     kinds={video_trial.JOB_KIND})
    local = work_queue.program_capabilities(
        queue, local_capabilities() & {"ffmpeg", "ocr"})
    report(0, t("karafun_check_copying").format(count=len(videos)))
    by_key, clips = {}, {}
    # v1.0.90: the rounds go out while the copies are still being made
    # (26 October: the program made copies for over an hour before the
    # first round of K.1 went out), and the window says how far it is
    # v1.0.116 (4 November: 7600 rounds of K.1 out at once, and every lane
    # that started read them all over the share first): never more than
    # AHEAD rounds out, and the copies made only that far ahead
    made: queue_module.Queue = queue_module.Queue(maxsize=AHEAD)
    # v1.0.92 (the owner: look again only where letters were not
    # recognised): "measure again" has the newest text reader look at the
    # unsure stretches of every video, not read it all again
    again = "rapid3" if test_panel.REMEASURE and \
        video_lyrics.newest_ocr_available() else ""

    learned = video_learning_state(queue)
    read_prints: dict[str, str] = {}

    # v1.0.166: the karaoke CDs of the same songs, for the comparison;
    # v1.0.199: those of these videos only, read by the computer of the
    # storage when there is one
    from . import storage_host

    stems = sorted({Path(video).stem for video in videos})
    # v1.0.219: the storage's computer the CDs at 100 %, the readings
    # here from the register
    got = storage_host.ask(context, "k1_cd_lines",
                           {"videos_folder": str(folder), "stems": stems,
                            "readings": False}, cancelled, code)
    from . import counterpart_check

    wanted_cds = {counterpart_check._names(stem)[0] for stem in stems}
    cds = (got or {}).get("cds") if got else None
    if cds is None:
        cds = cd_index(folder, wanted_cds)
    else:
        cds = cd_index(folder, wanted_cds, timings=False, out=dict(cds))

    def cd_of(artist: str, title: str) -> list:
        from . import counterpart_check

        return cds.get(counterpart_check._names(f"{artist} - {title}")[0],
                       [])

    def skip_kept(key: str, video: Path) -> bool:
        if test_panel.REMEASURE:
            return False
        try:
            read_prints[key] = read_print(video, learned)
            got = kept_read(queue, key, read_prints[key])
            if got is None:
                return False
            artist, title = vo.names_of(video)
            if kept_finish(queue, key, fingerprint(
                    got["read"], artist, title,
                    kept_readers(queue, key), cd_of(artist, title))) is None:
                return False
        except OSError:
            return False
        answers[key] = got
        by_key[key] = video
        steps.tick(kind="vid:read")
        return True

    def hand_on(item, last: bool = False) -> bool:
        """To the feed, waiting while AHEAD wait there; False when K.1
        stops meanwhile."""
        while True:
            try:
                made.put(item, timeout=1.0)
                return True
            except queue_module.Full:
                if (cancelled() or stop.is_set()) and not last:
                    return False
                if last and stop.is_set():
                    return False

    def copy_all() -> None:
        # v1.0.113 (4 November: after a restart K.1 went through 8345
        # videos at about 2000 an hour, nearly all judged before, and the
        # helpers waited): the videos without a kept judgement first, so
        # their rounds go out at once
        def unknown(video: Path) -> bool:
            try:
                return not _read_path(queue, video_trial.video_key(
                    folder, video)).exists()
            except OSError:
                return True

        order = sorted(videos, key=lambda video: not unknown(video))
        try:
            for number, video in enumerate(order, 1):
                if cancelled() or stop.is_set():
                    break
                work_queue.set_doing(work_queue.doing_text(
                    "doing_copies", test=code, done=number,
                    total=len(videos)))
                key = video_trial.video_key(folder, video)
                # v1.0.104: judged before, nothing changed, and finished
                # as well: no copy and no round
                if skip_kept(key, video):
                    continue
                try:
                    relative = video_trial.prepare(video, queue)
                except Exception:  # noqa: BLE001 - one video, not the test
                    logger.exception(t("log_video_trial_copy_failed"),
                                     video.name)
                    continue
                by_key[key] = video
                clips[key] = (queue.root / relative).resolve()
                payload = mirror.tag_relative(
                    {"video": relative, "name": key,
                     "content": video_trial._content(video)}, "video",
                    queue.root)
                if again:
                    payload["again"] = again
                if not hand_on({"id": work_queue.job_id(f"kf|{version}|{key}"),
                                "kind": video_trial.JOB_KIND,
                                "class": "vid:read",
                                "needs": ["ffmpeg", "ocr"],
                                "label": video.name[:60],
                                "payload": payload}):
                    break
        finally:
            work_queue.set_doing("")
            hand_on(None, last=True)

    stop = threading.Event()
    answers: dict[str, dict] = {}
    steps = test_panel.Steps(report, code, len(videos),
                             forecast=work_queue.forecaster(queue, version))
    copier = threading.Thread(target=copy_all, daemon=True)
    copier.start()
    fed = {"done": False, "out": 0, "in": 0}
    came: set = set()

    def feed() -> list | None:
        # v1.0.131 (11 November: K.1 waited from 04:16 with nothing out -
        # a round fed twice was answered once, so "out" stayed above "in"
        # for ever): when the copies are all made, the feeding is over;
        # what is still out the queue waits for by itself
        if fed["done"]:
            return None
        more = []
        while not fed["done"] and fed["out"] + len(more) - fed["in"] < AHEAD:
            try:
                item = made.get_nowait()
            except queue_module.Empty:
                break
            if item is None:
                fed["done"] = True
                break
            more.append(item)
        fed["out"] += len(more)
        return more if more or not fed["done"] else None

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        name = job["payload"]["name"]
        # v1.0.100 (the owner: 5874/5874 while 110 rounds were still out):
        # a round answered twice (a twin) counts once
        first = "read" not in (answers.get(name) or {})
        result = dict(answer.get("result") or {})
        if first or "read" in result:
            answers[name] = result
        if "read" in result and name in read_prints:
            keep_read(queue, name, read_prints[name], result)
        if name not in came:
            came.add(name)
            fed["in"] += 1
        if first:
            steps.tick(kind=job.get("class"))

    handlers = {video_trial.JOB_KIND: video_trial.run_round}
    can_here = work_queue.accept_for(local, handlers)

    def accept_here(job: dict) -> bool:
        # v1.0.130 (10 November: K.1 and an update waited three quarters
        # of an hour on the program reading a whole video): here only
        # videos measured before (judged again in seconds); a whole
        # reading is for the helpers, unless none of them can
        if not can_here(job):
            return False
        payload = job.get("payload") or {}
        try:
            measured = video_learning.adopt_tracks(
                queue, str(payload.get("name") or ""),
                str(payload.get("content") or ""))
        except OSError:
            measured = False
        return measured or not work_queue._helper_for(queue, job)

    try:
        work_queue.run_jobs(queue, [], version, handlers, on_answer,
                            cancelled, local_accept=accept_here,
                            can=sorted(local), test=code, feed=feed,
                            feed_kinds=[video_trial.JOB_KIND])
    finally:
        stop.set()
        copier.join()
    # v1.0.99: the finishing - kept answers first, the rest as rounds on
    # the helpers (and here), then the moving here
    place = check_folder(folder)
    place.mkdir(parents=True, exist_ok=True)
    names = {key: vo.names_of(video)
             for key, video in by_key.items()}
    finished: dict[str, dict] = {}
    todo = []
    for key in by_key:
        got = answers.get(key) or {}
        if "read" not in got:
            continue
        artist, title = names[key]
        readers = kept_readers(queue, key)
        cd = cd_of(artist, title)
        print_ = fingerprint(got["read"], artist, title, readers, cd)
        kept = kept_finish(queue, key, print_)
        if kept is not None:
            finished[key] = kept
            if not (place / f"{Path(key).stem}_nakijken_1.png").exists():
                place_pages(kept_pages(queue, key), place, key)
            continue
        clip = clips.get(key)
        todo.append({"key": key, "read": got["read"], "artist": artist,
                     "title": title, "print": print_, "readers": readers,
                     "cd": cd,
                     "clip": _clip_path(queue, clip)})
    if finished:
        logger.info(t("log_karafun_finish_kept"), len(finished), len(todo))
    prints = {item["key"]: item["print"] for item in todo}
    if todo:
        from . import test_board

        looking = test_board.Phase(code, t("board_lyrics"), len(todo),
                                   report)
        lyrics_along(todo, cancelled, context, progress=lambda done, _all:
                     looking.tick(max(0, int(done) - looking.done)))


    def keep(key: str, found: dict, pages: Sequence[Path]) -> None:
        found["fingerprint"] = prints.get(key, "")
        found["lyrics_mark"] = lyrics_mark(key)
        found["key"] = key                  # v1.0.199: for K.13
        finished[key] = found
        keep_finish(queue, key, found, pages)
        for old in sheet_pages(place / f"{Path(key).stem}_nakijken.png"):
            old.unlink(missing_ok=True)
        place_pages(pages, place, key)

    # v1.0.124 (9 November: K.3 carried on K.1's finishing run, closed it
    # when it was done, and the rounds K.1 still had out were taken out of
    # the line over and over): the finishing runs under its own code
    # v1.0.128: never carried on from before the rules of v1.0.126
    finish_on_helpers(queue, work_queue.run_version(
        queue, code, __version__, test_panel.REMEASURE,
        kinds={FINISH_KIND}, least=FINISH_SINCE), todo, report, cancelled,
        keep, code)
    # v1.0.82: what follows is done here alone - no rounds here meanwhile
    with work_queue.finishing_here(code):
        checked = load_checked(folder)
        rows, review = [], []
        moved = 0
        for key, video in by_key.items():
            got = answers.get(key) or {}
            artist, title = names[key]
            row = {"video": key, "artist": artist, "title": title}
            found = finished.get(key)
            if "read" not in got or found is None:
                row["note"] = str(got.get("failed", ""))[:200] \
                    if "read" not in got else t("karafun_finish_missing")
                rows.append(row)
                continue
            with_task(folder, key, found)
            row.update(found["numbers"])
            review += [[key] + item for item in found.get("review") or ()]
            if keep_beside(video, found) if other else \
                    row.get("complete") == "yes" and \
                    move_complete(folder, video, found["lines"]):
                row["moved"] = "yes"
                moved += 1
            checked[key] = {"at": time.strftime("%Y-%m-%d %H:%M"),
                            "complete": row.get("complete", "")}
            rows.append(row)
        # v1.0.80: a video moved before without its sound gets it now;
        # v1.0.125: and is remembered, the video stays beside it
        done = read_folder(folder)
        known = read_ledger(folder)
        for video in (sorted(done.iterdir()) if done.is_dir() else []):
            if video.suffix.lower() not in video_trial.VIDEO_SUFFIXES or \
                    (video.stem in known and sound_of(done, video.stem)):
                continue
            sound = sound_of(done, video.stem) or \
                keep_sound(video, done, video.stem)
            if sound is not None:
                remember_and_keep(folder, video, video.stem, sound.name)
        own = "" if only is None and not other else f"_{code}"
        _write(place / f"overzicht{own}.csv", COLUMNS, rows)
        if other:
            # v1.0.269: per maker, to find what goes wrong where
            _write_rows(place / f"makers{own}.csv",
                        ["maker", "videos", "read", "complete", "words",
                         "sure", "sure_share"], by_maker(rows, makers))
        with (place / f"nakijken{own}.csv").open(
                "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(["video", "line", "time", "read", "now", "why"])
            writer.writerows(review)
        # v1.0.167 (I): the same per video, the videos with the fewest
        # open words first (the quickest to finish)
        _write(place / f"nakijken_per_video{own}.csv", PER_VIDEO_COLUMNS,
               per_video(review))
        if other:
            return report_text(rows, moved, len(review), place)
        (place / CHECKED).write_text(json.dumps(checked, indent=1),
                                     encoding="utf-8")
        # v1.0.199: per video in the register, with what holds it from
        # 100 % (modules.song_db, place "karafun")
        register(context, rows, review)
        return report_text(rows, moved, len(review), place)


PER_VIDEO_COLUMNS = ("video", "open", "differs", "unconfirmed", "no_front",
                     "no_time", "first", "times", "other")


#: v1.0.199: what holds a video from 100 %, the first that applies.
BLOCKERS = ("no_lyrics", "coverage", "differs", "unconfirmed", "no_front",
            "no_time")


def blockers(row: dict, open_words: dict | None) -> dict:
    """What holds one video from 100 %: counts by kind, and the first
    (``reason``)."""
    out = {key: int((open_words or {}).get(key) or 0) for key in (
        "differs", "unconfirmed", "no_front", "no_time")}
    if not int(row.get("reference_lines") or 0):
        out["no_lyrics"] = 1
    elif float(row.get("coverage") or 0) < 100.0:
        out["coverage"] = 1
    reason = "" if row.get("complete") == "yes" else next(
        (key for key in BLOCKERS if out.get(key)), "other")
    return {"reason": reason, "counts": {k: v for k, v in out.items() if v}}


def register(context, rows: list, review: list) -> int:
    """The videos of a run in the register; how many."""
    from . import song_db

    opened = {row["video"]: row for row in per_video(review)}
    out = {}
    for row in rows:
        name = str(row.get("video") or "")
        if not name:
            continue
        found = blockers(row, opened.get(name))
        from . import __version__

        out[name] = {"reason": found["reason"],
                     "complete": row.get("complete") or "",
                     "blockers": json.dumps(found["counts"]),
                     "read_at": time.time(),
                     # v1.0.217: the version that read it last
                     "version": __version__}
    try:
        db = song_db.connect(song_db.path_of(context.paths.config_dir))
        try:
            song_db.put(db, song_db.KARAFUN, out)
            # v1.0.217: a plan of K.6 made before this is made anew
            song_db.set_meta(db, "k1_registered", time.time())
            logger.info(t("log_k1_register"), len(out), ", ".join(
                f"{key or 'complete'}: {count}" for key, count in sorted(
                    song_db.reasons(db, song_db.KARAFUN).items())))
        finally:
            db.close()
    except Exception:  # noqa: BLE001 - the register, never the test
        logger.exception(t("log_db_tick_failed"), "K.1", "-")
    return len(out)


def per_video(review: list) -> list[dict]:
    """v1.0.167 (letter I): the review grouped per video - only the
    words (what holds no word, like missing lines, in ``other``) - the
    fewest open words first."""
    out: dict[str, dict] = {}
    for item in review:
        if len(item) < 6:
            continue
        key, _line, at, _read, _now, why = item[:6]
        row = out.setdefault(key, {"video": key, "open": 0, "differs": 0,
                                   "unconfirmed": 0, "no_front": 0,
                                   "no_time": 0, "times": [], "other": ""})
        if why in ("differs", "unconfirmed", "no_front", "no_time"):
            row["open"] += 1
            row[why] += 1
            if at:
                row["times"].append(float(at))
        else:
            row["other"] = " ".join(filter(None, (row["other"], str(why))))
    rows = []
    for row in out.values():
        times = sorted(row.pop("times"))
        row["first"] = f"{times[0]:.1f}" if times else ""
        row["times"] = " ".join(f"{v:.1f}" for v in times[:30])
        rows.append(row)
    rows.sort(key=lambda r: (r["open"] == 0, r["open"], r["video"]))
    return rows


def _write(path: Path, columns, rows) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, delimiter=";",
                                extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in columns})


def with_task(videos_folder: Path, key: str, found: dict) -> int:
    """v1.0.130 (the owner: the list to check is too long for him - the
    scheduled task does what it can): the task's answers for this video
    taken (:func:`modules.open_words.video_settle`), the numbers counted
    again, and what is still open written for the task. v1.0.145: never a
    whole text; a video without lyrics is not complete. Returns the words
    the task settled."""
    from . import open_words

    tools = Path(videos_folder).parent
    name = Path(key).stem
    numbers = found.get("numbers") or {}
    lines = found.get("lines") or []
    given = open_words.answers(tools, open_words.VIDEO, name)
    # v1.0.327: the text two sites agree on first
    from . import leading_lyrics

    settled = leading_lyrics.settle_video(lines, numbers, key)
    # v1.0.344: and what two listeners heard in the same song
    from . import heard_proof

    settled += heard_proof.settle(
        Path(key).name, lines, lambda word: not word.get("confirmed"),
        lambda _line, word: open_words.video_offered(word))
    # v1.0.350: and what the own reader and OpenOCR 2 read alike
    from . import two_readers

    settled += two_readers.settle(
        Path(key).name, lines, lambda word: not word.get("confirmed"),
        open_words.video_ids(lines))
    settled += open_words.video_settle(lines, given.get("answers"),
                                       open_words.learned(tools),
                                       bool(given.get("reviewed")))
    lyrics = bool(numbers.get("reference_lines"))
    if settled:
        words = int(numbers.get("words") or 0)
        confirmed = sum(1 for line in lines for word in
                        line.get("words") or [] if word.get("confirmed"))
        numbers.update(confirmed=confirmed, task_words=settled)
        # v1.0.145: without lyrics (no whole text to judge any more) a
        # video is not complete
        numbers["complete"] = "yes" if words and confirmed == words and \
            int(numbers.get("timed") or 0) == words and lyrics and \
            numbers.get("covered_enough") else ""
    # v1.0.293: lyrics found under another artist count where they fit;
    # the language model hears they are another performance
    note = ""
    found_as = str(numbers.get("lyrics_from") or "").split(": ", 1)[-1]
    if " - " in found_as and " - " in str(name):
        from . import cdg_survey

        if cdg_survey.other_name(str(name).split(" - ", 1)[0],
                                 found_as.split(" - ", 1)[0]):
            note = found_as
    open_words.write_open(tools, open_words.VIDEO, name,
                          open_words.video_open(lines), note)
    return settled


def settle_answers(videos_folder: Path, cancelled=lambda: False,
                   waiting: list | None = None) -> dict:
    """v1.0.316 (the owner, 23 December: all the work of the reviewers
    taken by the program): the answers to videos that came after K.1
    finished them, taken into the kept finish now - not first at K.1's
    next pass. A video of KaraFun complete now goes to ``karafun_read``
    as K.1 does it. Returns ``{"videos", "words", "complete", "moved"}``.
    """
    from . import open_words, song_store

    folder = Path(videos_folder)
    tools = folder.parent
    out = {"videos": 0, "words": 0, "complete": 0, "moved": 0}
    if waiting is None:
        waiting = open_words.waiting_answers(tools, open_words.VIDEO)
    # v1.0.327: and videos whose lyrics two sites agree on
    from . import leading_lyrics

    by_sites = leading_lyrics.waiting_videos(FINISH_PLACE, waiting)
    # v1.0.344: and videos of songs heard since
    from . import heard_proof

    by_sites += heard_proof.more(
        leading_lyrics._config(), ("karafun", "video"),
        song_store.names(FINISH_PLACE), [*waiting, *by_sites])
    from . import two_readers

    by_sites += two_readers.more("video", [*waiting, *by_sites])
    waiting, by_sites = list(waiting) + by_sites, set(by_sites)
    if not waiting:
        return out
    from . import cdg_survey

    there = cdg_survey.places_there([folder])
    by_stem = {Path(name).stem: name
               for name in song_store.names(FINISH_PLACE)}
    ledger = open_words.settled_ledger(tools)
    taken: list = []
    todo = collections.deque(waiting)
    while todo:
        stem = todo.popleft()
        if cancelled():
            break
        taken.append(stem)
        name = by_stem.get(stem)
        found = song_store.get(FINISH_PLACE, name) if name else None
        key = str((found or {}).get("key") or "")
        if not isinstance(found, dict) or not key:
            continue
        if stem in by_sites and (found.get("numbers") or {}).get(
                "complete") == "yes":
            continue
        settled = with_task(folder, key, found)
        if not settled:
            # v1.0.321: the storage out of reach - not taken, the next look
            if there and not cdg_survey.places_there([folder]):
                taken.pop()
                if cdg_survey.storage_back(there, cancelled):
                    todo.appendleft(stem)
                    continue
                break
            continue
        song_store.put(FINISH_PLACE, name, found, "settle")
        out["videos"] += 1
        out["words"] += settled
        numbers = found.get("numbers") or {}
        if numbers.get("complete") != "yes":
            continue
        out["complete"] += 1
        video = folder / key
        if move_complete(folder, video, found.get("lines") or []) \
                if is_karafun(key) and video.is_file() else \
                keep_beside(video, found):
            out["moved"] += 1
    if taken:
        open_words.mark_settled(tools, open_words.VIDEO, taken, ledger)
    return out


def _write_rows(path: Path, header: list, rows: list) -> None:
    with Path(path).open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(header)
        writer.writerows(rows)


def report_text(rows, moved: int, to_check: int, place: Path) -> str:
    read = [row for row in rows if row.get("words")]
    words = sum(int(row.get("words") or 0) for row in read)
    sure = sum(int(row.get("confirmed") or 0) for row in read)
    timed = sum(int(row.get("timed") or 0) for row in read)
    complete = sum(1 for row in read if row.get("complete") == "yes")
    share = (lambda n: f"{100 * n / words:.1f}%" if words else "-")
    parts = ["## " + t("karafun_check_title"), "",
             t("karafun_check_intro").format(
                 videos=len(rows), read=len(read), complete=complete,
                 moved=moved, words=words, sure=share(sure),
                 timed=share(timed), check=to_check, folder=place)]
    # v1.0.180: what the colour (K.10) did
    colour = {key: sum(int(row.get(key) or 0) for row in read)
              for key in ("colour_timed", "colour_added", "colour_open",
                          "colour_untrusted")}
    if any(colour.values()):
        parts += ["", t("karafun_check_colour").format(
            timed=colour["colour_timed"], added=colour["colour_added"],
            open=colour["colour_open"], untrusted=colour["colour_untrusted"])]
    return "\n".join(parts)
