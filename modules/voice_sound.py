"""v1.0.361: when the voice sounds, for the times of a song heard.

The owner, 29 December, watching a series with subtitles: "what we do with
mp3s, there must be likenesses; see whether we can learn from those
projects". A subtitle comes in on the first picture of the sound, and
stable-ts (https://pypi.org/project/stable-ts/) moves every time that lies
in a silence to where the silence ends. The projects of this program do so
since B330; the loose songs were timed by the listeners alone.

* :func:`loudness`: how loud the voice (without the music) is, per
  :data:`STEP_S`, against its loudest moments - as stable-ts measures it;
  small enough to keep with the song (:func:`packed`).
* :func:`stretches`: where it sounds; a blip does not count, a breath
  between two words is no silence.
* :func:`on_voice`: a line begins where the voice sets in and its last word
  ends where the voice falls silent, within the :class:`Rule` that E.33
  learns from the songs somebody else timed (:func:`learn`) - and only when
  it brings the songs it did not learn from nearer to those times.
"""
from __future__ import annotations

import base64
import itertools
import json
import statistics
import subprocess
import zlib
from pathlib import Path
from typing import NamedTuple, Sequence

from .translations import t

STEP_S = 0.02
RATE = 16000
#: The loudest thousandth is full; twice as loud as that does not count.
LOUDEST = 0.001
#: Sounding shorter than this is a blip; silent shorter a breath.
BLIP_S, BREATH_S = 0.1, 0.12
#: A word lasts at least this long.
WORD_S = 0.06
#: The end of a line goes on with the voice for so long at most.
HOLD_S = 1.0
RULE_FILE = "voice_rule.json"
#: Learned from at least so many songs, and used when so much larger a
#: share of the beginnings of lines lies within 0.1 and 0.2 s.
SONGS_LEAST, GAIN = 16, 0.005


class Rule(NamedTuple):
    #: From this loudness on (0-255) the voice sounds.
    level: int
    #: The voice set in at most so long before our time, or after it.
    back: float
    ahead: float
    #: The word begins so long after the voice sets in (-: before).
    lag: float = 0.0


