"""1.5.24 - the words of the projects laid anew inside their lines
(v1.0.59, B779).

The owner times the LINES of his songs by hand; the words in them were
laid by the program of the day and scaled along when a line moved. Since
then the program lays words with two aligners (B758: 79% -> 87% of the
words within 0.3 s in 1.5.16). Whether that holds inside lines that stay
exactly where the owner put them is measured in 1.5.16 itself (every
round lays the words of the hand's lines anew, see
:func:`modules.jamendo_trial.hand_line_words`). When the newest 1.5.16
says the new words are better there, this action gives every project
with a hand timing the new words:

* the line starts and ends stay exactly as they are (checked per line;
  a line that would move keeps its old words);
* the new timing is kept beside the old one as
  ``settings/timing_words_<date>.json`` - ``timing.json`` is not touched;
* a new video is made with it, numbered after the highest that is there
  (``Name_4.mp4`` next to ``Name_3.mp4``), the others stay.
"""
from __future__ import annotations

import datetime
import json
import logging
import statistics
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "1.5.24"
#: The new words are used when they beat the old ones in 1.5.16 by at
#: least this many points.
LEAST_GAIN = 0.5


def gate(context) -> dict | None:
    """What the newest 1.5.16 says about words inside the hand's lines."""
    from . import jamendo_trial, work_queue

    queue = work_queue.queue_for(context)
    try:
        results = json.loads((jamendo_trial.data_dir(queue)
                              / "results.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return jamendo_trial.hand_line_totals(results)


def bounds_kept(old, new) -> bool:
    return all(abs(float(a.start) - float(b.start)) < 0.001
               and abs(float(a.end) - float(b.end)) < 0.001
               for a, b in zip(old, new)) and len(old) == len(new)


def retime(project) -> tuple[list, list, dict]:
    """``(old lines, new lines, figures)`` of one project."""
    from . import pipeline

    old = list(pipeline.load_timing_reanchored(project))
    laid = pipeline.words_within_lines(project, tuple(old))
    new = []
    kept = 0
    for before, after in zip(old, laid):
        if abs(float(before.start) - float(after.start)) >= 0.001 or \
                abs(float(before.end) - float(after.end)) >= 0.001 or \
                len(before.syllables) != len(after.syllables):
            new.append(before)
            kept += 1
        else:
            new.append(after)
    shifts = [abs(float(a.start) - float(b.start))
              for x, y in zip(old, new)
              for a, b in zip(x.syllables, y.syllables)]
    moved = [s for s in shifts if s > 0.02]
    return old, new, {
        "lines": len(old), "kept_old": kept, "pieces": len(shifts),
        "moved": len(moved),
        "median_shift": round(statistics.median(moved), 3) if moved else 0.0}


def next_number_target(project) -> Path:
    """The video after the highest number there is (B779)."""
    from . import pipeline

    base = pipeline.video_target(project)
    there = pipeline.existing_videos(project, like=base)
    number = max([pipeline.video_version(path) for path in there] + [0]) + 1
    if number <= 1:
        return base
    return base.with_name(f"{base.stem}_{number}{base.suffix}")


def make_video(project, lines) -> Path:
    from . import pipeline, shared_work, video

    project, _timed, audio, logo, title, options = \
        pipeline.video_render_inputs(project, sync=False)
    target = next_number_target(project)
    try:
        shared_work.render(lines, audio, logo, title, target, **options)
    except video.VideoError as exc:
        raise pipeline.PipelineError(str(exc)) from exc
    return target


def run(context, report, cancelled) -> str:
    from . import __version__, pipeline
    from . import timing as timing_module
    from .front_to_back import songs_with_hand_timing

    found = gate(context)
    if not found or found.get("scaled") is None:
        return t("retime_no_measure")
    gain = (found["retimed"] or 0.0) - (found["scaled"] or 0.0)
    head = t("retime_gate").format(**found, gain=gain)
    if gain < LEAST_GAIN:
        return "\n".join(["## " + t("retime_title"), "", head, "",
                          t("retime_not_better")])
    songs = songs_with_hand_timing(context)
    rows = []
    stamp = datetime.date.today().isoformat()
    for number, song in enumerate(songs):
        if cancelled():
            break
        report(int(100 * number / max(1, len(songs))), song)
        row = {"song": song}
        try:
            project = pipeline.context_for_project(context, song)
            old, new, figures = retime(project)
            row.update(figures)
            if not figures["moved"]:
                row["why"] = t("retime_nothing_moved")
            elif not bounds_kept(old, new):
                row["why"] = t("retime_bounds_moved")
            else:
                path = project.paths.output_dir / "settings" / \
                    f"timing_words_{stamp}.json"
                timing_module.save_timing(
                    new, path, offset=pipeline.current_offset(project),
                    project=song, version=__version__)
                row["timing"] = path.name
                row["video"] = make_video(project, new).name
        except Exception as exc:  # noqa: BLE001 - one project
            logger.exception(t("log_retime_failed"), song)
            row["why"] = f"{type(exc).__name__}: {exc}"[:200]
        rows.append(row)
    return report_text(head, rows)


def report_text(head: str, rows) -> str:
    out = ["## " + t("retime_title"), "", head, "", t("retime_cols"),
           "| --- | ---: | ---: | ---: | --- |"]
    for row in rows:
        out.append(f"| {row['song']} | {row.get('moved', '-')}"
                   f"/{row.get('pieces', '-')} "
                   f"| {row.get('median_shift', '-')} "
                   f"| {row.get('kept_old', '-')} "
                   f"| {row.get('video') or row.get('why', '')} |")
    out += ["", t("retime_legend")]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# v1.0.60 (B787): the new words taken over in a project
# ---------------------------------------------------------------------------

PREFIX = "timing_words_"
BEFORE = "timing_before_words_"


def newest_words(project) -> Path | None:
    """The newest ``timing_words_<date>.json`` of a project, or ``None``."""
    folder = project.paths.output_dir / "settings"
    found = sorted(folder.glob(PREFIX + "*.json"))
    return found[-1] if found else None


def adopt(project) -> Path | None:
    """Take the newest new words over as the project's timing: the
    current ``timing.json`` is kept as ``timing_before_words_<date>.json``
    first (never overwritten), then the new timing takes its place.
    Returns the kept copy, ``None`` when there were no new words."""
    import shutil

    source = newest_words(project)
    if source is None:
        return None
    timing = project.paths.timing_file
    stamp = source.stem[len(PREFIX):]
    kept = timing.with_name(f"{BEFORE}{stamp}.json")
    number = 2
    while kept.exists():
        kept = timing.with_name(f"{BEFORE}{stamp}_{number}.json")
        number += 1
    if timing.exists():
        shutil.copy2(timing, kept)
    shutil.copy2(source, timing)
    logger.info(t("log_words_adopted"), source.name, kept.name)
    return kept
