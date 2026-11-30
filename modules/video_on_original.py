"""Karaoke videos laid on the original through their text (v1.0.59).

E.6 and E.7. A karaoke video found online shows the original lyrics but
plays its own music - most are made anew, so its sound cannot be laid on
the original (58 of the owner's 87 videos would not lie). The words
Whisper heard in the original are the same words the reader sees in the
picture, so the two are paired by their text: every pair is a moment in
the video and the moment the original sings the same word, and the
straight line most pairs lie on (a shift and a tempo) carries the video
onto the original.

* **E.6** - the owner's songs. Through the coupling (karaoke line ->
  line of the original) every karaoke line gets the start the video gives
  its line of the original, held against the hand timing (lines only:
  the own songs are timed by hand per line). Beside it: the program's
  own timing (``timing_auto.json``) on the same lines, and the two
  together (the video where it is near the program, else the program).
* **E.7** - songs the owner has only the original of (``originelen`` in
  the videos folder): the program makes the karaoke the normal way, with
  the lyrics it finds online, on the helpers; its line starts are held
  against what the video gives. That tells whether a good karaoke comes
  out of an original alone.

The own videos the program rendered itself are no measure (their times
ARE the hand timing) and are left out.
"""
from __future__ import annotations

import json
import logging
import random
import shutil
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from .translations import t

logger = logging.getLogger(__name__)

CODE_OWN = "E.6"
CODE_ALONE = "E.7"
JOB_KIND = "alone_round"
#: The folder in the videos folder with the originals of E.7.
ORIGINALS = "originelen"
#: A pair this far from the line still lies on it.
FIT_TOLERANCE_S = 0.5
#: The tempo a video may have against the original.
TEMPO = (0.85, 1.18)
#: A map is believed from this many pairs on it, and this share of all.
FIT_LEAST = 6
FIT_SHARE = 0.3
#: Two line texts this alike (0-100) are the same line.
LINE_ALIKE = 70.0
#: In "together" the video's start is taken when it lies this near
#: the program's.
TOGETHER_S = 1.0
ON_TIME_S = 0.3


# ---------------------------------------------------------------------------
# The video on the original
# ---------------------------------------------------------------------------

def _words(text: str) -> list[str]:
    from .lyrics_fetch import normal_words

    return normal_words(text)


def line_time(line) -> float:
    """When a read line is sung: its colour front, else when it appears."""
    start = line.sung_start
    return float(start if start is not None else line.appear)


def video_words(lines: Sequence) -> list[tuple[str, float | None]]:
    """Every word the picture shows, with its sung moment where the
    reader saw one (the first word of a line always has one)."""
    out: list[tuple[str, float | None]] = []
    for line in lines:
        words = _words(line.text)
        timed = {}
        for n, word in enumerate(line.words or ()):
            timed[n] = float(word.start)
        for n, word in enumerate(words):
            moment = timed.get(n)
            if n == 0 and moment is None:
                moment = line_time(line)
            out.append((word, moment))
    return out


def pairs_with_heard(lines: Sequence, heard: Sequence[tuple[str, float]]
                     ) -> list[tuple[float, float]]:
    """``(video moment, heard moment)`` for the words both have, in order
    (runs of at least two words, so a lone common word does not pair)."""
    import difflib

    shown = video_words(lines)
    matcher = difflib.SequenceMatcher(None, [w for w, _m in shown],
                                      [w for w, _m in heard], autojunk=False)
    out = []
    for block in matcher.get_matching_blocks():
        if block.size < 2:
            continue
        for n in range(block.size):
            moment = shown[block.a + n][1]
            if moment is not None:
                out.append((moment, float(heard[block.b + n][1])))
    return out


@dataclass
class Fit:
    a: float
    b: float
    inliers: int
    pairs: int

    @property
    def share(self) -> float:
        return self.inliers / self.pairs if self.pairs else 0.0

    def __call__(self, moment: float) -> float:
        return self.a * moment + self.b


