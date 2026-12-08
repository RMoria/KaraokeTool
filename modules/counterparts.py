"""1.5.27: the owner's songs held against their counterparts (v1.0.93).

Most of the owner's songs are new words on a known song (Lied_Q is
sung on "Jailhouse Rock"); the project keeps that song's artist and title
for the credits. Where a karaoke CD (or a KaraFun video) of that very
song is in the collection, it is a counterpart: the same melody, its
lines timed by hand by the maker. The owner timed his own lines by hand
too, on his karaoke version - so the two hand timings can be laid side
by side, and the program's own timing held against both.

The owner (26 October): the counterparts come first - their discs are
the first to be made right (:func:`first_discs`, used by C.3's last pass)
and this test finishes a disc that was only read at once, with the glyph
table as it is now. Then the karaoke of the project is laid on the
disc's music (chroma, dynamic time warping - two recordings of one song,
not one recording) and every line start of the hand timing and of the
program's timing is held against the nearest line start of the disc.
"""
from __future__ import annotations

import json
import logging
import re
import statistics
from pathlib import Path
from typing import Sequence

import numpy as np

from .translations import t

logger = logging.getLogger(__name__)

CODE = "1.5.27"
RATE = 11025
HOP = 512
RESULTS_FILE = "counterparts.json"


# ---------------------------------------------------------------------------
# Which songs have a counterpart
# ---------------------------------------------------------------------------

def _plain(text: str) -> str:
    text = re.sub(r"\([^)]*\)|\[[^\]]*\]", "", str(text).lower())
    text = text.replace("&", " and ").replace("’", "'")
    text = re.sub(r",\s*the\b|^the\s+|\bthe\s*$", "", text.strip())
    return re.sub(r"[^a-z0-9]", "", text)


def same_title(a: str, b: str) -> bool:
    a, b = _plain(a), _plain(b)
    if len(a) < 4 or len(b) < 4:
        return False
    if a == b:
        return True
    short, long = sorted((a, b), key=len)
    return len(short) >= 6 and short in long and len(short) / len(long) >= 0.5


def same_artist(a: str, b: str) -> bool:
    from rapidfuzz import fuzz

    a, b = _plain(a), _plain(b)
    if not a or not b:
        return False
    return a in b or b in a or fuzz.ratio(a, b) >= 70


def matches(artist: str, title: str, name: str) -> bool:
    """Does the file name ``Artist - Title`` (either way round, as some
    discs are named) stand for this song?"""
    stem = Path(name).stem
    if " - " not in stem:
        return False
    first, second = stem.split(" - ", 1)
    for their_artist, their_title in ((first, second), (second, first)):
        flipped = re.sub(r"^(.+?),\s*(.+)$", r"\2 \1", their_artist)
        if same_title(title, their_title) and (
                same_artist(artist, their_artist)
                or same_artist(artist, flipped)):
            return True
    return False


def disc_folders(videos_folder: Path) -> list[Path]:
    from . import cdg_done, cdg_truth

    discs = Path(videos_folder) / cdg_truth.CD_FOLDER
    return [discs, cdg_done.read_folder(discs)]


def karafun_folders(videos_folder: Path) -> list[Path]:
    from . import karafun_check

    return [Path(videos_folder) / "karafun",
            karafun_check.read_folder(videos_folder)]


#: In the config folder: counterparts the names do not show, by hand -
#: ``{"Lied_L": ["DJ Jazzy Jeff & The Fresh Prince - The Fresh
#: Prince of Bel Air.mp4"]}`` (the project's song is called otherwise).
LINKS_FILE = "counterparts.json"


