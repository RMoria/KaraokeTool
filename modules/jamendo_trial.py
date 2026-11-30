"""Test 1.5.16 - other people's songs, front to back (JamendoLyrics, v1.0.19).

Every improvement so far was measured on the owner's own 22 songs with
hand timing - Dutch party songs. That is the program's real work, and
also a risk: what is tuned on 22 songs may be tuned to them. JamendoLyrics
is 79 songs in English, French, German and Spanish of which every word
has its start and end, made by hand: exactly what the owner's hand
timings are for us, on songs that are not his.

Every song is made the way the new "normal karaoke" path makes one: the
original only, the music made from it, the lyrics as both texts, the
words heard, coupled and timed - and every line start held against the
hand timing, the way 1.5.13 did it: the share within 0.3 s, the error
capped at 2 s, the lines more than 2 s off. Per language too, since a
change can help one and cost another.

The files are fetched once from Hugging Face into ``kt_data/jamendo``
next to the work queue and never shipped (the songs carry Creative
Commons licences, most of them non-commercial). A round is one song; it
goes through the work queue, so the helpers take them. What was measured
is kept per song and program version: a new version measures again, the
same one does not.
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import statistics
import tempfile
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

#: The dataset on Hugging Face.
REPO = "jamendolyrics/jamendolyrics"
#: The kind of job a round of 1.5.16 is in the work queue.
JOB_KIND = "jamendo_round"
#: An own song's karaoke text, beside its lyrics in the round's folder.
OWN_KARAOKE_TEXT = "karaoke.txt"
#: The ways a song is made. One for now: the program as it is.
VARIANTS = ("baseline",)
#: v1.0.48 (B742): measured in every round beside the program as it is,
#: on the same coupling - a model the other way round than its setting.
MEASURED_VARIANTS = {
    # v1.0.60: "lrclib", "both", "notes" and "beats" left the rounds: in
    # 1.5.16 and 1.5.22 on v1.0.59 they changed nothing (LRCLIB moved no
    # line at all, the others +-0.1) - seconds per round for no answer
    "chorus": {"B741": True},
    "no_pause_back": {"B351": False},
    # v1.0.51 (B750)
    "chorus_music": {"B750": True},
    # v1.0.53 (B752): the three sources, without and with their words
    "sources": {"B740": True, "B741": True, "B750": True},
    "sources_words": {"B740": True, "B741": True, "B750": True,
                      "B752": True},
    # v1.0.53 (B758)
    # v1.0.57: B758 is on; measured is the program without it
    "no_two_aligners": {"B758": False},
    # v1.0.75 (B800): a line's start onto where the voice comes in
    "voice_start": {"B800": True},
}

#: v1.0.75 (the owner: results sooner): what a round measures beside the
#: program as it is. The other variants changed next to nothing in 1.5.16
#: on v1.0.74 (every "all models but one" gave the same 88.2 % of the
#: words) and cost a run of both aligners each - they are measured on
#: request (1.5.26).
ROUND_VARIANTS = ("all_models", "no_two_aligners", "voice_start")
#: v1.0.75: the quick set (1.5.25): this many songs per language.
QUICK_PER_LANGUAGE = 5
QUICK_FILE = "quick_set.json"


def variant_changes(full: bool = False) -> dict[str, dict]:
    """The variants of a round: the few of :data:`ROUND_VARIANTS`, or
    (``full``) every measured variant and every "all models but one"."""
    every = dict(MEASURED_VARIANTS, all_models=_rounds_before())
    if full:
        every.update(leave_one_out())
        return every
    return {name: every[name] for name in ROUND_VARIANTS if name in every}

#: v1.0.60 (B784): every model of "all models" left out once - the
#: models that are off do nothing on their own (+-0.1) but +0.9 and +1.3
#: together (1.5.16 and 1.5.22 on v1.0.59); the one whose leaving out
#: costs most is the one that matters.
ALL_BUT = "all_but_"


def leave_one_out() -> dict[str, dict]:
    """``{"all_but_<code>": changes}`` for every model of
    :func:`_rounds_before`."""
    every = _rounds_before()
    return {ALL_BUT + _safe(code): {other: on for other, on in every.items()
                                     if other != code}
            for code in every if code not in BEFORE_COUPLING}


#: Models before the coupling: the variants of a round cannot measure
#: them (they change what the coupling is made of).
BEFORE_COUPLING = ("B757", "B773")


def variant_label(name: str) -> str:
    """The name of a variant in the reports."""
    if name.startswith(ALL_BUT):
        return t("jamendo_variant_all_but").format(
            model=name[len(ALL_BUT):].replace("_", "/"))
    return t(f"jamendo_variant_{name}")


def _rounds_before() -> dict:
    """B744: until v1.0.48 a round ran every model, the ones that are off
    in the program too - measured once more, to tie the new figures to
    the old."""
    from . import model_register

    return {model.code: True for model in model_register.register()
            if not model.default_on and
            model.code not in ("B740", "B741", "B750", "B752", "B756", "B759",
                               "B800")}


def data_dir(queue) -> Path:
    from . import work_queue

    return work_queue.data_root(queue) / "jamendo"


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name)[:80] or "song"


def hand_lines(record: dict) -> list[dict]:
    """The dataset's word times as a hand timing of this program: one
    line per line of the song, one piece per word. Blocks follow the
    empty lines of the song text, where it has them."""
    blocks = _block_of_lines(record.get("text", ""))
    lines: list[dict] = []
    current: list[dict] = []
    for word in record.get("words") or ():
        current.append(word)
        if word.get("line_end"):
            lines.append(_line(len(lines), current))
            current = []
    if current:
        lines.append(_line(len(lines), current))
    for line in lines:
        line["block"] = blocks[line["index"]] \
            if line["index"] < len(blocks) else (blocks[-1] if blocks else 0)
    return lines


def _line(index: int, words: list[dict]) -> dict:
    pieces = [{"text": ("" if n == 0 else " ") + str(word["text"]),
               "start": round(float(word["start"]), 3),
               "end": round(float(word["end"]), 3)}
              for n, word in enumerate(words)]
    return {"index": index, "text": " ".join(str(w["text"]) for w in words),
            "crowd": False, "block": 0, "disabled": False,
            "syllables": pieces}


def _block_of_lines(text: str) -> list[int]:
    """The block number of every non-empty line of a song text."""
    out, block, gap = [], 0, False
    for raw in str(text).splitlines():
        if not raw.strip():
            gap = bool(out)
            continue
        if gap:
            block += 1
            gap = False
        out.append(block)
    return out


def lyrics_text(lines: list[dict]) -> str:
    """The song text the program is given: the lines, an empty line
    between blocks."""
    rows, block = [], None
    for line in lines:
        if block is not None and line["block"] != block:
            rows.append("")
        rows.append(line["text"])
        block = line["block"]
    return "\n".join(rows) + "\n"


def prepare(queue, report=lambda *a: None) -> list[dict]:
    """The songs, fetched once: per song its mp3, its hand timing and
    its text, in ``kt_data/jamendo/songs/<name>``."""
    folder = data_dir(queue)
    ready = folder / "ready.json"
    if ready.exists():
        try:
            return json.loads(ready.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    from huggingface_hub import hf_hub_download

    folder.mkdir(parents=True, exist_ok=True)
    report(0, t("jamendo_trial_download"))
    meta = Path(hf_hub_download(REPO, "metadata.jsonl", repo_type="dataset",
                                local_dir=str(folder / "hf")))
    songs = []
    for raw in meta.read_text(encoding="utf-8").splitlines():
        if not raw.strip():
            continue
        record = json.loads(raw)
        name = _safe(record.get("name") or record["file_name"])
        target = folder / "songs" / name
        mp3 = target / "original.mp3"
        if not mp3.exists():
            report(0, t("jamendo_trial_download_song").format(song=name))
            fetched = Path(hf_hub_download(
                REPO, record["file_name"], repo_type="dataset",
                local_dir=str(folder / "hf")))
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(fetched, mp3)
        lines = hand_lines(record)
        (target / "hand.json").write_text(json.dumps(lines),
                                          encoding="utf-8")
        (target / "lyrics.txt").write_text(lyrics_text(lines),
                                           encoding="utf-8")
        songs.append({"name": name, "language": record.get("language", ""),
                      "folder": target.relative_to(folder).as_posix()})
    ready.write_text(json.dumps(songs), encoding="utf-8")
    return songs


def make_song(folder: Path, language: str, work: Path, cancelled,
              extras: dict | None = None, lyrics: str = "lyrics.txt",
              full: bool = False):
    """A normal karaoke of one song in a scratch installation of its
    own: the music made from the original, the words heard with the song
    text as hint, coupled and timed. Returns ``(fresh lines, hand)``."""
    from dataclasses import replace

    from . import karaoke_text, pipeline, song_text
    from .config import default_config
    from .filesystem import ProjectPaths, ProjectStore, ensure_directories

    paths = ProjectPaths(root=work, song="song")
    ensure_directories(paths)
    # v1.0.40: an own song brings its original as it is, and its own
    # karaoke text (1.5.22)
    original = next((f for f in sorted(Path(folder).glob("original.*"))),
                    Path(folder) / "original.mp3")
    shutil.copy2(original, paths.input_dir / ("original"
                                              + original.suffix.lower()))
    # v1.0.60 (B790): E.7 brings more than one text
    shutil.copy2(folder / lyrics,
                 paths.input_dir / song_text.LYRICS_FILENAME)
    karaoke = folder / OWN_KARAOKE_TEXT
    shutil.copy2(karaoke if karaoke.exists() else folder / lyrics,
                 paths.input_dir / karaoke_text.FILENAME)
    hand = json.loads((folder / "hand.json").read_text(encoding="utf-8"))
    config = default_config()
    config = replace(config, song=replace(config.song, title="song"))
    context = pipeline.AppContext(paths=paths, config=config,
                                  store=ProjectStore(paths.project_file))
    if language:
        context.store.set_meta("language_choice", language)
    # v1.0.75: how long every step takes, to see where a round's time goes
    clock = _Clock(extras)
    with clock("separate"):
        pipeline.make_karaoke_from_original(context)
    with clock("whisper"):
        pipeline.detect_track(context, pipeline.TRACK_ORIGINAL,
                              cancelled=cancelled)
    # v1.0.60 (B789): one model in memory at a time - Whisper goes before
    # the aligners come, so smaller computers can take rounds too
    from . import whisper

    whisper.release_models()
    # v1.0.62 (B796): the variants lay mostly the same lines again
    with pipeline.lines_laid_once():
        return _after_transcription(context, hand, extras, cancelled,
                                    full=full, clock=clock)


class _Clock:
    """Seconds per step of a round, into ``extras["steps"]``."""

    def __init__(self, extras: dict | None) -> None:
        self.steps: dict[str, float] = {}
        if extras is not None:
            extras["steps"] = self.steps

    def __call__(self, name: str):
        import contextlib

        @contextlib.contextmanager
        def timed():
            began = time.monotonic()
            try:
                yield
            finally:
                self.steps[name] = round(self.steps.get(name, 0.0)
                                         + time.monotonic() - began, 1)

        return timed()


def _after_transcription(context, hand, extras, cancelled, full=False,
                         clock=None):
    """The steps of :func:`make_song` after Whisper."""
    from . import pipeline
    from .test_panel import _regression_module

    regression = _regression_module()
    clock = clock or _Clock(extras)
    with clock("coupling"):
        try:
            coupling = pipeline.build_coupling(context)
        except Exception:  # noqa: BLE001 - measuring
            coupling = None
    if coupling is None or not coupling["timed"]:
        return None, hand, {}, None, {}
    with clock("timing"):
        made = regression.finish_for(context, coupling, hand)
    # B742: the steps after the coupling once more for every variant -
    # the coupling (and Whisper) once; v1.0.75 only the few that still
    # tell something, unless all are asked for (1.5.26)
    from . import model_register

    variants = {}
    with clock("variants"):
        for name, changes in variant_changes(full).items():
            try:
                with model_register.switched(changes):
                    variants[name] = regression.finish_for(
                        context, coupling, hand)[0]
            except Exception:  # noqa: BLE001 - a variant, not the round
                logger.exception(t("log_variant_failed"), name)
    # v1.0.55 (B764): a variant that could not run here for want of room
    # is no measure of it (it would count as "no change")
    from . import mms_align

    if mms_align.skipped_room:
        variants.pop("two_aligners", None)
    # v1.0.54 (B760): the program's own score of every timing
    selfs = {}
    try:
        from . import self_score

        heard, onsets, envelope = self_score.signals(context)
        selfs["baseline"] = self_score.score(made[0], heard, onsets,
                                             envelope)
        for name, lines in variants.items():
            selfs[name] = self_score.score(lines, heard, onsets, envelope)
        # v1.0.55 (B762): what the program would keep if it chose itself
        # v1.0.60: chosen among the variants proper, not the
        # leave-one-out measures
        chosen = self_score.choose(made[0], {
            name: lines for name, lines in variants.items()
            if not name.startswith(ALL_BUT)}, selfs)
        if chosen is not None:
            variants["self_choice"] = chosen[1]
            selfs["self_choice"] = dict(selfs.get(chosen[0]) or {},
                                        picked=chosen[0])
    except Exception:  # noqa: BLE001 - a measure, not the round
        logger.exception(t("log_self_score_failed"))
    # v1.0.59 (B779): the words laid anew inside the hand's lines
    if extras is not None:
        try:
            with clock("hand_words"):
                extras["hand_line_words"] = hand_line_words(
                    context, made[0], hand)
        except Exception:  # noqa: BLE001 - a measure, not the round
            logger.exception(t("log_hand_line_words_failed"))
    return made[0], hand, variants, coupling, selfs


def _hand_end(line: dict) -> float:
    pieces = line.get("syllables") or []
    return float(pieces[-1]["end"]) if pieces else 0.0


def hand_line_words(context, made, hand) -> dict:
    """B779: the program's lines put on the hand's starts and ends (the
    owner's projects have their lines by hand), then the words in them
    two ways - scaled along, as the projects have them now, and laid
    anew by both aligners (:func:`modules.pipeline.words_within_lines`) -
    each held against the hand's words."""
    from . import pipeline
    from . import timing as timing_module
    from .front_to_back import _start
    from .test_panel import _regression_module

    pairs = _regression_module().paired_lines(
        [str(line.get("text", "")) for line in hand],
        [line.text for line in made])
    if not pairs:
        return {}
    scaled = list(made)
    for i, j in pairs:
        low, high = _start(hand[i]), _hand_end(hand[i])
        if high > low and made[j].syllables:
            scaled[j] = timing_module._reflow_line(made[j], low, high)
    laid = pipeline.words_within_lines(context, tuple(scaled))
    moved = sum(1 for a, b in zip(scaled, laid)
                for x, y in zip(a.syllables, b.syllables)
                if abs(float(x.start) - float(y.start)) > 0.02)
    return {"scaled": word_hits(hand, scaled, pairs),
            "retimed": word_hits(hand, laid, pairs),
            "moved": moved}


def _version_key(text: str) -> tuple:
    return tuple(int(part) if part.isdigit() else 0
                 for part in str(text).split("."))


def last_worker(results: dict, name: str, variant: str) -> str:
    """B761: the computer that made this song last (the newest version
    among the results), so the next run gives it the same one."""
    best = None
    for key, row in results.items():
        parts = key.split("|")
        if len(parts) < 3 or parts[0] != name or parts[1] != variant or \
                not isinstance(row, dict) or not row.get("worker"):
            continue
        rank = _version_key(parts[2])
        if best is None or rank > best[0]:
            best = (rank, row["worker"])
    return best[1] if best else ""


def heard_words(work: Path) -> list[tuple[str, float]]:
    """The words Whisper heard in the original of the song made in
    ``work`` (B711), with their start."""
    from . import pipeline, whisper
    from .filesystem import ProjectPaths

    paths = ProjectPaths(root=work, song="song")
    cache = paths.cache_dir / f"transcription_{pipeline.TRACK_ORIGINAL}.json"
    try:
        segments = whisper.load_segments(cache)
    except (OSError, ValueError, whisper.WhisperError):
        return []
    from .lyrics_fetch import normal_words

    out = []
    for segment in segments:
        for word in segment.words:
            for text in normal_words(word.text):
                out.append((text, float(word.start)))
    return out


# -- where and why a line goes wrong (B711) -------------------------------------------

#: The causes a line can have, the first that fits.
CAUSES = ("ok", "not_heard", "guessed", "repeat", "after_gap", "carried",
          "fast", "near", "far")
#: A pause before a line of at least this long.
GAP_S = 4.0
#: Sung this fast (words a second) is fast.
FAST_WPS = 4.0
#: Whisper heard at least this share of a line's words near it.
HEARD_SHARE = 0.3


def _norm(text: str) -> list[str]:
    from .lyrics_fetch import normal_words

    return normal_words(text)


def _line_end(line: dict) -> float:
    pieces = line.get("syllables") or ()
    return float(pieces[-1].get("end", pieces[-1]["start"])) if pieces \
        else 0.0


def _word_starts(line) -> list[float]:
    """The start of every word of a made line (its syllables that begin
    a word)."""
    out = []
    for number, piece in enumerate(getattr(line, "syllables", ()) or ()):
        text = str(getattr(piece, "text", ""))
        if number == 0 or text.startswith(" "):
            out.append(float(piece.start))
    return out


def diagnose(hand: list[dict], fresh: list, pairs: list[tuple[int, int]],
             heard: list[tuple[str, float]],
             sung: dict[int, str] | None = None) -> dict:
    """Per hand line what was made of it and the likely cause of its
    error; with the word starts compared too (JamendoLyrics has a time for
    every word)."""
    from .front_to_back import _start

    texts = [" ".join(_norm(line.get("text", ""))) for line in hand]
    made_of = dict(pairs)
    rows = []
    previous_error = None
    word_errors: list[float] = []
    for index, line in enumerate(hand):
        start, end = _start(line), _line_end(line)
        # B746: heard is judged on what the original sings there - the
        # owner's karaoke text is mostly another text than the original's
        words = _norm((sung or {}).get(index) or line.get("text", ""))
        near = {w for w, at in heard if start - 2.0 <= at <= end + 2.0}
        heard_share = (sum(1 for w in words if w in near) / len(words)) \
            if words else 0.0
        gap = start - _line_end(hand[index - 1]) if index else start
        length = max(0.1, end - start)
        repeats = [other for other, text in enumerate(texts)
                   if other != index and text and
                   difflib_ratio(text, texts[index]) >= 0.9]
        row = {"line": index, "text": line.get("text", ""),
               "hand": round(start, 3), "heard": round(heard_share, 2),
               "gap_before": round(gap, 2),
               "words_per_s": round(len(words) / length, 2),
               "repeats": len(repeats)}
        j = made_of.get(index)
        if j is None:
            row["cause"] = "missing"
            rows.append(row)
            previous_error = None
            continue
        made = fresh[j]
        error = float(made.start) - start
        row.update(made=round(float(made.start), 3), error=round(error, 3),
                   quality=str(getattr(made, "quality", "")))
        starts = _word_starts(made)
        # an own song's hand timing is per syllable: per word here
        pieces = as_words([line])[0].get("syllables") or ()
        if len(starts) == len(pieces):
            word_errors += [abs(a - float(b["start"]))
                            for a, b in zip(starts, pieces)]
        row["cause"] = _cause(row, error, previous_error, repeats, hand)
        rows.append(row)
        previous_error = error
    counts = {cause: 0 for cause in CAUSES + ("missing",)}
    for row in rows:
        counts[row["cause"]] = counts.get(row["cause"], 0) + 1
    return {"lines": rows, "causes": counts, "judged_on_original":
            bool(sung),
            "words_compared": len(word_errors),
            "words_within": sum(1 for e in word_errors if e <= 0.3)}


def as_words(lines: list[dict]) -> list[dict]:
    from .video_experiment import as_words as words_of

    return words_of(lines)


def difflib_ratio(a: str, b: str) -> float:
    import difflib

    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _cause(row: dict, error: float, previous: float | None,
           repeats: list[int], hand: list[dict]) -> str:
    from .front_to_back import WRONG_S, _start

    size = abs(error)
    if size <= WRONG_S:
        return "ok"
    if row["heard"] < HEARD_SHARE:
        return "not_heard"
    if row["quality"] not in ("syllable", "word", "high"):
        return "guessed"
    if size > 2.0 and any(abs(row["made"] - _start(hand[other])) <= 1.0
                          for other in repeats):
        return "repeat"
    if row["gap_before"] >= GAP_S and error < 0:
        return "after_gap"
    if previous is not None and abs(previous) > WRONG_S and \
            abs(error - previous) <= 0.5:
        return "carried"
    if row["words_per_s"] >= FAST_WPS:
        return "fast"
    return "near" if size <= 1.0 else "far"


def run_round(job: dict, queue, stop) -> dict:
    """One song made front to back and held against its hand timing."""
    from . import whisper
    from .front_to_back import _start
    from .test_panel import _regression_module

    from .local_copy import fetched

    payload = job["payload"]
    began = time.monotonic()
    # v1.0.23 (B647): the song fetched once, not read over the network.
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            tempfile.TemporaryDirectory(prefix="kt_jamendo_",
                                        ignore_cleanup_errors=True) as work:
        extras: dict = {}
        try:
            fresh, hand, variants, coupling, selfs = make_song(
                folder, payload.get("language", ""), Path(work), stop,
                extras=extras, full=bool(payload.get("all_variants")))
        except whisper.CancelledError:
            return {"cancelled": True}
        heard = heard_words(Path(work))
        try:
            original_hand = json.loads((Path(folder) / ORIGINAL_HAND)
                                       .read_text(encoding="utf-8"))
        except (OSError, ValueError):
            original_hand = None
    if not fresh:
        return {"failed": t("front_to_back_no_timing")}
    pairs = _regression_module().paired_lines(
        [str(line.get("text", "")) for line in hand],
        [line.text for line in fresh])
    if not pairs:
        return {"failed": t("front_to_back_no_timing")}
    out = {"starts": [round(float(fresh[j].start), 3) for _i, j in pairs],
           "hand": [round(_start(hand[i]), 3) for i, _j in pairs],
           "lines": len(hand),
           "diagnosis": diagnose(hand, fresh, pairs, heard,
                                 sung_by_hand(fresh, pairs, coupling)),
           "seconds": round(time.monotonic() - began, 1)}
    # B742: the variants, paired the same way (only times differ)
    out["variants"] = {
        name: [round(float(lines[j].start), 3) for _i, j in pairs]
        for name, lines in variants.items() if len(lines) == len(fresh)}
    # B743: what Whisper heard, as a check on the cause "not heard"
    out["heard_check"] = heard_check(hand, heard, coupling)
    # v1.0.54: the words too, per variant (B752 moves words, not lines)
    out["words"] = word_hits(hand, fresh, pairs)
    out["variant_words"] = {
        name: word_hits(hand, lines, pairs)
        for name, lines in variants.items() if len(lines) == len(fresh)}
    # v1.0.54 (B760): the program's own score of each timing
    out["self"] = selfs
    # v1.0.59 (B779): the words laid anew inside the hand's lines
    if extras.get("hand_line_words"):
        out["hand_line_words"] = extras["hand_line_words"]
    # v1.0.75: seconds per step, and per line the error of its start, of
    # its first word and of its second
    out["steps"] = dict(extras.get("steps") or {})
    out["first_words"] = first_words(hand, fresh, pairs)
    # v1.0.91: against the owner's word timing of the original too
    if original_hand:
        twin = _regression_module().paired_lines(
            [str(line.get("text", "")) for line in original_hand],
            [line.text for line in fresh])
        if twin:
            out["original"] = {
                "starts": [round(float(fresh[j].start), 3) for _i, j in twin],
                "hand": [round(_start(original_hand[i]), 3)
                         for i, _j in twin],
                "lines": len(original_hand),
                "words": word_hits(original_hand, fresh, twin)}
    return out


def first_words(hand: list[dict], lines: list, pairs) -> list[list]:
    """``[[line error, first word error, second word error or None],
    ...]`` per paired line (made minus hand, seconds). Tells whether a
    line that starts early has its first word early only, or all."""
    out = []
    for i, j in pairs:
        made = _word_starts(lines[j])
        pieces = as_words([hand[i]])[0].get("syllables") or ()
        if not made or not pieces:
            continue
        first = round(made[0] - float(pieces[0]["start"]), 3)
        second = round(made[1] - float(pieces[1]["start"]), 3) \
            if len(made) > 1 and len(pieces) > 1 else None
        out.append([round(float(lines[j].start) - _start_of(hand[i]), 3),
                    first, second])
    return out


def _start_of(line: dict) -> float:
    from .front_to_back import _start

    return float(_start(line))


def word_hits(hand: list[dict], lines: list, pairs) -> list[int]:
    """``[compared, within 0.3 s]`` over the words of the paired lines
    whose word count matches the hand's."""
    compared = within = 0
    for i, j in pairs:
        starts = _word_starts(lines[j])
        pieces = as_words([hand[i]])[0].get("syllables") or ()
        if len(starts) != len(pieces):
            continue
        for a, b in zip(starts, pieces):
            compared += 1
            within += abs(a - float(b["start"])) <= 0.3
    return [compared, within]


def sung_by_hand(fresh: list, pairs: list[tuple[int, int]],
                 coupling: dict | None) -> dict[int, str]:
    """B746: per hand line the text of the original's line its made line
    is coupled to."""
    if not coupling:
        return {}
    items = coupling.get("original_items") or []
    mapping = coupling.get("mapping") or {}
    out = {}
    for hand_index, made_index in pairs:
        item = mapping.get(getattr(fresh[made_index], "index", None))
        if item is not None and 0 <= int(item) < len(items):
            out[hand_index] = items[int(item)]["text"]
    return out


def heard_check(hand: list[dict], heard: list[tuple[str, float]],
                coupling: dict | None = None) -> dict:
    """B743: how many words Whisper heard, how many of them are words of
    the hand timing's text, and the shift between the two that makes the
    most of them meet (a time line that is off shows here)."""
    words = {w for line in hand for w in _norm(line.get("text", ""))}
    out = {"heard": len(heard),
           "in_text": round(sum(1 for w, _at in heard if w in words)
                            / len(heard), 3) if heard else None}
    # B746: and in the original's text (what is sung in the original)
    sung = {w for item in (coupling or {}).get("original_items") or ()
            for w in _norm(item.get("text", ""))}
    if heard and sung:
        out["in_original"] = round(sum(1 for w, _at in heard if w in sung)
                                   / len(heard), 3)
    from .front_to_back import _start

    starts = sorted(_start(line) for line in hand if line.get("syllables"))
    if heard and starts:
        import numpy as np

        times = np.array([at for _w, at in heard])[:, None]
        lines = np.array(starts)[None, :]

        def near(shift: float) -> int:
            return int((np.abs(times + shift - lines) <= 3.0).any(axis=1)
                       .sum())

        best = max(((near(k / 2), k / 2) for k in range(-60, 61)),
                   key=lambda item: (item[0], -abs(item[1])))
        out.update(best_shift=best[1], near_best=best[0],
                   near_zero=near(0.0))
    return out


def figures(rows: list[dict]) -> dict:
    """Lines, share within 0.3 s, capped mean error, lines > 2 s off."""
    from .front_to_back import CAP_S, WRONG_S

    errors = [abs(now - truth) for row in rows
              for now, truth in zip(row["starts"], row["hand"])]
    if not errors:
        return {"songs": len(rows), "lines": 0}
    return {"songs": len(rows), "lines": len(errors),
            "within": 100.0 * sum(e <= WRONG_S for e in errors) / len(errors),
            "capped": statistics.mean(min(e, CAP_S) for e in errors),
            "runaway": sum(e > CAP_S for e in errors)}


def report_text(results: dict, songs: list[dict], version: str) -> str:
    lines = ["## " + t("jamendo_trial_title"), "",
             t("jamendo_trial_intro").format(count=len(songs)), "",
             t("jamendo_trial_cols"), "| --- |" + " ---: |" * 6]
    for variant in VARIANTS:
        groups: dict[str, list] = {}
        failed: dict[str, int] = {}
        for song in songs:
            row = results.get(f"{song['name']}|{variant}|{version}")
            language = song.get("language") or "?"
            if not row or "failed" in row:
                failed[language] = failed.get(language, 0) + 1
                continue
            groups.setdefault(language, []).append(row)
        everything = [row for rows in groups.values() for row in rows]
        # A language whose songs all failed still gets its row.
        languages = sorted(set(groups) | set(failed))
        for label, rows in [(name, groups.get(name, []))
                            for name in languages] + [
                (t("jamendo_trial_all"), everything)]:
            found = figures(rows)
            fails = sum(failed.values()) if rows is everything \
                else failed.get(label, 0)
            if not found.get("lines"):
                lines.append(f"| {label} | {found['songs']} | 0 | - | - | - "
                             f"| {fails} |")
                continue
            lines.append(f"| {label} | {found['songs']} | {found['lines']} "
                         f"| {found['within']:.1f}% | {found['capped']:.3f} "
                         f"| {found['runaway']} | {fails} |")
    lines += ["", t("jamendo_trial_legend")]
    lines += variants_text(results, songs, version)
    lines += noise_text(results, songs, version)
    lines += words_text(results, songs, version)
    lines += hand_words_text(results, songs, version)
    lines += drift_text(results, songs, version)
    lines += self_text(results, songs, version)
    lines += causes_text(results, songs, version)
    lines += first_words_text(results, songs, version)
    lines += steps_text(results, songs, version)
    return "\n".join(lines)


def first_words_text(results: dict, songs: list[dict], version: str
                     ) -> list[str]:
    """v1.0.75: of the lines that start 0.3 to 1 s early or late, how
    many have their first word off while the second is on time - the
    first word stretched over a breath or the end of the line before."""
    rows = [results.get(f"{song['name']}|baseline|{version}") or {}
            for song in songs]
    found = [item for row in rows for item in row.get("first_words") or []]
    if not found:
        return []
    out = ["", "### " + t("first_words_title"), "", t("first_words_cols"),
           "| --- | ---: | ---: | ---: |"]
    for label, test in ((t("first_words_early"),
                         lambda e: -1.0 <= e < -0.3),
                        (t("first_words_late"), lambda e: 0.3 < e <= 1.0)):
        lines = [item for item in found if test(item[0])]
        alone = sum(1 for item in lines if item[2] is not None
                    and abs(item[2]) <= 0.3)
        both = sum(1 for item in lines if item[2] is not None
                   and abs(item[2]) > 0.3)
        out.append(f"| {label} | {len(lines)} | {alone} | {both} |")
    out += ["", t("first_words_legend")]
    return out


#: v1.0.75: the steps of a round in the order they come.
STEP_ORDER = ("separate", "whisper", "coupling", "timing", "variants",
              "hand_words")


def steps_text(results: dict, songs: list[dict], version: str
               ) -> list[str]:
    """v1.0.75: minutes per step of a round, per computer - where the
    time of the test goes."""
    rows = [results.get(f"{song['name']}|baseline|{version}") or {}
            for song in songs]
    rows = [row for row in rows if row.get("steps")]
    if not rows:
        return []
    by_worker: dict[str, list] = {}
    for row in rows:
        by_worker.setdefault(row.get("worker") or "?", []).append(row)
    out = ["", "### " + t("steps_title"), "",
           "| " + t("steps_worker") + " | " + t("steps_rounds") + " | "
           + " | ".join(t(f"steps_{name}") for name in STEP_ORDER)
           + " | " + t("steps_total") + " |",
           "| --- | ---: |" + " ---: |" * (len(STEP_ORDER) + 1)]
    for worker, group in sorted(by_worker.items(), key=lambda item: -len(
            item[1])):
        cells = []
        for name in STEP_ORDER:
            values = [row["steps"].get(name, 0.0) for row in group]
            cells.append(f"{sum(values) / len(values) / 60:.1f}")
        total = sum(row.get("seconds", 0.0) for row in group) / len(group)
        out.append(f"| {worker} | {len(group)} | " + " | ".join(cells)
                   + f" | {total / 60:.1f} |")
    out += ["", t("steps_legend")]
    return out


def _within(starts, hand) -> float | None:
    errors = [abs(a - b) for a, b in zip(starts or (), hand or ())]
    return 100.0 * sum(1 for e in errors if e <= 0.3) / len(errors) \
        if errors else None


def words_text(results: dict, songs: list[dict], version: str
               ) -> list[str]:
    """v1.0.54: the words within 0.3 s, the program and each variant -
    a variant that moves words and not lines (B752, B756, B758) shows
    here."""
    rows = [results.get(f"{song['name']}|baseline|{version}") or {}
            for song in songs]
    rows = [row for row in rows if row.get("words")]
    if not rows:
        return []

    def share(pairs):
        compared = sum(p[0] for p in pairs)
        return (100.0 * sum(p[1] for p in pairs) / compared, compared) \
            if compared else (None, 0)

    out = ["", "### " + t("words_variants_title"), "",
           t("words_variants_cols"), "| --- | ---: | ---: |"]
    value, count = share([row["words"] for row in rows])
    if value is None:
        return []
    out.append(f"| {t('jamendo_variant_now')} | {count} | {value:.1f}% |")
    names = sorted({n for row in rows for n in row.get("variant_words", {})})
    for name in names:
        value, count = share([row["variant_words"][name] for row in rows
                              if name in row.get("variant_words", {})])
        if value is not None:
            out.append(f"| {variant_label(name)} | {count} | "
                       f"{value:.1f}% |")
    return out


def hand_line_totals(results: dict, songs: list[dict] | None = None,
                     version: str | None = None) -> dict | None:
    """B779: the words within 0.3 s inside the hand's lines, scaled
    along and laid anew, over the songs of one run (``version``: the
    newest that has the measure when not given)."""
    rows = [(key, row) for key, row in results.items()
            if isinstance(row, dict) and row.get("hand_line_words")
            and key.count("|") >= 2]
    if version is None:
        versions = sorted({key.split("|")[2] for key, _row in rows},
                          key=_version_key)
        if not versions:
            return None
        version = versions[-1]
    names = {song["name"] for song in songs} if songs else None
    picked = [row["hand_line_words"] for key, row in rows
              if key.split("|")[2] == version
              and (names is None or key.split("|")[0] in names)]
    if not picked:
        return None
    out = {"version": version, "songs": len(picked)}
    for way in ("scaled", "retimed"):
        compared = sum(item[way][0] for item in picked if way in item)
        within = sum(item[way][1] for item in picked if way in item)
        out[way] = round(100.0 * within / compared, 1) if compared else None
        out["words"] = compared
    out["better"] = sum(1 for item in picked
                        if item["retimed"][1] > item["scaled"][1])
    out["worse"] = sum(1 for item in picked
                       if item["retimed"][1] < item["scaled"][1])
    return out


def hand_words_text(results: dict, songs: list[dict], version: str
                    ) -> list[str]:
    """B779 in the report."""
    found = hand_line_totals(results, songs, version)
    if not found or found.get("scaled") is None:
        return []
    return ["", "### " + t("hand_words_title"), "",
            t("hand_words_line").format(**found)]


def drift_text(results: dict, songs: list[dict], version: str
               ) -> list[str]:
    """B761: this run beside the run before it, song by song - on the
    same computer and on another. The difference on another computer is
    the noise a comparison between versions carries."""
    import statistics

    older = sorted({key.split("|")[2] for key in results
                    if key.count("|") >= 2 and key.split("|")[1] ==
                    "baseline"} - {version}, key=_version_key)
    older = [v for v in older if _version_key(v) < _version_key(version)]
    if not older:
        return []
    before = older[-1]
    same, other = [], []
    for song in songs:
        now = results.get(f"{song['name']}|baseline|{version}") or {}
        then = results.get(f"{song['name']}|baseline|{before}") or {}
        a, b = _within(now.get("starts"), now.get("hand")), \
            _within(then.get("starts"), then.get("hand"))
        if a is None or b is None:
            continue
        (same if now.get("worker") == then.get("worker") else
         other).append(a - b)
    if not same and not other:
        return []

    def say(values):
        if not values:
            return "-"
        return t("run_drift_values").format(
            count=len(values), mean=statistics.mean(values),
            spread=statistics.median(abs(v) for v in values))

    return ["", "### " + t("run_drift_title").format(before=before), "",
            t("run_drift_same").format(values=say(same)),
            t("run_drift_other").format(values=say(other)), "",
            t("run_drift_legend")]


def _rank(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=lambda n: values[n])
    out = [0.0] * len(values)
    for position, n in enumerate(order):
        out[n] = float(position)
    return out


def spearman(a: list[float], b: list[float]) -> float | None:
    if len(a) < 5:
        return None
    import statistics

    ra, rb = _rank(a), _rank(b)
    try:
        return statistics.correlation(ra, rb)
    except statistics.StatisticsError:
        return None


def self_text(results: dict, songs: list[dict], version: str
              ) -> list[str]:
    """B760: does the program's own score know better from worse? Per
    variant: how often its change in the own score has the sign of its
    change against the hand, and what choosing per song by the own score
    would give, beside always the program, always the variant, and the
    best per song (known only with the hand)."""
    rows = [results.get(f"{song['name']}|baseline|{version}") or {}
            for song in songs]
    rows = [row for row in rows if (row.get("self") or {}).get("baseline")]
    if not rows:
        return []
    from .self_score import CHOOSE_BY as key
    scores = [_within(row["starts"], row["hand"]) for row in rows]
    own = [row["self"]["baseline"].get(key) for row in rows]
    pairs = [(a, b) for a, b in zip(own, scores)
             if a is not None and b is not None]
    rho = spearman([p[0] for p in pairs], [p[1] for p in pairs])
    out = ["", "### " + t("self_score_title"), "",
           t("self_score_songs").format(
               rho="-" if rho is None else f"{rho:+.2f}", songs=len(pairs)),
           "", t("self_score_cols"),
           "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    names = sorted({n for row in rows for n in row.get("variants", {})
                    if n in row["self"] and n != "self_choice"})
    for name in names:
        base_sum = var_sum = chosen_sum = best_sum = 0.0
        count = agree = decided = 0
        parts = {"heard": [0, 0], "onset": [0, 0], "rise": [0, 0]}
        for row, base in zip(rows, scores):
            mine = row["variants"].get(name)
            theirs = row["self"].get(name) or {}
            if mine is None or base is None or key not in theirs:
                continue
            value = _within(mine, row["hand"])
            if value is None:
                continue
            count += 1
            delta = value - base
            own_delta = theirs[key] - row["self"]["baseline"][key]
            base_sum += base
            var_sum += value
            best_sum += max(base, value)
            chosen_sum += value if own_delta > 0 else base
            if abs(delta) > 0.5 and abs(own_delta) > 1e-6:
                decided += 1
                agree += (delta > 0) == (own_delta > 0)
            for part, tally in parts.items():
                a = theirs.get(part)
                b = row["self"]["baseline"].get(part)
                if a is None or b is None or abs(delta) <= 0.5 or \
                        abs(a - b) < 1e-6:
                    continue
                tally[0] += 1
                tally[1] += (delta > 0) == (a > b)
        if not count:
            continue
        part_text = " ".join(
            f"{part[0]}:{100 * v[1] / v[0]:.0f}%" if v[0] else f"{part[0]}:-"
            for part, v in parts.items())
        out.append(
            f"| {variant_label(name)} | {count} | "
            f"{(100 * agree / decided) if decided else 0:.0f}% ({decided}) | "
            f"{base_sum / count:.1f}% | {var_sum / count:.1f}% | "
            f"{chosen_sum / count:.1f}% | {best_sum / count:.1f}% | "
            f"{part_text} |")
    # all variants at once: per song the timing with the highest own score
    picked, plain, ceiling = [], [], []
    for row, base in zip(rows, scores):
        if base is None or key not in row["self"]["baseline"]:
            continue
        options = [(row["self"]["baseline"][key], base)]
        for name in names:
            mine = row["variants"].get(name)
            theirs = row["self"].get(name) or {}
            value = _within(mine, row["hand"]) if mine else None
            if value is not None and key in theirs:
                options.append((theirs[key], value))
        plain.append(base)
        picked.append(max(options, key=lambda o: o[0])[1])
        ceiling.append(max(o[1] for o in options))
    if plain:
        out.append(f"| {t('self_score_all')} | {len(plain)} | - | "
                   f"{sum(plain) / len(plain):.1f}% | - | "
                   f"{sum(picked) / len(picked):.1f}% | "
                   f"{sum(ceiling) / len(ceiling):.1f}% | - |")
    return out + ["", t("self_score_legend")]


