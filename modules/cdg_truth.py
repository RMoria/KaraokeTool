"""C.1: karaoke CDs as the truth for the program (v1.0.66).

A CD+G disc track is a word timing made by hand (:mod:`modules.cdg`), on
the disc's own backing track. Where the owner also has the original of
the song (``originelen`` in the videos folder, as for E.7), the program
makes the karaoke of that original the normal way - on the helpers, in a
scratch folder, no project is made - and its line and word starts are
held against the disc's.

The disc's times are on the backing track and the program's on the
original, so the disc is first laid on the original: the words Whisper
heard in the original and the words read on the disc are paired by
their text, the straight line most pairs lie on gives tempo and shift,
and near every moment the pairs around it correct that line a little
(a band that drifts). Karaoke videos of the same song are laid on the
original the same way (E.7) and measured against the same truth.

What was read of a disc is kept in the work folder (``cdg``) and stays
on this computer.
"""
from __future__ import annotations

import json
import re
import logging
import statistics
from pathlib import Path
from types import SimpleNamespace
from typing import Sequence

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.1"
#: The folder in the videos folder with the CD+G files.
CD_FOLDER = "karaokecd"
#: A word this far from the program's still counts as on time (as E.7).
ON_TIME_S = 0.3
#: The local correction of the map: pairs within this reach of a moment,
#: at least this many of them.
LOCAL_REACH_S = 20.0
LOCAL_LEAST = 4
#: A pair further than this from the straight line is not used locally.
LOCAL_TOLERANCE_S = 1.5


# ---------------------------------------------------------------------------
# The songs
# ---------------------------------------------------------------------------

def cd_files(folder: Path) -> list[Path]:
    place = Path(folder) / CD_FOLDER
    # v1.0.217 (the owner: no scan at the start of a test): the discs the
    # library knows there; listed only while it has none
    from . import library

    known = library.paths_under(place, ("cdg",))
    if known is not None:
        return [path for path in known if path.parent == place]
    if not place.is_dir():
        return []
    return sorted(p for p in place.iterdir()
                  if p.is_file() and p.suffix.lower() == ".cdg")


def disc_names(path: Path) -> tuple[str, str]:
    """``"SF278-16 - Artist - Title.cdg"`` -> ``("Artist", "Title")``."""
    parts = [part.strip() for part in Path(path).stem.split(" - ")]
    if len(parts) >= 3:
        return parts[1], " - ".join(parts[2:])
    if len(parts) == 2:
        return parts[0], parts[1]
    return "", Path(path).stem


#: v1.0.70: what a disc adds to a name that is no part of the song's
#: name on a lyrics site: the version (remix, clean...), the duet, the
#: event. In the intro the full name stays, as on the disc.
_VERSION_TAGS = re.compile(
    r"\s*[\(\[][^\)\]]*\b(?:remix|mix|radio edit|edit|clean|explicit|"
    r"duet|trio|eng & span|span & fr|eurovision[^\)\]]*|olympics[^\)\]]*|"
    r"world cup[^\)\]]*|superbowl[^\)\]]*|the voice[^\)\]]*|musical|"
    r"the greatest showman|charity|ver|with (?:backing |male |female )?"
    r"vocals)\b[^\)\]]*[\)\]]",
    re.IGNORECASE)


#: v1.0.259 (9 December: 7,808 of the 9,740 songs no site had were asked
#: as "Shilo [SC Karaoke]"): the maker's mark of a karaoke file - "[SC
#: Karaoke]", "(Karaoke Version)", "[Spanish Karaoke]" - is no part of the
#: song's name.
_MAKER_TAGS = re.compile(r"\s*[\(\[][^\)\]]*\bkaraoke\b[^\)\]]*[\)\]]",
                         re.IGNORECASE)


def search_names(path: Path) -> tuple[str, str]:
    """Artist and title to look the lyrics up by: :func:`disc_names`
    without the version and event tags, and without the maker's mark."""
    artist, title = disc_names(path)
    artist = _MAKER_TAGS.sub("", artist).strip(" -") or artist
    title = _MAKER_TAGS.sub("", title).strip(" -") or title
    # v1.0.235: "Gaynor, Gloria" asked as "Gloria Gaynor"
    from .library import in_order

    artist = in_order(artist)
    return (_VERSION_TAGS.sub("", artist).strip(" -"),
            _VERSION_TAGS.sub("", title).strip(" -"))


