"""The trial of the video reader (v1.0.30): can karaoke videos be read for
their text and their timing, and how well?

The owner collects karaoke videos of songs he also has as projects. Per
video this module

* finds the project the song belongs to (the title and artist that are in
  the original audio of the project, against the name of the video - and
  an override file when it cannot tell),
* fetches the real text of the song from the lyrics sites
  (:mod:`lyrics_fetch`),
* reads the video (:mod:`video_lyrics`),
* and compares what was read with the real text: how many of the real
  lines were found, how many of the lines read are really in the song,
  how many words got a time, and whether the lines come in the order of
  the song.

A song with several videos gets the measurement per video; the versions of
a karaoke video differ in their timing but not in their text, so that
shows which kind of video reads best.
"""
from __future__ import annotations

import json
import threading
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import lyrics_fetch, proc, video_lyrics
from .translations import t

logger = logging.getLogger(__name__)

VIDEO_SUFFIXES = (".mp4", ".mkv", ".webm", ".avi", ".mov", ".m4v")
ORIGINAL_SUFFIXES = (".mp3", ".wav", ".m4a", ".flac", ".ogg", ".opus")
#: A video name and a project title that are this alike (0-100) are the same
#: song; the second best has to be this much below the best.
SAME_SONG = 85.0
MARGIN = 10.0
#: A line read counts as a line of the song at this resemblance (0-100).
LINE_MATCH = 75.0
#: The file with what the program could not tell, in the folder of the videos.
OVERRIDES = "video_matches.json"


@dataclass
class Project:
    name: str
    artist: str
    title: str


@dataclass
class Match:
    video: Path
    project: str | None = None
    artist: str = ""
    title: str = ""
    note: str = ""


@dataclass
class Comparison:
    """What a reading says about itself against the real text."""

    reference_lines: int = 0
    lines_read: int = 0
    covered: int = 0                 # real lines that were found
    real: int = 0                    # lines read that are in the song
    word_error_rate: float = 1.0
    words_timed: int = 0
    words_total: int = 0
    out_of_order: int = 0

    @property
    def coverage(self) -> float:
        return self.covered / self.reference_lines if self.reference_lines \
            else 0.0

    @property
    def precision(self) -> float:
        return self.real / self.lines_read if self.lines_read else 0.0

    @property
    def timed_share(self) -> float:
        return self.words_timed / self.words_total if self.words_total \
            else 0.0

    def as_dict(self) -> dict:
        return {"reference_lines": self.reference_lines,
                "lines_read": self.lines_read,
                "coverage": round(self.coverage, 3),
                "precision": round(self.precision, 3),
                "word_error_rate": round(self.word_error_rate, 3),
                "words_timed": self.words_timed,
                "words_total": self.words_total,
                "out_of_order": self.out_of_order}


@dataclass
class VideoResult:
    video: str
    project: str | None
    artist: str
    title: str
    kind: str = "none"
    reference: dict | None = None
    comparison: Comparison = field(default_factory=Comparison)
    note: str = ""
    #: v1.0.42 (B718): the video as it was given (width, height, bit rate)
    source: dict = field(default_factory=dict)
    #: ... and read at its own resolution, up to 1280 wide
    hires: Comparison | None = None
    #: (B716) what chose the text among the sites, with their scores
    chosen_by: str = ""
    scores: dict = field(default_factory=dict)
    #: (B719) who made the video, as its intro or watermark says
    maker: str = ""
    #: v1.0.107: the share of the lyrics' lines found once the words were
    #: put right as K.1 does (I2-I4) - beside ``comparison.coverage``
    corrected: dict | None = None

    def as_dict(self) -> dict:
        return {"video": self.video, "project": self.project,
                "artist": self.artist, "title": self.title,
                "kind": self.kind, "note": self.note,
                "reference_sources": (self.reference or {}).get("sources"),
                "reference_agreement": (self.reference or {}).get(
                    "agreement"),
                "comparison": self.comparison.as_dict(),
                "source": self.source,
                "hires": self.hires.as_dict() if self.hires else None,
                "chosen_by": self.chosen_by, "scores": self.scores,
                "maker": self.maker, "corrected": self.corrected}


# ---------------------------------------------------------------------------
# Projects and videos
# ---------------------------------------------------------------------------

def _tag_title(path: Path) -> str:
    """The title tag of an audio file, "" when it has none."""
    try:
        result = proc.run(
            [video_lyrics.ffmpeg._tool("ffprobe"), "-v", "error",
             "-show_entries", "format_tags=title", "-of", "csv=p=0",
             str(path)], check=False, timeout=60)
    except Exception:                                   # noqa: BLE001
        return ""
    return (result.stdout or "").strip() if result.returncode == 0 else ""


