"""E.14 - the same song at 100 % as the truth for open words (v1.0.149).

The owner, 17 November: "Wat kan er nog meer gedaan worden aan wat er nu
open staat" - then "Bouw alles en start de tests". 23,109 open words of
karaoke CDs and 6,974 of KaraFun videos belong to a song of which another
CD or video with the same name is at 100 % (``karaokecd_read``,
``karafun_read``); its text is checked.

The rule measured: the word's line is looked for in the other song by the
words around the word (one on each side, or two on the one side at the
start or end of a line); where they match, the other song's word there is
what it says. Said only when every place found in every other song says
the same. Held against the words two reviewers chose alike (as E.13), per
kind of match (artist and title, or only the title), and whether the
other song confirms the disc's own reading or would change it. The
words still open that it would settle (the other song's word among those
offered) are counted for the CDs and the videos. Only measured: the
program does not use it before the owner says so.
"""
from __future__ import annotations

import json
import logging
import re
from collections import Counter
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.14"
TIMING = ".timing.json"
#: The kinds of match, in the report's order.
FULL, TITLE = "full", "title"
#: Where the measurements go, beside the open words.
MEASURED = "measured"
#: The other song's word against the disc's own reading.
SAME, OTHER = "same", "other"
#: The media of the songs, and the other song of the other medium or of
#: the same one (17 November, a first look: 728 of 772 disagreements came
#: from another disc of the same song - the same pictures, the same
#: misreadings, at 100 % all the same).
CD, VIDEO = "cd", "video"
CROSS, SAME_MEDIUM = "cross", "same_medium"
#: The names in the report.
ROW_LABELS = {"full": "e14_row_full", "full_same": "e14_row_full_same",
              "full_other": "e14_row_full_other", "title": "e14_row_title",
              "title_same": "e14_row_title_same",
              "title_other": "e14_row_title_other"}
MEDIUM_LABELS = {CROSS: "e14_medium_cross",
                 SAME_MEDIUM: "e14_medium_same_medium"}
KIND_LABELS = {CD: "e14_kind_cd", VIDEO: "e14_kind_video"}


def _plain(text: str) -> str:
    from . import open_words

    return open_words._plain(str(text or ""))


def _names(stem: str) -> tuple[str, str]:
    """``(artist and title, title)`` of a file name, plain."""
    def clean(text: str) -> str:
        text = re.sub(r"\(.*?\)|\[.*?\]", " ", text.lower())
        text = re.sub(r"\bkaraoke\b|\bversion\b|\bkarafun\b", " ", text)
        return re.sub(r"[^0-9a-z]+", "", text)

    artist, _sep, title = str(stem).partition(" - ")
    if not title:
        artist, title = "", artist
    return clean(artist) + "|" + clean(title), clean(title)


def counterparts(folders: dict) -> dict:
    """``{"full": {key: [(stem, medium, lines)]}, "title": {...}}`` of the
    songs at 100 % (``folders``: medium -> folder): ``lines`` the plain
    words of each line."""
    found: dict = {FULL: {}, TITLE: {}}
    for medium, folder in folders.items():
        try:
            paths = sorted(Path(folder).glob("*" + TIMING))
        except OSError:
            continue
        for path in paths:
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            lines = [[_plain(word.get("text")) for word in
                      line.get("words") or []]
                     for line in (data.get("lines") or [])
                     if isinstance(line, dict)]
            lines = [[w for w in line if w] for line in lines]
            if not any(lines):
                continue
            stem = path.name[:-len(TIMING)]
            full, title = _names(stem)
            found[FULL].setdefault(full, []).append((stem, medium, lines))
            found[TITLE].setdefault(title, []).append((stem, medium, lines))
    return found


def said_by(words: list[str], index: int, lines: list) -> set[str]:
    """What one other song has where the words around ``words[index]``
    fit (one on each side, or two on the one side at the start or end of
    a line)."""
    left = words[index - 1] if index > 0 else None
    right = words[index + 1] if index + 1 < len(words) else None
    said = set()
    if left is None and right is None:
        return said
    for line in lines:
        for spot in range(len(line)):
            if left is not None and right is not None:
                fits = 0 < spot < len(line) - 1 and \
                    line[spot - 1] == left and line[spot + 1] == right
            elif left is None:
                # the start of a line: two words to the right
                fits = spot == 0 and len(words) > index + 2 and \
                    line[1:3] == words[index + 1:index + 3]
            else:
                fits = spot == len(line) - 1 and index >= 2 and \
                    line[spot - 2:spot] == words[index - 2:index]
            if fits:
                said.add(line[spot])
    return said