#: B753: two repeated lines whose gaps differ more than this are sung
#: differently, not timed differently by hand.
NOISE_CUT_S = 1.0
#: B753: fewer pairs than this give no margin for a song.
NOISE_LEAST = 3


def noise_pairs(lines: list[dict]) -> list[float]:
    """B753: how much the hand timing of a repeat differs from its twin.

    Two lines in a row whose text comes back later as two lines in a row
    (a chorus): the gap between them is the music's, the same both times.
    What differs is the hand (and a singer singing it differently): per
    pair ``(b2 - a2) - (b1 - a1)``, with the hand's error in each of the
    four starts."""
    texts = [" ".join(_norm(line.get("text", ""))) for line in lines]
    starts = [line.get("hand") for line in lines]
    found = []
    for i in range(len(lines) - 1):
        if not texts[i] or not texts[i + 1] or None in (starts[i],
                                                        starts[i + 1]):
            continue
        for j in range(i + 1, len(lines) - 1):
            if texts[j] == texts[i] and texts[j + 1] == texts[i + 1] \
                    and None not in (starts[j], starts[j + 1]):
                d = (starts[j + 1] - starts[j]) - (starts[i + 1] - starts[i])
                if abs(d) <= NOISE_CUT_S:
                    found.append(float(d))
    return found