def loudness(path: Path) -> bytes:
    """Per :data:`STEP_S` how loud ``path`` is (0-255)."""
    import numpy as np

    from . import ffmpeg, proc

    tool = ffmpeg.find_executable("ffmpeg")
    if tool is None:
        raise RuntimeError(t("err_ffmpeg_missing"))
    done = proc.run([tool, "-v", "error", "-i", str(path), "-ac", "1", "-ar",
                     str(RATE), "-f", "s16le", "-"], text=False, check=False,
                    timeout=600)
    wave = np.frombuffer(done.stdout[:len(done.stdout) // 2 * 2],
                         dtype="<i2").astype("float32")
    size = int(RATE * STEP_S)
    count = len(wave) // size
    if count < 10:
        return b""
    level = np.sqrt((wave[:count * size].reshape(count, size) ** 2).mean(1))
    # five steps together, as stable-ts: a consonant is no silence
    level = np.convolve(np.pad(level, 2, mode="reflect"), np.ones(5) / 5,
                        "valid")
    full = float(np.sort(level)[-max(1, int(count * LOUDEST)):][0])
    if full < 1.0:
        return b""
    return np.clip(level / full * 255, 0, 255).round().astype(
        "uint8").tobytes()


def packed(loud: bytes) -> str:
    return base64.b64encode(zlib.compress(loud, 9)).decode("ascii")


def unpacked(text) -> bytes:
    try:
        return zlib.decompress(base64.b64decode(str(text or "")))
    except (ValueError, zlib.error):
        return b""


def for_songs(files: dict) -> dict:
    """Task on the computer of the storage: ``{name: packed}`` of the voices
    kept there ("" where there is none), read from its own disk."""
    from . import test_board

    out = {}
    for number, (name, path) in enumerate(sorted(files.items())):
        test_board.running("E.33", done=number, total=len(files))
        try:
            out[name] = packed(loudness(Path(path))) \
                if Path(path).is_file() else ""
        except (OSError, RuntimeError, subprocess.SubprocessError):
            out[name] = ""
    test_board.done("E.33")
    return {"loud": out}


def stretches(loud: bytes, level: int) -> list[tuple[float, float]]:
    """``[(from, to)]`` where the voice sounds."""
    found: list[list[int]] = []
    since = None
    for at, value in enumerate(itertools.chain(loud, (0,))):
        if value >= level:
            since = at if since is None else since
        elif since is not None:
            if found and (since - found[-1][1]) * STEP_S < BREATH_S:
                found[-1][1] = at
            else:
                found.append([since, at])
            since = None
    return [(a * STEP_S, b * STEP_S) for a, b in found
            if (b - a) * STEP_S >= BLIP_S]


def begin(start: float, sounds: Sequence[tuple[float, float]], rule: Rule
          ) -> float:
    """Where a line that begins at ``start`` by the listeners begins by the
    voice."""
    for a, b in sounds:
        if b <= start:
            continue
        if a <= start:                      # it sounds already: since when?
            return a + rule.lag if start - a <= rule.back else start
        return a + rule.lag if a - start <= rule.ahead else start
    return start


def _between(word: dict, start: float, end: float) -> None:
    """The word and its syllables from ``start`` to ``end``."""
    was, long = word["start"], max(0.001, word["end"] - word["start"])

    def moved(x: float) -> float:
        return round(start + (x - was) / long * (end - start), 3)

    for part in word.get("syllables") or ():
        part.update({key: moved(part[key]) for key in ("start", "end")
                     if part.get(key) is not None})
    word["start"], word["end"] = round(start, 3), round(end, 3)


def on_voice(lines: Sequence[dict], loud: bytes, rule: Rule | None,
             kept: frozenset | set = frozenset()) -> int:
    """The lines of a song (as in a ``.timing.json``) laid on the voice;
    ``kept``: the numbers of the lines somebody else timed exactly. How
    many began elsewhere."""
    if not rule or not loud:
        return 0
    sounds = stretches(loud, rule.level)
    count = 0
    for number, line in enumerate(lines):
        words = line.get("words") or []
        if not words:
            continue
        first, last = words[0], words[-1]
        if number not in kept:
            start = begin(first["start"], sounds, rule)
            low = lines[number - 1]["words"][-1]["start"] + WORD_S \
                if number and lines[number - 1].get("words") else 0.0
            high = (words[1]["start"] if len(words) > 1 else
                    first["end"]) - WORD_S
            if low <= start <= high and abs(start - first["start"]) > 0.005:
                _between(first, start, max(first["end"], start + WORD_S))
                count += 1
        after = next((other["words"][0]["start"] for other in
                      lines[number + 1:] if other.get("words")), None)
        # the last word: till the voice falls silent, not till the next
        end = next((b for a, b in sounds if a <= last["start"] + 0.1 < b),
                   last["end"])
        end = min(end, last["end"] + HOLD_S,
                  after - 0.02 if after is not None else end)
        if end >= last["start"] + 0.1:
            _between(last, last["start"], end)
        line["start"], line["end"] = first["start"], last["end"]
    return count


def _near(pairs) -> float:
    """The mean share within 0.1 and 0.2 s."""
    off = [abs(a - b) for a, b in pairs]
    return (sum(x <= 0.1 for x in off) + sum(x <= 0.2 for x in off)) / \
        max(1, 2 * len(off))


def learn(songs: Sequence[tuple[bytes, Sequence[tuple[float, float]]]]
          ) -> dict:
    """The best :class:`Rule` by ``[(loudness, [(our start of a line,
    his)])]``: chosen on every other song, judged on the rest. ``{"rule",
    "songs", "lines", "before", "after"}``; ``rule`` ``None`` when it does
    not help there."""
    mine, rest = list(songs)[::2], list(songs)[1::2]
    if len(songs) < SONGS_LEAST:
        return {"rule": None, "songs": len(songs)}
    best, best_near = None, _near(
        pair for _loud, pairs in mine for pair in pairs)
    for level in (6, 10, 16, 26, 40, 60):
        heard = [(stretches(loud, level), pairs) for loud, pairs in mine]
        for back, ahead in itertools.product((0.0, 0.1, 0.2, 0.35, 0.6),
                                             (0.0, 0.15, 0.3, 0.6)):
            if not back and not ahead:
                continue
            free = Rule(level, back, ahead)
            late = [his - start for sounds, pairs in heard
                    for ours, his in pairs
                    for start in (begin(ours, sounds, free),)
                    if start != ours and abs(his - start) < 0.5]
            if not late:
                continue
            rule = free._replace(lag=round(statistics.median(late), 3))
            near = _near((begin(ours, sounds, rule), his)
                         for sounds, pairs in heard for ours, his in pairs)
            if near > best_near:
                best, best_near = rule, near
    pairs = [(stretches(loud, best.level) if best else [], rows)
             for loud, rows in rest]
    before = _near(pair for _s, rows in pairs for pair in rows)
    after = _near((begin(ours, sounds, best), his) for sounds, rows in pairs
                  for ours, his in rows) if best else before
    return {"rule": list(best) if best and after - before >= GAIN else None,
            "tried": list(best) if best else None, "songs": len(songs),
            "lines": sum(len(rows) for _l, rows in songs),
            "before": round(before, 4), "after": round(after, 4)}


def rule_of(config_dir: Path) -> Rule | None:
    try:
        found = json.loads((Path(config_dir) / RULE_FILE).read_text(
            encoding="utf-8")).get("rule")
        return Rule(*found) if found else None
    except (OSError, ValueError, TypeError, AttributeError):
        return None