def projects(input_folder: Path,
             tag_title: Callable[[Path], str] = _tag_title) -> list[Project]:
    """The projects of the input folder with the title and artist that are
    in their original audio."""
    found = []
    for folder in sorted(Path(input_folder).iterdir()):
        if not folder.is_dir():
            continue
        original = next((f for f in sorted(folder.glob("original.*"))
                         if f.suffix.lower() in ORIGINAL_SUFFIXES), None)
        raw = tag_title(original) if original else ""
        artist, title = lyrics_fetch.clean_title(raw)
        found.append(Project(folder.name, artist, title))
    return found


def _alike(a: str, b: str) -> float:
    from rapidfuzz import fuzz

    return float(fuzz.token_set_ratio(" ".join(lyrics_fetch.normal_words(a)),
                                      " ".join(lyrics_fetch.normal_words(b))))


def _video_name(path: Path) -> str:
    text = re.sub(r"\b(" + lyrics_fetch.vocabulary("words_video_noise")
                  + r")(?!\w)", " ", path.stem, flags=re.I)
    artist, title = lyrics_fetch.clean_title(text)
    return f"{artist} {title}".strip()


def match_videos(videos: list[Path], known: list[Project],
                 overrides: dict | None = None) -> list[Match]:
    """Which project each video belongs to. A video whose project cannot be
    told (nothing resembles it, or two projects do equally well) is left
    without one and says why in its note; ``overrides`` maps a video file
    name to {"project", "artist", "title"} for those (v1.0.120: no maker's
    song list any more; the name comes from the file)."""
    overrides = overrides or {}
    out = []
    for video in videos:
        match = Match(video)
        given = overrides.get(video.name)
        if given is not None:
            match.project = given.get("project")
            match.artist = given.get("artist", "")
            match.title = given.get("title", "")
            known_one = next((p for p in known if p.name == match.project),
                             None)
            if known_one is not None:
                match.artist = match.artist or known_one.artist
                match.title = match.title or known_one.title
            match.note = t("video_trial_note_given")
            out.append(match)
            continue
        name = _video_name(video)
        scored = sorted(((_alike(name, f"{p.artist} {p.title}")
                          if p.title else 0.0, p) for p in known),
                        key=lambda item: -item[0])
        if scored and scored[0][0] >= SAME_SONG:
            second = scored[1][0] if len(scored) > 1 else 0.0
            if scored[0][0] - second >= MARGIN:
                best = scored[0][1]
                match.project, match.artist, match.title = (
                    best.name, best.artist, best.title)
            else:
                match.note = t("video_trial_note_ambiguous")
        else:
            match.note = t("video_trial_note_none")
        if not match.title:
            artist, title = lyrics_fetch.clean_title(_video_name(video))
            match.artist = match.artist or artist
            match.title = title
        out.append(match)
    return out


def load_overrides(folder: Path) -> dict:
    try:
        return json.loads((Path(folder) / OVERRIDES).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}


# ---------------------------------------------------------------------------
# Comparing
# ---------------------------------------------------------------------------

def _best(line: str, others: list[str]) -> tuple[float, int]:
    """The reference line most like ``line``: on the words, or (v1.0.44)
    on the letters, since the text reader often misses a space."""
    from rapidfuzz import fuzz

    wanted = " ".join(lyrics_fetch.normal_words(line))
    letters = wanted.replace(" ", "")
    best, where = 0.0, -1
    for number, other in enumerate(others):
        words = " ".join(lyrics_fetch.normal_words(other))
        score = max(float(fuzz.ratio(wanted, words)),
                    float(fuzz.ratio(letters, words.replace(" ", ""))))
        if score > best:
            best, where = score, number
    return best, where


#: A line read that is this much a piece of one reference line is lyrics
#: (B725): a video breaks the text into shorter lines than a site does.
PIECE_MATCH = 90.0
#: The shortest piece that counts.
PIECE_LETTERS = 6


def _piece_of(line: str, others: list[str]) -> int:
    """The reference line that ``line`` is a piece of, or -1."""
    from rapidfuzz import fuzz

    letters = "".join(lyrics_fetch.normal_words(line))
    if len(letters) < PIECE_LETTERS:
        return -1
    for number, other in enumerate(others):
        whole = "".join(lyrics_fetch.normal_words(other))
        if len(whole) > len(letters) and \
                fuzz.partial_ratio(letters, whole) >= PIECE_MATCH:
            return number
    return -1