def fit_map(pairs: Sequence[tuple[float, float]], seed: int = 0
            ) -> Fit | None:
    """The straight line most pairs lie on (within
    :data:`FIT_TOLERANCE_S`), its tempo within :data:`TEMPO`; ``None``
    when too few lie on it to believe it."""
    pairs = sorted(pairs)
    if len(pairs) < FIT_LEAST:
        return None
    chance = random.Random(seed)
    tries = [(i, j) for i in range(len(pairs))
             for j in range(i + 1, len(pairs))
             if pairs[j][0] - pairs[i][0] >= 5.0]
    if len(tries) > 3000:
        tries = chance.sample(tries, 3000)
    best: tuple[int, float, float] | None = None
    for i, j in tries:
        (x1, y1), (x2, y2) = pairs[i], pairs[j]
        a = (y2 - y1) / (x2 - x1)
        if not TEMPO[0] <= a <= TEMPO[1]:
            continue
        b = y1 - a * x1
        count = sum(1 for x, y in pairs if abs(a * x + b - y)
                    <= FIT_TOLERANCE_S)
        if best is None or count > best[0]:
            best = (count, a, b)
    if best is None:
        return None
    _count, a, b = best
    near = [(x, y) for x, y in pairs if abs(a * x + b - y)
            <= FIT_TOLERANCE_S]
    if len(near) >= 2:
        mean_x = statistics.fmean(x for x, _y in near)
        mean_y = statistics.fmean(y for _x, y in near)
        spread = sum((x - mean_x) ** 2 for x, _y in near)
        if spread > 0:
            slope = sum((x - mean_x) * (y - mean_y)
                        for x, y in near) / spread
            if TEMPO[0] <= slope <= TEMPO[1]:
                a, b = slope, mean_y - slope * mean_x
    inliers = sum(1 for x, y in pairs if abs(a * x + b - y)
                  <= FIT_TOLERANCE_S)
    fit = Fit(round(a, 5), round(b, 3), inliers, len(pairs))
    if fit.inliers < FIT_LEAST or fit.share < FIT_SHARE:
        return None
    return fit


def _letters(text: str) -> str:
    return " ".join(_words(text))


def align_texts(first: Sequence[str], second: Sequence[str],
                alike: float = LINE_ALIKE) -> list[tuple[int, int]]:
    """``(i, j)``: the lines of two texts that are the same line, in order
    (a monotone alignment that keeps the most likeness)."""
    from rapidfuzz import fuzz

    a = [_letters(x) for x in first]
    b = [_letters(x) for x in second]
    n, m = len(a), len(b)
    score = [[0.0] * (m + 1) for _ in range(n + 1)]
    step = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            like = fuzz.ratio(a[i - 1], b[j - 1]) if a[i - 1] and b[j - 1] \
                else 0.0
            options = [(score[i - 1][j], 1), (score[i][j - 1], 2)]
            if like >= alike:
                options.append((score[i - 1][j - 1] + like, 3))
            score[i][j], step[i][j] = max(options)
    out = []
    i, j = n, m
    while i > 0 and j > 0:
        move = step[i][j]
        if move == 3:
            out.append((i - 1, j - 1))
            i, j = i - 1, j - 1
        elif move == 1:
            i -= 1
        else:
            j -= 1
    return out[::-1]


#: A video's start further than this from where the line was heard is a
#: line paired with the wrong one of its repeats: left out. (E.6 on 43
#: videos: 59% of the lines within 0.3 s of the hand without this, 72%
#: with it, on 78% of the lines.)
EXPECTED_REACH_S = 2.0


def video_starts(lines: Sequence, heard: Sequence[tuple[str, float]],
                 texts: Sequence[str],
                 expected: dict[int, float] | None = None
                 ) -> tuple[dict[int, float], Fit | None]:
    """Per line of ``texts`` the start the video gives it on the time
    line of ``heard`` (only the lines the video shows), and the map.
    ``expected``: where each line was heard; a start further from it
    than :data:`EXPECTED_REACH_S` is left out."""
    fit = fit_map(pairs_with_heard(lines, heard))
    if fit is None:
        return {}, None
    pairs = align_texts([line.text for line in lines], list(texts))
    out = {j: round(fit(line_time(lines[i])), 3) for i, j in pairs}
    if expected is not None:
        out = {j: moment for j, moment in out.items()
               if j in expected
               and abs(moment - expected[j]) <= EXPECTED_REACH_S}
    return out, fit


# ---------------------------------------------------------------------------
# Measures
# ---------------------------------------------------------------------------

#: v1.0.141: a video whose lines lie this far (median, s) from the
#: program's is another version - no yardstick.
FAR_SHIFT_S = 10.0