def predict(words: list[str], index: int, others: list) -> str:
    """What the other songs say for ``words[index]``; "" when they say
    nothing or do not agree."""
    said = set()
    for _stem, _medium, lines in others:
        said |= said_by(words, index, lines)
    return said.pop() if len(said) == 1 else ""


def twin_conflicts(items, index: dict) -> dict[str, int]:
    """v1.0.152 (E.14 of 17 November: another disc of the same song at
    100 % said what the reviewers did not choose for 777 of 1,627 words):
    per disc at 100 %, the words where a disc of the same artist and title
    has a word two reviewers chose otherwise."""
    found: dict[str, int] = {}
    for stem, words, place, right, _own in items:
        kind, others = _others(index, stem, CD, cross=False)
        if kind != FULL:
            continue
        for other, _medium, lines in others:
            said = said_by(words, place, lines)
            if said and right not in said:
                found[other] = found.get(other, 0) + 1
    return found


def _others(index: dict, stem: str, medium: str, cross: bool = True
            ) -> tuple[str, list]:
    """The other songs of ``stem``: of the other medium (``cross``) or of
    the same one; by artist and title, else by title."""
    full, title = _names(stem)
    for kind, key in ((FULL, full), (TITLE, title)):
        mine = [item for item in index[kind].get(key, [])
                if (item[1] != medium) == cross and
                not (item[0] == stem and item[1] == medium)]
        if mine:
            return kind, mine
    return "", []


# -- the truth: the words two reviewers chose alike --------------------------------------------

def kept_songs(discs_folder: Path) -> dict:
    """``{answer file name: kept reading}`` of every disc read (those not
    at 100 % and those at 100 %)."""
    from . import cdg_done, cdg_text, open_words

    found = {}
    for folder in (cdg_text.folder_of(discs_folder),
                   cdg_done.read_folder(discs_folder)):
        try:
            paths = list(Path(folder).glob("*.json"))
        except OSError:
            continue
        for path in paths:
            if path.name.endswith(TIMING):
                continue
            found.setdefault(open_words._file_name(open_words.CD, path.stem),
                             path)
    return found


def truth_songs(tools: Path, discs_folder: Path, cancelled=lambda: False,
                least: int = 2):
    """``(stem, song, {word id: truth})`` of every disc with words two
    reviewers chose alike."""
    from . import open_words

    kept = kept_songs(discs_folder)
    base = open_words.home(tools)
    names = set()
    for folder in open_words.ANSWER_FOLDERS:
        try:
            names |= {p.name for p in (base / folder).glob("cd_*.json")}
        except OSError:
            pass
    for file_name in sorted(names):
        if cancelled():
            return
        path = kept.get(file_name)
        if path is None:
            continue
        given = open_words.answers(tools, open_words.CD, path.stem)
        sure = {key: str(value.get("choice") or "")
                for key, value in (given.get("answers") or {}).items()
                if int(value.get("votes") or 1) >= least and
                value.get("choice")}
        if not sure:
            continue
        try:
            song = json.loads(path.read_text(encoding="utf-8")).get("song")
        except (OSError, ValueError):
            continue
        if isinstance(song, dict):
            yield path.stem, song, sure


def truth_words(tools: Path, discs_folder: Path, cancelled=lambda: False):
    """``(disc, line words, index, truth, own reading)`` for every word two
    reviewers chose alike."""
    from . import open_words

    for stem, song, sure in truth_songs(tools, discs_folder, cancelled):
        for line in song.get("lines") or []:
            words = line.get("words") or []
            plain = [_plain(word.get("text")) for word in words]
            for index, word in enumerate(words):
                key = open_words.cd_word_id(line, word)
                if key in sure:
                    yield (stem, plain, index, _plain(sure[key]),
                           _plain(word.get("read", word.get("text"))))