def hand_margin(pairs: list[float]) -> float | None:
    """B753: the hand's error per start (seconds, one sigma): a pair holds
    four starts, so its spread is twice that of one; robust (MAD)."""
    if len(pairs) < NOISE_LEAST:
        return None
    import statistics

    middle = statistics.median(pairs)
    mad = statistics.median(abs(d - middle) for d in pairs)
    return round(1.4826 * mad / 2.0, 3)


def noise_text(results: dict, songs: list[dict], version: str
               ) -> list[str]:
    """B753: the margin of the hand timing, from its own repeats, and how
    many lines the program puts within that margin."""
    out_rows, everything = [], []
    inside = total = 0
    for song in songs:
        found = results.get(f"{song['name']}|baseline|{version}") or {}
        diagnosis = found.get("diagnosis") or {}
        pairs = noise_pairs(diagnosis.get("lines") or [])
        everything += pairs
        margin = hand_margin(pairs)
        if margin is None:
            continue
        allowed = max(0.3, 2.0 * margin)
        errors = [abs(a - b) for a, b in zip(found.get("starts") or (),
                                              found.get("hand") or ())]
        song_in = sum(1 for e in errors if e <= allowed)
        inside += song_in
        total += len(errors)
        share = 100.0 * song_in / len(errors) if errors else 0.0
        out_rows.append(f"| {song['name']} | {len(pairs)} | {margin:.3f} | "
                        f"{allowed:.2f} | {share:.1f}% |")
    margin = hand_margin(everything)
    if margin is None:
        return []
    out = ["", "### " + t("hand_margin_title"), "",
           t("hand_margin_all").format(margin=margin, pairs=len(everything),
                                       share=(100.0 * inside / total)
                                       if total else 0.0), "",
           t("hand_margin_cols"), "| --- | ---: | ---: | ---: | ---: |"]
    return out + out_rows + ["", t("hand_margin_legend")]