def compare(truth: dict[int, float], guess: dict[int, float]) -> dict:
    """How near ``guess`` is to ``truth`` on the lines both have."""
    common = sorted(set(truth) & set(guess))
    errors = [abs(guess[k] - truth[k]) for k in common]
    if not errors:
        return {"lines": 0}
    # v1.0.99 (the owner: karaoke videos and CDs colour a little early):
    # the same with the median difference taken off
    signed = [guess[k] - truth[k] for k in common]
    shift = statistics.median(signed)
    return {"lines": len(errors),
            "within": round(100.0 * sum(e <= ON_TIME_S for e in errors)
                            / len(errors), 1),
            "median": round(statistics.median(errors), 3),
            "shift": round(shift, 3),
            "within_shifted": round(100.0 * sum(
                abs(e - shift) <= ON_TIME_S for e in signed)
                / len(errors), 1)}


def together(program: dict[int, float], video: dict[int, float],
             reach: float = TOGETHER_S) -> dict[int, float]:
    """The video's start where it lies within ``reach`` of the
    program's, else the program's."""
    out = dict(program)
    for key, moment in video.items():
        if key in out and abs(out[key] - moment) <= reach:
            out[key] = moment
    return out


#: v1.0.99: a shift this small is not shown.
SHIFT_SHOWN_S = 0.05


def _cell(found: dict) -> str:
    if not found.get("lines"):
        return "-"
    text = f"{found['within']:.0f}% ({found['lines']})"
    shift = found.get("shift")
    if shift is not None and abs(shift) >= SHIFT_SHOWN_S and \
            found.get("within_shifted") is not None:
        text += f" [{found['within_shifted']:.0f}% {shift:+.2f} s]"
    return text


def _total(rows: Sequence[dict], key: str) -> dict:
    lines = sum((row.get(key) or {}).get("lines", 0) for row in rows)
    if not lines:
        return {"lines": 0}
    hits = sum((row[key]["within"] / 100.0) * row[key]["lines"]
               for row in rows if (row.get(key) or {}).get("lines"))
    out = {"lines": lines, "within": round(100.0 * hits / lines, 1)}
    shifted = [row[key] for row in rows
               if (row.get(key) or {}).get("lines")
               and row[key].get("within_shifted") is not None]
    if shifted and sum(f["lines"] for f in shifted) == lines:
        out["within_shifted"] = round(100.0 * sum(
            f["within_shifted"] / 100.0 * f["lines"] for f in shifted)
            / lines, 1)
        out["shift"] = round(statistics.median(f["shift"]
                                               for f in shifted), 3)
    return out


# ---------------------------------------------------------------------------
# What was read of a video
# ---------------------------------------------------------------------------

def read_lines(queue, folder: Path, video: Path):
    """The lines read of a video, judged anew from what was measured of
    it (1.5.21 measures it); ``None`` when it was never measured."""
    from . import video_learning, video_lyrics, video_trial

    name = video_trial.video_key(folder, video)
    kept = video_lyrics.load_tracks(video_learning.tracks_file(queue, name))
    if kept is None:
        return None
    settings = video_learning.settings_for(queue, kept[0])
    return video_lyrics.judge_tracks(kept[0], kept[1], name, settings).lines


def _rendered_own(video: Path) -> bool:
    """A video the program rendered of an own song (E.1): no measure."""
    return Path(video).name.startswith("own_")


def data_dir(queue) -> Path:
    from . import work_queue

    return work_queue.data_root(queue) / "video_on_original"


# ---------------------------------------------------------------------------
# E.6 - the own songs
# ---------------------------------------------------------------------------

def _hand_starts(project) -> dict[int, float]:
    from .front_to_back import _hand_lines, _start

    lines = _hand_lines(project.paths.output_dir) or []
    return {int(line.get("line", n)): _start(line)
            for n, line in enumerate(lines)
            if not line.get("disabled") and not line.get("bg")
            and line.get("syllables")}


def _auto_starts(project) -> dict[int, float]:
    from .front_to_back import _start

    path = project.paths.output_dir / "settings" / "timing_auto.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    lines = data["lines"] if isinstance(data, dict) else data
    return {int(line.get("line", n)): _start(line)
            for n, line in enumerate(lines) if line.get("syllables")}


