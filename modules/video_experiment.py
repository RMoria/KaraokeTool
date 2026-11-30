"""Experiment E.1: the video reader against a hand timing (v1.0.34).

The karaoke videos of the owner's songs say nothing about how exact the
video reader's word times are: nobody knows the true times there. The
JamendoLyrics set does - every word of its 80 songs has a hand-set time.
So this experiment makes a karaoke video of every Jamendo song with the
program's own render and that hand timing, lets the video reader read
it, and measures how far the times it read lie from the true ones.

Every video gets a look of its own, chosen at random but always the same
for the same song (seeded by its name): a font of ``assets/fonts``, the
colours of the text before, while and after it is sung, the background,
and the size of the picture. A look is only used when it stays readable:
enough contrast between the text and the background (WCAG 4.5) and a
clear difference between sung and not yet sung text.

An experiment, not one of the tests: it has its own place in the test
panel (:mod:`modules.experiments`), is not ticked with "all", does not
count with the tests, and lives in this module and its translation keys,
so it can be taken out again in one go. Everything it makes is kept in
``kt_data``, next to the Jamendo set of 1.5.16: the songs, the videos
and what the reader saw are made once and used again.

The work goes through the queue: the videos are made by whoever has the
processor free (the laptop or a helper), and read by whoever has the
text reader.
"""
from __future__ import annotations

import colorsys
import hashlib
import json
import logging
import random
import re
import shutil
import statistics
import tempfile
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

#: The code of the experiment in the panel.
CODE = "E.1"
#: The kind of job that makes a video.
RENDER_KIND = "jamvid_render"
#: Picture sizes a video is made in.
SIZES = ((960, 540), (1280, 720))
#: Frames per second of the videos (the reader looks ten times a second).
FPS = 25
#: How the background moves: not, with noise, or as a slowly shifting
#: colour gradient.
MOVING = ("none", "noise", "gradient")
#: Readable: contrast of the text against the background at least this
#: (WCAG AA for normal text).
MIN_CONTRAST = 4.5
#: ...and the sung text this far from the text still to be sung (RGB).
MIN_SUNG_DISTANCE = 140.0
#: A word read within this of its hand time counts as on time.
ON_TIME_S = 0.3
#: v1.0.40 (B709): the videos are kept this wide - the reader shrinks every
#: picture to this width anyway, and a moving background of noise made
#: them up to 2 GB each.
KEEP_WIDTH = 640
#: Videos bigger than this (made before v1.0.40) are shrunk once.
SHRINK_ABOVE_MB = 100.0
#: The noise of a moving background changes this often a second.
NOISE_FPS = 5


def data_dir(queue) -> Path:
    from . import work_queue

    return work_queue.data_root(queue) / "jamendo_video"


def fonts() -> list[Path]:
    folder = Path(__file__).resolve().parents[1] / "assets" / "fonts"
    return sorted(path for path in folder.glob("*.ttf"))


# -- the look of a video ---------------------------------------------------------

def _luminance(colour) -> float:
    def channel(value: float) -> float:
        value /= 255.0
        return value / 12.92 if value <= 0.03928 \
            else ((value + 0.055) / 1.055) ** 2.4

    red, green, blue = (channel(float(c)) for c in colour[:3])
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first, second) -> float:
    """WCAG contrast ratio of two colours (1 to 21)."""
    light, dark = sorted((_luminance(first), _luminance(second)),
                         reverse=True)
    return (light + 0.05) / (dark + 0.05)


def _distance(first, second) -> float:
    return sum((float(a) - float(b)) ** 2
               for a, b in zip(first[:3], second[:3])) ** 0.5


def _random_colour(rng: random.Random) -> tuple[int, int, int]:
    hue, light, saturation = rng.random(), rng.random(), rng.random()
    return tuple(int(round(v * 255))                       # type: ignore
                 for v in colorsys.hls_to_rgb(hue, light, saturation))


def readable(style: dict) -> bool:
    """Is the look readable: text and sung text against the background
    (both its colours, when it moves), and sung text told apart from text
    still to be sung?"""
    grounds = [style["background"]]
    if style.get("moving", "none") != "none" and style.get("background2"):
        grounds.append(style["background2"])
    return (all(contrast(style["before"], g) >= MIN_CONTRAST
                and contrast(style["vocal"], g) >= MIN_CONTRAST
                and contrast(style["after"], g) >= 3.0 for g in grounds)
            and _distance(style["vocal"], style["before"])
            >= MIN_SUNG_DISTANCE)


