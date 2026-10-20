"""The times LRCLIB gives with a text, and laying them on a video (v1.0.47).

LRCLIB, the open lyrics database the program already asks (B715), often
has a song's text with a time per line (LRC: ``[01:02.34] a line``) and
now and then a time per word too (enhanced LRC: ``<01:02.34> word``). The
times are those of a recording of the song - mostly the original - and
come with its duration. :func:`lyrics_fetch.fetch_reference` keeps what
LRCLIB answered as ``lrclib.json`` beside the text.

Two uses (B738):

* a karaoke video of a song that is no project of the owner (a KaraFun
  video) gets its line times from LRCLIB, laid on the video: the moments
  the reader saw lines being sung decide the shift (the intro) and a small
  difference in tempo (a re-recording) - and whether it fits at all, just
  like the harmony (B729): clearly more often than at a random shift;
* a project with a hand timing shows how well LRCLIB's times agree with
  it - the measure of whether they can help the program's own timing.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

#: The tempo a re-recording may differ by.
SPEEDS = np.arange(0.95, 1.0501, 0.0025)
#: A time laid on is "there" within this many seconds of a front.
HIT_S = 0.5
#: Believed from this hit rate on, and at least twice chance. On 60 of
#: the owner's videos with LRCLIB times 31 reached 0.4 - several of them
#: only just, at a tempo 3-5% off: half is the safer line.
HIT_MIN = 0.5
#: At least this many lines with a time, and this many fronts.
MIN_LINES = 8
MIN_FRONTS = 10
#: A song LRCLIB has no times for is asked again after this many days.
NOTHING_DAYS = 7.0
#: The bins of the shift search (seconds).
BIN_S = 0.25

_TAG = re.compile(r"\[(\d+):(\d+(?:[.:]\d+)?)\]")
_WORD = re.compile(r"<(\d+):(\d+(?:[.:]\d+)?)>")
_OFFSET = re.compile(r"\[offset:\s*([+-]?\d+)\]", re.I)


@dataclass
class SyncedLine:
    text: str
    start: float
    #: ``(word, start)`` when the source has word times (enhanced LRC).
    words: list[tuple[str, float]] = field(default_factory=list)


@dataclass
class Synced:
    lines: list[SyncedLine]
    #: The duration of the recording the times belong to (s), or 0.
    duration: float = 0.0

    @property
    def has_words(self) -> bool:
        timed = [line for line in self.lines if line.text.strip()]
        return bool(timed) and all(len(line.words) >= 1 for line in timed)

    def starts(self) -> list[float]:
        return [line.start for line in self.lines if line.text.strip()]


def _seconds(minutes: str, seconds: str) -> float:
    return int(minutes) * 60 + float(seconds.replace(":", "."))


def parse_lrc(text: str) -> list[SyncedLine]:
    """The lines of an LRC text with their times, in time order; a line
    with several tags (a chorus written once) comes once per tag."""
    offset = 0.0
    found = _OFFSET.search(text or "")
    if found:
        # LRC: a positive offset makes the lyrics come sooner
        offset = -int(found.group(1)) / 1000.0
    out = []
    for raw in (text or "").splitlines():
        tags = list(_TAG.finditer(raw))
        if not tags:
            continue
        rest = raw[tags[-1].end():]
        words: list[tuple[str, float]] = []
        marks = list(_WORD.finditer(rest))
        for number, mark in enumerate(marks):
            end = marks[number + 1].start() if number + 1 < len(marks) \
                else len(rest)
            word = rest[mark.end():end].strip()
            if word:
                words.append((word, _seconds(mark.group(1), mark.group(2))
                              + offset))
        plain = " ".join(_WORD.sub(" ", rest).split())
        for tag in tags:
            start = _seconds(tag.group(1), tag.group(2)) + offset
            if words and tag is not tags[0]:
                shift = start - (_seconds(tags[0].group(1),
                                          tags[0].group(2)) + offset)
                these = [(w, s + shift) for w, s in words]
            else:
                these = list(words)
            out.append(SyncedLine(plain, start, these))
    out.sort(key=lambda line: line.start)
    return out


def parse_lyricsfile(text: str) -> list[SyncedLine]:
    """LRCLIB's newer ``lyricsfile`` (YAML): lines with ``start_ms``, and
    with ``hasWordSync`` the words of a line with theirs. Empty when it
    cannot be read."""
    try:
        import yaml
    except ImportError:
        return []
    try:
        data = yaml.safe_load(text or "")
    except Exception:  # noqa: BLE001 - a file of another site
        return []
    if not isinstance(data, dict) or not isinstance(data.get("lines"), list):
        return []
    out = []
    for item in data["lines"]:
        if not isinstance(item, dict) or "start_ms" not in item:
            continue
        words = []
        for word in item.get("words") or item.get("syllables") or []:
            if isinstance(word, dict) and "start_ms" in word:
                words.append((str(word.get("text", "")).strip(),
                              float(word["start_ms"]) / 1000.0))
        out.append(SyncedLine(str(item.get("text", "")).strip(),
                              float(item["start_ms"]) / 1000.0,
                              [w for w in words if w[0]]))
    out.sort(key=lambda line: line.start)
    return out


def from_lrclib(raw: str) -> Synced | None:
    """What LRCLIB answered (its json), or ``None`` without times. Word
    times come from its ``lyricsfile`` or from enhanced LRC."""
    try:
        data = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    lines: list[SyncedLine] = []
    if data.get("hasWordSync") and data.get("lyricsfile"):
        lines = parse_lyricsfile(str(data["lyricsfile"]))
    if not lines and data.get("syncedLyrics"):
        lines = parse_lrc(str(data["syncedLyrics"]))
    if sum(1 for line in lines if line.text.strip()) < MIN_LINES:
        return None
    try:
        duration = float(data.get("duration") or 0.0)
    except (TypeError, ValueError):
        duration = 0.0
    return Synced(lines, duration)


def fits(synced: Synced | None, duration: float | None) -> bool:
    """v1.0.51: are these the times of a recording of this length? (No
    length to go by: yes.)"""
    from .lyrics_fetch import DURATION_S

    if synced is None:
        return False
    if not duration or not synced.duration:
        return True
    return abs(synced.duration - duration) <= DURATION_S


def load(artist: str, title: str, cache: Path | None = None,
         duration: float | None = None) -> Synced | None:
    """LRCLIB's times of a song, as kept beside its text; v1.0.51: with
    ``duration`` only when they belong to a recording of that length."""
    from . import lyrics_fetch

    cache = cache or lyrics_fetch.CACHE_DIR
    for first, second in ((artist, title), (title, artist)):
        path = lyrics_fetch._folder(first, second, cache) / "lrclib.json"
        try:
            synced = from_lrclib(path.read_text(encoding="utf-8"))
        except OSError:
            continue
        return synced if fits(synced, duration) else None
    return None


def get(artist: str, title: str, duration: float | None = None,
        cache: Path | None = None) -> Synced | None:
    """Kept, or asked of LRCLIB - the version of the original's length."""
    return load(artist, title, cache, duration) or \
        fetch(artist, title, cache, duration=duration)