def is_clean(path: Path) -> bool:
    """A disc made of a clean (censored) version of the song."""
    return bool(re.search(r"(?i)\(clean\b", Path(path).stem))


def pair_discs(discs: Sequence[Path], originals: Sequence[Path],
               names_of) -> list[tuple[Path, Path]]:
    """``(disc, original)`` for every original that has a disc."""
    from rapidfuzz import fuzz

    from .video_on_original import _letters

    out = []
    for original in originals:
        artist, title = names_of(original)
        wanted = _letters(f"{artist} {title}")
        best = None
        for disc in discs:
            theirs = _letters(" ".join(disc_names(disc)))
            score = fuzz.token_set_ratio(wanted, theirs)
            if score >= 85 and (best is None or score > best[0]):
                best = (score, disc)
        if best is not None:
            out.append((best[1], original))
    return out


def kept_reading(disc: Path) -> dict | None:
    """v1.0.97: the reading C.3 kept of ``disc`` (beside the discs, or
    beside a disc read completely), ``None`` without lines."""
    from . import cdg_text

    try:
        kept = cdg_text.load(disc.parent, disc)
    except Exception:  # noqa: BLE001 - read anew then
        kept = None
    if not kept:                     # v1.0.219: in the register
        kept = cdg_text.raw(disc.parent, disc)
    song = (kept or {}).get("song") if isinstance(kept, dict) else None
    if isinstance(song, dict) and song.get("lines") and \
            any(line.get("words") for line in song["lines"]):
        return song
    return None


class NotReadYet(LookupError):
    """v1.0.134: C.3 has not read this disc yet."""


#: v1.0.220: the place in the register of what C.8 read of a disc itself.
C8_PLACE = "c8"


def read_disc(queue, disc: Path, fresh: bool = True) -> dict:
    """What is read of a disc, kept per file (it takes a while). Without
    ``fresh`` only what was read before (:class:`NotReadYet` else)."""
    from . import cdg, song_store
    from .video_on_original import data_dir

    # v1.0.220: in the register (place ``c8``), no longer a file a disc
    kept = data_dir(queue).parent / "cdg" / (disc.stem + ".json")
    found = song_store.kept(C8_PLACE, disc.name, kept)
    try:
        if found.get("size") == disc.stat().st_size:
            return found["song"]
    except (OSError, KeyError, AttributeError):
        pass
    # v1.0.97 (C.8 read its 60 discs here for 1 h 45 before its first
    # round went out): what C.3 kept of the disc, when it has lines
    song = kept_reading(disc)
    if song is None and not fresh:
        raise NotReadYet(disc.name)
    if song is None:
        song = cdg.read_song(disc)
    try:
        song_store.keep(C8_PLACE, disc.name, {"size": disc.stat().st_size,
                                              "song": song}, kept, "c8")
    except OSError:
        pass
    return song


def disc_lines(song: dict) -> list[str]:
    return [" ".join(word["text"] for word in line["words"])
            for line in song["lines"] if line["words"]]


# ---------------------------------------------------------------------------
# The disc on the original
# ---------------------------------------------------------------------------

def as_read_lines(song: dict) -> list:
    """The disc's lines in the shape E.6/E.7 pair with heard words."""
    out = []
    for line in song["lines"]:
        if not line["words"]:
            continue
        out.append(SimpleNamespace(
            text=" ".join(word["text"] for word in line["words"]),
            sung_start=line["words"][0]["start"],
            appear=line["start"],
            words=[SimpleNamespace(start=word["start"])
                   for word in line["words"]]))
    return out


class DiscMap:
    """Backing-track moment -> moment in the original."""

    def __init__(self, fit, pairs: Sequence[tuple[float, float]]) -> None:
        self.fit = fit
        self.pairs = sorted((x, y) for x, y in pairs
                            if abs(fit(x) - y) <= LOCAL_TOLERANCE_S)

    def __call__(self, moment: float) -> float:
        near = [(x, y) for x, y in self.pairs
                if abs(x - moment) <= LOCAL_REACH_S]
        if len(near) < LOCAL_LEAST:
            return round(self.fit(moment), 3)
        # The straight line keeps its tempo; only the shift is taken
        # from the pairs around this moment (their median, so one wrong
        # pair does not pull it).
        shift = statistics.median(y - self.fit(x) for x, y in near)
        return round(self.fit(moment) + shift, 3)