def variants_text(results: dict, songs: list[dict], version: str
                  ) -> list[str]:
    """B742: the program as it is beside each variant, on the songs that
    have them all - the same lines, so the difference is the variant's."""
    rows = [results.get(f"{song['name']}|baseline|{version}") or {}
            for song in songs]
    rows = [row for row in rows if row.get("variants")]
    if not rows:
        return []
    # v1.0.55: a variant missing on some songs (skipped for want of room
    # on a computer) is shown on the songs that have it
    names = [n for n in list(MEASURED_VARIANTS) + ["all_models",
                                                    "self_choice"]
             if any(n in row["variants"] for row in rows)]
    out = ["", "### " + t("jamendo_variants_title"), "",
           t("jamendo_variants_cols"), "| --- | ---: | ---: | ---: | ---: "
           "| ---: |"]
    base = figures(rows)
    out.append(f"| {t('jamendo_variant_now')} | {base['lines']} | "
               f"{base['within']:.1f}% | {base['capped']:.3f} | "
               f"{base['runaway']} | - |")
    for name in names:
        having = [row for row in rows if name in row["variants"]]
        moved = [dict(row, starts=row["variants"][name]) for row in having]
        found = figures(moved)
        better = worse = 0
        for row in having:
            for now, other, truth in zip(row["starts"], row["variants"][name],
                                         row["hand"]):
                before, after = abs(now - truth), abs(other - truth)
                better += after < before - 0.1
                worse += after > before + 0.1
        label = variant_label(name)
        out.append(f"| {label} | {found['lines']} | "
                   f"{found['within']:.1f}% | {found['capped']:.3f} | "
                   f"{found['runaway']} | +{better} / -{worse} |")
    out += ["", t("jamendo_variants_legend")]
    return out


