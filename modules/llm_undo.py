"""v1.0.264: M.14 - the words the language model alone settled, opened
again (once).

The owner, 9 December, after E.23 (the model follows the lyrics; where
the lyrics differ from the disc it is right one time in six): "Moeten de
resultaten van c.16 worden teruggedraaid?" Its choice of the lyrics' word
counted as two votes until v1.0.264; on 9 December at 14:38 that settled
8 words of 8 discs (6 then complete, 1 moved to the discs at 100 %). Every
word settled from the answers of the language model alone (no other
reviewer answered the disc) goes back to what was read and is open again;
a disc moved to 100 % by it comes back beside the others. Its answer stays
as one vote.
"""
from __future__ import annotations

import json
import logging
import shutil
import time
from pathlib import Path

from . import library
from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.14"
STATE = "llm_undo.json"


def _llm_only(base: Path, file_name: str) -> dict:
    """``{word id: choice}`` of the model's answers to a disc no other
    reviewer answered (else empty)."""
    from . import open_words

    for folder in open_words.ANSWER_FOLDERS:
        if folder != open_words.LLM_ANSWERS and \
                (base / folder / file_name).exists():
            return {}
    try:
        found = json.loads((base / open_words.LLM_ANSWERS / file_name)
                           .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {key: str(value.get("choice") or "")
            for key, value in (found.get("answers") or {}).items()
            if isinstance(value, dict)}


def undo_song(song: dict, chosen: dict) -> int:
    """The words of ``song`` the model's ``chosen`` settled, back to what
    was read; how many."""
    from . import open_words

    undone = 0
    for line in song.get("lines") or []:
        for word in line.get("words") or []:
            if not str(word.get("confirmed") or "").startswith("task") or \
                    word.get("filled") != "task":
                continue
            choice = chosen.get(open_words.cd_word_id(line, word))
            if not choice or open_words._plain(choice) != \
                    open_words._plain(str(word.get("text") or "")):
                continue
            if word.get("read"):
                word["text"] = word.pop("read")
                word["syllables"] = [{"text": word["text"],
                                      "start": word.get("start"),
                                      "end": word.get("end")}]
            for key in ("confirmed", "filled"):
                word.pop(key, None)
            word["why"] = "llm_undone"
            undone += 1
    return undone


def _back(discs: Path, done: Path, name: str, media: Path) -> bool:
    """A disc moved to 100 % comes back beside the others; its timing goes
    aside (never deleted)."""
    from . import cdg_done, cdg_text

    try:
        for part in cdg_done._parts(done, name):
            target = discs / part.name
            if target.exists():
                return False
            library.move(part, target)
        timing = done / (Path(name).stem + ".timing.json")
        if timing.exists():
            aside = library.aside_of(media) / \
                f"llm_undone_{time.strftime('%Y%m%d')}"
            aside.mkdir(parents=True, exist_ok=True)
            shutil.move(str(timing), str(aside / timing.name))
        cdg_text.move_reading(done, done / name, discs, name)
    except OSError as exc:
        logger.warning(t("log_m14_back_failed"), name, exc)
        return False
    return True


def run(context, force: bool = False) -> dict:
    from . import cdg_done, cdg_text, cdg_truth, open_words, video_trial

    config = Path(context.paths.config_dir)
    counts = {"discs": 0, "words": 0, "back": 0}
    if not force and (config / STATE).exists():
        return counts
    discs = Path(video_trial.videos_folder(context)) / cdg_truth.CD_FOLDER
    tools = discs.parent.parent
    base = open_words.home(tools)
    done = cdg_done.read_folder(discs)
    try:
        names = sorted(p.name for p in (base / open_words.LLM_ANSWERS)
                       .glob(f"{open_words.CD}_*.json"))
    except OSError:
        names = []
    for file_name in names:
        chosen = _llm_only(base, file_name)
        if not chosen:
            continue
        stem = file_name[len(open_words.CD) + 1:-len(".json")]
        for place in (discs, done):
            disc = place / (stem + ".cdg")
            data = cdg_text.raw(place, disc)
            if not isinstance(data, dict) or \
                    not isinstance(data.get("song"), dict):
                continue
            undone = undo_song(data["song"], chosen)
            if not undone:
                continue
            numbers = dict(data.get("compare") or {})
            numbers["complete"] = ""
            try:
                cdg_text.save(place, disc, data["song"], numbers,
                              str(data.get("reader_version") or ""),
                              str(data.get("artist") or ""),
                              str(data.get("title") or ""))
            except OSError as exc:
                logger.warning(t("log_m14_back_failed"), disc.name, exc)
                continue
            counts["discs"] += 1
            counts["words"] += undone
            if place == done and _back(discs, done, disc.name,
                                       tools):
                counts["back"] += 1
    try:
        (config / STATE).write_text(json.dumps(
            {"at": time.time(), **counts}), encoding="utf-8")
    except OSError:
        pass
    logger.info(t("log_m14_done"), counts["discs"], counts["words"],
                counts["back"])
    return counts