def lay_disc(song: dict, heard: Sequence[tuple[str, float]]
             ) -> DiscMap | None:
    from .video_on_original import fit_map, pairs_with_heard

    pairs = pairs_with_heard(as_read_lines(song), heard)
    fit = fit_map(pairs)
    if fit is None:
        return None
    return DiscMap(fit, pairs)


def truth(song: dict, laid: DiscMap) -> list[dict]:
    """The disc's lines on the original: ``{"text", "start", "words":
    [[word, start], ...]}``."""
    out = []
    for line in song["lines"]:
        if not line["words"]:
            continue
        words = [[word["text"], laid(word["start"])]
                 for word in line["words"]]
        out.append({"text": " ".join(word for word, _at in words),
                    "start": words[0][1], "words": words})
    return out


# ---------------------------------------------------------------------------
# Measures
# ---------------------------------------------------------------------------

def made_words(made: Sequence[dict]) -> list[tuple[str, float | None, bool]]:
    """The program's words in order: ``(word, start, first of its line)``;
    the start is ``None`` where the round did not give one (older rounds
    gave the line start only)."""
    out: list[tuple[str, float | None, bool]] = []
    for line in made:
        words = line.get("words") or []
        if words:
            for n, (word, start) in enumerate(words):
                for k, plain in enumerate(_plains(str(word))):
                    out.append((plain, float(start) if k == 0 else None,
                                n == 0 and k == 0))
            continue
        for n, plain in enumerate(_plains(str(line.get("text", "")))):
            out.append((plain, float(line["start"]) if n == 0 else None,
                        n == 0))
    return out


def _plains(text: str) -> list[str]:
    from .lyrics_fetch import normal_words

    return normal_words(text)


def true_words(true_lines: Sequence[dict]) -> list[tuple[str, float]]:
    out = []
    for line in true_lines:
        for word, start in line["words"]:
            for k, plain in enumerate(_plains(str(word))):
                if k == 0:
                    out.append((plain, float(start)))
                else:
                    out.append((plain, None))
    return out


def summary(errors: Sequence[float]) -> dict:
    if not errors:
        return {"count": 0}
    return {"count": len(errors),
            "within": round(100.0 * sum(e <= ON_TIME_S for e in errors)
                            / len(errors), 1),
            "median": round(statistics.median(errors), 3)}


#: Two words are the same moment of the song only within this reach -
#: further apart it is another repeat of the chorus.
PAIR_REACH_S = 8.0


def _carried(times: Sequence[float | None]) -> list[float | None]:
    """Every word gets the last known start before it (for nearness)."""
    out: list[float | None] = []
    last = None
    for moment in times:
        last = moment if moment is not None else last
        out.append(last)
    return out


def pair_words(truth_seq: Sequence[tuple], made_seq: Sequence[tuple]
               ) -> list[tuple[int, int]]:
    """``(i, j)``: the same word of the song in the disc and in the
    program. A word pairs with the nearest copy (within
    :data:`PAIR_REACH_S`) whose neighbour - the next or the one before -
    is the same word too, so a lone common word or another repeat of
    the chorus does not pair."""
    near_truth = _carried([at for _w, at in truth_seq])
    near_made = _carried([item[1] for item in made_seq])
    where: dict[str, list[int]] = {}
    for j, item in enumerate(made_seq):
        where.setdefault(item[0], []).append(j)
    out = []
    used: set[int] = set()
    for i, (word, _at) in enumerate(truth_seq):
        if near_truth[i] is None:
            continue
        best = None
        for j in where.get(word, ()):
            if j in used or near_made[j] is None:
                continue
            distance = abs(near_made[j] - near_truth[i])
            if distance > PAIR_REACH_S:
                continue
            after = (i + 1 < len(truth_seq) and j + 1 < len(made_seq)
                     and truth_seq[i + 1][0] == made_seq[j + 1][0])
            before = (i > 0 and j > 0
                      and truth_seq[i - 1][0] == made_seq[j - 1][0])
            if (after or before) and (best is None or distance < best[0]):
                best = (distance, j)
        if best is not None:
            used.add(best[1])
            out.append((i, best[1]))
    return out