def causes_text(results: dict, songs: list[dict], version: str) -> list[str]:
    """Where and why lines go wrong (B711): the causes, per language, the
    words, and the songs that went worst with their main cause."""
    rows: dict[str, dict] = {}
    words = [0, 0]
    worst = []
    for song in songs:
        found = results.get(f"{song['name']}|baseline|{version}") or {}
        diagnosis = found.get("diagnosis")
        if not diagnosis:
            continue
        language = song.get("language") or "?"
        for place in (language, t("jamendo_trial_all")):
            counts = rows.setdefault(place, {})
            for cause, count in diagnosis["causes"].items():
                counts[cause] = counts.get(cause, 0) + int(count)
        words[0] += int(diagnosis.get("words_compared", 0))
        words[1] += int(diagnosis.get("words_within", 0))
        total = sum(diagnosis["causes"].values()) or 1
        good = diagnosis["causes"].get("ok", 0) / total
        bad = {c: n for c, n in diagnosis["causes"].items() if c != "ok"}
        main = max(bad, key=bad.get) if bad and max(bad.values()) else "-"
        worst.append((good, song["name"], language, main))
    if not rows:
        return []
    causes = list(CAUSES) + ["missing"]
    out = ["", "### " + t("jamendo_causes_title"), "",
           "| " + t("jamendo_causes_language") + " | " + " | ".join(
               t(f"jamendo_cause_{c}") for c in causes) + " |",
           "| --- |" + " ---: |" * len(causes)]
    for place, counts in sorted(rows.items(),
                                key=lambda item: item[0] ==
                                t("jamendo_trial_all")):
        total = sum(counts.values()) or 1
        out.append(f"| {place} | " + " | ".join(
            f"{100.0 * counts.get(c, 0) / total:.0f}%" for c in causes)
            + " |")
    if words[0]:
        out += ["", t("jamendo_words_within").format(
            share=f"{100.0 * words[1] / words[0]:.1f}%", count=words[0])]
    out += ["", t("jamendo_worst_title"), "",
            t("jamendo_worst_cols"), "| --- | --- | ---: | --- |"]
    for good, name, language, main in sorted(worst)[:10]:
        out.append(f"| {name[:50]} | {language} | {100.0 * good:.0f}% | "
                   f"{t(f'jamendo_cause_{main}') if main != '-' else '-'} |")
    out += ["", t("jamendo_causes_legend")]
    return out