def links(config_dir: Path) -> dict[str, list[str]]:
    """The owner's links (his file, a setting); v1.0.219: as they are
    read, also the songs' links in the register (table ``link``)."""
    try:
        found = json.loads((Path(config_dir) / LINKS_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    out = {str(k): [str(v) for v in values] for k, values in
           found.items() if isinstance(values, list)} \
        if isinstance(found, dict) else {}
    tie(out)
    return out


def tie(found: dict[str, list[str]]) -> int:
    """v1.0.219: the links of the owner's file as the register's links of
    kind ``counterpart`` (what is no longer in the file goes); how many."""
    from . import library, song_store

    db = song_store.connect()
    if db is None:
        return 0
    rows = []
    for project, videos in found.items():
        for video in videos:
            artist, title = library.names_of(str(video))
            rows.append((library.key_of(artist, title), "counterpart",
                         str(project), str(video)))
    with db:
        db.execute("DELETE FROM link WHERE kind='counterpart'")
        db.executemany("INSERT OR REPLACE INTO link (song_key, kind, "
                       "target, note) VALUES (?,?,?,?)", rows)
    return len(rows)


def find(context, videos_folder: Path) -> list[dict]:
    """Every project whose song has a disc or a KaraFun video:
    ``{"project", "artist", "title", "discs": [...], "karafun": [...]}``."""
    from . import karafun_check, pipeline
    from .test_panel import _projects

    discs = [p for folder in disc_folders(videos_folder)
             if folder.is_dir() for p in sorted(folder.glob("*.cdg"))]
    karafun = [p for folder in karafun_folders(videos_folder)
               if folder.is_dir() for p in sorted(folder.iterdir())
               if p.suffix.lower() in (".mp4",)
               + karafun_check.SOUND_SUFFIXES]
    by_hand = links(context.paths.config_dir)
    out = []
    for song in _projects(context):
        try:
            project = pipeline.context_for_project(
                pipeline.read_only(context), song)
            artist, title = pipeline.song_names(project)
        except Exception:  # noqa: BLE001 - one project
            continue
        if not title:
            continue
        named = set(by_hand.get(song, ()))
        found = {"project": song, "artist": artist, "title": title,
                 "discs": [d for d in discs if d.name in named
                           or matches(artist, title, d.name)],
                 "karafun": [k for k in karafun if k.name in named
                             or matches(artist, title, k.name)]}
        if found["discs"] or found["karafun"]:
            out.append(found)
    return out


def first_discs(context) -> set[str]:
    """The disc names that are a counterpart: first in C.3's last pass."""
    from . import video_trial

    try:
        return {disc.name for item in find(
            context, video_trial.videos_folder(context))
            for disc in item["discs"]}
    except Exception:  # noqa: BLE001 - an order, never the test
        logger.exception(t("log_counterparts_failed"))
        return set()


# ---------------------------------------------------------------------------
# Two recordings of one song laid on each other
# ---------------------------------------------------------------------------

def _chroma(path: Path) -> np.ndarray:
    import librosa

    sound, _rate = librosa.load(str(path), sr=RATE, mono=True)
    return librosa.feature.chroma_cqt(y=sound, sr=RATE,
                                      hop_length=HOP) + 1e-6


def time_map(one: Path, other: Path) -> tuple[np.ndarray, np.ndarray]:
    """Moments of ``one`` and the moments of ``other`` they fall on (a
    warping path, two recordings of the same song)."""
    import librosa

    _cost, path = librosa.sequence.dtw(X=_chroma(one), Y=_chroma(other),
                                       metric="cosine")
    path = path[::-1]
    return path[:, 0] * HOP / RATE, path[:, 1] * HOP / RATE


def line_errors(starts: Sequence[float], theirs: Sequence[float],
                ours: np.ndarray, mapped: np.ndarray) -> list[float]:
    """Every start of ``starts`` (on our clock) to the nearest of
    ``theirs`` (on their clock)."""
    if not starts or not theirs:
        return []
    moved = np.interp(starts, ours, mapped)
    return [float(min(abs(m - x) for x in theirs)) for m in moved]


def signed_errors(starts: Sequence[float], theirs: Sequence[float],
                  ours: np.ndarray, mapped: np.ndarray) -> list[float]:
    """v1.0.99: like :func:`line_errors`, with the sign: positive when
    our start comes after the disc's."""
    if not starts or not theirs:
        return []
    moved = np.interp(starts, ours, mapped)
    out = []
    for m in moved:
        nearest = min(theirs, key=lambda x: abs(m - x))
        out.append(float(m - nearest))
    return out


#: v1.0.99: a lead of the disc larger than this is not taken off.
MAX_LEAD_S = 1.0


def disc_lead(signed: Sequence[float]) -> float | None:
    """How far the disc colours ahead of our (program's) starts: the
    median of the signed errors, ``None`` when it is not plausible."""
    near = [e for e in signed if abs(e) <= MAX_LEAD_S]
    if len(near) < 5:
        return None
    return round(float(statistics.median(near)), 3)


def summary(errors: Sequence[float]) -> dict:
    if not errors:
        return {"count": 0}
    return {"count": len(errors),
            "within_03": round(100.0 * sum(e <= 0.3 for e in errors)
                               / len(errors), 1),
            "within_05": round(100.0 * sum(e <= 0.5 for e in errors)
                               / len(errors), 1),
            "median": round(statistics.median(errors), 3)}


def _line_starts(path: Path) -> list[float]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    lines = data.get("lines") if isinstance(data, dict) else data
    out = []
    for line in lines or ():
        pieces = line.get("syllables") or []
        if pieces and not line.get("disabled") and not line.get("bg"):
            out.append(float(pieces[0]["start"]))
    return out


# ---------------------------------------------------------------------------
# A disc made right first
# ---------------------------------------------------------------------------

def disc_state(disc: Path) -> dict:
    """What was kept of a disc: its numbers and its line starts."""
    from . import cdg_text

    # a disc read completely lies in karaokecd_read with its reading
    # (modules.cdg_done; v1.0.219: in the register, under that place)
    kept = cdg_text.load(disc.parent, disc) or \
        cdg_text.raw(disc.parent, disc) or {}
    song = kept.get("song") or {}
    numbers = kept.get("compare") or {}
    starts = [float(line["words"][0]["start"])
              for line in song.get("lines") or [] if line.get("words")]
    return {"numbers": numbers, "starts": starts, "kept": bool(kept)}


def read_now(disc: Path) -> dict | None:
    """v1.0.97: one disc read here and kept as read (as a C.3 round
    would); ``None`` when it has no line."""
    from . import cdg, cdg_survey

    try:
        song = cdg.read_song(disc)
    except cdg.CdgError:
        return None
    if not song.get("lines") or not song.get("reader"):
        return None
    cdg_survey.keep_reading(disc.parent, disc, song)
    return song


def finish_now(disc: Path) -> bool:
    """A disc only read so far finished here at once, with the glyph table
    as it is now (the owner: the counterparts first)."""
    from . import cdg_glyphs, cdg_survey, cdg_text, cdg_truth, lyrics_fetch

    kept = cdg_text.load(disc.parent, disc)
    if not kept or not (kept.get("song") or {}).get("lines"):
        # v1.0.97: a disc never read, or read to no line at all (Escape:
        # the reader before the redraw reader), is read here at once
        song = read_now(disc)
        if not song:
            return False
        kept = {"song": song, "reader_version": song.get("reader") or ""}
    table = cdg_glyphs.Table.load(cdg_glyphs.table_path(
        cdg_text.folder_of(disc.parent)))
    try:
        reference = lyrics_fetch.fetch_reference(*cdg_truth.search_names(
            disc))
    except Exception:  # noqa: BLE001 - finished without the lyrics then
        reference = None
    cdg_survey.finish(disc.parent, disc, kept["song"], table, reference,
                      kept.get("reader_version") or "", search=True)
    return True


# ---------------------------------------------------------------------------
# The test
# ---------------------------------------------------------------------------

def disc_words(disc: Path) -> list[dict]:
    """The lines of a kept disc reading as ``{"text", "start", "end",
    "words": [{"text", "start", "end"}]}`` (its own clock)."""
    from . import cdg_text

    kept = cdg_text.load(disc.parent, disc) or \
        cdg_text.raw(disc.parent, disc) or {}
    out = []
    for line in (kept.get("song") or {}).get("lines") or []:
        words = [{"text": str(w["text"]), "start": float(w["start"]),
                  "end": float(w["end"])}
                 for w in line.get("words") or [] if w.get("text")]
        if words and not line.get("disabled") and not line.get("bg"):
            out.append({"text": " ".join(w["text"] for w in words),
                        "start": words[0]["start"], "end": words[-1]["end"],
                        "words": words})
    return out


def adopt_timing(project_dir: Path, disc: Path, ours: np.ndarray,
                 theirs: np.ndarray, lead: float, name: str = "") -> dict:
    """v1.0.104 (the owner, 30 October: existing projects are not simply
    changed): the word timing of a counterpart at 100 %, its lead taken
    off, laid on the clock of the project's karaoke, as the project's
    timing of the original - only for a project WITHOUT hand timing; what
    was there is kept (the history copy), and the project says it came
    from the counterpart. Returns what was done."""
    from . import history, pipeline

    settings = Path(project_dir) / "settings"
    if (settings / "timing.json").exists():
        return {"adopted": False, "why": "hand_timing"}
    lines = disc_words(disc)
    if not lines:
        return {"adopted": False, "why": "no_words"}

    def onto(moment: float) -> float:
        return round(float(np.interp(moment + lead, theirs, ours)), 3)

    out = []
    for number, line in enumerate(lines, 1):
        out.append({"line_no": number, "text": line["text"],
                    "start": onto(line["start"]), "end": onto(line["end"]),
                    "by_hand": False,
                    "words": [{"text": w["text"], "start": onto(w["start"]),
                               "end": onto(w["end"])}
                              for w in line["words"]]})
    target = settings / pipeline.ORIGINAL_TIMING
    target.parent.mkdir(parents=True, exist_ok=True)
    kept = history.keep_a_copy(target)
    spare = target.with_name(target.name + ".tmp")
    spare.write_text(json.dumps({
        "version": "counterpart", "clock": "karaoke",
        "source": name or disc.name, "lead": lead, "lines": out},
        ensure_ascii=False, indent=1), encoding="utf-8")
    spare.replace(target)
    return {"adopted": True, "lines": len(out), "kept_old": bool(kept)}


def measure(project_dir: Path, karaoke: Path, disc: Path,
            music: Path, adopt=None) -> dict:
    """The hand timing and the program's of one project against one
    counterpart's line starts."""
    state = disc_state(disc)
    row = {"disc": disc.name, "numbers": {
        k: state["numbers"].get(k) for k in (
            "complete", "exact_share", "done_share", "unknown_glyphs",
            "status")}}
    if not state["starts"]:
        row["why"] = t("counterparts_no_lines")
        return row
    ours, theirs = time_map(karaoke, music)
    settings = project_dir / "settings"
    row["hand"] = summary(line_errors(
        _line_starts(settings / "timing.json"), state["starts"], ours,
        theirs))
    row["auto"] = summary(line_errors(
        _line_starts(settings / "timing_auto.json"), state["starts"], ours,
        theirs))
    # v1.0.99 (the owner: a disc colours a little early, think of it
    # where it is the yardstick): the disc's lead, measured against the
    # program (which follows the voice), taken off
    lead = disc_lead(signed_errors(_line_starts(
        settings / "timing_auto.json"), state["starts"], ours, theirs))
    if lead is not None:
        sung = [start + lead for start in state["starts"]]
        row["lead"] = lead
        row["hand_sung"] = summary(line_errors(
            _line_starts(settings / "timing.json"), sung, ours, theirs))
        row["auto_sung"] = summary(line_errors(
            _line_starts(settings / "timing_auto.json"), sung, ours,
            theirs))
        # v1.0.104: a counterpart at 100 % gives a project without hand
        # timing its word timing (the old one is kept)
        if adopt is not None and state["numbers"].get("complete") == "yes":
            row["adopted"] = adopt(ours, theirs, lead)
    return row


def run(context, report, cancelled) -> str:
    from . import filesystem, karafun_check, pipeline, video_trial
    from . import work_queue

    folder = video_trial.videos_folder(context)
    found = find(context, folder)
    if not found:
        return t("counterparts_none")
    rows = []
    for number, item in enumerate(found):
        if cancelled():
            break
        report(int(100 * number / len(found)), t(
            "counterparts_at").format(song=item["project"]))
        project = pipeline.context_for_project(pipeline.read_only(context),
                                               item["project"])
        karaoke = filesystem.find_audio_file(project.paths.input_dir,
                                             pipeline.TRACK_KARAOKE)
        for disc in item["discs"]:
            state = disc_state(disc)
            # v1.0.97: also a disc without lines (never read, or read to
            # nothing) - it is read here first
            if (disc.suffix.lower() == ".cdg" and not state["starts"]) or (
                    state["kept"] and
                    state["numbers"].get("complete") != "yes"):
                try:
                    finish_now(disc)
                except Exception:  # noqa: BLE001 - one disc
                    logger.exception(t("log_counterparts_failed"))
            music = next((disc.with_suffix(s) for s in
                          karafun_check.SOUND_SUFFIXES + (".wav",)
                          if disc.with_suffix(s).exists()), None)
            row = {"project": item["project"], "song":
                   f"{item['artist']} - {item['title']}"}
            if karaoke is None or music is None:
                row.update(disc=disc.name, why=t("counterparts_no_audio"))
            else:
                try:
                    row.update(measure(
                        project.paths.output_dir, karaoke, disc, music,
                        adopt=lambda o, th, lead, p=project, d=disc:
                        adopt_timing(p.paths.output_dir, d, o, th, lead)))
                except Exception as exc:  # noqa: BLE001 - one disc
                    logger.exception(t("log_counterparts_failed"))
                    row.update(disc=disc.name,
                               why=f"{type(exc).__name__}: {exc}"[:200])
            rows.append(row)
        for video in item["karafun"]:
            rows.append({"project": item["project"], "song":
                         f"{item['artist']} - {item['title']}",
                         "disc": video.name,
                         "why": t("counterparts_karafun_later")})
    try:
        store = work_queue.data_root(work_queue.queue_for(context))
        store.mkdir(parents=True, exist_ok=True)
        (store / RESULTS_FILE).write_text(json.dumps(rows, indent=1),
                                          encoding="utf-8")
    except OSError:
        pass
    return report_text(rows)


def _cell(found: dict | None) -> str:
    if not found or not found.get("count"):
        return "-"
    return (f"{found['within_03']:.0f}% / {found['within_05']:.0f}% "
            f"({found['count']}, {found['median']:.2f} s)")


def report_text(rows: Sequence[dict]) -> str:
    out = ["## " + t("counterparts_title"), "", t("counterparts_intro"), "",
           t("counterparts_cols"),
           "| --- | --- | --- | --- | --- | ---: | --- | --- | --- |"]
    open_discs = []
    for row in rows:
        numbers = row.get("numbers") or {}
        read = ("100%" if numbers.get("complete") == "yes" else
                f"{numbers.get('done_share') or 0}%"
                f" ({numbers.get('unknown_glyphs') or 0} ?)")
        if numbers and numbers.get("complete") != "yes":
            open_discs.append(row.get("disc", ""))
        out.append(f"| {row['project']} | {row.get('disc', '')} | {read} "
                   f"| {_cell(row.get('hand'))} | {_cell(row.get('auto'))} "
                   f"| {row.get('lead', '-')} "
                   f"| {_cell(row.get('hand_sung'))} "
                   f"| {_cell(row.get('auto_sung'))} "
                   f"| {row.get('why', '')} |")
    if open_discs:
        out += ["", t("counterparts_open").format(
            discs=", ".join(sorted(set(open_discs))))]
    # v1.0.104: which projects got the timing of their counterpart
    adopted = sorted({row["project"] for row in rows
                      if (row.get("adopted") or {}).get("adopted")})
    if adopted:
        out += ["", t("counterparts_adopted").format(
            projects=", ".join(adopted))]
    out += ["", t("counterparts_legend")]
    return "\n".join(out)