def compare(read: video_lyrics.VideoLyrics,
            reference: lyrics_fetch.Reference) -> Comparison:
    """What was read against the real text of the song.

    v1.0.44 (B725): a line read that is a piece of a reference line is
    lyrics too, and a reference line whose pieces were read covers at
    least that share of its letters is found - a video breaks the text
    into shorter lines than the sites do ("in her hair" / "and a dress")."""
    from rapidfuzz.distance import Levenshtein

    real_lines = [line for line in reference.lines if line]
    seen = [line.text for line in read.lines]
    result = Comparison(reference_lines=len(real_lines),
                        lines_read=len(seen))
    if not real_lines:
        return result
    pieces: dict[int, set] = {}
    places = []
    for line in seen:
        score, where = _best(line, real_lines)
        if score >= LINE_MATCH:
            result.real += 1
            places.append(where)
            continue
        part = _piece_of(line, real_lines)
        if part >= 0:
            result.real += 1
            places.append(part)
            pieces.setdefault(part, set()).add(
                "".join(lyrics_fetch.normal_words(line)))
    for number, line in enumerate(real_lines):
        size = max(1, len("".join(lyrics_fetch.normal_words(line))))
        if _best(line, seen)[0] >= LINE_MATCH or \
                sum(map(len, pieces.get(number, ()))) >= 0.75 * size:
            result.covered += 1
    # a line that is read for the first time and stands BEFORE the one read
    # before it is out of order; a chorus that comes again is not
    seen_before: set[int] = set()
    for before, now in zip(places, places[1:]):
        seen_before.add(before)
        if now < before and now not in seen_before:
            result.out_of_order += 1
    wanted = reference.words()
    got = lyrics_fetch.normal_words(read.text())
    if wanted:
        result.word_error_rate = min(
            1.0, Levenshtein.distance(wanted, got) / len(wanted))
    for line in read.lines:
        result.words_total += len(line.text.split())
        result.words_timed += len(line.words)
    return result


# ---------------------------------------------------------------------------
# The trial
# ---------------------------------------------------------------------------

def run_trial(videos_folder: Path, input_folder: Path, *,
              ocr: video_lyrics.Ocr | None = None,
              fetch: lyrics_fetch.Fetch | None = None,
              cache: Path | None = None,
              reference_cache: Path | None = None,
              pause: Callable[[float], None] | None = None,
              say: Callable[[str], None] | None = None,
              stop: Callable[[], bool] | None = None,
              tag_title: Callable[[Path], str] = _tag_title,
              only: str | None = None,
              save_to: Path | None = None) -> list[VideoResult]:
    """Read every video of the folder and compare it with the real text.
    With ``save_to`` the report is written after each video, so a stop
    loses nothing; ``only`` limits the videos to those with that text in
    their name."""
    say = say or (lambda message: None)
    folder = Path(videos_folder)
    videos = [p for p in list_videos(folder)
              if only is None or only.lower() in p.name.lower()]
    known = projects(Path(input_folder), tag_title)
    matches = match_videos(videos, known, load_overrides(folder))
    kept: dict[tuple[str, str], lyrics_fetch.Reference | None] = {}
    results: list[VideoResult] = []
    for number, match in enumerate(matches, 1):
        if stop is not None and stop():
            break
        say(t("video_trial_video").format(
            number=number, total=len(matches), name=match.video.name))
        result = VideoResult(video_key(folder, match.video), match.project,
                             match.artist, match.title, note=match.note)
        key = (match.artist.lower(), match.title.lower())
        if key not in kept:
            options: dict = {"fetch": fetch, "say": say,
                             "cache": reference_cache}
            if pause is not None:
                options["pause"] = pause
            kept[key] = lyrics_fetch.fetch_reference(
                match.artist, match.title, **options)
        reference = kept[key]
        try:
            read = video_lyrics.read_video(
                match.video, ocr, stop=stop, progress=say, cache=cache)
        except video_lyrics.OcrUnavailable:
            raise
        except video_lyrics.VideoLyricsError as exc:
            result.note = str(exc)
            results.append(result)
            if save_to is not None:
                save_report(results, save_to)
            continue
        result.kind = read.kind
        if reference is None:
            result.note = (result.note + " " if result.note else "") + t(
                "video_trial_no_reference")
            result.comparison = Comparison(lines_read=len(read.lines))
        else:
            result.reference = reference.as_dict()
            result.comparison = compare(read, reference)
        results.append(result)
        if save_to is not None:
            save_report(results, save_to)
    return results