QUICK_CODE = "1.5.25"
FULL_CODE = "1.5.26"


def quick_set(queue, songs: list[dict], results: dict) -> list[dict]:
    """v1.0.75: the quick set - :data:`QUICK_PER_LANGUAGE` songs per
    language, chosen once and kept (``quick_set.json``) so every run
    measures the same: from the newest results, the two worst, the best
    and two in the middle; without results the first by name."""
    path = data_dir(queue) / QUICK_FILE
    try:
        names = set(json.loads(path.read_text(encoding="utf-8")))
        chosen = [song for song in songs if song["name"] in names]
        if chosen:
            return chosen
    except (OSError, ValueError):
        pass
    newest = {}
    for key, row in results.items():
        name, _variant, version = (key.split("|") + ["", ""])[:3]
        if "failed" in row or not row.get("starts"):
            continue
        if name not in newest or _version_key(version) > \
                _version_key(newest[name][0]):
            newest[name] = (version, _within(row["starts"], row["hand"]))
    chosen = []
    by_language: dict[str, list] = {}
    for song in songs:
        by_language.setdefault(song.get("language") or "?", []).append(song)
    for language, group in sorted(by_language.items()):
        scored = sorted(group, key=lambda song: (
            (newest.get(song["name"]) or (None, None))[1] is None,
            (newest.get(song["name"]) or (None, 0.0))[1] or 0.0,
            song["name"]))
        if all(newest.get(song["name"]) is None for song in group):
            picked = sorted(group, key=lambda song: song["name"])[
                :QUICK_PER_LANGUAGE]
        else:
            middle = len(scored) // 2
            order = [0, 1, len(scored) - 1, middle, middle + 1]
            picked = []
            for number in order:
                if 0 <= number < len(scored) and \
                        scored[number] not in picked:
                    picked.append(scored[number])
            picked = picked[:QUICK_PER_LANGUAGE]
        chosen += picked
    try:
        path.write_text(json.dumps(sorted(song["name"] for song in chosen)),
                        encoding="utf-8")
    except OSError:
        pass
    return chosen