def fetch(artist: str, title: str, cache: Path | None = None,
          get=None, duration: float | None = None) -> Synced | None:
    """LRCLIB asked again for times only (a text kept before v1.0.47 may
    come from a hit without them); what it gives is kept beside the
    text."""
    from . import lyrics_fetch

    import time

    cache = cache or lyrics_fetch.CACHE_DIR
    get = get or lyrics_fetch.http_fetch
    folder = lyrics_fetch._folder(artist, title, cache)
    nothing = folder / "lrclib_none.json"
    # v1.0.48: the timing asks every time it is made - a song LRCLIB has
    # no times for is asked again after a week, not every time
    try:
        asked = json.loads(nothing.read_text(encoding="utf-8"))
        same = not duration or abs(float(asked.get("duration") or 0)
                                   - duration) <= 1.0
        if same and time.time() - float(asked["at"]) < \
                NOTHING_DAYS * 86400:
            return None
    except (OSError, ValueError, KeyError, TypeError):
        pass
    synced = None
    raw = ""
    try:
        page = lyrics_fetch.lrclib_page(artist, title, get, duration)
        if page is not None:
            raw = get(page)
            synced = from_lrclib(raw)
    except (lyrics_fetch.FetchError, OSError, ValueError):
        return None                     # not reached: asked again later
    if not fits(synced, duration):
        synced = None                   # v1.0.51: another version's times
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if synced is not None:
            (folder / "lrclib.json").write_text(raw, encoding="utf-8")
        else:
            nothing.write_text(json.dumps({"at": time.time(),
                                           "duration": duration}),
                               encoding="utf-8")
    except OSError:
        pass
    return synced