def report(results: list[VideoResult]) -> str:
    """The results as a readable table, one line per video."""
    rows = [t("video_trial_header")]
    for r in results:
        c = r.comparison
        rows.append(t("video_trial_row").format(
            video=r.video[:42], kind=r.kind,
            coverage=round(100 * c.coverage),
            precision=round(100 * c.precision),
            timed=round(100 * c.timed_share), lines=c.lines_read,
            project=r.project or "-"))
        if r.note:
            rows.append(f"    {r.note}")
    return "\n".join(rows)


def save_report(results: list[VideoResult], file: Path) -> None:
    file = Path(file)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps([r.as_dict() for r in results],
                               ensure_ascii=False, indent=1),
                    encoding="utf-8")


# ---------------------------------------------------------------------------
# Through the work queue (v1.0.31): test 1.5.21
# ---------------------------------------------------------------------------

#: The kind of job a video is in the work queue.
JOB_KIND = "video_read"
#: A copy of a video is made this wide and no wider: the reader looks at
#: 640 pixels anyway, and a helper then fetches 5 MB and not 70.
COPY_WIDTH = 640


def data_dir(queue) -> Path:
    from . import work_queue

    return work_queue.data_root(queue) / "video"


def videos_folder(context) -> Path:
    """Where the karaoke videos lie: v1.0.177: on the storage once they
    moved there (:func:`modules.media_mirror.switched`), else here
    (:func:`local_videos_folder`)."""
    from . import media_mirror

    local = local_videos_folder(context)
    there = media_mirror.switched(local.name or "karaokevideo",
                                  context.paths.config_dir)
    return Path(there) if there else local


def local_videos_folder(context) -> Path:
    """Where the karaoke videos lie here: ``tools\\karaokevideo`` in the
    program folder, else ``karaokevideo`` next to it."""
    root = Path(context.paths.root)
    for folder in (root / "tools" / "karaokevideo",
                   root.parent / "karaokevideo"):
        if folder.is_dir():
            return folder
    return root / "tools" / "karaokevideo"


