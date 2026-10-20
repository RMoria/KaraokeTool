"""Who made a karaoke video, told from its intro or watermark (v1.0.42, B719).

Karaoke videos come from a few makers, and the videos of one maker look
alike: the same place for the lines, the same letters, the same colours,
often the same intro. When the reader knows who made a video it can treat
it like the others of that maker - :mod:`modules.video_learning` learns
settings per kind of video, and a maker is a better kind than the number of
rows of lyrics.

Nothing is known by heart: the names are found in what the text reader
saw. A word that stands in the intro (the first :data:`INTRO_S` seconds) or
in the picture for most of the video (a watermark), that is no word of the
song's lyrics and no general karaoke word, and that turns up in the videos
of at least two different songs, is a maker's name. A video's maker is the
name of that kind it shows that the most videos share.

What was found is kept in ``kt_data/video/makers.json`` beside the video
data.
"""
from __future__ import annotations

import json
import logging
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

#: The intro: the first this many seconds.
INTRO_S = 25.0
#: A text in the picture for at least this share of the video's readings
#: is a watermark.
WATERMARK_SHARE = 0.5
#: A maker's name is found in the videos of at least this many songs ...
MIN_SONGS = 3
#: ... and below this many it may not be just words of songs run together.
SURE_SONGS = 6
#: A word in more than this share of all videos (of ten or more) is no
#: name (karaoke...).
TOO_COMMON = 0.6
#: Two names seen in this share of the same videos are one maker's.
TOGETHER = 0.8
#: The shortest name.
MIN_LETTERS = 4


def _words(text: str) -> list[str]:
    # "2013recisio": a year in front of a name is no part of it
    words = (re.sub(r"^[0-9]+(?=[a-z])", "", w)
             for w in re.split(r"[^a-z0-9]+", str(text).lower()))
    return [w for w in words if len(w) >= MIN_LETTERS]


def _general_words() -> set[str]:
    """The general words of karaoke video names, in every language."""
    from .lyrics_fetch import vocabulary

    found = set()
    for key in ("words_video_noise", "words_video_maker_noise"):
        for part in vocabulary(key).split("|"):
            found |= set(_words(re.sub(r"\\.", " ", part)))
    return found


def _function_words() -> set[str]:
    """Short words that hold nothing of a name (in every language)."""
    from .lyrics_fetch import vocabulary

    return {w for w in re.split(r"[^a-z]+", vocabulary("words_function")
                                .lower()) if w}


def candidates(sightings: list, lyrics_words: set[str]) -> set[str]:
    """The words in a video's intro or watermark that are not its lyrics."""
    if not sightings:
        return set()
    moments = sorted({s.time for s in sightings})
    seen: dict[str, set[float]] = defaultdict(set)
    for sighting in sightings:
        for word in _words(sighting.text):
            seen[word].add(sighting.time)
    out = set()
    for word, times in seen.items():
        if word in lyrics_words:
            continue
        if min(times) < INTRO_S or \
                len(times) >= WATERMARK_SHARE * len(moments):
            out.add(word)
    return out


def _variants(names: dict[str, int]) -> dict[str, str]:
    """v1.0.44: one name for the ways the text reader misread a maker's
    name ("partytyme", "dartytyme", "tyme"): a name one letter off a more
    common one, or held in it, is that one."""
    from rapidfuzz.distance import Levenshtein

    canon: dict[str, str] = {}
    for word in sorted(names, key=lambda w: (-names[w], -len(w), w)):
        home = next((c for c in set(canon.values())
                     if len(word) >= 4 and len(c) >= 4 and (
                         (min(len(word), len(c)) >= 5 and
                          Levenshtein.distance(word, c) <= 1)
                         or (min(len(word), len(c)) >= 7 and
                             Levenshtein.distance(word, c) <= 2)
                         or word in c or c in word)), None)
        canon[word] = home or word
    return canon


def _made_of(word: str, parts: set[str]) -> bool:
    """Is ``word`` only general words run together ("inthe",
    "karaokeversion")?"""
    if not word:
        return True
    return any(word.startswith(part) and _made_of(word[len(part):], parts)
               for part in parts if part)


def _near_general(word: str, general: set[str]) -> bool:
    """A misreading of a general word ("karauke")."""
    from rapidfuzz.distance import Levenshtein

    return any(len(word) >= 5 and len(other) >= 5 and
               Levenshtein.distance(word, other) <= (2 if len(word) >= 7
                                                     else 1)
               for other in general)