def measure(true_lines: Sequence[dict], made: Sequence[dict]) -> dict:
    """The program's lines and words against the disc's.

    Paired word by word over the whole song, not line by line: a disc
    breaks a sentence over the screen where it fits, so its lines are
    seldom the program's (:func:`pair_words`). A line start is the start
    of its first word."""
    truth_seq = true_words(true_lines)
    made_seq = made_words(made)
    lines: list[float] = []
    words: list[float] = []
    for i, j in pair_words(truth_seq, made_seq):
        truth_at = truth_seq[i][1]
        _word, made_at, first = made_seq[j]
        if truth_at is None or made_at is None:
            continue
        error = abs(made_at - truth_at)
        words.append(error)
        if first:
            lines.append(error)
    firsts = sum(1 for item in made_seq if item[2])
    return {"lines": summary(lines), "words": summary(words),
            "disc_lines": len(true_lines), "made_lines": firsts}


def measure_videos(queue, folder: Path, videos: Sequence[Path],
                   true_lines: Sequence[dict],
                   heard: Sequence[tuple[str, float]]) -> dict | None:
    """The karaoke video reader against the same truth: the best laid of
    the song's videos, its line starts."""
    from .video_on_original import read_lines, video_starts

    texts = [line["text"] for line in true_lines]
    best = None
    for video in videos:
        lines = read_lines(queue, folder, video)
        if not lines:
            continue
        starts, fit = video_starts(lines, heard, texts)
        if fit is None or not starts:
            continue
        errors = [abs(moment - true_lines[k]["start"])
                  for k, moment in starts.items()]
        found = {"video": Path(video).name, "inliers": fit.inliers,
                 "lines": summary(errors)}
        if best is None or fit.inliers > best["inliers"]:
            best = found
    return best


def measure_song(queue, folder: Path, song: dict, result: dict,
                 videos: Sequence[Path]) -> dict:
    heard = [(str(w), float(at)) for w, at in result.get("heard") or ()]
    laid = lay_disc(song, heard)
    if laid is None:
        return {"why": t("cdg_truth_no_fit")}
    true_lines = truth(song, laid)
    row = {"fit": {"tempo": laid.fit.a, "shift": laid.fit.b,
                   "inliers": laid.fit.inliers, "pairs": laid.fit.pairs}}
    row.update(measure(true_lines, result.get("lines") or []))
    if videos:
        row["video"] = measure_videos(queue, folder, videos, true_lines,
                                      heard)
    return row


# ---------------------------------------------------------------------------
# C.1 itself
# ---------------------------------------------------------------------------

