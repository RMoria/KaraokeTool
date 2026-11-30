"""The video reader learns (v1.0.36) - experiment E.2.

The reader of karaoke videos (:mod:`modules.video_lyrics`) has a dozen
numbers that decide what it calls the colour front, where a word begins
and ends, what a logo is. They were set by hand on two videos. Here they
are learned, without a model and without a graphics card: from videos
whose true timing is known, by trying other settings on what was
measured of those videos once (a measured video is judged again in a
fraction of a second) and keeping what does better - on videos the
trying did not look at.

The videos with a true timing:

* the JamendoLyrics videos of experiment E.1 - made by the program itself
  from the hand timing of the data set, with intros, countdowns and
  moving backgrounds thrown in: the word times are known exactly;
* the owner's own karaoke videos of songs that have a hand timing as a
  project. Their audio is laid against the project's original to find
  where the song sits in the video (and whether it runs faster or
  slower); the line starts of the hand timing are then the truth. The
  words of a project are those of its karaoke text, which may be a
  parody, so here only the lines count, not the words.

What is learned and kept (``kt_data/video/learning/state.json``):

* the settings, for all videos and - once there are enough videos of a
  kind - per kind of video (how many rows of lyrics, small or large
  letters);
* texts that came out of the videos but are no lyrics (titles, websites,
  channel names) - seen in two videos, they are skipped from then on;
* words the text reader keeps misreading, put right from then on;
* every round in a history, with the score on the videos it learned
  from and on the ones it did not.

The trying goes through the work queue: every helper judges a share of
the candidate settings on every video. A setting is only taken when it
does better on the videos it learned from and no worse on the others.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import logging
import random
import statistics
import time
from pathlib import Path

import numpy as np

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.2"
#: Truths with times: the settings are judged on these.
TIMED = ("words", "lines")
#: Truths the words are learned from: the hand timing of JamendoLyrics and
#: the text of the sites (v1.0.39).
WORDS_FROM = ("words", "text")
#: A video's text from the sites counts when this share of the lines read
#: is found in it.
TEXT_MATCH_SHARE = 0.4
#: The kind of job that judges candidate settings.
JOB_KIND = "vlearn_eval"
#: Candidate settings per round, and how many one job judges.
CANDIDATES = 24
#: B745: tried around the settings of a kind of video with its own.
STYLE_CANDIDATES = 6
PER_JOB = 6
#: Rounds of trying per run of the experiment.
ROUNDS = 3
#: A word or a line within this of its true time is on time.
ON_TIME_S = 0.3
#: v1.0.45: the share of the word ends in the score of a video.
END_WEIGHT = 0.2
#: What a line read that is no lyrics costs in the score.
NOISE_PRICE = 0.25
#: A kind of video gets settings of its own from this many videos on.
STYLE_MIN = 6
#: What may be tried, and between which bounds.
TUNABLE = {
    "event_share": (0.03, 0.6, float),      # v1.0.45: it sat at 0.1
    "global_share": (0.3, 0.95, float),
    "jump_price": (0.0, 0.3, float),
    "late_reward": (0.0, 0.01, float),
    "median_columns": (1, 61, int),
    "min_order": (0.5, 0.98, float),
    "min_front_frames": (2, 10, int),
    "present_share": (0.3, 0.9, float),
    "word_gap": (0.1, 0.5, float),
    "word_start": (-0.15, 0.4, float),     # v1.0.45: it sat near 0
    "word_end": (0.6, 1.0, float),
    "logo_s": (20.0, 120.0, float),
    "settle_share": (0.05, 0.6, float),
}


def base(queue) -> Path:
    from . import work_queue

    return work_queue.data_root(queue) / "video"


def tracks_file(queue, name: str) -> Path:
    return base(queue) / "tracks" / (_safe(name) + ".npz")


def content_of(video: Path) -> str:
    """v1.0.107: what a video is, whatever it is called (size and time of
    the file): a video that was moved or renamed is the same video."""
    info = Path(video).stat()
    return f"{info.st_size}-{int(info.st_mtime)}"


def _content_file(queue, content: str) -> Path:
    return base(queue) / "tracks_by_content" / (_safe(content) + ".txt")


def adopt_tracks(queue, name: str, content: str) -> bool:
    """v1.0.107 (the owner: a video read once is not read again, by any
    test): when this name has nothing measured but the same video was
    measured under another name, its measuring is taken over. True when
    there is something measured now."""
    import shutil

    target = tracks_file(queue, name)
    if target.exists():
        return True
    if not content:
        return False
    try:
        other = _content_file(queue, content).read_text(
            encoding="utf-8").strip()
    except OSError:
        return False
    source = tracks_file(queue, other)
    if not other or not source.exists():
        return False
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        spare = target.with_name(target.name + ".tmp")
        shutil.copyfile(source, spare)
        spare.replace(target)
    except OSError:
        return False
    return True


def remember_content(queue, name: str, content: str) -> None:
    """The name under which this video's measuring is kept."""
    if not content or not tracks_file(queue, name).exists():
        return
    path = _content_file(queue, content)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name, encoding="utf-8")
    except OSError:
        pass


def truth_file(queue, name: str) -> Path:
    return base(queue) / "truth" / (_safe(name) + ".json")


def state_file(queue) -> Path:
    return base(queue) / "learning" / "state.json"


def _safe(name: str) -> str:
    import re

    return re.sub(r"[^\w.-]+", "_", name)[:120]


# -- what is learned ------------------------------------------------------------------