def style_for(name: str, available: list[Path] | None = None) -> dict:
    """The look of the video of song ``name``: random, readable, and the
    same every time for the same song."""
    seed = int(hashlib.sha1(name.encode("utf-8")).hexdigest()[:12], 16)
    rng = random.Random(seed)
    available = available if available is not None else fonts()
    font = rng.choice(available).name if available else ""
    width, height = rng.choice(SIZES)
    # v1.0.36: what real karaoke videos have besides the lyrics - an
    # intro and outro with a channel's logo and the title (the render
    # counts down before the singing by itself), and a background that
    # moves - so the reader learns to read through them.
    intro = rng.random() < 0.5
    moving = rng.choice(MOVING)
    for _attempt in range(5000):
        style = {"font": font, "width": width, "height": height,
                 "background": _random_colour(rng),
                 "background2": _random_colour(rng),
                 "before": _random_colour(rng),
                 "vocal": _random_colour(rng),
                 "after": _random_colour(rng),
                 "intro": intro, "moving": moving}
        if readable(style):
            break
    else:                                    # never: white, green, black
        style = {"font": font, "width": width, "height": height,
                 "background": (10, 10, 14), "background2": (30, 30, 60),
                 "before": (255, 255, 255), "vocal": (60, 176, 67),
                 "after": (158, 158, 158), "intro": intro,
                 "moving": moving}
    style["id"] = hashlib.sha1(json.dumps(
        style, sort_keys=True).encode("utf-8")).hexdigest()[:8]
    return style


def video_name(song: str, style: dict) -> str:
    return f"{song}__{style['id']}.mp4"


# -- the hand timing as lines of the program --------------------------------------

def timed_lines(hand: list[dict]):
    """The dataset's hand timing as lines the render takes."""
    from .timing import Syllable, TimedLine

    out = []
    for number, line in enumerate(hand):
        pieces = tuple(Syllable(text=str(piece["text"]),
                                start=float(piece["start"]),
                                end=max(float(piece["end"]),
                                        float(piece["start"]) + 0.05))
                       for piece in line.get("syllables", ()))
        if not pieces:
            continue
        out.append(TimedLine(index=number, text=str(line.get("text", "")),
                             crowd=False, syllables=pieces,
                             quality="syllable",
                             block=int(line.get("block", 0))))
    return out


def _colours(style: dict) -> dict:
    """The colours of a look, through the program's own video settings."""
    from types import SimpleNamespace

    from .video import colors_from_settings

    def hex_of(colour) -> str:
        return "#%02x%02x%02x" % tuple(int(c) for c in colour[:3])

    return colors_from_settings(SimpleNamespace(
        color_before=hex_of(style["before"]),
        color_vocal=hex_of(style["vocal"]),
        color_after=hex_of(style["after"]),
        color_crowd=hex_of(style["vocal"]),
        color_background=hex_of(style["background"])))


# -- the rounds ---------------------------------------------------------------------

def render_round(job: dict, queue, stop) -> dict:
    """One video made from a song and its hand timing, in its look."""
    from . import video
    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    style = payload["style"]
    target = queue.root / payload["video"]
    if target.exists() and target.stat().st_size > 0:
        return {"made": payload["video"], "kept": True}
    font = Path(__file__).resolve().parents[1] / "assets" / "fonts" / \
        str(style.get("font", ""))
    with fetched(queue.root, job["id"], [payload["song"]]) as (folder,), \
            tempfile.TemporaryDirectory(prefix="kt_jamvid_",
                                        ignore_cleanup_errors=True) as work:
        hand = json.loads((Path(folder) / "hand.json").read_text(
            encoding="utf-8"))
        original = next((f for f in sorted(Path(folder).glob("original.*"))
                         if f.suffix.lower() in (".mp3", ".wav", ".flac",
                                                 ".m4a", ".ogg", ".opus")),
                        Path(folder) / "original.mp3")
        made = Path(work) / "video.mp4"
        lines = timed_lines(hand)
        logo = _logo(Path(work), style, payload.get("title", "")) \
            if style.get("intro") else None
        try:
            video.render_video(
                lines, original, logo,
                payload.get("title", ""), made, width=int(style["width"]),
                height=int(style["height"]), fps=FPS,
                font_path=str(font) if font.is_file() else "",
                colors=_colours(style),
                # v1.0.93: a style without intro stays without (a video
                # without a logo has one now)
                intro=bool(style.get("intro")))
        except video.VideoError as exc:
            return {"failed": str(exc)[:300]}
        if stop():
            return {"cancelled": True}
        if style.get("moving", "none") != "none":
            made = _moving_background(made, Path(work), style)
        made = shrink(made, Path(work) / "small.mp4")
        shift = intro_shift(lines) if logo is not None else 0.0
        target.parent.mkdir(parents=True, exist_ok=True)
        spare = target.with_suffix(".part.mp4")
        shutil.copy2(made, spare)
        spare.replace(target)
        from . import video_learning

        if payload.get("own"):
            # B706: the owner's own song - his timing is per syllable, the
            # truth is per word
            truth = video_learning.jamendo_truth(
                queue, target.name, as_words(hand), shift,
                source="rendered_own")
        else:
            truth = video_learning.jamendo_truth(queue, target.name, hand,
                                                 shift)
        target.with_name(target.name + ".truth.json").write_text(
            json.dumps(truth, ensure_ascii=False), encoding="utf-8")
    return {"made": payload["video"], "shift": shift,
            "seconds": round(time.monotonic() - began, 1)}