def judge_truth(items, index: dict) -> dict:
    """Per medium of the other song (``cross``: a KaraFun video for a CD;
    ``same``: another CD), per kind of match and per same/other reading:
    words, sure, right, wrong."""
    rows: dict[str, Counter] = {}
    for stem, words, place, right, own in items:
        for medium in (CROSS, SAME_MEDIUM):
            kind, others = _others(index, stem, CD, medium == CROSS)
            if not others:
                continue
            row = rows.setdefault(f"{medium}_{kind}", Counter())
            row["words"] += 1
            said = predict(words, place, others)
            if not said:
                continue
            part = rows.setdefault(
                f"{medium}_{kind}_{SAME if said == own else OTHER}",
                Counter())
            part["words"] += 1
            for counter in (row, part):
                counter["sure"] += 1
                counter["right" if said == right else "wrong"] += 1
    return {name: dict(row) for name, row in rows.items()}


# -- what is open now --------------------------------------------------------------------------

def _marked(line: str) -> tuple[list[str], int]:
    words, place = [], -1
    for token in str(line or "").split():
        if token.startswith("[[") and token.endswith("]]"):
            place = len(words)
            token = token[2:-2]
        words.append(_plain(token))
    return words, place


def open_potential(tools: Path, index: dict, cancelled=lambda: False
                   ) -> dict:
    """Per CD/video: open words, with another song at 100 %, said by it,
    and said with a word that is among those offered."""
    from . import open_words

    rows = {kind: Counter() for kind in (open_words.CD, open_words.VIDEO)}
    try:
        paths = sorted((open_words.home(tools) / open_words.OPEN)
                       .glob("*.json"))
    except OSError:
        return {}
    for path in paths:
        if cancelled():
            break
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        kind = data.get("kind")
        if kind not in rows:
            continue
        row = rows[kind]
        _kind, others = _others(index, str(data.get("name") or ""), kind)
        for word in data.get("words") or []:
            row["open"] += 1
            if not others:
                continue
            row["with_other"] += 1
            words, place = _marked(word.get("line"))
            if place < 0:
                continue
            said = predict(words, place, others)
            if not said:
                continue
            row["said"] += 1
            if said in {_plain(o) for o in word.get("offered") or ()}:
                row["offered"] += 1
    return {kind: dict(row) for kind, row in rows.items()}


def report_text(truth: dict, potential: dict) -> str:
    out = ["## " + t("e14_title"), "", t("e14_intro"), "", t("e14_cols"),
           "| --- | ---: | ---: | ---: | ---: |"]
    for medium in (CROSS, SAME_MEDIUM):
        for name, label_key in ROW_LABELS.items():
            row = truth.get(f"{medium}_{name}")
            if not row:
                continue
            sure, wrong = row.get("sure", 0), row.get("wrong", 0)
            share = 100.0 * wrong / sure if sure else 0.0
            label = (t(MEDIUM_LABELS[medium]) + ": ") \
                if "_" not in name else ""
            out.append(f"| {label}{t(label_key)} | "
                       f"{row.get('words', 0)} | {sure} | "
                       f"{row.get('right', 0)} | {wrong} "
                       f"({share:.1f} %) |")
    out += ["", t("e14_open_cols"), "| --- | ---: | ---: | ---: | ---: |"]
    for kind, label_key in KIND_LABELS.items():
        row = potential.get(kind) or {}
        out.append(f"| {t(label_key)} | {row.get('open', 0)} | "
                   f"{row.get('with_other', 0)} | {row.get('said', 0)} | "
                   f"{row.get('offered', 0)} |")
    out += ["", t("e14_legend")]
    return "\n".join(out)


def run(context, report, cancelled) -> str:
    from . import cdg_done, cdg_truth, karafun_check, open_words, video_trial

    folder = Path(video_trial.videos_folder(context))
    discs_folder = folder / cdg_truth.CD_FOLDER
    tools = folder.parent
    report(5, t("e14_step_others"))
    index = counterparts({CD: cdg_done.read_folder(discs_folder),
                          VIDEO: karafun_check.read_folder(folder)})
    report(20, t("e14_step_truth"))
    truth = judge_truth(truth_words(tools, discs_folder, cancelled), index)
    if cancelled():
        return t("e14_title")
    report(70, t("e14_step_open"))
    potential = open_potential(tools, index, cancelled)
    try:
        place = open_words.home(tools) / MEASURED
        place.mkdir(parents=True, exist_ok=True)
        (place / "e14.json").write_text(json.dumps(
            {"truth": truth, "open": potential}, indent=1),
            encoding="utf-8")
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)
    return report_text(truth, potential)