def run(context, report, cancelled) -> str:
    """C.1: the rounds through the helpers (E.7's), measured here."""
    from . import __version__, lyrics_fetch, test_panel
    from . import video_on_original as vo
    from . import video_trial, work_queue
    from .separation_trial import _clear_files, local_capabilities

    folder = video_trial.videos_folder(context)
    discs = cd_files(folder)
    if not discs:
        return t("cdg_truth_no_discs").format(
            folder=Path(folder) / CD_FOLDER)
    found = pair_discs(discs, vo.originals(folder),
                       vo.names_of)
    if not found:
        return t("cdg_truth_no_pairs").format(
            folder=Path(folder) / vo.ORIGINALS)
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    known = video_trial.projects(Path(context.paths.input_root))
    matches = video_trial.match_videos(
        [v for v in video_trial.list_videos(folder)
         if vo.ORIGINALS not in v.relative_to(folder).parts
         and CD_FOLDER not in v.relative_to(folder).parts],
        known, video_trial.load_overrides(folder))
    store_path = vo.data_dir(queue) / "c1.json"
    try:
        results = json.loads(store_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        results = {}
    songs, jobs = [], []
    for number, (disc, original) in enumerate(found):
        if cancelled():
            break
        artist, title = disc_names(disc)
        report(int(30 * number / len(found)),
               t("cdg_truth_reading").format(song=f"{artist} - {title}"))
        entry = {"disc": disc, "original": original,
                 "song": f"{artist} - {title}",
                 "videos": [m.video for m in vo.videos_of(artist, title,
                                                          matches)]}
        songs.append(entry)
        try:
            entry["read"] = read_disc(queue, disc)
        except Exception as exc:  # noqa: BLE001 - one disc
            entry["why"] = f"{type(exc).__name__}: {exc}"[:200]
            continue
        try:
            reference = lyrics_fetch.fetch_reference(artist, title)
        except Exception:  # noqa: BLE001 - one song
            reference = None
        lyrics = list(reference.lines) if reference is not None and \
            reference.lines else disc_lines(entry["read"])
        if reference is not None and reference.lines:
            from . import cdg

            cdg.correct(entry["read"], "\n".join(reference.lines))
        if not lyrics:
            entry["why"] = t("vo_no_lyrics")
            continue
        place = vo.alone_folder(queue, original, {"cdg": lyrics})
        key = f"{original.name}|cdg|{version}"
        entry["key"] = key
        if key in results and "failed" not in results[key]:
            continue
        jobs.append({"id": work_queue.job_id("cdg|" + key),
                     "kind": vo.JOB_KIND, "class": "alone:cdg",
                     "needs": ["ffmpeg", "demucs", "whisper",
                               queue.ram_need("alone:cdg")],
                     "label": entry["song"][:60],
                     "payload": {"key": key, "language": "",
                                 "lyrics": vo.lyrics_name("cdg"),
                                 "folder": Path("..").joinpath(
                                     place.relative_to(
                                         queue.root.parent)).as_posix()}})
    steps = test_panel.Steps(report, CODE, len(jobs),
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

    handlers = {vo.JOB_KIND: vo.run_round}
    if jobs:
        work_queue.run_jobs(queue, jobs, version, handlers, on_answer,
                            cancelled,
                            local_accept=work_queue.accept_for(
                                local_capabilities(), handlers),
                            can=sorted(local_capabilities()),
                            test=CODE, useful=lambda answer: bool(
                                (answer.get("result") or {}).get("lines")))
    _clear_files(queue, "alone")
    rows = []
    for entry in songs:
        row = {"song": entry["song"], "disc": entry["disc"].name,
               "videos": len(entry["videos"])}
        result = results.get(entry.get("key", ""))
        if "why" in entry:
            row["why"] = entry["why"]
        elif not result or "failed" in result or not result.get("lines"):
            row["why"] = (result or {}).get("failed") or t("vo_no_round")
        else:
            try:
                row.update(measure_song(queue, folder, entry["read"],
                                        result, entry["videos"]))
            except Exception as exc:  # noqa: BLE001 - one song
                logger.exception(t("log_vo_failed"), entry["song"])
                row["why"] = f"{type(exc).__name__}: {exc}"[:200]
        rows.append(row)
    try:
        (vo.data_dir(queue) / "c1_rows.json").write_text(
            json.dumps(rows, indent=1), encoding="utf-8")
    except OSError:
        pass
    return report_text(rows)


def _cell(found: dict | None) -> str:
    if not found or not found.get("count"):
        return "-"
    return f"{found['within']:.0f}% ({found['count']}, {found['median']:.2f} s)"


def _total(rows: Sequence[dict], key: str) -> dict:
    count = sum((row.get(key) or {}).get("count", 0) for row in rows)
    if not count:
        return {"count": 0}
    hits = sum(row[key]["within"] / 100.0 * row[key]["count"]
               for row in rows if (row.get(key) or {}).get("count"))
    return {"count": count, "within": round(100.0 * hits / count, 1),
            "median": round(statistics.median(
                row[key]["median"] for row in rows
                if (row.get(key) or {}).get("count")), 3)}


def report_text(rows: Sequence[dict]) -> str:
    measured = [row for row in rows if "fit" in row]
    out = ["## " + t("cdg_truth_title"), "",
           t("cdg_truth_intro").format(songs=len(rows),
                                       measured=len(measured)), "",
           t("cdg_truth_cols"),
           "| --- | --- | ---: | ---: | ---: | --- |"]
    for row in rows:
        if "fit" not in row:
            out.append(f"| {row['song'][:50]} | - | - | - | - "
                       f"| {row.get('why', '')} |")
            continue
        fit = row["fit"]
        video = (row.get("video") or {}).get("lines")
        out.append(f"| {row['song'][:50]} "
                   f"| {fit['inliers']}/{fit['pairs']}, x{fit['tempo']:.3f} "
                   f"| {_cell(row['lines'])} | {_cell(row['words'])} "
                   f"| {_cell(video)} | |")
    if measured:
        videos = [{"lines": row["video"]["lines"]} for row in measured
                  if row.get("video")]
        out += ["", t("cdg_truth_total").format(
            lines=_cell(_total(measured, "lines")),
            words=_cell(_total(measured, "words")),
            video=_cell(_total(videos, "lines")))]
    out += ["", t("cdg_truth_legend")]
    return "\n".join(out)
