"""C.8: listening measured against the karaoke CDs with vocals (v1.0.91).

A disc "(with vocals)" carries its own word timing (the highlight of
every word, made by hand) on its own music, and that music has the voice
in it. So the disc is a truth for the program's listening without any
mapping: the program makes the karaoke of the disc's music the normal way
(separation, Whisper, coupling, timing - on the helpers, as E.7 and C.1)
and every line and word start is held against the disc's. Besides the
timing it counts how many of the disc's words Whisper heard at all.

The set is fixed the first time (:data:`SET_SIZE` discs spread over the
alphabet, kept in ``c8_set.json``), so every version is measured on the
same songs; discs read completely (``karaokecd_read``) go first, their
text is known to be right.
"""
from __future__ import annotations

import difflib
import json
import logging
import re
import statistics
from pathlib import Path
from typing import Sequence

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.8"
#: How many discs the fixed set holds.
SET_SIZE = 60
SET_FILE = "c8_set.json"
RESULTS_FILE = "c8.json"
#: A disc's own music: the tempo of the heard words against the disc's
#: must be this near 1 (else it is another recording).
TEMPO_REACH = 0.03
_VOCALS = re.compile(r"\((?:with )?(?:backing |male |female )?vocals?\)",
                     re.IGNORECASE)
AUDIO = (".mp3", ".wav", ".ogg", ".flac")


def is_vocal(path: Path) -> bool:
    return bool(_VOCALS.search(Path(path).stem))


def music_of(disc: Path) -> Path | None:
    for suffix in AUDIO:
        candidate = Path(disc).with_suffix(suffix)
        if candidate.exists():
            return candidate
    return None


def vocal_discs(folders: Sequence[Path]) -> list[Path]:
    """Every disc with vocals that has its music beside it; the discs of
    the first folder (read completely) first."""
    out: list[Path] = []
    for folder in folders:
        if not Path(folder).is_dir():
            continue
        for path in sorted(Path(folder).iterdir()):
            if path.suffix.lower() == ".cdg" and is_vocal(path) and \
                    music_of(path) is not None:
                out.append(path)
    return out


def choose_set(discs: Sequence[Path], read: Sequence[Path] = (),
               size: int = SET_SIZE) -> list[str]:
    """The fixed set: the discs read completely, then discs spread evenly
    over the rest (by name), ``size`` in all."""
    names = [Path(d).name for d in discs]
    first = [Path(d).name for d in read if Path(d).name in names][:size]
    rest = [name for name in names if name not in first]
    room = size - len(first)
    if room <= 0 or not rest:
        return first
    step = max(1.0, len(rest) / room)
    picked = [rest[int(i * step)] for i in range(min(room, len(rest)))]
    return first + picked