def list_videos(folder: Path) -> list[Path]:
    """The videos in the folder and in its subfolders (v1.0.39: the owner
    keeps every load of videos in a folder of its own)."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted(path for path in folder.rglob("*")
                  if path.is_file()
                  and path.suffix.lower() in VIDEO_SUFFIXES
                  and not path.name.endswith(".part.mp4")
                  and "_to_delete" not in path.relative_to(folder).parts)


def video_key(folder: Path, video: Path) -> str:
    """The name a video goes by in the reports and what is kept of it:
    its path inside the folder (just its name when it lies in the folder
    itself, as before v1.0.39)."""
    return Path(video).relative_to(folder).as_posix()


def _copy_name(video: Path) -> str:
    import hashlib

    info = video.stat()
    key = f"{video.name}|{info.st_size}|{int(info.st_mtime)}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


#: A video wider than :data:`COPY_WIDTH` is also read this wide (B718), to
#: see whether small letters gain by more pixels.
HIRES_WIDTH = 1280
#: Copies made at the same time on this computer (B717).
COPY_LANES = 3
#: v1.0.44: reading the videos wide is asked for here
#: (``{"read_wide": true}``): on 111 videos it found 1-2 points more and
#: cost nearly twice the work, so it is off unless asked.
OPTIONS_FILE = Path(__file__).resolve().parents[1] / "config" / \
    "video_trial.json"


def read_wide() -> bool:
    try:
        return bool(json.loads(OPTIONS_FILE.read_text(
            encoding="utf-8")).get("read_wide"))
    except (OSError, ValueError, AttributeError):
        return False


def prepare(video: Path, queue, width: int = COPY_WIDTH) -> str:
    """A small copy of the video in ``kt_data/video/clips``, made once;
    returns its path relative to the work folder, for the job. Wider than
    :data:`COPY_WIDTH` (B718) it is made no wider than the video itself."""
    from . import media_mirror

    # v1.0.177: on the storage once the copies moved there
    there = media_mirror.switched(media_mirror.CLIPS)
    clips = Path(there) if there else data_dir(queue) / "clips"
    clips.mkdir(parents=True, exist_ok=True)
    name = _copy_name(video) + ("" if width == COPY_WIDTH else f"_{width}")
    target = clips / f"{name}.mp4"
    scale = f"scale={COPY_WIDTH}:-2" if width == COPY_WIDTH \
        else f"scale='min({width},iw)':-2"
    if not target.exists() or target.stat().st_size == 0:
        part = target.with_suffix(f".{threading.get_ident()}.part.mp4")
        proc.run([video_lyrics.ffmpeg._tool("ffmpeg"), "-y", "-v", "error",
                  "-i", str(video), "-an", "-vf", scale,
                  "-c:v", "libx264", "-crf", "18", "-preset", "veryfast",
                  str(part)], check=True, timeout=3600)
        part.replace(target)
    if there:
        return str(target)
    return Path("..").joinpath(target.relative_to(
        queue.root.parent)).as_posix()


def _content(video: Path) -> str:
    from . import video_learning

    try:
        return video_learning.content_of(video)
    except OSError:
        return ""


def source_info(video: Path) -> dict:
    """Width, height, length and bit rate of a video as it was given."""
    result = proc.run([video_lyrics.ffmpeg._tool("ffprobe"), "-v", "error",
                       "-select_streams", "v:0", "-show_entries",
                       "stream=width,height:format=duration,bit_rate",
                       "-of", "json", str(video)], check=False)
    try:
        data = json.loads(result.stdout or "{}")
        stream = (data.get("streams") or [{}])[0]
        form = data.get("format") or {}
        return {"width": int(stream.get("width") or 0),
                "height": int(stream.get("height") or 0),
                "seconds": round(float(form.get("duration") or 0), 1),
                "kbps": round(int(form.get("bit_rate") or 0) / 1000)}
    except (ValueError, TypeError):
        return {}


def run_round(job: dict, queue, stop) -> dict:
    """One video read; the answer is the reading as plain data.

    v1.0.36: what was measured of the video is kept
    (:func:`modules.video_learning.tracks_file`), so a video read before
    is not read again - only judged, with what the reader has learned by
    now, for its kind of video. v1.0.42: ``width`` reads it wider (B718)."""
    from . import video_learning
    from .local_copy import fetched

    payload = job["payload"]
    began = __import__("time").monotonic()
    cache = data_dir(queue) / "read"
    tracks = queue.root / payload["tracks"] if payload.get("tracks") \
        else video_learning.tracks_file(queue, payload["name"])
    width = int(payload.get("width") or video_lyrics.FRAME_WIDTH)
    measured: list = []
    # v1.0.92: "again" - a newer text reader looks at the unsure stretches
    # of a video read before (only there, not the whole video)
    again = None
    if payload.get("again"):
        try:
            again = video_lyrics.make_ocr(str(payload["again"]))
        except video_lyrics.OcrUnavailable:
            again = None
    content = str(payload.get("content") or "")
    if content and width != video_lyrics.FRAME_WIDTH:
        content += f"@{width}"
    if not payload.get("tracks"):
        video_learning.adopt_tracks(queue, payload["name"], content)
    if again is not None or video_lyrics.load_tracks(tracks) is None:
        with fetched(queue.root, job["id"], [payload["video"]],
                     mirror=payload.get("mirror")) as (path,):
            try:
                video_lyrics.read_video(
                    path, stop=stop, cache=cache, cache_name=payload["name"],
                    tracks=tracks, measured_into=measured, width=width,
                    again=again)
            except video_lyrics.VideoLyricsError as exc:
                if stop is not None and stop():
                    return {"cancelled": True}
                return {"failed": str(exc)}
        if stop is not None and stop():
            return {"cancelled": True}
    kept = video_lyrics.load_tracks(tracks)
    if kept is not None and not payload.get("tracks"):
        video_learning.remember_content(queue, payload["name"], content)
    lost = False
    if kept is None and measured:
        # B710: measured, but not kept where the laptop keeps it (it was
        # away a moment): judged from what was measured all the same
        kept, lost = (measured[0], measured[1]), True
    if kept is None:
        return {"failed": t("err_video_not_measured").format(
            name=payload["name"])}
    settings = video_learning.settings_for(queue, kept[0])
    read = video_lyrics.judge_tracks(kept[0], kept[1], payload["name"],
                                     settings)
    return {"read": read.as_dict(), "tracks_lost": lost,
            "style": video_learning.style_of(kept[0]),
            "seconds": round(__import__("time").monotonic() - began, 1)}


def read_words(read: dict) -> list[str]:
    """What the reader saw, as words, for choosing between versions."""
    return lyrics_fetch.normal_words(" ".join(
        line.get("text", "") for line in read.get("lines", ())))


def run(context, report, cancelled) -> str:
    """1.5.21 itself: the videos read by whoever has the text reader,
    everything compared here.

    v1.0.42 (B717): a video goes into the work queue as soon as its copy is
    made (three at a time), so the helpers start on the first while this
    computer makes the rest; the texts of the sites are fetched meanwhile.
    (B718) A video wider than 640 is also read at up to 1280 wide, after
    the others. (B716) When the sites give versions of a song that differ,
    the one that fits what the reader saw is taken. (B719) Who made a video
    is told from its intro or watermark."""
    import queue as queues
    from concurrent.futures import ThreadPoolExecutor

    from . import __version__, lyrics_sites, test_panel, video_makers
    from . import work_queue
    from .separation_trial import local_capabilities

    folder = videos_folder(context)
    if not folder.is_dir():
        return t("video_trial_no_folder").format(folder=folder)
    queue = work_queue.queue_for(context).ensure()
    # v1.0.107 (the owner, 3 November: K.1 learns on the KaraFun videos;
    # 1.5.21 leaves them to it): 1.5.21 reads the other karaoke videos
    from . import karafun_check

    try:
        makers = video_makers.load(queue)
    except Exception:  # noqa: BLE001 - the makers are a help
        makers = {}
    videos = [video for video in list_videos(folder)
              if not karafun_check.is_karafun(video_key(folder, video),
                                              makers)
              and karafun_check.FOLDER not in Path(
                  video_key(folder, video)).parts]
    if not videos:
        return t("video_trial_no_folder").format(folder=folder)
    version = work_queue.run_version(
        queue, "1.5.21", __version__, test_panel.REMEASURE)
    local = local_capabilities() & {"ffmpeg", "ocr"}
    local = work_queue.program_capabilities(queue, local)
    from . import stem_trial

    if "ocr" not in local and not stem_trial._somebody_can(queue, "ocr"):
        return t("video_trial_no_reader")
    known = projects(Path(context.paths.input_root))
    matches = match_videos(videos, known, load_overrides(folder))
    sources = lyrics_sites.active_sources()
    kept: dict[tuple, lyrics_fetch.Reference | None] = {}

    def song_key(match: Match) -> tuple:
        return tuple(sorted((" ".join(lyrics_fetch.normal_words(
            match.artist)), " ".join(lyrics_fetch.normal_words(
                match.title)))))

    def fetch_all() -> None:
        for match in matches:
            if cancelled():
                return
            key = song_key(match)
            if key not in kept:
                try:
                    kept[key] = lyrics_fetch.fetch_reference(
                        match.artist, match.title, sources=sources,
                        say=lambda line: report(0, line))
                except Exception:  # noqa: BLE001 - one song, not the test
                    logger.exception(t("log_video_trial_reference_failed"),
                                     match.video.name)
                    kept[key] = None

    infos: dict[str, dict] = {}
    made: "queues.Queue" = queues.Queue()
    planned = [0]

    from .media_mirror import Mirror

    mirror = Mirror.for_context(context)

    def copy_one(match: Match, width: int) -> None:
        if cancelled():
            return
        key = video_key(folder, match.video)
        try:
            if width == COPY_WIDTH:
                infos[key] = source_info(match.video)
            elif int(infos.get(key, {}).get("width") or 0) <= COPY_WIDTH:
                return
            relative = prepare(match.video, queue, width)
        except Exception:  # noqa: BLE001 - one video, not the test
            logger.exception(t("log_video_trial_copy_failed"),
                             match.video.name)
            return
        name = key if width == COPY_WIDTH else f"{key}@{width}"
        job = {"id": work_queue.job_id(f"vid|{version}|{name}|{relative}"),
               "kind": JOB_KIND, "class": "vid:read" if width == COPY_WIDTH
               else "vid:wide", "needs": ["ffmpeg", "ocr"],
               "label": (match.video.name if width == COPY_WIDTH else
                         f"{match.video.name} @{width}")[:60],
               "payload": mirror.tag_relative(
                   {"video": relative, "name": name,
                    "content": _content(match.video)}, "video", queue.root)}
        if width != COPY_WIDTH:
            job["payload"]["width"] = width
        made.put(job)

    def copy_all() -> None:
        with ThreadPoolExecutor(COPY_LANES) as pool:
            # the plain reading of every video first, the wide one after
            for match in matches:
                pool.submit(copy_one, match, COPY_WIDTH)
            pool.shutdown(wait=True)
        if read_wide():
            with ThreadPoolExecutor(COPY_LANES) as pool:
                for match in matches:
                    pool.submit(copy_one, match, HIRES_WIDTH)
        made.put(None)

    done_copying = [False]

    def feed() -> list | None:
        out = []
        while True:
            try:
                job = made.get_nowait()
            except queues.Empty:
                break
            if job is None:
                done_copying[0] = True
                break
            out.append(job)
        planned[0] += len(out)
        wide = sum(1 for job in out if job["payload"].get("width"))
        if wide:
            steps.more(wide)
        if done_copying[0] and not out:
            return None
        return out

    steps = test_panel.Steps(report, "1.5.21", len(matches),
                             forecast=work_queue.forecaster(queue, version))
    answers: dict[str, dict] = {}

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        answers[job["payload"]["name"]] = dict(answer.get("result") or {})
        steps.tick(kind=job.get("class"))
        report(0, f"{job.get('label', '')}  ({answer.get('worker', '')})")

    fetcher = threading.Thread(target=fetch_all, daemon=True)
    copier = threading.Thread(target=copy_all, daemon=True)
    fetcher.start()
    copier.start()
    handlers = {JOB_KIND: run_round}
    try:
        work_queue.run_jobs(queue, [], version, handlers, on_answer,
                            cancelled,
                            local_accept=work_queue.accept_for(local,
                                                               handlers),
                            can=sorted(local), test="1.5.21", feed=feed,
                            feed_kinds=[JOB_KIND],
                            useful=lambda answer: bool(
                                ((answer.get("result") or {}).get("read")
                                 or {}).get("lines")))
    finally:
        copier.join(timeout=5)
    fetcher.join()
    results = []
    for match in matches:
        key = video_key(folder, match.video)
        result = VideoResult(key, match.project, match.artist, match.title,
                             note=match.note, source=infos.get(key, {}))
        got = answers.get(key)
        if got is None:
            continue
        if "read" not in got:
            result.note = str(got.get("failed", ""))
            results.append(result)
            continue
        read = video_lyrics.VideoLyrics.from_dict(got["read"])
        result.kind = read.kind
        reference = lyrics_fetch.choose_version(
            kept.get(song_key(match)), read_words(got["read"]), "ocr")
        if reference is None:
            result.note = (result.note + " " if result.note else "") + t(
                "video_trial_no_reference")
            result.comparison = Comparison(lines_read=len(read.lines))
        else:
            result.reference = reference.as_dict()
            result.chosen_by, result.scores = reference.chosen_by, \
                reference.scores
            result.comparison = compare(read, reference)
            result.corrected = corrected_coverage(read, reference)
            wide = answers.get(f"{key}@{HIRES_WIDTH}") or {}
            if "read" in wide:
                result.hires = compare(video_lyrics.VideoLyrics.from_dict(
                    wide["read"]), reference)
        results.append(result)
    try:
        makers = video_makers.find(queue, results, kept_texts={
            video_key(folder, m.video): kept.get(song_key(m))
            for m in matches})
        for result in results:
            result.maker = makers.get(result.video, "")
        video_makers.save(queue, makers)
    except Exception:  # noqa: BLE001 - an extra, never the test
        logger.exception(t("log_video_makers_failed"))
    try:
        save_report(results, Path(context.paths.logs_dir) /
                    "video_trial.json")
    except (OSError, AttributeError):
        pass
    return report_text(results) + "\n".join(missing_rows(known, matches))


#: The most projects without a video the report lists.
MISSING_ROWS = 80


def missing_rows(known: list[Project], matches: list[Match]) -> list[str]:
    """v1.0.46 (B736): the projects that have no karaoke video in the
    folder yet, each with a link to find one (a video found before, or a
    search - nothing is searched for the report)."""
    from . import song_links

    have = {m.project for m in matches if m.project}
    missing = [p for p in known if p.name not in have and p.title]
    if not missing:
        return []
    out = ["", "### " + t("video_trial_missing_title"), "",
           t("video_trial_missing_intro").format(count=len(missing)), "",
           t("video_trial_missing_cols"), "| --- | --- |"]
    for project in missing[:MISSING_ROWS]:
        link = song_links.best(project.artist, project.title)
        out.append(f"| {project.name} | {song_links.markdown(link)} |")
    if len(missing) > MISSING_ROWS:
        out.append("")
        out.append(t("video_trial_missing_more").format(
            count=len(missing) - MISSING_ROWS))
    return out


#: v1.0.112 (the owner: "1.5.21 uitzoeken" - putting right as K.1 does
#: took lines found from 74 % to 72 %): every step left out once, the
#: vote too, and all of them ("none": only what K.1 leaves out besides -
#: echo lines and screens).
VARIANTS = ("all", "none", "no_vote") + tuple(
    f"no_{step}" for step in ("repeat", "split", "letter", "sound", "line"))


def corrected_coverage(read, reference) -> dict | None:
    """v1.0.107: what 1.5.21 finds of the lyrics once the words read are
    put right the way K.1 does (:func:`modules.karafun_check.check`: the
    sites' vote, split words, the steps against the lyrics); v1.0.112:
    per :data:`VARIANTS`, so the report shows what each step does."""
    from . import karafun_check, language_packs, text_check

    try:
        language = language_packs.detect(" ".join(reference.lines))
        lexicon = language_packs.words(language) if language else \
            frozenset()
        out = {}
        for variant in VARIANTS:
            off = set(text_check.STEPS) if variant == "none" else \
                {variant[3:]} if variant[3:] in text_check.STEPS else set()
            found = karafun_check.check(
                read, reference, lexicon, off=off,
                vote=variant not in ("none", "no_vote"))["numbers"]
            if not found.get("reference_lines"):
                return None
            out[variant] = round(found.get("covered", 0)
                                 / found["reference_lines"], 3)
        return out
    except Exception:  # noqa: BLE001 - a figure beside, never the test
        logger.exception(t("log_video_trial_corrected_failed"))
        return None


def report_text(results: list[VideoResult]) -> str:
    text = "## " + t("test_video_read") + "\n\n```\n" + report(results) \
        + "\n```\n"
    return text + "\n".join(extra_sections(results))


def _height_group(height: int) -> str:
    if not height:
        return "?"
    for limit, label in ((480, "< 480"), (720, "480-719"),
                         (1080, "720-1079")):
        if height < limit:
            return label
    return ">= 1080"


def _mean_share(values) -> str:
    values = [v for v in values if v is not None]
    return f"{100 * sum(values) / len(values):.0f}%" if values else "-"


def extra_sections(results: list[VideoResult]) -> list[str]:
    """v1.0.42: per resolution, read at 640 and wider (B718); how often what
    the reader saw chose another site's text (B716); per maker (B719)."""
    from . import video_makers

    done = [r for r in results if r.reference]
    if not done:
        return []
    out = ["", "### " + t("video_trial_by_height"), "",
           t("video_trial_by_height_cols"),
           "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    groups: dict[str, list] = {}
    for result in done:
        groups.setdefault(_height_group(int(result.source.get("height")
                                            or 0)), []).append(result)
    for label in ("< 480", "480-719", "720-1079", ">= 1080", "?"):
        rows = groups.get(label)
        if not rows:
            continue
        wide = [r for r in rows if r.hires is not None]
        out.append(
            f"| {label} | {len(rows)} | "
            f"{_mean_share(r.comparison.coverage for r in rows)} | "
            f"{_mean_share(r.comparison.timed_share for r in rows)} | "
            f"{len(wide)} | "
            f"{_mean_share(r.hires.coverage for r in wide)} | "
            f"{_mean_share(r.hires.timed_share for r in wide)} |")
    other = [r for r in done if r.chosen_by and
             (r.reference or {}).get("sites_choice") and
             (r.reference or {}).get("sites_choice") !=
             (r.reference or {}).get("sources", [""])[0]]
    chosen = [r for r in done if r.chosen_by]
    out += ["", t("video_trial_versions").format(
        compared=len(chosen), songs=len(done), other=len(other))]
    out += video_makers.report_rows(done)
    # v1.0.107: what putting the words right adds (I2-I4); v1.0.112: per
    # step, each left out once
    both = [r for r in done if isinstance(r.corrected, dict)]
    if both:
        out += ["", t("video_trial_corrected").format(
            videos=len(both),
            read=_mean_share(r.comparison.coverage for r in both),
            corrected=_mean_share(r.corrected.get("all") for r in both)),
            "", t("video_trial_steps_cols"), "| --- | ---: | ---: | ---: |"]
        for variant in VARIANTS:
            better = sum(1 for r in both if r.corrected.get(variant, 0)
                         > r.corrected.get("all", 0) + 1e-9)
            worse = sum(1 for r in both if r.corrected.get(variant, 0)
                        < r.corrected.get("all", 0) - 1e-9)
            values = [r.corrected[variant] for r in both
                      if r.corrected.get(variant) is not None]
            share = f"{100 * sum(values) / len(values):.1f}%" \
                if values else "-"
            out.append(f"| {t('video_trial_variant_' + variant)} | "
                       f"{share} | {better} | {worse} |")
        out += ["", t("video_trial_steps_legend")]
    return out