def intro_shift(lines) -> float:
    """How much later the song starts in a video with an intro: what the
    render puts in front (the logo and title must be seen long enough)."""
    from . import video

    first = min((line.start for line in lines), default=0.0)
    padding = max(0.0, video.INTRO_MIN_S + video.LEAD_IN_S - first)
    return round(padding, 3) if padding > 0.05 else 0.0


def _logo(folder: Path, style: dict, title: str) -> Path:
    """A made-up channel logo for the intro: a coloured badge with a name
    of its own, the same for the same look."""
    from PIL import Image, ImageDraw, ImageFont

    name = f"Karaoke {style['id'][:4].upper()}"
    image = Image.new("RGBA", (600, 220), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((10, 10, 590, 210), radius=40,
                           fill=tuple(style["vocal"]) + (255,))
    try:
        font = ImageFont.truetype(str(Path(__file__).resolve().parents[1]
                                      / "assets" / "fonts" /
                                      "DejaVuSans-Bold.ttf"), 64)
    except OSError:
        font = ImageFont.load_default()
    draw.text((300, 110), name, fill=tuple(style["background"]) + (255,),
              font=font, anchor="mm")
    path = folder / "logo.png"
    image.save(path)
    return path


def _hex(colour) -> str:
    return "0x%02x%02x%02x" % tuple(int(c) for c in colour[:3])


def _moving_background(made: Path, folder: Path, style: dict) -> Path:
    """The plain background of a rendered video replaced by one that
    moves; the video as it was when ffmpeg cannot do it."""
    from . import ffmpeg, proc

    width, height = int(style["width"]), int(style["height"])
    if style.get("moving") == "gradient":
        source = (f"gradients=s={width}x{height}:r={FPS}:"
                  f"c0={_hex(style['background'])}:"
                  f"c1={_hex(style['background2'])}:speed=0.02")
    else:
        # B709: coarse noise that changes five times a second - still a
        # background that moves, but no longer 2 GB a video
        source = (f"color=c={_hex(style['background'])}:"
                  f"s={max(16, width // 8)}x{max(16, height // 8)}"
                  f":r={NOISE_FPS},noise=alls=30:allf=t,"
                  f"scale={width}x{height}:flags=neighbor,fps={FPS}")
    out = folder / "moving.mp4"
    result = proc.run(
        [ffmpeg._tool("ffmpeg"), "-v", "error", "-y", "-i", str(made),
         "-f", "lavfi", "-i", source, "-filter_complex",
         f"[0:v]colorkey={_hex(style['background'])}:0.12:0.05[fg];"
         "[1:v][fg]overlay=shortest=1[v]", "-map", "[v]", "-map", "0:a?",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
         "-c:a", "copy", str(out)], check=False, timeout=3600)
    if result.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        logger.warning(t("log_moving_background_failed"),
                       (result.stderr or "")[-300:])
        return made
    return out


def shrink(video: Path, out: Path) -> Path:
    """The video :data:`KEEP_WIDTH` wide (B709); the video itself when
    ffmpeg cannot."""
    from . import ffmpeg, proc

    result = proc.run(
        [ffmpeg._tool("ffmpeg"), "-v", "error", "-y", "-i", str(video),
         "-vf", f"scale={KEEP_WIDTH}:-2", "-c:v", "libx264", "-preset",
         "veryfast", "-crf", "18", "-c:a", "copy", str(out)],
        check=False, timeout=3600)
    if result.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        logger.warning(t("log_video_shrink_failed"),
                       (result.stderr or "")[-300:])
        return video
    return out


def shrink_big(videos: Path, report) -> int:
    """The videos made before v1.0.40 that are bigger than
    :data:`SHRINK_ABOVE_MB`, shrunk in their place, once. How many."""
    count = 0
    for video in sorted(Path(videos).glob("*.mp4")):
        if video.name.endswith(".part.mp4"):
            continue
        try:
            big = video.stat().st_size > SHRINK_ABOVE_MB * 1e6
        except OSError:
            continue
        if not big:
            continue
        report(0, t("video_experiment_shrinking").format(video=video.name))
        small = video.with_name(video.stem + ".small.part.mp4")
        made = shrink(video, small)
        if made == small:
            small.replace(video)
            count += 1
    return count


def as_words(hand: list[dict]) -> list[dict]:
    """A timing per syllable as one per word: a word begins at a piece
    that begins with a space (or the first of the line)."""
    out = []
    for line in hand:
        words: list[dict] = []
        for number, piece in enumerate(line.get("syllables") or ()):
            text = str(piece.get("text", ""))
            if number == 0 or text.startswith(" ") or not words:
                words.append(dict(piece, text=text))
            else:
                words[-1]["text"] += text
                words[-1]["end"] = piece.get("end", piece["start"])
        out.append(dict(line, syllables=words))
    return out


def own_songs(context, queue, report) -> list[dict]:
    """B706: the owner's projects with a hand timing as songs for E.1: per
    project its hand timing and original in ``kt_data/jamendo_video/own``
    (kept on this computer, never exported)."""
    from . import filesystem, pipeline
    from .front_to_back import _hand_lines, songs_with_hand_timing

    out = []
    for project in songs_with_hand_timing(context):
        other = pipeline.context_for_project(pipeline.read_only(context),
                                             project)
        hand = _hand_lines(other.paths.output_dir)
        original = filesystem.find_audio_file(other.paths.input_dir,
                                              pipeline.TRACK_ORIGINAL)
        if not hand or original is None:
            continue
        name = "own_" + re.sub(r"[^\w.-]+", "_", project)[:60]
        folder = data_dir(queue) / "own" / name
        try:
            folder.mkdir(parents=True, exist_ok=True)
            text = json.dumps(hand, ensure_ascii=False)
            kept = folder / "hand.json"
            if not kept.exists() or kept.read_text(encoding="utf-8") != text:
                kept.write_text(text, encoding="utf-8")
            copy = folder / ("original" + original.suffix.lower())
            if not copy.exists() or \
                    copy.stat().st_size != original.stat().st_size:
                shutil.copy2(original, copy)
        except OSError as exc:
            logger.warning(t("log_learning_video_failed"), name)
            logger.debug(str(exc))
            continue
        language = str(other.store.get_meta("language_choice") or "nl")
        out.append({"name": name, "language": language, "own": True,
                    "path": folder})
    report(0, t("video_experiment_own").format(count=len(out)))
    return out


# -- held against the hand timing --------------------------------------------------

def compare(read: dict, hand: list[dict]) -> dict:
    """How the word times the reader found lie against the hand times
    (:func:`modules.video_learning.compare_words`, v1.0.36)."""
    from . import video_learning

    return video_learning.compare_words(read, hand, detail=True)


# -- the experiment ------------------------------------------------------------------

def _store(queue) -> Path:
    return data_dir(queue) / "results.json"


def _load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def run(context, report, cancelled) -> str:
    """E.1 itself, through the work queue."""
    from . import __version__, jamendo_trial, test_panel, video_lyrics
    from . import video_trial, work_queue
    from .separation_trial import local_capabilities

    queue = work_queue.queue_for(context).ensure()
    try:
        songs = jamendo_trial.prepare(queue, report)
    except Exception as exc:  # noqa: BLE001 - no data, no experiment
        logger.exception(t("jamendo_trial_no_data"))
        return t("jamendo_trial_no_data") + f" ({str(exc)[:200]})"
    local = local_capabilities() & {"ffmpeg", "processor", "ocr"}
    from . import stem_trial

    if "ocr" not in local and not stem_trial._somebody_can(queue, "ocr"):
        return t("video_trial_no_reader")
    results = {} if test_panel.REMEASURE else _load(_store(queue))
    jam = jamendo_trial.data_dir(queue)
    videos = data_dir(queue) / "videos"
    shrink_big(videos, report)
    try:
        songs = list(songs) + own_songs(context, queue, report)
    except Exception:  # noqa: BLE001 - the dataset alone then
        logger.exception(t("log_learning_video_failed"), "own")
    jobs, plan = [], []
    styles: dict[str, dict] = {}
    for song in songs:
        style = style_for(song["name"])
        name = video_name(song["name"], style)
        styles[name] = dict(style, song=song["name"],
                            language=song.get("language", ""),
                            source="own" if song.get("own") else "jamendo")
        done = results.get(name) or {}
        if done and "failed" not in done and \
                done.get("measure") == video_lyrics.MEASURE_VERSION:
            continue
        relative = Path("..").joinpath(
            (videos / name).relative_to(queue.root.parent)).as_posix()
        song_path = Path(song["path"]) if song.get("path") \
            else jam / song["folder"]
        song_rel = Path("..").joinpath(
            song_path.relative_to(queue.root.parent)).as_posix()
        render_id = work_queue.job_id(f"jamvid|render|{name}")
        after = []
        if not (videos / name).exists():
            jobs.append({"id": render_id, "kind": RENDER_KIND,
                         "class": "jvx:render",
                         "needs": ["ffmpeg", "processor"],
                         "label": t("video_experiment_make").format(
                             song=song["name"]),
                         "payload": {"song": song_rel, "video": relative,
                                     "style": style, "own": bool(
                                         song.get("own")),
                                     "title": song["name"]}})
            plan.append("jvx:render")
            after = [render_id]
        jobs.append({"id": work_queue.job_id(
            f"jamvid|read|{name}|m{video_lyrics.MEASURE_VERSION}"),
                     "kind": video_trial.JOB_KIND, "class": "jvx:read",
                     "needs": ["ffmpeg", "ocr"], "after": after,
                     "label": t("video_experiment_read").format(
                         song=song["name"]),
                     "payload": {"video": relative, "name": name}})
        plan.append("jvx:read")
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    steps = test_panel.Steps(report, CODE, len(jobs), plan=plan,
                             forecast=work_queue.forecaster(queue, version))
    store = _store(queue)

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        result = dict(answer.get("result") or {})
        steps.tick(kind=job.get("class"))
        report(0, f"{job.get('label', '')}  ({answer.get('worker', '')})")
        if job.get("kind") != video_trial.JOB_KIND:
            return
        name = job["payload"]["name"]
        style = styles.get(name, {})
        entry = {"style": style, "worker": answer.get("worker", ""),
                 "measure": video_lyrics.MEASURE_VERSION}
        if "read" in result:
            read = video_lyrics.VideoLyrics.from_dict(result["read"])
            # v1.0.36: the truth beside the video - the hand timing moved
            # by its intro, if it has one.
            beside = videos / (name + ".truth.json")
            hand_file = (data_dir(queue) / "own" / style.get("song", "")
                         if style.get("source") == "own"
                         else jam / "songs" / style.get("song", "")) \
                / "hand.json"
            try:
                if beside.exists():
                    hand = json.loads(beside.read_text(
                        encoding="utf-8")).get("lines") or []
                else:
                    hand = json.loads(hand_file.read_text(encoding="utf-8"))
                    if style.get("source") == "own":
                        hand = as_words(hand)
            except (OSError, ValueError):
                hand = []
            entry.update(kind=read.kind, **compare(result["read"], hand))
        else:
            entry["failed"] = str(result.get("failed", "-"))[:300]
        results[name] = entry
        try:
            store.parent.mkdir(parents=True, exist_ok=True)
            store.write_text(json.dumps(results, ensure_ascii=False),
                             encoding="utf-8")
        except OSError:
            pass

    handlers = {RENDER_KIND: render_round,
                video_trial.JOB_KIND: video_trial.run_round}
    if jobs:
        work_queue.run_jobs(queue, jobs, version, handlers, on_answer,
                            cancelled,
                            local_accept=work_queue.accept_for(local,
                                                               handlers),
                            can=sorted(local), test=CODE,
                            useful=_useful)
    return report_text(results)


def _useful(answer: dict) -> bool:
    """A made video, or a video read with lines in it (B712)."""
    result = answer.get("result") or {}
    if result.get("made"):
        return True
    return bool(((result.get("read") or {}).get("lines")))


def _mean(values) -> str:
    values = [v for v in values if v is not None]
    return f"{statistics.mean(values):.3f}" if values else "-"


def _share(values) -> str:
    values = [v for v in values if v is not None]
    return f"{100 * statistics.mean(values):.0f}%" if values else "-"


def report_text(results: dict) -> str:
    """Per video one row; then per font and per kind of background."""
    rows = ["## " + t("video_experiment_title"), "",
            t("video_experiment_intro").format(count=len(results)), "",
            t("video_experiment_cols"), "| --- |" + " ---: |" * 6 + " --- |"]
    done = []
    for name in sorted(results):
        entry = results[name]
        style = entry.get("style", {})
        if "failed" in entry:
            rows.append(f"| {name[:40]} | - | - | - | - | - | - | "
                        f"{entry['failed'][:60]} |")
            continue
        done.append(entry)
        rows.append(
            f"| {name[:40]} | {entry.get('lines_found', 0)}/"
            f"{entry.get('hand_lines', 0)} | {entry.get('words_paired', 0)}/"
            f"{entry.get('hand_words', 0)} | "
            f"{entry.get('median_error') if entry.get('median_error') is not None else '-'} | "
            f"{_share([entry.get('on_time')])} | {style.get('font', '-')} | "
            f"{style.get('width', '-')}x{style.get('height', '-')} | "
            f"{entry.get('kind', '-')} |")
    rows += ["", "### " + t("video_experiment_by_font"), "",
             t("video_experiment_group_cols"), "| --- | ---: | ---: | ---: |"]
    groups: dict[str, list] = {}
    for entry in done:
        groups.setdefault(entry.get("style", {}).get("font", "-"),
                          []).append(entry)
    for font, entries in sorted(groups.items()):
        rows.append(f"| {font} | {len(entries)} | "
                    f"{_mean(e.get('median_error') for e in entries)} | "
                    f"{_share(e.get('on_time') for e in entries)} |")
    rows += ["", "### " + t("video_experiment_by_background"), "",
             t("video_experiment_group_cols"), "| --- | ---: | ---: | ---: |"]
    light = [e for e in done
             if _luminance(e.get("style", {}).get("background", (0, 0, 0)))
             >= 0.5]
    dark = [e for e in done if e not in light]
    for label, entries in ((t("video_experiment_light"), light),
                           (t("video_experiment_dark"), dark)):
        rows.append(f"| {label} | {len(entries)} | "
                    f"{_mean(e.get('median_error') for e in entries)} | "
                    f"{_share(e.get('on_time') for e in entries)} |")
    rows += _groups_text(done)
    # v1.0.45: where the colour leaves a word, against the hand timing
    rows += ["", t("video_experiment_ends").format(
        share=_share(e.get("ends_on_time") for e in done),
        median=_mean(e.get("median_end_error") for e in done))]
    rows += ["", t("video_experiment_legend")]
    return "\n".join(rows)


def _groups_text(done: list[dict]) -> list[str]:
    """v1.0.40: the line starts on time and the lines read too often, per
    source (the dataset or the owner's songs), moving background, intro,
    language and letter type - where the reader still goes wrong."""
    out = ["", "### " + t("video_experiment_groups"), "",
           t("video_experiment_groups_cols"),
           "| --- | --- | ---: | ---: | ---: | ---: |"]
    ways = (("source", lambda e: e.get("style", {}).get("source",
                                                         "jamendo")),
            ("moving", lambda e: e.get("style", {}).get("moving", "none")),
            ("intro", lambda e: t("video_learning_yes")
             if e.get("style", {}).get("intro") else "-"),
            ("language", lambda e: e.get("style", {}).get("language", "?")),
            ("font", lambda e: e.get("style", {}).get("font", "-")))
    for label, key in ways:
        groups: dict[str, list] = {}
        for entry in done:
            groups.setdefault(str(key(entry)), []).append(entry)
        for value, entries in sorted(groups.items()):
            starts = [e.get("starts_on_time") for e in entries]
            copies = [e.get("copies", 0) / max(1, e.get("hand_lines", 1))
                      for e in entries]
            found = [e.get("lines_found", 0) / max(1, e.get("hand_lines", 1))
                     for e in entries]
            out.append(f"| {t('video_experiment_group_' + label)} | {value} | "
                       f"{len(entries)} | {_share(starts)} | "
                       f"{_share(found)} | {_mean(copies)} |")
    return out