def the_set(store: Path, discs: Sequence[Path], read: Sequence[Path]
            ) -> list[Path]:
    """The set kept in ``store`` (made once); discs no longer there are
    left out."""
    by_name = {Path(d).name: Path(d) for d in discs}
    try:
        names = json.loads((store / SET_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        names = None
    if not isinstance(names, list) or not names:
        names = choose_set(discs, read)
        try:
            store.mkdir(parents=True, exist_ok=True)
            (store / SET_FILE).write_text(json.dumps(names, indent=1),
                                          encoding="utf-8")
        except OSError:
            pass
    return [by_name[name] for name in names if name in by_name]


def _plain(text: str) -> list[str]:
    return [w for w in re.sub(r"[^\w' ]+", " ", str(text).lower()
                              .replace("’", "'")).split() if w]


def heard_share(song: dict, heard: Sequence[tuple[str, float]]) -> float | None:
    """The share (0-100) of the disc's words that Whisper heard, in order."""
    disc = [w for line in song.get("lines") or []
            for word in line.get("words") or []
            for w in _plain(word.get("text", ""))]
    if not disc:
        return None
    got = [w for word, _at in heard for w in _plain(word)]
    matcher = difflib.SequenceMatcher(None, disc, got, autojunk=False)
    same = sum(block.size for block in matcher.get_matching_blocks())
    return round(100.0 * same / len(disc), 1)


def measure_song(song: dict, result: dict) -> dict:
    """One disc: the program's starts against the disc's own (no map),
    and what was heard."""
    from . import cdg_truth

    heard = [(str(w), float(at)) for w, at in result.get("heard") or ()]
    row: dict = {"heard": heard_share(song, heard)}
    laid = cdg_truth.lay_disc(song, heard)
    if laid is not None:
        row["fit"] = {"tempo": laid.fit.a, "shift": laid.fit.b,
                      "inliers": laid.fit.inliers, "pairs": laid.fit.pairs}
        if abs(laid.fit.a - 1.0) > TEMPO_REACH:
            row["why"] = t("cdg_vocals_other_track")
            return row
    true_lines = cdg_truth.truth(song, lambda moment: moment)
    row.update(cdg_truth.measure(true_lines, result.get("lines") or []))
    # v1.0.98 (C.8, 29 October: on every disc the colouring ran 0.24 to
    # 0.37 s ahead of the voice): also against the moment the disc's words
    # are sung - its timing moved by its own lead
    if laid is not None and abs(laid.fit.b) <= MAX_LEAD_S:
        row["lead"] = round(float(laid.fit.b), 3)
        sung = cdg_truth.truth(song, lambda moment: moment + laid.fit.b)
        found = cdg_truth.measure(sung, result.get("lines") or [])
        row["lines_sung"] = found.get("lines")
        row["words_sung"] = found.get("words")
    return row


#: v1.0.99: below this share of the disc's words heard there is no voice
#: to measure against.
MIN_HEARD = 15.0
#: v1.0.98: a lead larger than this is no lead but another recording.
MAX_LEAD_S = 1.5


def lyrics_language(lyrics) -> str:
    """v1.0.98 (29 October: without a language Whisper took Ray Charles
    for Somali): the language of the disc's lyrics, ``""`` when unsure."""
    from . import language_packs

    try:
        return language_packs.detect(" ".join(str(line) for line in lyrics)
                                     ) or ""
    except Exception:  # noqa: BLE001 - Whisper chooses then
        return ""


def run(context, report, cancelled) -> str:
    """C.8 itself: the rounds through the helpers, measured here."""
    from . import __version__, cdg, cdg_done, cdg_truth, lyrics_fetch
    from . import test_panel, video_trial, work_queue
    from . import video_on_original as vo
    from .separation_trial import _clear_files, local_capabilities

    folder = video_trial.videos_folder(context)
    discs_folder = Path(folder) / cdg_truth.CD_FOLDER
    read_folder = cdg_done.read_folder(discs_folder)
    read = vocal_discs([read_folder])
    discs = read + vocal_discs([discs_folder])
    if not discs:
        return t("cdg_vocals_none").format(folder=discs_folder)
    queue = work_queue.queue_for(context).ensure()
    store = vo.data_dir(queue)
    chosen = the_set(store, discs, read)
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    try:
        results = json.loads((store / RESULTS_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        results = {}
    songs, jobs = [], []
    for number, disc in enumerate(chosen):
        if cancelled():
            break
        if not disc.exists() and (read_folder / disc.name).exists():
            # v1.0.134 (C.8 of 11 November: 10 discs "not found"): C.3
            # moved the disc to the discs read completely meanwhile
            disc = read_folder / disc.name
        artist, title = cdg_truth.disc_names(disc)
        name = f"{artist} - {title}"
        report(int(30 * number / max(1, len(chosen))),
               t("cdg_truth_reading").format(song=name))
        entry = {"disc": disc, "song": name}
        songs.append(entry)
        try:
            # v1.0.134 (C.8 of 11 November: every disc C.3 had not read
            # yet failed on "WinError 2" when read here): only what C.3
            # read; the rest comes the next time
            entry["read"] = cdg_truth.read_disc(queue, disc, fresh=False)
        except cdg_truth.NotReadYet:
            entry["why"] = t("cdg_vocals_not_read_yet")
            continue
        except Exception as exc:  # noqa: BLE001 - one disc
            entry["why"] = f"{type(exc).__name__}: {exc}"[:200]
            continue
        search = cdg_truth.search_names(disc)
        try:
            reference = lyrics_fetch.fetch_reference(*search)
        except Exception:  # noqa: BLE001 - one song
            reference = None
        if reference is not None and reference.lines:
            lyrics = list(reference.lines)
            cdg.correct(entry["read"], "\n".join(reference.lines))
        else:
            lyrics = cdg_truth.disc_lines(entry["read"])
        if not lyrics:
            entry["why"] = t("vo_no_lyrics")
            continue
        music = music_of(disc)
        place = vo.alone_folder(queue, music, {"cdg": lyrics})
        key = f"{disc.name}|vocals|{version}"
        entry["key"] = key
        if key in results and "failed" not in results[key]:
            continue
        jobs.append({"id": work_queue.job_id("c8|" + key),
                     "kind": vo.JOB_KIND, "class": "alone:cdg",
                     "needs": ["ffmpeg", "demucs", "whisper",
                               queue.ram_need("alone:cdg")],
                     "label": name[:60],
                     "payload": {"key": key,
                                 "language": lyrics_language(lyrics),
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
            store.mkdir(parents=True, exist_ok=True)
            (store / RESULTS_FILE).write_text(json.dumps(results),
                                              encoding="utf-8")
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
                            can=sorted(local_capabilities()), test=CODE,
                            useful=lambda answer: bool(
                                (answer.get("result") or {}).get("lines")))
    _clear_files(queue, "alone")
    rows = []
    for entry in songs:
        row = {"song": entry["song"], "disc": entry["disc"].name}
        result = results.get(entry.get("key", ""))
        if "why" in entry:
            row["why"] = entry["why"]
        elif not result or "failed" in result or not result.get("lines"):
            row["why"] = (result or {}).get("failed") or t("vo_no_round")
        else:
            try:
                row.update(measure_song(entry["read"], result))
            except Exception as exc:  # noqa: BLE001 - one song
                logger.exception(t("log_vo_failed"), entry["song"])
                row["why"] = f"{type(exc).__name__}: {exc}"[:200]
        rows.append(row)
    try:
        (store / "c8_rows.json").write_text(json.dumps(rows, indent=1),
                                            encoding="utf-8")
    except OSError:
        pass
    return report_text(rows)


def report_text(rows: Sequence[dict]) -> str:
    from .cdg_truth import _cell, _total

    # v1.0.99 (29 October: Whisper heard next to nothing on 9 discs "with
    # vocals" - no voice on their music): such a disc says so and is not
    # counted
    for row in rows:
        if "why" not in row and isinstance(row.get("heard"), (int, float)) \
                and row["heard"] < MIN_HEARD:
            row["why"] = t("cdg_vocals_no_voice")
    measured = [row for row in rows if row.get("words") and "why" not in row]
    heard = [row["heard"] for row in measured
             if isinstance(row.get("heard"), (int, float))]
    out = ["## " + t("cdg_vocals_title"), "",
           t("cdg_vocals_intro").format(songs=len(rows),
                                        measured=len(measured)), "",
           t("cdg_vocals_cols"),
           "| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    for row in rows:
        if row in measured:
            out.append(f"| {row['song'][:50]} | {row.get('heard', '-')}% "
                       f"| {_cell(row.get('lines'))} "
                       f"| {_cell(row.get('words'))} "
                       f"| {row.get('lead', '-')} "
                       f"| {_cell(row.get('lines_sung'))} "
                       f"| {_cell(row.get('words_sung'))} | |")
        else:
            out.append(f"| {row['song'][:50]} | - | - | - | - | - | - "
                       f"| {row.get('why', '')} |")
    if measured:
        sung = [row for row in measured if row.get("words_sung")]
        leads = [row["lead"] for row in measured
                 if isinstance(row.get("lead"), (int, float))]
        out += ["", t("cdg_vocals_total").format(
            heard=round(sum(heard) / len(heard), 1) if heard else "-",
            lines=_cell(_total(measured, "lines")),
            words=_cell(_total(measured, "words")))]
        if sung:
            out.append(t("cdg_vocals_total_sung").format(
                lead=round(statistics.median(leads), 2) if leads else "-",
                lines=_cell(_total(sung, "lines_sung")),
                words=_cell(_total(sung, "words_sung"))))
    out += ["", t("cdg_vocals_legend")]
    return "\n".join(out)