# -- laying times on other times ---------------------------------------------------------------

def _hits(mapped: np.ndarray, fronts: np.ndarray, within: float) -> float:
    if mapped.size == 0 or fronts.size == 0:
        return 0.0
    gaps = np.min(np.abs(mapped[:, None] - fronts[None, :]), axis=1)
    return float(np.mean(gaps <= within))


def fit(times: list[float], fronts: list[float], within: float = HIT_S,
        speeds=SPEEDS) -> dict:
    """The straight line ``a * time + b`` that lays ``times`` on the most
    ``fronts``: ``{"ok", "a", "b", "hit", "chance"}``. Believed when the
    hit rate is at least :data:`HIT_MIN` and twice what a random shift
    gives."""
    source = np.array(sorted(times), dtype=float)
    target = np.array(sorted(fronts), dtype=float)
    if source.size < MIN_LINES or target.size < MIN_FRONTS:
        return {"ok": False, "why": "too_few"}
    best = (-1.0, 1.0, 0.0)
    for a in speeds:
        shifts = (target[None, :] - a * source[:, None]).ravel()
        bins = np.round(shifts / BIN_S).astype(int)
        values, counts = np.unique(bins, return_counts=True)
        for value in values[np.argsort(counts)[-3:]]:
            near = shifts[np.abs(shifts - value * BIN_S) <= BIN_S]
            b = float(np.median(near))
            hit = _hits(a * source + b, target, within)
            if hit > best[0]:
                best = (hit, float(a), b)
    hit, a, b = best
    # the pairs that hit decide the line exactly (least squares)
    mapped = a * source + b
    nearest = target[np.argmin(np.abs(mapped[:, None] - target[None, :]),
                               axis=1)]
    close = np.abs(nearest - mapped) <= within
    if close.sum() >= MIN_LINES // 2:
        fine_a, fine_b = np.polyfit(source[close], nearest[close], 1)
        if speeds[0] <= fine_a <= speeds[-1]:
            fine_hit = _hits(fine_a * source + fine_b, target, within)
            if fine_hit >= hit:
                hit, a, b = fine_hit, float(fine_a), float(fine_b)
    rng = np.random.default_rng(7)
    chance = float(np.mean([
        _hits(a * source + b + shift, target, within)
        for shift in rng.choice([-1, 1], 30) * rng.uniform(3, 20, 30)]))
    return {"ok": hit >= max(HIT_MIN, 2 * chance), "a": round(a, 4),
            "b": round(b, 3), "hit": round(hit, 3),
            "chance": round(chance, 3)}


def laid_on(synced: Synced, a: float, b: float) -> list[dict]:
    """The lines with their times laid on: ``{"text", "start",
    "syllables"}`` (one piece per word when the source has word times)."""
    out = []
    timed = [line for line in synced.lines if line.text.strip()]
    for number, line in enumerate(timed):
        following = timed[number + 1].start if number + 1 < len(timed) \
            else line.start + 5.0
        pieces = []
        for index, (word, start) in enumerate(line.words):
            end = line.words[index + 1][1] if index + 1 < len(line.words) \
                else min(following, start + 1.5)
            pieces.append({"text": (" " if index else "") + word,
                           "start": round(a * start + b, 3),
                           "end": round(a * max(start, end) + b, 3)})
        out.append({"text": line.text, "start": round(a * line.start + b, 3),
                    "syllables": pieces})
    return out