def _coupling(project) -> tuple[list, dict]:
    step = project.store.get_step("coupling") or {}
    items = step.get("original_items") or []
    mapping = {int(k): int(v) for k, v in (step.get("mapping") or {}).items()
               if v is not None}
    if items and mapping:
        return items, mapping
    from . import pipeline

    try:
        coupling = pipeline.build_coupling(project)
    except Exception:  # noqa: BLE001 - measuring
        coupling = None
    if not coupling:
        return [], {}
    return coupling["original_items"], {
        int(k): int(v) for k, v in coupling["mapping"].items()
        if v is not None}


def _item_starts(project, items) -> dict[int, float]:
    """Where each line of the original was heard, on the karaoke's time
    line."""
    from . import align

    step = project.store.get_step("align")
    regions = (align.regions_from_dicts(step["regions"])
               if step is not None else ())
    return {n: align.project_time(float(item["start"]), regions)
            for n, item in enumerate(items)
            if item.get("start") is not None}


def fresh_starts(queue, song: str, hand: dict[int, float]
                 ) -> dict[int, float]:
    """The program's own line starts for this song from the newest
    1.5.22 (made from scratch, so not the timing the owner corrected),
    per karaoke line (paired through the hand's starts)."""
    from . import jamendo_trial

    try:
        results = json.loads((jamendo_trial.own_data_dir(queue)
                              / "results.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    rows = [(key.split("|")[2], row) for key, row in results.items()
            if key.split("|")[0] == song and isinstance(row, dict)
            and row.get("starts") and key.count("|") >= 2]
    if not rows:
        return {}
    _version, row = max(rows, key=lambda item: jamendo_trial._version_key(
        item[0]))
    by_hand = {round(float(h), 3): float(s)
               for h, s in zip(row.get("hand") or (), row["starts"])}
    return {k: by_hand[round(h, 3)] for k, h in hand.items()
            if round(h, 3) in by_hand}


def measure_own(project, lines, fresh: dict[int, float] | None = None
                ) -> dict:
    """E.6 for one project and one video's read lines; ``fresh``: the
    program's own starts (:func:`fresh_starts`)."""
    from . import pipeline

    heard = pipeline._heard_words(project)
    if not heard:
        return {"why": t("vo_no_heard")}
    items, mapping = _coupling(project)
    if not items or not mapping:
        return {"why": t("vo_no_coupling")}
    by_item, fit = video_starts(
        lines, heard, [str(item.get("text", "")) for item in items],
        expected=_item_starts(project, items))
    if fit is None:
        return {"why": t("vo_no_fit")}
    video = {k: by_item[o] for k, o in mapping.items() if o in by_item}
    hand = _hand_starts(project)
    made = fresh or {}
    same = {k: v for k, v in made.items() if k in video}
    chosen, scores = choose_timing(project, same, video)
    return {"fit": {"tempo": fit.a, "shift": fit.b, "inliers": fit.inliers,
                    "pairs": fit.pairs},
            "video": compare(hand, video),
            "program": compare(hand, same),
            "program_all": compare(hand, made),
            "together": compare(hand, {k: v for k, v in together(
                made, video).items() if k in video}),
            "chosen": chosen, "scores": scores,
            "choice": compare(hand, video if chosen == "video" else same)}


#: The self-score's signals per project (several videos of one song).
_SIGNALS: dict = {}


def choose_timing(project, program: dict[int, float],
                  video: dict[int, float]) -> tuple[str, dict]:
    """v1.0.112 (the owner: "E.6 laat het programma kiezen"): the video's
    starts or the program's, by the program's own score of each
    (:data:`modules.self_score.CHOOSE_BY`, the voice getting louder at a
    line start) - without the hand timing. The program's on a tie or
    without a score."""
    from types import SimpleNamespace

    from . import self_score

    if not program or not video:
        return ("program" if program else "video"), {}
    key = str(project.paths.output_dir)
    try:
        if key not in _SIGNALS:
            _SIGNALS[key] = self_score.signals(project)
        heard, onsets, envelope = _SIGNALS[key]
    except Exception:  # noqa: BLE001 - a choice, never the test
        return "program", {}

    def scored(starts: dict[int, float]) -> float | None:
        lines = [SimpleNamespace(start=float(v), end=float(v) + 1.0,
                                 text="") for v in starts.values()]
        found = self_score.score(lines, heard, onsets, envelope)
        return found.get(self_score.CHOOSE_BY, found.get("total"))

    scores = {"program": scored(program), "video": scored(video)}
    if scores["video"] is not None and (scores["program"] is None or
                                        scores["video"] > scores["program"]):
        return "video", scores
    return "program", scores


def run_own(context, report, cancelled) -> str:
    """E.6 itself, on this computer (it only reads)."""
    from . import pipeline, video_trial, work_queue

    folder = video_trial.videos_folder(context)
    videos = [v for v in video_trial.list_videos(folder)
              if not _rendered_own(v)]
    if not videos:
        return t("video_trial_no_folder").format(folder=folder)
    queue = work_queue.queue_for(context).ensure()
    known = video_trial.projects(Path(context.paths.input_root))
    matches = [m for m in video_trial.match_videos(
        videos, known, video_trial.load_overrides(folder)) if m.project]
    rows = []
    for number, match in enumerate(matches):
        if cancelled():
            break
        report(int(100 * number / max(1, len(matches))),
               f"{match.project}: {match.video.name}")
        row = {"project": match.project, "file": match.video.name}
        lines = read_lines(queue, folder, match.video)
        if not lines:
            row["why"] = t("vo_not_read")
        else:
            try:
                project = pipeline.context_for_project(
                    pipeline.read_only(context), match.project)
                row.update(measure_own(project, lines, fresh_starts(
                    queue, match.project, _hand_starts(project))))
            except Exception as exc:  # noqa: BLE001 - one video
                logger.exception(t("log_vo_failed"), match.video.name)
                row["why"] = f"{type(exc).__name__}: {exc}"[:200]
        rows.append(row)
    target = data_dir(queue) / "e6.json"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    except OSError:
        pass
    return own_report(rows)


def own_report(rows: Sequence[dict]) -> str:
    laid = [row for row in rows if "fit" in row]
    out = ["## " + t("vo_own_title"), "",
           t("vo_own_intro").format(videos=len(rows), laid=len(laid)), "",
           t("vo_own_cols"),
           "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |"]
    for row in rows:
        if "fit" not in row:
            out.append(f"| {row['project']} | {row['file'][:40]} | - | - "
                       f"| - | - | - | {row.get('why', '')} |")
            continue
        fit = row["fit"]
        chosen = t("vo_chosen_" + row.get("chosen", "program"))
        out.append(f"| {row['project']} | {row['file'][:40]} "
                   f"| {_cell(row['video'])} | {_cell(row['program'])} "
                   f"| {_cell(row['together'])} "
                   f"| {_cell(row.get('choice') or {})} ({chosen}) "
                   f"| {_cell(row['program_all'])} "
                   f"| {fit['inliers']}/{fit['pairs']}, x{fit['tempo']:.3f} |")
    if laid:
        out += ["", t("vo_own_total").format(
            video=_cell(_total(laid, "video")),
            program=_cell(_total(laid, "program")),
            together=_cell(_total(laid, "together")),
            choice=_cell(_total(laid, "choice")),
            videos=sum(1 for row in laid if row.get("chosen") == "video"),
            laid=len(laid))]
    out += ["", t("vo_own_legend")]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# E.7 - an original alone
# ---------------------------------------------------------------------------

def originals(folder: Path) -> list[Path]:
    from .video_trial import ORIGINAL_SUFFIXES

    place = Path(folder) / ORIGINALS
    if not place.is_dir():
        return []
    return sorted(p for p in place.iterdir()
                  if p.is_file() and p.suffix.lower() in ORIGINAL_SUFFIXES)


def names_of(path: Path) -> tuple[str, str]:
    """Artist and title of an original or a video from its file name."""
    from . import lyrics_fetch

    return lyrics_fetch.clean_title(path.stem)


def videos_of(artist: str, title: str, matches: Sequence) -> list:
    """The videos (without a project) of this song."""
    from rapidfuzz import fuzz

    wanted = _letters(f"{artist} {title}")
    only_title = _letters(title)
    out = []
    for match in matches:
        if match.project or _rendered_own(match.video):
            continue
        theirs = _letters(f"{match.artist} {match.title}") \
            if match.title else _letters(match.video.stem)
        if fuzz.token_set_ratio(wanted, theirs) >= 85 or (
                only_title and fuzz.token_set_ratio(only_title, theirs) >= 95
                and len(only_title) > 6):
            out.append(match)
    return out


def _duration(path: Path) -> float:
    from . import proc

    try:
        done = proc.run(["ffprobe", "-v", "error", "-show_entries",
                         "format=duration", "-of",
                         "default=noprint_wrappers=1:nokey=1", str(path)],
                        timeout=60)
        return float(str(done.stdout).strip())
    except Exception:  # noqa: BLE001 - a bound only
        return 900.0


#: v1.0.60 (B790): the texts E.7 makes a karaoke with. v1.0.134: the
#: two together gone (E.7 of 11 November: 24 % on time against 51 % and
#: 52 % for each alone).
TEXTS = ("internet", "video")


def lyrics_name(text: str) -> str:
    return f"lyrics_{text}.txt"


def alone_folder(queue, original: Path, texts: dict[str, Sequence[str]]
                 ) -> Path:
    """The folder of one original for its rounds: the music once, a
    ``lyrics_<text>.txt`` per text (B790)."""
    from . import work_queue

    folder = queue.files / "alone" / work_queue.job_id(original.name)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("original" + original.suffix.lower())
    if not target.exists() or target.stat().st_size != \
            original.stat().st_size:
        shutil.copy2(original, target)
    for text, lines in texts.items():
        (folder / lyrics_name(text)).write_text("\n".join(lines) + "\n",
                                                encoding="utf-8")
    length = _duration(original)
    (folder / "hand.json").write_text(json.dumps(
        [{"text": "", "syllables": [{"text": "", "start": 0.0,
                                     "end": round(length, 2)}]}]),
        encoding="utf-8")
    return folder


def sung_text(lines: Sequence) -> list[str]:
    """v1.0.112: the lines of a video that are sung, once. E.7 of 3
    November put every line read into the text - the line shown before
    or after it is sung, the title, the credits - and "both together"
    (16 % on time, lines up to 24 s off) laid the extra lines over the
    song. Lines with a colour front when the video has those; credits
    out; a line the same as the one before out."""
    from . import karafun_check

    sung = [line for line in lines if getattr(line, "kind", "") == "front"]
    out: list[str] = []
    for line in sung or list(lines):
        text = str(line.text).strip()
        if not text or karafun_check.is_credits(text):
            continue
        if out and _letters(out[-1]) == _letters(text):
            continue
        out.append(text)
    return out


def video_text(queue, folder: Path, videos: Sequence[Path]) -> list[str]:
    """B790: the sung lines (:func:`sung_text`) of the song's video that
    shows most of them (empty when none was read)."""
    best: list[str] = []
    for video in videos:
        try:
            lines = read_lines(queue, folder, video) or []
        except Exception:  # noqa: BLE001 - one video
            lines = []
        texts = sung_text(lines)
        if len(texts) > len(best):
            best = texts
    return best


def song_texts(internet: Sequence[str], video: Sequence[str]
               ) -> dict[str, list[str]]:
    """B790: the texts there are for one song."""
    out: dict[str, list[str]] = {}
    if internet and video:
        # v1.0.78 (the owner: what is learned goes to the KaraFun videos
        # too): a word the text reader got almost right is put right by
        # the lyrics, as on the karaoke CDs
        from . import language_packs, text_check

        words = " ".join(internet).split()
        try:
            language = language_packs.detect(" ".join(internet))
            lexicon = language_packs.words(language) if language \
                else frozenset()
        except Exception:  # noqa: BLE001 - the word list is a help only
            lexicon = frozenset()
        video = [text_check.fix_line(line, words, lexicon)
                 for line in video]
    if internet:
        out["internet"] = list(internet)
    if video:
        out["video"] = list(video)
    return out


def run_round(job: dict, queue, stop) -> dict:
    """E.7: the karaoke of one original made the normal way."""
    import tempfile

    from . import whisper
    from .jamendo_trial import heard_words, make_song
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            tempfile.TemporaryDirectory(prefix="kt_alone_",
                                        ignore_cleanup_errors=True) as work:
        try:
            made = make_song(Path(folder), payload.get("language", ""),
                             Path(work), stop,
                             lyrics=payload.get("lyrics") or "lyrics.txt")
        except whisper.CancelledError:
            return {"cancelled": True}
        heard = heard_words(Path(work))
    fresh = made[0]
    if not fresh:
        return {"failed": t("front_to_back_no_timing")}
    # v1.0.66: the word starts as well, for C.1 (:mod:`modules.cdg_truth`)
    return {"lines": [{"text": line.text, "start": round(float(line.start), 3),
                       "words": word_starts(line)}
                      for line in fresh
                      if not line.bg and not line.disabled],
            "heard": [[word, round(float(at), 3)] for word, at in heard],
            "self": (made[4] or {}).get("baseline") or {},
            "seconds": round(time.monotonic() - began, 1)}


def word_starts(line) -> list[list]:
    """``[[word, start], ...]`` of a timed line: a piece that starts with
    a space begins a word (as in the render); background pieces left
    out."""
    out: list[list] = []
    for piece in line.syllables:
        if getattr(piece, "bg", False):
            continue
        text = str(piece.text)
        if not out or text.startswith(" "):
            out.append([text.strip(), round(float(piece.start), 3)])
        else:
            out[-1][0] += text.strip()
    return [word for word in out if word[0]]


def run_alone(context, report, cancelled) -> str:
    """E.7 itself: the rounds through the helpers, compared here."""
    from . import __version__, lyrics_fetch, test_panel
    from . import video_trial, work_queue
    from .separation_trial import _clear_files, local_capabilities

    folder = video_trial.videos_folder(context)
    found = originals(folder)
    if not found:
        return t("vo_no_originals").format(
            folder=Path(folder) / ORIGINALS)
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE_ALONE, __version__,
                                     test_panel.REMEASURE)
    known = video_trial.projects(Path(context.paths.input_root))
    matches = video_trial.match_videos(
        [v for v in video_trial.list_videos(folder)
         if ORIGINALS not in v.relative_to(folder).parts],
        known, video_trial.load_overrides(folder))
    store_path = data_dir(queue) / "e7.json"
    try:
        results = json.loads(store_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        results = {}
    songs, jobs = [], []
    for original in found:
        artist, title = names_of(original)
        song = {"file": original.name, "artist": artist, "title": title,
                "videos": [m.video for m in videos_of(artist, title,
                                                      matches)]}
        songs.append(song)
        if not song["videos"]:
            song["why"] = t("vo_no_video")
            continue
        try:
            reference = lyrics_fetch.fetch_reference(artist, title)
        except Exception:  # noqa: BLE001 - one song
            reference = None
        internet = list(reference.lines) if reference is not None and \
            reference.lines else []
        # v1.0.60 (B790): the text read of the video too, and both
        # together - the program chooses afterwards by its own score
        seen = video_text(queue, folder, song["videos"])
        texts = song_texts(internet, seen)
        if not texts:
            song["why"] = t("vo_no_lyrics")
            continue
        song["sources"] = list(reference.sources) if internet else []
        song["keys"] = {}
        place = alone_folder(queue, original, texts)
        for text in texts:
            key = f"{original.name}|{text}|{version}"
            song["keys"][text] = key
            if key in results and "failed" not in results[key]:
                continue
            jobs.append({"id": work_queue.job_id("alone|" + key),
                         "kind": JOB_KIND, "class": f"alone:{text}",
                         "needs": ["ffmpeg", "demucs", "whisper",
                                   queue.ram_need(f"alone:{text}")],
                         "label": f"{artist} - {title} ({text})"[:60],
                         "payload": {"key": key, "language": "",
                                     "lyrics": lyrics_name(text),
                                     "folder": Path("..").joinpath(
                                         place.relative_to(
                                             queue.root.parent)).as_posix()}})
    steps = test_panel.Steps(report, CODE_ALONE, len(jobs),
                             plan=[job["class"] for job in jobs],
                             forecast=work_queue.forecaster(queue, version))

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        result = dict(answer.get("result") or {})
        result["worker"] = answer.get("worker", "")
        results[job["payload"]["key"]] = result
        try:
            store_path.parent.mkdir(parents=True, exist_ok=True)
            store_path.write_text(json.dumps(results), encoding="utf-8")
        except OSError:
            pass
        steps.tick(kind=job.get("class"))
        report(0, f"{job.get('label', '')}  ({result['worker']})")

    handlers = {JOB_KIND: run_round}
    if jobs:
        work_queue.run_jobs(queue, jobs, version, handlers, on_answer,
                            cancelled,
                            local_accept=work_queue.accept_for(
                                local_capabilities(), handlers),
                            can=sorted(local_capabilities()),
                            test=CODE_ALONE, useful=lambda answer: bool(
                                (answer.get("result") or {}).get("lines")))
    _clear_files(queue, "alone")
    rows = []
    for song in songs:
        row = {"song": f"{song['artist']} - {song['title']}".strip(" -"),
               "videos": len(song["videos"]),
               "sources": song.get("sources", [])}
        if "why" in song:
            row["why"] = song["why"]
        else:
            row.update(measure_texts(queue, folder, song["videos"], {
                text: results.get(key)
                for text, key in song["keys"].items()}))
        rows.append(row)
    try:
        (data_dir(queue) / "e7_rows.json").write_text(
            json.dumps(rows, indent=1), encoding="utf-8")
    except OSError:
        pass
    return alone_report(rows)


def measure_alone(queue, folder: Path, videos: Sequence[Path],
                  result: dict) -> dict:
    """E.7 for one song: the best laid of its videos as the truth."""
    heard = [(str(w), float(at)) for w, at in result.get("heard") or ()]
    made = result.get("lines") or []
    texts = [str(line.get("text", "")) for line in made]
    program = {n: float(line["start"]) for n, line in enumerate(made)}
    best: dict | None = None
    for video in videos:
        lines = read_lines(queue, folder, video)
        if not lines:
            continue
        starts, fit = video_starts(lines, heard, texts)
        if fit is None or not starts:
            continue
        measured = compare(starts, program)
        # v1.0.141 (E.7 of 14 November: Killers 86 s and Amy Winehouse
        # 28 s away - another version or video): no yardstick
        if abs(float(measured.get("shift") or 0.0)) > FAR_SHIFT_S:
            continue
        found = {"video": Path(video).name,
                 "fit": {"tempo": fit.a, "inliers": fit.inliers,
                         "pairs": fit.pairs},
                 "program": measured,
                 "lines_made": len(made)}
        if best is None or fit.inliers > best["fit"]["inliers"]:
            best = found
    if best is None:
        return {"why": t("vo_no_fit")}
    return best


def measure_texts(queue, folder: Path, videos: Sequence[Path],
                  results: dict) -> dict:
    """B790: E.7 for one song with each of its texts, and the text the
    program itself would have chosen (the highest own score,
    :data:`modules.self_score.CHOOSE_BY`)."""
    from .self_score import CHOOSE_BY

    out: dict = {"texts": {}}
    best = None
    whys = []
    for text in TEXTS:
        result = results.get(text)
        if result is None:
            continue
        if "failed" in result:
            whys.append(f"{text}: {result['failed']}"[:120])
            continue
        found = measure_alone(queue, folder, videos, result)
        own = (result.get("self") or {}).get(CHOOSE_BY)
        if own is not None:
            found["own"] = own
            if best is None or own > best[1]:
                best = (text, own)
        out["texts"][text] = found
    measured = {text: found for text, found in out["texts"].items()
                if "program" in found}
    if not measured:
        out["why"] = "; ".join(whys) or t("vo_no_round")
        return out
    if best is not None and best[0] in measured:
        out["chosen"] = best[0]
        out["choice"] = measured[best[0]]["program"]
    return out


def alone_report(rows: Sequence[dict]) -> str:
    """B790: per song the three texts and the program's own choice."""
    measured = [row for row in rows if row.get("texts")]
    out = ["## " + t("vo_alone_title"), "",
           t("vo_alone_intro").format(songs=len(rows),
                                      measured=len(measured)), "",
           t("vo_alone3_cols"),
           "| --- | ---: | ---: | ---: | --- | --- |"]
    totals: dict[str, list] = {text: [] for text in TEXTS + ("choice",)}
    for row in rows:
        texts = row.get("texts") or {}
        if not texts:
            out.append(f"| {row['song'][:50]} | {row.get('videos', 0)} "
                       f"| - | - | - | {row.get('why', '')} |")
            continue
        cells = []
        for text in TEXTS:
            found = (texts.get(text) or {}).get("program")
            cells.append(_cell(found) if found else "-")
            if found and found.get("lines"):
                totals[text].append({"program": found})
        if row.get("choice", {}).get("lines"):
            totals["choice"].append({"program": row["choice"]})
        chosen = t("vo_text_" + row["chosen"]) if row.get("chosen") \
            else "-"
        out.append(f"| {row['song'][:50]} | {row['videos']} | "
                   + " | ".join(cells)
                   + f" | {chosen} | {row.get('why', '')} |")
    if measured:
        out += ["", t("vo_alone3_total").format(**{
            key: _cell(_total(found, "program"))
            for key, found in totals.items()})]
    out += ["", t("vo_alone_legend"), t("vo_alone3_legend")]
    return "\n".join(out)