def assign(found: dict[str, set[str]], songs: dict[str, str],
           general: set[str] | None = None,
           lyrics: set[str] | None = None) -> dict[str, str]:
    """``video -> maker`` from the candidate words of every video and the
    song of every video. ``lyrics``: every word of every song's text - a
    maker's name is in none (v1.0.44)."""
    general = _general_words() if general is None else general
    general_only = set(general)
    joined = set(general) | _function_words()
    # the songs' own names are no makers either
    titles = {w for song in songs.values() for w in _words(song)}
    titles |= {"".join(_words(song)) for song in songs.values()}
    general = set(general) | set(lyrics or ()) | titles
    by_word: dict[str, set[str]] = defaultdict(set)
    for video, words in found.items():
        for word in words:
            by_word[word].add(video)
    total = max(1, len(found))
    possible = {}
    for word, videos in by_word.items():
        if word in general or (total >= 10 and
                               len(videos) > TOO_COMMON * total) \
                or _made_of(word, joined) or any(
                    word in title for title in titles if len(word) >= 5):
            continue
        possible[word] = len(videos)
    # the misreadings of one name first, then the songs it is seen with
    canon = _variants(possible)
    seen_with: dict[str, set[str]] = defaultdict(set)
    for word in possible:
        seen_with[canon[word]] |= {songs.get(v, v) for v in by_word[word]}
    lyric_parts = {w for w in (lyrics or ()) if len(w) >= 2} | joined
    names = {}
    for word, count in possible.items():
        reach = len(seen_with[canon[word]])
        if reach < MIN_SONGS or _near_general(word, general_only):
            continue
        # a few songs only, and just their words run together ("causei"):
        # lyrics the reader read without spaces
        if reach < SURE_SONGS and _made_of(word, lyric_parts):
            continue
        names[word] = count
    # names that come in the same videos are one maker's ("zoom" and
    # "entertainments" of zoom-entertainments.co.uk)
    shows: dict[str, set[str]] = defaultdict(set)
    for video, words in found.items():
        for word in words:
            if word in names:
                shows[canon[word]].add(video)
    order = sorted(shows, key=lambda w: (-len(shows[w]), w))
    group: dict[str, str] = {}
    for word in order:
        home = next((other for other in order[:order.index(word)]
                     if group.get(other) == other and
                     len(shows[word] & shows[other]) >=
                     TOGETHER * min(len(shows[word]), len(shows[other]))),
                    None)
        group[word] = home or word
    spelled: dict[str, list[str]] = defaultdict(list)
    for word in sorted(names, key=lambda w: (-names[w], w)):
        spelled[group[canon[word]]].append(word)
    label = {head: "/".join(dict.fromkeys(words[:2]))
             for head, words in spelled.items()}
    out = {}
    for video, words in found.items():
        mine = {group[canon[w]] for w in words if w in names}
        if mine:
            best = max(mine, key=lambda w: (len(shows[w]), len(w), w))
            out[video] = label[best]
    return out


def find(queue, results, kept_texts: dict) -> dict[str, str]:
    """The maker of every video read in a run of 1.5.21."""
    from . import lyrics_fetch, video_lyrics, video_trial

    cache = video_trial.data_dir(queue) / "read"
    found: dict[str, set[str]] = {}
    songs: dict[str, str] = {}
    everything: set[str] = set()
    for result in results:
        sightings = video_lyrics._load_sightings(video_lyrics._cache_file(
            cache, Path(result.video), result.video)) or []
        reference = kept_texts.get(result.video)
        lyrics_words = set()
        if reference is not None:
            for lines in list(reference.versions.values()) or \
                    [reference.lines]:
                lyrics_words |= set(_words(" ".join(lines)))
        found[result.video] = candidates(sightings, lyrics_words)
        everything |= lyrics_words
        songs[result.video] = " ".join(lyrics_fetch.normal_words(
            f"{result.artist} {result.title}"))
    return assign(found, songs, lyrics=everything)


def file(queue) -> Path:
    from . import video_trial

    return video_trial.data_dir(queue) / "makers.json"


def save(queue, makers: dict[str, str]) -> None:
    try:
        file(queue).parent.mkdir(parents=True, exist_ok=True)
        file(queue).write_text(json.dumps(makers, ensure_ascii=False,
                                          indent=1), encoding="utf-8")
    except OSError as exc:
        logger.warning(t("log_video_makers_not_saved"), exc)


def load(queue) -> dict[str, str]:
    try:
        data = json.loads(file(queue).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def report_rows(results) -> list[str]:
    """Per maker: how many videos, how well they were read, and whether
    they look alike (B719)."""
    groups: dict[str, list] = defaultdict(list)
    for result in results:
        groups[result.maker or "-"].append(result)
    if set(groups) == {"-"}:
        return ["", t("video_makers_none")]
    out = ["", "### " + t("video_makers_title"), "",
           t("video_makers_cols"), "| --- | ---: | ---: | ---: | ---: | --- |"]
    for maker, rows in sorted(groups.items(),
                              key=lambda item: (item[0] == "-",
                                                -len(item[1]))):
        heights = Counter(int(r.source.get("height") or 0) for r in rows)
        out.append(
            f"| {maker} | {len(rows)} | "
            f"{_share(r.comparison.coverage for r in rows)} | "
            f"{_share(r.comparison.precision for r in rows)} | "
            f"{_share(r.comparison.timed_share for r in rows)} | "
            f"{', '.join(f'{h}p x{n}' for h, n in heights.most_common(3))} |")
    out += ["", t("video_makers_legend")]
    return out


def _share(values) -> str:
    values = [v for v in values if v is not None]
    return f"{100 * statistics.mean(values):.0f}%" if values else "-"