def run_quick(context, report, cancelled) -> str:
    """1.5.25 (v1.0.75): 1.5.16 on the quick set."""
    return run(context, report, cancelled, quick=True)


def run_full(context, report, cancelled) -> str:
    """1.5.26 (v1.0.75): 1.5.16 with every variant measured."""
    return run(context, report, cancelled, full=True)


def run(context, report, cancelled, quick: bool = False,
        full: bool = False) -> str:
    """1.5.16 itself, through the work queue. v1.0.75: on the quick set
    (``quick``, 1.5.25) or with every variant (``full``, 1.5.26)."""
    from . import __version__, test_panel, work_queue
    from .separation_trial import local_capabilities

    code = QUICK_CODE if quick else FULL_CODE if full else "1.5.16"
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(
        queue, code, __version__, test_panel.REMEASURE)
    try:
        songs = prepare(queue, report)
    except Exception as exc:  # noqa: BLE001 - no data, no test
        logger.exception(t("jamendo_trial_no_data"))
        return t("jamendo_trial_no_data") + f" ({str(exc)[:200]})"
    store_path = data_dir(queue) / "results.json"
    try:
        results = json.loads(store_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        results = {}
    if quick:
        songs = quick_set(queue, songs, results)
    if test_panel.REMEASURE:
        results = {key: value for key, value in results.items()
                   if not key.endswith("|" + version)}
    jobs = []
    for variant in VARIANTS:
        for song in songs:
            key = f"{song['name']}|{variant}|{version}"
            if key in results and "failed" not in results[key] and \
                    (not full or len(results[key].get("variants") or {})
                     >= len(variant_changes(True))):
                continue
            folder = data_dir(queue) / song["folder"]
            jobs.append({"id": work_queue.job_id("jam|" + key),
                         "prefer": last_worker(results, song["name"],
                                               variant),
                         "kind": JOB_KIND, "class": f"jam:{variant}",
                         "needs": ["ffmpeg", "demucs", "whisper",
                                   queue.ram_need(f"jam:{variant}")],
                         "label": f"{song['name']} ({song['language']})",
                         "payload": {"key": key, "language": song["language"],
                                     "all_variants": full,
                                     "folder": Path("..").joinpath(
                                         folder.relative_to(
                                             queue.root.parent)).as_posix()}})
    steps = test_panel.Steps(report, code, len(jobs),
                             plan=[job["class"] for job in jobs],
                             forecast=work_queue.forecaster(queue,
                                                            version))
    ids = {job["id"] for job in jobs}

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        result = dict(answer.get("result") or {})
        result["worker"] = answer.get("worker", "")
        key = job["payload"]["key"]
        earlier = results.get(key)
        if not ("failed" in result and earlier and "failed" not in earlier):
            results[key] = result
            try:
                store_path.write_text(json.dumps(results), encoding="utf-8")
            except OSError:
                pass
        if job["id"] in ids:
            ids.discard(job["id"])
            steps.tick(kind=job.get("class"))
            report(0, f"{job.get('label', '')}  ({result['worker']})")

    handlers = {JOB_KIND: run_round}
    work_queue.run_jobs(queue, jobs, version, handlers, on_answer,
                        cancelled,
                        local_accept=work_queue.accept_for(
                            local_capabilities(), handlers),
                        can=sorted(local_capabilities()),
                        test=code, useful=lambda answer: bool(
                            (answer.get("result") or {}).get("starts")))
    return report_text(results, songs, version)


# -- 1.5.22: the owner's own songs the same way, through the helpers -------------------------

OWN_CODE = "1.5.22"


#: v1.0.55: the own songs with a hand timing per word (the others are
#: timed per line) - set in the settings, kept beside the test data.
WORD_TIMED_FILE = "word_timed.json"


def word_timed(queue) -> set[str]:
    from . import work_queue

    try:
        data = json.loads((work_queue.data_root(queue) / WORD_TIMED_FILE)
                          .read_text(encoding="utf-8"))
        return {str(name) for name in data} if isinstance(data, list) \
            else set()
    except (OSError, ValueError):
        return set()


def set_word_timed(queue, names) -> None:
    from . import work_queue

    path = work_queue.data_root(queue) / WORD_TIMED_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(sorted(set(names)), ensure_ascii=False),
                    encoding="utf-8")