def load_state(queue) -> dict:
    try:
        data = json.loads(state_file(queue).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("global", {})
            data.setdefault("styles", {})
            data.setdefault("ignore", [])
            data.setdefault("history", [])
            return data
    except (OSError, ValueError):
        pass
    return {"global": {}, "styles": {}, "ignore": [], "history": []}


def save_state(queue, state: dict) -> None:
    path = state_file(queue)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_name(path.name + ".part")
        spare.write_text(json.dumps(state, ensure_ascii=False, indent=1),
                         encoding="utf-8")
        spare.replace(path)
    except OSError as exc:
        logger.warning(t("log_learning_not_saved"), exc)


def settings_from(state: dict, style: str | None = None):
    """The reader's settings: learned for this kind of video when there
    are, else for all videos, with what was learned besides."""
    from .video_lyrics import ReaderSettings

    numbers = dict(state.get("global") or {})
    if style and style in (state.get("styles") or {}):
        numbers.update(state["styles"][style])
    numbers["ignore"] = list(state.get("ignore") or [])
    return ReaderSettings.from_dict(numbers)


def settings_for(queue, tracks=None):
    """What the reader uses for a video (its kind decided from its
    measured lines, when they are given)."""
    state = load_state(queue)
    return settings_from(state, style_of(tracks) if tracks else None)


# -- the kind of a video ---------------------------------------------------------------

def style_of(tracks) -> str:
    """How many rows of lyrics the picture has, and small or large
    letters - from the measured lines (where their boxes stand). A moving
    background is not told apart: inside the boxes of the letters it
    hardly shows (measured on a KaraFun video that has one)."""
    boxes = [tr.box for tr in tracks or () if len(tr.box) == 4]
    if not boxes:
        return "none"
    heights = sorted(max(1, b[3] - b[1]) for b in boxes)
    height = heights[len(heights) // 2]
    rows: dict[int, int] = {}
    for b in boxes:
        row = round(((b[1] + b[3]) / 2) / height)
        rows[row] = rows.get(row, 0) + 1
    count = sum(1 for n in rows.values() if n >= 0.1 * len(boxes))
    lines = "1" if count <= 1 else "2" if count == 2 else "3+"
    size = "small" if height < 26 else "large"
    return f"{lines}-{size}"


# -- held against the truth --------------------------------------------------------------

def _words(text: str) -> list[str]:
    from .lyrics_fetch import normal_words

    return normal_words(text)


def _likeness(texts: list[str], hand_texts: list[str]) -> tuple[float, float]:
    """How much a line read is like a hand line: as a whole (on the words,
    or on the letters when the text reader missed spaces), and as one row
    of it - a sentence too long for one row is shown on two (v1.0.40)."""
    whole = difflib.SequenceMatcher(None, texts, hand_texts).ratio()
    read_letters, hand_letters = "".join(texts), "".join(hand_texts)
    if not read_letters or not hand_letters:
        return whole, 0.0
    letters = difflib.SequenceMatcher(None, read_letters, hand_letters,
                                      autojunk=False)
    whole = max(whole, letters.ratio())
    piece = 0.0
    if 6 <= len(read_letters) < 0.8 * len(hand_letters) and \
            len(read_letters) >= 0.25 * len(hand_letters):
        same = sum(block.size for block in letters.get_matching_blocks())
        piece = same / len(read_letters)
        piece = piece if piece >= 0.85 else 0.0
    return whole, piece


def compare_words(read: dict, hand: list[dict], collect: bool = False,
                  detail: bool = False) -> dict:
    """The word times read against a hand timing with the same words (the
    JamendoLyrics videos).

    v1.0.40 (B707): every hand line is paired with one line read at most
    (or with the two rows it was shown on), and every line read with one
    hand line at most - of the lines read that look like it, the one sung
    nearest in time. Before, a line that was read four times (it moved up
    the screen) was paired four times, and the words found came out above
    100%. A line read that looks like lyrics but is not paired is a copy,
    no noise. With ``collect`` also the words read wrongly (``pairs``) and
    the lines that are no lyrics (``noise``)."""
    hand_lines = [(line, _words(line.get("text", ""))) for line in hand]
    hand_words = sum(len(words) for _line, words in hand_lines)
    hand_starts = []
    for line, _words_of in hand_lines:
        pieces = line.get("syllables") or ()
        hand_starts.append(float(pieces[0]["start"]) if pieces else None)
    reads = []
    for line in read.get("lines", ()):
        words = line.get("words") or []
        texts = _words(" ".join(w["text"] for w in words) if words
                       else line.get("text", ""))
        if texts:
            reads.append((line, words, texts))
    noise: list[str] = []
    matched = 0
    options = []
    for number, (line, words, texts) in enumerate(reads):
        row = [_likeness(texts, hand_texts) for _l, hand_texts in hand_lines]
        best = max((max(pair) for pair in row), default=0.0)
        if best < 0.5:
            noise.append(line.get("text", ""))
            continue
        matched += 1
        for index, (whole, piece) in enumerate(row):
            score = max(whole, piece)
            if score < 0.5 or score < best - 0.05:
                continue
            truth = hand_starts[index]
            gap = abs(float(words[0]["start"]) - truth) \
                if words and truth is not None else None
            # timed pairs first and nearest in time, then the most alike
            options.append((0 if gap is not None else 1,
                            gap if gap is not None else -score,
                            number, index, piece > whole))
    options.sort()
    used_read: set[int] = set()
    taken: dict[int, list[int]] = {}
    for _kind, _key, number, index, is_piece in options:
        if number in used_read:
            continue
        have = taken.get(index)
        if have:
            first_piece = len(have) == 1 and options_piece(options,
                                                           have[0], index)
            if not (is_piece and first_piece and abs(
                    float(reads[have[0]][0].get("appear", 0.0))
                    - float(reads[number][0].get("appear", 0.0))) <= 1.5):
                continue
        used_read.add(number)
        taken.setdefault(index, []).append(number)
    errors: list[float] = []
    ends: list[float] = []
    starts: list[float] = []
    pairs: list[tuple[str, str]] = []
    for index, numbers in sorted(taken.items()):
        numbers = sorted(numbers, key=lambda n: (reads[n][0].get("box")
                                                 or [0, 0])[1])
        words = [w for n in numbers for w in reads[n][1]]
        texts = [w for n in numbers for w in reads[n][2]]
        hand_texts = hand_lines[index][1]
        matcher = difflib.SequenceMatcher(None, texts, hand_texts)
        if collect:
            for tag, a0, a1, b0, b1 in matcher.get_opcodes():
                if tag == "replace" and a1 - a0 == b1 - b0:
                    pairs += list(zip(texts[a0:a1], hand_texts[b0:b1]))
        if not words or hand_starts[index] is None:
            continue
        starts.append(abs(min(float(w["start"]) for w in words)
                          - hand_starts[index]))
        if len(words) != len(texts):
            continue
        pieces = hand_lines[index][0].get("syllables", ())
        for block in matcher.get_matching_blocks():
            for offset in range(block.size):
                ri, hi = block.a + offset, block.b + offset
                if ri < len(words) and hi < len(pieces):
                    errors.append(abs(float(words[ri]["start"])
                                      - float(pieces[hi]["start"])))
                    # v1.0.45: where the colour leaves the word, too
                    if "end" in words[ri] and "end" in pieces[hi]:
                        ends.append(abs(float(words[ri]["end"])
                                        - float(pieces[hi]["end"])))
    within = sum(1 for e in errors if e <= ON_TIME_S)
    out = {"hand_lines": len(hand), "lines_found": len(taken),
           "hand_words": hand_words, "words_paired": len(errors),
           "lines_read": len(reads), "lines_matched": matched,
           "copies": matched - len(used_read),
           "lines_timed": len(starts),
           "starts_on_time": round(sum(1 for e in starts if e <= ON_TIME_S)
                                   / max(1, len(hand)), 3),
           "median_error": round(statistics.median(errors), 3)
           if errors else None,
           "on_time": round(within / len(errors), 3) if errors else None,
           "ends_on_time": round(sum(1 for e in ends if e <= ON_TIME_S)
                                 / len(ends), 3) if ends else None,
           "median_end_error": round(statistics.median(ends), 3)
           if ends else None}
    out["score"] = round(_score(out), 4)
    if collect:
        out["pairs"], out["noise"] = pairs, noise
    if detail:
        # per hand line, for the analysis: when it was sung, when it was
        # read to be sung, on how many rows, and how often it was read
        rows = []
        lyric = [n for n in range(len(reads))
                 if n not in noise_numbers(reads, noise)]
        for index, start in enumerate(hand_starts):
            numbers = taken.get(index, [])
            sung = [float(w["start"]) for n in numbers for w in reads[n][1]]
            alike = sum(1 for n in lyric
                        if _likeness(reads[n][2], hand_lines[index][1])[0]
                        >= 0.8)
            rows.append({"line": index, "hand": start,
                         "read": round(min(sung), 3) if sung else None,
                         "rows": len(numbers), "seen": alike})
        out["detail"] = rows
        out["noise_texts"] = noise[:50]
    return out


def noise_numbers(reads: list, noise: list[str]) -> set[int]:
    texts = set(noise)
    return {n for n, (line, _w, _t) in enumerate(reads)
            if line.get("text", "") in texts}


def options_piece(options: list, number: int, index: int) -> bool:
    """Was line ``number`` taken for hand line ``index`` as a row of it?"""
    return any(o[2] == number and o[3] == index and o[4] for o in options)


def compare_lines(read: dict, starts: list[float]) -> dict:
    """The line starts read against true line starts (the owner's own
    videos): in order, each true start with the nearest line read that
    starts within two seconds."""
    read_starts = []
    for line in read.get("lines", ()):
        words = line.get("words") or []
        read_starts.append(float(words[0]["start"]) if words
                           else float(line.get("appear", 0.0)))
    read_starts.sort()
    used: set[int] = set()
    errors = []
    for true in sorted(starts):
        best, best_gap = None, 2.0
        for number, start in enumerate(read_starts):
            if number in used:
                continue
            gap = abs(start - true)
            if gap < best_gap:
                best, best_gap = number, gap
        if best is not None:
            used.add(best)
            errors.append(best_gap)
    within = sum(1 for e in errors if e <= ON_TIME_S)
    out = {"hand_lines": len(starts), "lines_found": len(errors),
           "hand_words": len(starts), "words_paired": len(errors),
           "lines_read": len(read_starts), "lines_matched": len(used),
           "median_error": round(statistics.median(errors), 3)
           if errors else None,
           "on_time": round(within / len(errors), 3) if errors else None}
    out["score"] = round(_score(out), 4)
    return out


def _score(m: dict) -> float:
    """One number per video, 0 to 1 (higher is better): the words (or
    lines) on time over all there are, less a price for lines that are no
    lyrics."""
    total = max(1, int(m.get("hand_words") or 0))
    on_time = float(m.get("on_time") or 0.0)
    if m.get("ends_on_time") is not None:
        # v1.0.45: the end of a word (where the colour leaves it) counts
        # for a fifth - so E.2 learns ``word_end`` too
        on_time = (1 - END_WEIGHT) * on_time + \
            END_WEIGHT * float(m["ends_on_time"])
    on_time *= int(m.get("words_paired") or 0) / total
    read = int(m.get("lines_read") or 0)
    noise = (read - int(m.get("lines_matched") or 0)) / read if read else 0.0
    return max(0.0, on_time - NOISE_PRICE * noise)


def evaluate(tracks_path: Path, truth: dict, settings,
             collect: bool = False) -> dict | None:
    """One video judged with ``settings`` and held against its truth."""
    from . import video_lyrics

    kept = video_lyrics.load_tracks(tracks_path)
    if kept is None or truth.get("skip"):
        return None
    read = video_lyrics.judge_tracks(kept[0], kept[1], "", settings)
    return judge_read(read.as_dict(), truth, collect)


def judge_read(data: dict, truth: dict, collect: bool = False) -> dict:
    """What a reader read (``VideoLyrics.as_dict``) held against a truth
    (v1.0.45: E.3 too)."""
    if truth.get("kind") == "lines":
        return compare_lines(data, [float(s) for s in truth["starts"]])
    lines = truth.get("lines") or []
    if truth.get("versions"):
        lines, _site = best_version(truth["versions"], data, lines)
    return compare_words(data, lines, collect)


def best_version(versions: dict, read: dict, fallback: list) -> tuple:
    """The version of the text that fits what the reader saw (B716)."""
    from . import lyrics_fetch, video_trial

    evidence = video_trial.read_words(read)
    if len(evidence) < 10:
        return fallback, ""
    scores = {name: lyrics_fetch.evidence_score(lines, evidence)
              for name, lines in versions.items() if lines}
    if not scores:
        return fallback, ""
    site = max(scores, key=scores.get)
    return [{"text": line} for line in versions[site]], site


# -- a round on a helper ---------------------------------------------------------------------

def run_round(job: dict, queue, stop) -> dict:
    """Candidate settings judged on every video with a truth; the answer
    is the score per candidate per video."""
    from .video_lyrics import ReaderSettings

    payload = job["payload"]
    began = time.monotonic()
    learned = {"ignore": payload.get("ignore") or []}
    scores: dict = {}
    truths = {}
    for name in payload["videos"]:
        try:
            truths[name] = json.loads(truth_file(queue, name).read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            continue
    for key, numbers in payload["candidates"].items():
        if stop():
            return {"cancelled": True}
        settings = ReaderSettings.from_dict(dict(numbers, **learned))
        row = {}
        for name, truth in truths.items():
            found = evaluate(tracks_file(queue, name), truth, settings)
            if found is not None:
                row[name] = found["score"]
        scores[key] = row
    return {"scores": scores, "seconds": round(time.monotonic() - began, 1)}


# -- the audio of a video against the original of a project --------------------------------

ENVELOPE_RATE = 50.0


def envelope(path: Path, rate: float = ENVELOPE_RATE) -> np.ndarray:
    """How the loudness of a file rises, ``rate`` values a second (where
    the beats and the notes begin)."""
    from . import ffmpeg, proc

    result = proc.run([ffmpeg._tool("ffmpeg"), "-v", "error", "-i",
                       str(path), "-ac", "1", "-ar", "8000", "-f", "f32le",
                       "-"], text=False, check=False, timeout=600)
    samples = np.frombuffer(result.stdout or b"", np.float32)
    hop = int(8000 / rate)
    count = samples.size // hop
    if count < 10:
        return np.zeros(0)
    frames = samples[:count * hop].reshape(count, hop)
    energy = np.log1p(1000.0 * (frames ** 2).mean(axis=1))
    rise = np.maximum(0.0, np.diff(energy, prepend=energy[0]))
    return (rise - rise.mean()) / (rise.std() or 1.0)


def _lag(a: np.ndarray, b: np.ndarray, rate: float,
         limit_s: float) -> tuple[float, float, float]:
    """Where in ``b`` the piece ``a`` lies best (seconds from the start of
    ``b``), how clear that is (the best match against the next best more
    than a second away), and how strong the match is."""
    size = 1
    while size < a.size + b.size:
        size *= 2
    spectrum = np.fft.rfft(b, size) * np.conj(np.fft.rfft(a, size))
    corr = np.fft.irfft(spectrum, size)
    limit = min(int(limit_s * rate), size // 2 - 1)
    lags = np.concatenate([np.arange(0, limit + 1), np.arange(-limit, 0)])
    values = np.concatenate([corr[:limit + 1], corr[-limit:]])
    best = int(np.argmax(values))
    peak = float(values[best])
    others = np.abs(lags - lags[best]) > rate        # more than 1 s away
    second = float(values[others].max()) if others.any() else 0.0
    return (lags[best] / rate, (peak / second if second > 0 else 0.0),
            peak / max(1, a.size))


def _stretched(values: np.ndarray, factor: float) -> np.ndarray:
    """``values`` played ``factor`` times slower (longer)."""
    count = max(2, int(values.size * factor))
    return np.interp(np.arange(count) / factor, np.arange(values.size),
                     values)


def time_map(original: Path, video: Path, rate: float = ENVELOPE_RATE,
             window_s: float = 20.0) -> dict:
    """Where the song of a project sits in a video: ``video = a * original
    + b``. Every speed from 10% slower to 10% faster is tried on the whole
    song; the best is then checked piece by piece, and only believed
    (``ok``) when the pieces agree with it."""
    first, second = envelope(original, rate), envelope(video, rate)
    if first.size < rate * 20 or second.size < rate * 20:
        return {"ok": False, "why": "short"}
    best = None
    for factor in np.arange(0.90, 1.1001, 0.0025):
        piece = _stretched(first, float(factor))
        at, clear, strength = _lag(piece, second, rate, second.size / rate)
        if best is None or strength > best[3]:
            best = (float(factor), at, clear, strength)
    factor, offset, clear, _strength = best
    if clear < 1.2:
        return {"ok": False, "why": "unclear", "clear": round(clear, 2)}
    size = int(window_s * rate)
    stretched = _stretched(first, factor)
    agree = checked = 0
    for start in range(0, stretched.size - size, size):
        piece = stretched[start:start + size]
        if piece.std() < 1e-6:
            continue
        expected = offset + start / rate
        low = max(0, int((expected - 2.0) * rate))
        high = min(second.size, int((expected + 2.0) * rate) + size)
        if high - low < size:
            continue
        at, here, _s = _lag(piece, second[low:high], rate, 4.0 + window_s)
        checked += 1
        if here >= 1.1 and abs(low / rate + at - expected) < 0.15:
            agree += 1
    if checked < 3 or agree < max(3, checked // 2):
        return {"ok": False, "why": "drift", "checked": checked,
                "agree": agree}
    return {"ok": True, "a": round(factor, 4), "b": round(offset, 3),
            "checked": checked, "agree": agree}


# -- by the harmony: another recording of the song (v1.0.45, B729) ----------

#: The sound is looked at this often a second for the harmony.
CHROMA_SR = 11025
CHROMA_HOP = 1024
#: The share of the way through both songs that must lie on one straight
#: line (within half a second) for the line to be believed.
CHROMA_INLIERS = 0.6
#: A karaoke video plays the song 15% slower or faster at most.
CHROMA_SPEED = (0.85, 1.18)


def _chroma(path: Path) -> np.ndarray:
    """Which notes sound, ten times a second (12 x frames, normalised)."""
    import librosa

    from . import ffmpeg, proc

    result = proc.run([ffmpeg._tool("ffmpeg"), "-v", "error", "-i",
                       str(path), "-ac", "1", "-ar", str(CHROMA_SR), "-f",
                       "f32le", "-"], text=False, check=False, timeout=600)
    samples = np.frombuffer(result.stdout or b"", np.float32)
    if samples.size < CHROMA_SR * 20:
        return np.zeros((12, 0))
    chroma = librosa.feature.chroma_stft(y=samples.astype(np.float32),
                                         sr=CHROMA_SR, hop_length=CHROMA_HOP,
                                         n_fft=4096) + 1e-6
    return librosa.util.normalize(chroma, axis=0)


def _straight(xs: np.ndarray, ys: np.ndarray,
              tries: int = 400) -> tuple[float, float, float] | None:
    """The straight line most of the path lies on: ``(a, b, share)``."""
    rng = np.random.default_rng(0)
    best = None
    for _ in range(tries):
        i, j = sorted(rng.choice(len(xs), 2, replace=False))
        if xs[j] - xs[i] < 30:
            continue
        a = (ys[j] - ys[i]) / (xs[j] - xs[i])
        if not CHROMA_SPEED[0] < a < CHROMA_SPEED[1]:
            continue
        b = ys[i] - a * xs[i]
        share = float(np.mean(np.abs(ys - (a * xs + b)) < 0.5))
        if best is None or share > best[2]:
            best = (float(a), float(b), share)
    return best


def chroma_map(song: Path, video: Path) -> dict:
    """Where a song sits in a video that has another recording of it
    (a karaoke version made anew): the harmony of both followed with
    dynamic time warping, and the straight line most of that way lies on
    (B729). Not as exact as :func:`time_map` on the same recording; it is
    checked against the lines the reader saw (:func:`check_with_fronts`)."""
    import librosa

    first, second = _chroma(song), _chroma(video)
    if first.shape[1] < 200 or second.shape[1] < 200:
        return {"ok": False, "why": "short"}
    _cost, path = librosa.sequence.dtw(X=first, Y=second, metric="cosine",
                                       subseq=True)
    path = path[::-1]
    rate = CHROMA_SR / CHROMA_HOP
    found = _straight(path[:, 0] / rate, path[:, 1] / rate)
    if found is None or found[2] < CHROMA_INLIERS:
        return {"ok": False, "why": "unclear",
                "share": round(found[2], 2) if found else 0.0}
    a, b, share = found
    return {"ok": True, "a": round(a, 4), "b": round(b, 3),
            "share": round(share, 2), "how": "chroma"}


#: A line start mapped by the harmony is believed when this share of them
#: falls within this many seconds of a line the reader saw being sung -
#: and clearly more often than at a random place.
FRONT_HIT = 0.4
FRONT_TOLERANCE_S = 0.5
FRONT_MIN = 10


def fronts_of(tracks_path: Path, settings=None) -> np.ndarray | None:
    """The moments the reader saw lines being sung (the first word of
    every line it timed), or ``None`` when the video was not read."""
    from . import video_lyrics

    kept = video_lyrics.load_tracks(tracks_path)
    if kept is None:
        return None
    read = video_lyrics.judge_tracks(kept[0], kept[1], "",
                                     settings or video_lyrics.DEFAULT)
    return np.array(sorted(line.words[0].start for line in read.lines
                           if line.words))


def check_with_fronts(starts: list[float], tracks_path: Path,
                      settings=None) -> tuple[bool, dict]:
    """Does a truth made by the harmony fit what the reader saw?"""
    fronts = fronts_of(tracks_path, settings)
    if fronts is None:
        return False, {"why": "not_read"}
    if fronts.size < FRONT_MIN or not starts:
        return False, {"why": "too_few_fronts", "fronts": int(fronts.size)}

    def hit(values) -> float:
        return float(np.mean([np.min(np.abs(fronts - v)) <=
                              FRONT_TOLERANCE_S for v in values]))

    here = hit(starts)
    rng = np.random.default_rng(1)
    chance = float(np.mean([hit([v + shift for v in starts])
                            for shift in rng.uniform(-20, 20, 30)]))
    good = here >= max(FRONT_HIT, 2 * chance)
    return good, {"hit": round(here, 2), "chance": round(chance, 2)}


# -- LRCLIB's times (B738) ---------------------------------------------------------------------

#: Truths that were laid on by the harmony or the sound and failed.
LRCLIB_AFTER = ("unclear", "drift", "fronts", "short")


def lrclib_wanted(truth: dict) -> bool:
    """A text truth, or a timed one that could not be laid on - LRCLIB
    not tried yet."""
    if truth.get("lrclib_tried"):
        return False
    if truth.get("kind") == "text":
        return not truth.get("skip")
    return truth.get("kind") == "lines" and truth.get("skip") in LRCLIB_AFTER


def lrclib_truth(truth: dict, names, tracks_path: Path) -> dict | None:
    """The truth with LRCLIB's times laid on the video, or the old one
    marked as tried; ``None`` while the video is not read."""
    from . import synced_lyrics

    fronts = fronts_of(tracks_path)
    if fronts is None:
        return None
    tried = dict(truth, lrclib_tried=True)
    synced = synced_lyrics.load(*names) or synced_lyrics.fetch(*names)
    if synced is None:
        tried["lrclib"] = {"why": "no_times"}
        return tried
    fitted = synced_lyrics.fit(synced.starts(), list(fronts))
    if not fitted.get("ok"):
        tried["lrclib"] = fitted
        return tried
    lines = synced_lyrics.laid_on(synced, fitted["a"], fitted["b"])
    text = {"lines": truth.get("lines") or [{"text": line["text"]}
                                            for line in lines]}
    if truth.get("versions"):
        text["versions"] = truth["versions"]
    if synced.has_words:
        return {"kind": "words", "source": "lrclib", "lines": lines,
                "map": dict(fitted, how="lrclib"), "lrclib_tried": True,
                "text": text}
    return {"kind": "lines", "source": "lrclib",
            "starts": [line["start"] for line in lines],
            "map": dict(fitted, how="lrclib"), "lrclib_tried": True,
            "text": text}


def lrclib_against_hand(context, report=lambda *a: None) -> list[dict]:
    """B738: for every project with a hand timing, how well LRCLIB's line
    times agree with it - laid on with a shift (and a tempo within 2%),
    the share of the hand's line starts within 0.3 s of one of them."""
    from . import front_to_back, pipeline, synced_lyrics

    out = []
    for song in front_to_back.songs_with_hand_timing(context):
        here = pipeline.context_for_project(pipeline.read_only(context),
                                            song)
        # v1.0.51: the names of the project's credits, and the version of
        # the original's length
        artist, title = pipeline.song_names(here)
        if not title:
            continue
        report(0, t("video_learning_lrclib_asking").format(song=song))
        synced = synced_lyrics.get(artist, title,
                                   pipeline.original_duration(here))
        row = {"song": song, "times": synced is not None}
        if synced is not None:
            hand = front_to_back._hand_lines(here.paths.output_dir) or []
            starts = [front_to_back._start(line) for line in hand
                      if line.get("syllables")]
            fitted = synced_lyrics.fit(
                synced.starts(), starts, within=ON_TIME_S,
                speeds=np.arange(0.98, 1.0201, 0.0025))
            row.update(fitted, words=synced.has_words,
                       lines=len(synced.starts()), hand=len(starts))
        out.append(row)
    return out


def lrclib_rows(rows: list[dict]) -> list[str]:
    if not rows:
        return []
    timed = [r for r in rows if r.get("times")]
    fitting = [r for r in timed if r.get("ok")]
    hits = [r["hit"] for r in fitting]
    return ["", "### " + t("video_learning_lrclib_title"), "",
            t("video_learning_lrclib_hand").format(
                songs=len(rows), timed=len(timed),
                words=sum(1 for r in timed if r.get("words")),
                fitting=len(fitting),
                hit=f"{100 * statistics.median(hits):.0f}%" if hits else "-")]


# -- making the truth ------------------------------------------------------------------------

def jamendo_truth(queue, name: str, hand: list[dict], shift: float,
                  source: str = "jamendo") -> dict:
    """A JamendoLyrics video: the hand timing, moved by the intro."""
    lines = []
    for line in hand:
        lines.append(dict(line, syllables=[
            dict(piece, start=round(float(piece["start"]) + shift, 3),
                 end=round(float(piece["end"]) + shift, 3))
            for piece in line.get("syllables", ())]))
    return {"kind": "words", "source": source, "lines": lines,
            "shift": shift}


def _truth_wanted(target: Path, timed: bool) -> bool:
    """A truth is made when there is none, and (v1.0.45) again for a video
    of a project that could not be laid on the original before the
    harmony was tried."""
    if not target.exists():
        return True
    if not timed:
        return False
    try:
        truth = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    return truth.get("kind") == "lines" and bool(truth.get("skip")) and \
        not truth.get("chroma_tried")


def project_truth(hand: list[dict], mapping: dict) -> dict:
    """An own video: the line starts of the project's hand timing, put
    on the video's clock."""
    if not mapping.get("ok"):
        return {"kind": "lines", "skip": mapping.get("why", "unclear"),
                "starts": []}
    starts = []
    for line in hand:
        if line.get("disabled"):
            continue
        pieces = line.get("syllables") or []
        if pieces:
            starts.append(round(mapping["a"] * float(pieces[0]["start"])
                                + mapping["b"], 3))
    return {"kind": "lines", "source": "project", "starts": starts,
            "map": mapping}


def text_truth(reference) -> dict:
    """A video of a song without a hand timing: the song's text as the
    sites give it (v1.0.39) - for the words only, never for the times."""
    if reference is None:
        return {"kind": "text", "skip": "no_reference", "lines": []}
    truth = {"kind": "text", "source": "sites",
             "lines": [{"text": line} for line in reference.lines
                       if str(line).strip()]}
    if len(reference.versions) > 1:
        # B716: every version the sites gave of this song; the one that
        # fits what the reader saw is taken when the video is judged
        truth["versions"] = {name: [line for line in lines if line.strip()]
                             for name, lines in reference.versions.items()}
    return truth


def write_truth(queue, name: str, truth: dict) -> None:
    path = truth_file(queue, name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(truth, ensure_ascii=False), encoding="utf-8")


# -- learning ----------------------------------------------------------------------------------

def _half(name: str) -> str:
    """Every video always on the same side: learned from, or tested on."""
    return "train" if int(hashlib.sha1(name.encode("utf-8")).hexdigest()[:4],
                          16) % 2 == 0 else "test"


def candidates(current: dict, rng: random.Random,
               count: int = CANDIDATES) -> list[dict]:
    """Settings to try: the current ones, nudges of them, and a few far
    away (so a better corner can be found)."""
    from .video_lyrics import DEFAULT

    start = DEFAULT.as_dict()
    start.update(current)
    out = [{k: start[k] for k in TUNABLE}]
    for number in range(1, count):
        far = number % 6 == 0
        trial = {}
        for name, (low, high, kind) in TUNABLE.items():
            value = float(start[name])
            if far:
                value = rng.uniform(low, high)
            elif rng.random() < 0.5:
                value += rng.gauss(0.0, (high - low) * 0.12)
            value = min(high, max(low, value))
            if kind is int:
                value = int(round(value))
                if name == "median_columns" and value % 2 == 0:
                    value += 1
            trial[name] = value
        out.append(trial)
    return out


def _mean(values) -> float:
    values = list(values)
    return float(statistics.mean(values)) if values else 0.0


def choose(scores: dict, names: list[str], styles: dict[str, str],
           state: dict, tried: dict[str, dict],
           style_keys: dict[str, str] | None = None) -> dict:
    """What the scores of a round say: the best candidate for all videos
    and per kind of video, taken when better on the videos learned from
    and no worse on the others. Changes ``state``; returns a summary."""
    train = [n for n in names if _half(n) == "train"]
    test = [n for n in names if _half(n) == "test"]

    def side(key: str, videos: list[str]) -> float:
        row = scores.get(key) or {}
        return _mean(row.get(n, 0.0) for n in videos)

    summary = {"videos": len(names), "train_videos": len(train),
               "test_videos": len(test)}
    now_train, now_test = side("0", train), side("0", test)
    best = max(scores, key=lambda key: side(key, train)) if scores else "0"
    summary.update(before_train=round(now_train, 4),
                   before_test=round(now_test, 4))
    adopted = False
    if best != "0" and side(best, train) > now_train + 0.002 and \
            side(best, test) >= now_test - 0.002:
        state["global"] = dict(tried[best])
        adopted = True
    summary.update(adopted=adopted,
                   after_train=round(side(best if adopted else "0", train),
                                     4),
                   after_test=round(side(best if adopted else "0", test), 4))
    per_style = {}
    for style in sorted(set(styles.values())):
        videos = [n for n in names if styles.get(n) == style]
        s_train = [n for n in videos if _half(n) == "train"]
        s_test = [n for n in videos if _half(n) == "test"]
        if len(videos) < STYLE_MIN or not s_train or not s_test:
            continue
        here = max(scores, key=lambda key: side(key, s_train))
        # B745: against the settings this kind has now, not the general
        # ones - those let a kind lose what it had learned
        own = (style_keys or {}).get(style, "0")
        own = own if own in scores else "0"
        base_train, base_test = side(own, s_train), side(own, s_test)
        if side(here, s_train) > base_train + 0.002 and \
                side(here, s_test) >= base_test - 0.002:
            state["styles"][style] = dict(tried[here])
            per_style[style] = round(side(here, s_test), 4)
    summary["styles"] = per_style
    return summary


def learn_words(evaluations: list[dict], state: dict) -> dict:
    """Words read wrongly in the videos of two songs, and texts that are
    no lyrics seen in the videos of two songs, into what the reader
    knows."""
    from .video_lyrics import _letters_only

    noise: dict[str, set] = {}
    real_words: set[str] = set()
    # v1.0.39: counted per song, not per video - two videos of one song
    # can both have a line the text of the sites lacks (another version of
    # the song), and that line is lyrics all the same.
    for found in evaluations:
        real_words |= set(found.get("words", ()))
    for number, found in enumerate(evaluations):
        song = found.get("song", number)
        text_only = found.get("kind") == "text"
        if text_only and not _same_song(found):
            continue
        for text in found.get("noise", ()):
            letters = _letters_only(text)
            if len(letters) < 4:
                continue
            if text_only and _mostly_words(text, real_words):
                # lyrics the text of the sites lacks (another version of
                # the song, an 'ooh yeah') - not counted as no lyrics
                continue
            noise.setdefault(letters, set()).add(song)
    # v1.0.130: no corrections of words any more (learned in one language
    # they spoiled another: "the" -> "che"); the lyrics put a word right
    # per song
    state.pop("corrections", None)
    ignore = set(state.get("ignore") or [])
    for letters, seen in noise.items():
        if len(seen) >= 2:
            ignore.add(letters)
    state["ignore"] = sorted(ignore)[:1000]
    return {"ignore": len(state["ignore"])}


def _same_song(found: dict) -> bool:
    """The text of the sites belongs to the video: most lines read are
    found in it (else it is another song or a very other version)."""
    read = int(found.get("lines_read") or 0)
    return read > 0 and int(found.get("lines_matched") or 0) \
        >= TEXT_MATCH_SHARE * read


def _mostly_words(text: str, real_words: set) -> bool:
    words = _words(text)
    if not words:
        return False
    return sum(1 for w in words if w in real_words) >= 0.5 * len(words)


# -- the experiment -----------------------------------------------------------------------------

def _rel(queue, path: Path) -> str:
    return Path("..").joinpath(path.relative_to(queue.root.parent)).as_posix()


def gather(context, queue, report) -> dict[str, dict]:
    """The videos with a truth: ``name -> {"video": path from the queue,
    "truth": ...}``. Makes the truth where it is missing."""
    from . import jamendo_trial, pipeline, video_experiment, video_trial
    from .front_to_back import _hand_lines

    found: dict[str, dict] = {}
    videos = video_experiment.data_dir(queue) / "videos"
    if videos.is_dir():
        for video in sorted(videos.glob("*.mp4")):
            if video.name.endswith(".part.mp4"):
                continue
            target = truth_file(queue, video.name)
            if not target.exists():
                beside = video.with_name(video.name + ".truth.json")
                song = video.name.split("__")[0]
                hand_path = jamendo_trial.data_dir(queue) / "songs" / song \
                    / "hand.json"
                try:
                    if beside.exists():
                        truth = json.loads(beside.read_text(encoding="utf-8"))
                    else:
                        truth = jamendo_truth(queue, video.name, json.loads(
                            hand_path.read_text(encoding="utf-8")), 0.0)
                    write_truth(queue, video.name, truth)
                except (OSError, ValueError):
                    continue
            found[video.name] = {"video": _rel(queue, video),
                                 "song": video.name.split("__")[0]}
    folder = video_trial.videos_folder(context)
    if folder.is_dir():
        from . import filesystem, lyrics_fetch

        known = video_trial.projects(Path(context.paths.input_root))
        own = video_trial.list_videos(folder)
        for match in video_trial.match_videos(own, known,
                                              video_trial.load_overrides(
                                                  folder)):
            name = video_trial.video_key(folder, match.video)
            hand = None
            project = None
            if match.project:
                project = pipeline.context_for_project(
                    pipeline.read_only(context), match.project)
                hand = _hand_lines(project.paths.output_dir)
            target = truth_file(queue, name)
            if _truth_wanted(target, bool(hand)):
                if hand:
                    original = filesystem.find_audio_file(
                        project.paths.input_dir, pipeline.TRACK_ORIGINAL)
                    if original is None:
                        continue
                    report(0, t("video_learning_aligning").format(
                        video=name))
                    mapping = time_map(original, match.video)
                    if not mapping.get("ok"):
                        # B729: another recording of the song - by the
                        # harmony, against the project's music (without
                        # the voice, like the karaoke video) when it has it
                        music = filesystem.find_audio_file(
                            project.paths.input_dir, pipeline.TRACK_KARAOKE)
                        try:
                            mapping = chroma_map(music or original,
                                                 match.video)
                        except Exception:  # noqa: BLE001 - one video
                            logger.exception(t("log_learning_video_failed"),
                                             name)
                    truth = project_truth(hand, mapping)
                    truth["chroma_tried"] = True
                    write_truth(queue, name, truth)
                else:
                    # v1.0.39: no hand timing - the text of the song from
                    # the sites, only for the words the reader misreads
                    # and the texts that are no lyrics. It may be another
                    # version of the song than the video's.
                    from . import lyrics_sites

                    reference = lyrics_fetch.fetch_reference(
                        match.artist, match.title,
                        sources=lyrics_sites.active_sources(),
                        say=lambda line: report(0, line))
                    write_truth(queue, name, text_truth(reference))
            try:
                relative = video_trial.prepare(match.video, queue)
            except Exception:  # noqa: BLE001 - one video, not the run
                logger.exception(t("log_learning_video_failed"), name)
                continue
            found[name] = {"video": relative,
                           "song": match.project or
                           f"{match.artist}|{match.title}".lower(),
                           "names": [match.artist, match.title]}
    for name in list(found):
        try:
            truth = json.loads(truth_file(queue, name).read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            found.pop(name)
            continue
        if truth.get("skip"):
            found[name]["skip"] = truth["skip"]
        found[name]["truth"] = truth
    return found


def run(context, report, cancelled) -> str:
    """E.2: measure what is not measured yet, then learn."""
    from . import __version__, stem_trial, test_panel, video_lyrics
    from . import video_trial, work_queue
    from .separation_trial import local_capabilities

    queue = work_queue.queue_for(context).ensure()
    local = local_capabilities() & {"ffmpeg", "processor", "ocr"}
    if "ocr" not in local and not stem_trial._somebody_can(queue, "ocr"):
        return t("video_trial_no_reader")
    state = load_state(queue)
    videos = gather(context, queue, report)
    usable = {n: v for n, v in videos.items() if not v.get("skip")}
    # 1. what has not been measured yet is read once, with its lines kept
    jobs = []
    for name, item in usable.items():
        if tracks_file(queue, name).exists():
            continue
        jobs.append({"id": work_queue.job_id(f"vlearn|read|{name}"),
                     "kind": video_trial.JOB_KIND, "class": "vlearn:read",
                     "needs": ["ffmpeg", "ocr"],
                     "label": t("video_experiment_read").format(song=name),
                     "payload": {"video": item["video"], "name": name,
                                 "tracks": _rel(queue,
                                                tracks_file(queue, name))}})
    handlers = {video_trial.JOB_KIND: video_trial.run_round,
                JOB_KIND: run_round}
    steps = test_panel.Steps(report, CODE, len(jobs) + ROUNDS * (
        (CANDIDATES + STYLE_CANDIDATES * len(state.get("styles") or {}))
        // PER_JOB + 1),
                             forecast=work_queue.forecaster(queue,
                                                            __version__))

    def tick(answer: dict) -> None:
        steps.tick(kind=answer["job"].get("class"))
        report(0, f"{answer['job'].get('label', '')}  "
                  f"({answer.get('worker', '')})")

    if jobs and not cancelled():
        work_queue.run_jobs(queue, jobs, __version__, handlers, tick,
                            cancelled,
                            local_accept=work_queue.accept_for(local,
                                                               handlers),
                            can=sorted(local))
    # B729: a truth laid by the harmony is believed when it fits the lines
    # the reader saw being sung
    for name in list(usable):
        truth = usable[name].get("truth") or {}
        if (truth.get("map") or {}).get("how") != "chroma" or \
                "checked" in truth:
            continue
        good, info = check_with_fronts(truth.get("starts") or [],
                                       tracks_file(queue, name))
        truth["checked"] = info
        if not good:
            truth["skip"] = "fronts" if info.get("why") is None \
                else info["why"]
            videos[name]["skip"] = truth["skip"]
            usable.pop(name)
        write_truth(queue, name, truth)
    # B738: a video of a song without a hand timing (or one the harmony
    # could not lay on) gets LRCLIB's line times, laid on by the fronts
    for name, item in videos.items():
        truth = item.get("truth") or {}
        if not lrclib_wanted(truth) or not item.get("names") or \
                not tracks_file(queue, name).exists():
            continue
        new = lrclib_truth(truth, item["names"], tracks_file(queue, name))
        if new is None:
            continue
        item["truth"] = new
        if not new.get("skip"):
            item.pop("skip", None)
            usable[name] = item
        write_truth(queue, name, new)
    names = sorted(n for n in usable if tracks_file(queue, n).exists())
    styles = {}
    for name in names:
        kept = video_lyrics.load_tracks(tracks_file(queue, name))
        styles[name] = style_of(kept[0]) if kept else "none"
    # B719: a maker with enough videos is the better kind of video
    from . import video_makers

    makers = video_makers.load(queue)
    counts: dict[str, int] = {}
    for name in names:
        if makers.get(name):
            counts[makers[name]] = counts.get(makers[name], 0) + 1
    for name in names:
        maker = makers.get(name)
        if maker and counts.get(maker, 0) >= STYLE_MIN:
            styles[name] = "maker:" + maker
    # the settings are judged on videos with times; a video with only the
    # text of the sites helps with the words alone (v1.0.39)
    timed = [n for n in names
             if (usable[n].get("truth") or {}).get("kind") in TIMED]
    note = "" if len(timed) >= 2 else t("video_learning_too_few")
    # 2. trying other settings, a few rounds
    rng = random.Random(len(state["history"]) * 7919 + len(timed))
    summaries = []
    for number in range(ROUNDS if len(timed) >= 2 else 0):
        if cancelled():
            break
        tried = {str(i): c for i, c in enumerate(
            candidates(state.get("global") or {}, rng))}
        # B745: a kind of video with settings of its own is held against
        # those, and nudges of them are tried too
        style_keys = {}
        for number, style in enumerate(sorted(state.get("styles") or {})):
            if style not in set(styles.values()):
                continue
            own = dict(state.get("global") or {}, **state["styles"][style])
            for k, candidate in enumerate(candidates(own, rng,
                                                     STYLE_CANDIDATES)):
                tried[f"s{number}.{k}"] = candidate
            style_keys[style] = f"s{number}.0"
        keys = sorted(tried, key=lambda key: (key.startswith("s"),
                                              int(key) if key.isdigit()
                                              else 0, key))
        round_jobs = []
        stamp = f"{len(state['history'])}-{number}-{time.time_ns()}"
        for first in range(0, len(keys), PER_JOB):
            part = {k: tried[k] for k in keys[first:first + PER_JOB]}
            round_jobs.append({
                "id": work_queue.job_id(f"vlearn|{stamp}|{first}"),
                "kind": JOB_KIND, "class": "vlearn:try", "needs": [],
                "label": t("video_learning_trying").format(
                    round=number + 1, part=first // PER_JOB + 1),
                "payload": {"candidates": part, "videos": timed,
                            "ignore": state.get("ignore") or []}})
        scores: dict = {}

        def on_answer(answer: dict) -> None:
            tick(answer)
            for key, row in ((answer.get("result") or {}).get("scores")
                             or {}).items():
                scores[key] = row

        work_queue.run_jobs(queue, round_jobs, __version__, handlers,
                            on_answer, cancelled,
                            local_accept=work_queue.accept_for(
                                {"ffmpeg", "processor"}, handlers),
                            can=sorted(local))
        if not scores:
            break
        summary = choose(scores, timed, styles, state, tried, style_keys)
        summary.update(round=len(state["history"]) + 1,
                       when=time.strftime("%Y-%m-%d %H:%M"),
                       version=__version__)
        state["history"].append(summary)
        summaries.append(summary)
        save_state(queue, state)
    # 3. the words and the texts that are no lyrics
    evaluations = []
    for name in names:
        truth = usable[name].get("truth") or {}
        if truth.get("kind") not in WORDS_FROM and truth.get("text"):
            # B738: line times from LRCLIB - the words from its text
            truth = dict(truth["text"], kind="text")
        if truth.get("kind") not in WORDS_FROM:
            continue
        kept = video_lyrics.load_tracks(tracks_file(queue, name))
        if kept is None:
            continue
        found = evaluate(tracks_file(queue, name), truth,
                         settings_from(state, styles.get(name)), True)
        if found is not None:
            found["words"] = [w for line in truth.get("lines") or []
                              for w in _words(line.get("text", ""))] + [
                w for lines in (truth.get("versions") or {}).values()
                for line in lines for w in _words(line)]
            found["song"] = usable[name].get("song") or name
            found["kind"] = truth.get("kind")
            evaluations.append(found)
    learned = learn_words(evaluations, state)
    save_state(queue, state)
    text = report_text(state, videos, styles, summaries, note, learned)
    # B738: LRCLIB's times held against the owner's hand timings
    try:
        against = lrclib_against_hand(context, report)
        target = base(queue) / "learning" / "lrclib_vs_hand.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(against, indent=1), encoding="utf-8")
        text += "\n".join(lrclib_rows(against))
    except Exception:  # noqa: BLE001 - an extra, never the test
        logger.exception(t("log_learning_lrclib_failed"))
    return text


def report_text(state: dict, videos: dict, styles: dict, summaries: list,
                note: str = "", learned: dict | None = None) -> str:
    rows = ["## " + t("video_learning_title"), ""]
    if note:
        rows += [note, ""]
    jam = sum(1 for v in videos.values()
              if (v.get("truth") or {}).get("source") in ("jamendo",
                                                         "rendered_own"))
    own = sum(1 for v in videos.values()
              if (v.get("truth") or {}).get("source") == "project")
    sites = sum(1 for v in videos.values()
                if (v.get("truth") or {}).get("source") == "sites")
    skipped = [n for n, v in videos.items() if v.get("skip")]
    by_harmony = [v for v in videos.values()
                  if ((v.get("truth") or {}).get("map") or {}).get("how")
                  == "chroma"]
    rows += [t("video_learning_videos").format(jamendo=jam, own=own,
                                               skipped=len(skipped)),
             t("video_learning_videos_text").format(count=sites),
             t("video_learning_by_harmony").format(
                 count=len(by_harmony),
                 believed=sum(1 for v in by_harmony if not v.get("skip"))),
             t("video_learning_by_lrclib").format(
                 tried=sum(1 for v in videos.values()
                           if (v.get("truth") or {}).get("lrclib_tried")),
                 laid=sum(1 for v in videos.values()
                          if (v.get("truth") or {}).get("source")
                          == "lrclib"),
                 words=sum(1 for v in videos.values()
                           if (v.get("truth") or {}).get("source")
                           == "lrclib" and (v.get("truth") or {})
                           .get("kind") == "words")),
             ""]
    why = {"no_reference": t("video_learning_skip_no_reference"),
           "fronts": t("video_learning_skip_fronts"),
           "too_few_fronts": t("video_learning_skip_few_fronts"),
           "not_read": t("video_learning_skip_not_read"),
           "short": t("video_learning_skip_short"),
           "unclear": t("video_learning_skip_unclear"),
           "drift": t("video_learning_skip_drift")}
    for name in skipped[:30]:
        reason = str(videos[name]["skip"])
        rows.append(f"- {name[:60]}: {why.get(reason, reason)}")
    rows += ["", "### " + t("video_learning_rounds"), "",
             t("video_learning_rounds_cols"),
             "| ---: | --- | ---: | ---: | ---: | ---: | --- |"]
    for item in state.get("history", [])[-20:]:
        rows.append(f"| {item.get('round')} | {item.get('when', '-')} | "
                    f"{item.get('videos', 0)} | "
                    f"{item.get('before_train', 0):.3f} -> "
                    f"{item.get('after_train', 0):.3f} | "
                    f"{item.get('before_test', 0):.3f} -> "
                    f"{item.get('after_test', 0):.3f} | "
                    f"{t('video_learning_yes') if item.get('adopted') else '-'} | "
                    f"{', '.join(item.get('styles') or {}) or '-'} |")
    counts: dict[str, int] = {}
    for style in styles.values():
        counts[style] = counts.get(style, 0) + 1
    rows += ["", "### " + t("video_learning_styles"), "",
             t("video_learning_styles_cols"), "| --- | ---: | --- |"]
    for style, count in sorted(counts.items()):
        rows.append(f"| {style} | {count} | "
                    f"{t('video_learning_yes') if style in state.get('styles', {}) else '-'} |")
    if learned:
        rows += ["", t("video_learning_words").format(**learned)]
    rows += ["", "### " + t("video_learning_settings"), "", "```",
             json.dumps(state.get("global") or {}, indent=1), "```", "",
             t("video_learning_legend")]
    return "\n".join(rows)