def own_data_dir(queue) -> Path:
    from . import work_queue

    return work_queue.data_root(queue) / "own_front_to_back"


def own_folder(context, queue, song: str) -> Path | None:
    """The round's folder of an own song in the queue's files: its
    original, lyrics, karaoke text and hand timing (copies; the project
    itself is only read)."""
    from . import filesystem, karaoke_text, pipeline, song_text, work_queue
    from .front_to_back import _hand_lines

    project = pipeline.context_for_project(pipeline.read_only(context), song)
    hand = _hand_lines(project.paths.output_dir)
    original = filesystem.find_audio_file(project.paths.input_dir,
                                          pipeline.TRACK_ORIGINAL)
    lyrics = project.paths.input_dir / song_text.LYRICS_FILENAME
    if not hand or original is None or not lyrics.exists():
        return None
    folder = queue.files / "ftb" / work_queue.job_id(song)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("original" + original.suffix.lower())
    if not target.exists() or target.stat().st_size != \
            original.stat().st_size:
        shutil.copy2(original, target)
    shutil.copy2(lyrics, folder / "lyrics.txt")
    karaoke = project.paths.input_dir / karaoke_text.FILENAME
    if karaoke.exists():
        shutil.copy2(karaoke, folder / OWN_KARAOKE_TEXT)
    (folder / "hand.json").write_text(json.dumps(hand, ensure_ascii=False),
                                      encoding="utf-8")
    # v1.0.91: the owner's word timing of the original lyrics, when he
    # made one, as a second truth
    original_hand = original_hand_lines(pipeline.original_word_timing(project))
    target = folder / ORIGINAL_HAND
    if original_hand:
        target.write_text(json.dumps(original_hand, ensure_ascii=False),
                          encoding="utf-8")
    else:
        target.unlink(missing_ok=True)
    return folder


#: v1.0.91: the round's copy of the original's own word timing.
ORIGINAL_HAND = "hand_original.json"


def original_hand_lines(kept: list[dict]) -> list[dict]:
    """The kept word timing of the original lyrics
    (``timing_original.json``) as hand lines: per line its words, on the
    original recording's clock (``o_start``/``o_end``) where it has it -
    the clock the program's karaoke of the original is made on."""
    out = []
    for line in kept or ():
        words = []
        for word in line.get("words") or ():
            start = word.get("o_start", word.get("start"))
            end = word.get("o_end", word.get("end", start))
            if not isinstance(start, (int, float)):
                words = []
                break
            words.append({"text": str(word.get("text", "")),
                          "start": float(start),
                          "end": float(end if isinstance(end, (int, float))
                                       else start)})
        if words:
            out.append(_line(len(out), words))
    return out


def run_own(context, report, cancelled) -> str:
    """1.5.22 (v1.0.40): every own song with a hand timing made the
    normal way - the program as it is - and every line held against the
    hand timing with the cause of its error, like 1.5.16; through the
    work queue, so the helpers do the work."""
    from . import __version__, pipeline, test_panel, work_queue
    from .front_to_back import _inputs_of, songs_with_hand_timing
    from .separation_trial import _clear_files, local_capabilities

    songs = songs_with_hand_timing(context)
    if not songs:
        return t("front_to_back_nothing")
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, OWN_CODE, __version__,
                                     test_panel.REMEASURE)
    store_path = own_data_dir(queue) / "results.json"
    try:
        results = json.loads(store_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        results = {}
    jobs, listed = [], []
    for song in songs:
        key = f"{song}|baseline|{version}|{_inputs_of(context, song)}"
        project = pipeline.context_for_project(pipeline.read_only(context),
                                               song)
        language = str(project.store.get_meta("language_choice") or "")
        if not language:
            # v1.0.96: no language chosen - the one of the lyrics, for the
            # report and for Whisper (every own song stood as "?")
            language = lyrics_language(project)
        listed.append({"name": song, "language": language or "?",
                       "key": key})
        if key in results and "failed" not in results[key]:
            continue
        folder = own_folder(context, queue, song)
        if folder is None:
            continue
        jobs.append({"id": work_queue.job_id("own|" + key),
                     "prefer": last_worker(results, song, "baseline"),
                     "kind": JOB_KIND, "class": "own:baseline",
                     "needs": ["ffmpeg", "demucs", "whisper",
                               queue.ram_need("own:baseline")],
                     "label": song,
                     "payload": {"key": key, "language": language,
                                 "folder": Path("..").joinpath(
                                     folder.relative_to(
                                         queue.root.parent)).as_posix()}})
    steps = test_panel.Steps(report, OWN_CODE, len(jobs),
                             plan=[job["class"] for job in jobs],
                             forecast=work_queue.forecaster(queue, version))

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        result = dict(answer.get("result") or {})
        result["worker"] = answer.get("worker", "")
        key = job["payload"]["key"]
        earlier = results.get(key)
        if not ("failed" in result and earlier and "failed" not in earlier):
            results[key] = result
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
                            test=OWN_CODE, useful=lambda answer: bool(
                                (answer.get("result") or {}).get("starts")))
    _clear_files(queue, "ftb")
    return own_report(results, listed, word_timed(queue))


def original_text(results: dict, listed: list[dict]) -> str:
    """v1.0.91: the songs with the owner's word timing of the original,
    held against it: lines and words within 0.3 s."""
    rows = []
    for song in listed:
        found = (results.get(song["key"]) or {}).get("original")
        if not found:
            continue
        compared, within = (found.get("words") or [0, 0])[:2]
        line_share = _within(found.get("starts"), found.get("hand"))
        rows.append(f"| {song['name'][:50]} "
                    f"| {line_share:.0f}% ({len(found.get('hand') or [])}) "
                    if line_share is not None else
                    f"| {song['name'][:50]} | - ")
        rows[-1] += (f"| {100.0 * within / compared:.0f}% ({compared}) |"
                     if compared else "| - |")
    if not rows:
        return ""
    return "\n\n" + "\n".join(["### " + t("own_original_title"), "",
                                t("own_original_cols"),
                                "| --- | ---: | ---: |"] + rows
                               + ["", t("own_original_legend")])


def lyrics_language(project) -> str:
    """v1.0.96: the language of a project's lyrics, when it is clear."""
    from . import pipeline

    try:
        candidates = pipeline.language_candidates(project,
                                                  pipeline.TRACK_ORIGINAL)
    except Exception:  # noqa: BLE001 - no language then
        return ""
    if candidates and not pipeline.language_ambiguous(candidates) and \
            candidates[0][1] >= pipeline.LANGUAGE_MIN_PROB:
        return str(candidates[0][0])
    return ""


def own_report(results: dict, listed: list[dict],
               timed_words: set | frozenset = frozenset()) -> str:
    """The table of 1.5.16 and its causes, for the own songs. v1.0.55:
    the words are compared only for the songs the owner timed word by
    word (:func:`word_timed`); the others have a time per line, and
    their words were only spread over it."""
    by_key = {}
    for song in listed:
        found = results.get(song["key"])
        if found is not None:
            if song["name"] not in timed_words:
                found = {k: v for k, v in found.items()
                         if k not in ("words", "variant_words")}
                if isinstance(found.get("diagnosis"), dict):
                    found["diagnosis"] = dict(found["diagnosis"],
                                              words_compared=0,
                                              words_within=0)
            by_key[f"{song['name']}|baseline|own"] = found
    songs = [{"name": s["name"], "language": s["language"]} for s in listed]
    text = report_text(by_key, songs, "own") + original_text(results, listed)
    return text.replace("## " + t("jamendo_trial_title"),
                        "## " + t("own_trial_title"), 1).replace(
        t("jamendo_trial_intro").format(count=len(songs)),
        t("own_trial_intro").format(count=len(songs)), 1)
