"""v1.0.206: the capitals of a song at 100 % (C.14).

The owner, 3 December: the rules for 100 % were sharpened - a capital
only at the start of a sentence; names of people and places (and Jesus)
keep theirs: "Kijk daarna de lijst na op eigen namen/Jesus/plaatsnamen
e.d. (als het daar staat moet het blijven) en de rest moet worden
aangepast". And: "God en afgeleiden, laten staan zoals het is, maar wel
hetzelfde over het hele lied. Mama kan klein."

* **The first word of a sentence** (of a line, and after ``.``, ``!``
  or ``?`` in it) begins with a capital; "I" (I'm, I'll ...) is "I".
* **Words that keep their capital**: ``config\\case_keep.txt``
  (:data:`KEEP`, a word a line; names of people, places, ...), as that
  file writes them.
* **God and the words for him** (:data:`GOD_WORDS`): as they stand, but
  the same over the whole song - the form most of them have there (a
  tie: the capital).
* **Every other word** inside a sentence: small.

Without the keep list nothing is changed (a name would lose its
capital): the program has it, the helpers do not.
"""
from __future__ import annotations

import csv
import json
import logging
import re
import shutil
import time
from collections import Counter, defaultdict
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.14"
KEEP = "case_keep.txt"
#: The list of what has a capital inside a sentence (``nakijken\\case``).
FOLDER = "case"
LIST = "case_list.csv"
LIST_COLUMNS = ("word", "count", "songs", "kept", "example", "newest")
I_FORMS = {"i", "i'm", "i'll", "i'd", "i've"}
#: v1.0.208: and every other word of "I" with an apostrophe (I'ma, I'd've)
#: - the apostrophe as it is typed or curled.
_APOSTROPHES = str.maketrans({"\u2019": "'", "`": "'", "\u00b4": "'"})


def is_i(lower: str) -> bool:
    lower = lower.translate(_APOSTROPHES)
    return lower in I_FORMS or lower.startswith("i'")
#: The words for God: as they stand, the same over the song.
GOD_WORDS = frozenset({
    "god", "god's", "gods", "lord", "lord's", "lords", "jesus", "jesus'",
    "christ", "christ's", "savior", "saviour", "messiah", "almighty",
    "he", "him", "his", "himself", "thy", "thee", "thou", "thine",
    "father", "father's", "holy", "spirit", "lamb", "king", "redeemer",
    "creator", "heaven", "heavenly", "you", "your", "yours",
    # v1.0.208: what the list of 3 December showed
    "hosanna", "hallelujah", "alleluia", "amen", "trinity", "bible",
    "grail", "virgin", "calvary", "calvary's", "dios", "dieu", "dio",
    "deo", "jah", "cristo", "santo", "dominum", "gott", "heaven's"})
#: v1.0.208: a song in German writes its nouns with a capital: left as it
#: is (these words make up GERMAN_SHARE of it or more).
GERMAN = frozenset({"ich", "und", "nicht", "ist", "mich", "dich", "wir",
                    "auf", "ein", "eine", "mit", "den", "dem", "auch",
                    "noch", "kein", "sind", "bin", "hast", "wenn", "aber",
                    "nur", "mein", "dein", "uns", "immer"})
GERMAN_SHARE = 0.08
_SENTENCE_END = (".", "!", "?")


#: The program's settings (the helpers have no keep list: they change
#: nothing).
PROGRAM_CONFIG = Path(__file__).resolve().parents[1] / "config"


def keep_path(config_dir: Path) -> Path:
    return Path(config_dir) / KEEP


def load_keep(config_dir: Path) -> dict[str, str] | None:
    """lower case -> the form to keep; ``None`` when there is no list."""
    try:
        text = keep_path(config_dir).read_text(encoding="utf-8-sig")
    except OSError:
        return None
    out = {}
    for line in text.splitlines():
        word = line.split("#", 1)[0].strip()
        if word:
            out[word.lower()] = word
    return out


def apply_new(song: dict) -> int:
    """v1.0.232 (the owner, 4 December: "Het programma moet het regelen
    voor alle nieuw binnenkomende resultaten"; C.14 is the broom for the
    old ones): a song just read or finished, by the rules, with the
    program's keep list (none - a helper: nothing changes)."""
    return fix_song(song, load_keep(PROGRAM_CONFIG))


def core(text: str) -> tuple[str, str, str]:
    lead = re.match(r"^[^\w']*", text).group(0)
    rest = text[len(lead):]
    tail = re.search(r"[^\w']*$", rest).group(0)
    return lead, rest[:len(rest) - len(tail)], tail


def _capital(word: str) -> str:
    return word[:1].upper() + word[1:]


def _god_forms(lines: list) -> dict[str, str]:
    """Per word for God the form most of its places inside a sentence
    have in this song (a tie: the capital)."""
    seen: dict[str, Counter] = defaultdict(Counter)
    for line in lines:
        for _word, middle, body in _places(line):
            if middle and body.lower() in GOD_WORDS:
                seen[body.lower()][body] += 1
    out = {}
    for lower, forms in seen.items():
        ranked = sorted(forms.items(), key=lambda item: (
            -item[1], not item[0][:1].isupper()))
        out[lower] = ranked[0][0]
    return out


def _places(line: dict):
    """Per word of a line: the word, whether it stands inside a sentence
    (not its first word), and its letters."""
    start = True
    for word in line.get("words") or []:
        text = str(word.get("text") or "")
        _lead, body, tail = core(text)
        if not body:
            continue
        yield word, not start, body
        start = tail.rstrip("\"')]").endswith(_SENTENCE_END)


def word_form(body: str, middle: bool, keep: dict, god: dict) -> str:
    """How a word is written by the rules."""
    lower = body.lower()
    if is_i(lower):
        return "I" + body[1:].lower()
    if not middle:
        return _capital(body)
    if lower in GOD_WORDS:
        return god.get(lower, body)
    if not any(ch.isupper() for ch in body):
        # v1.0.210 (3 December: "la" became "LA" and "y" "Y" in every
        # Spanish song): a small word stays small - the list keeps a
        # capital that is there, it gives none
        return body
    if lower in keep:
        return keep[lower]
    return lower


def fix_song(song: dict, keep: dict | None) -> int:
    """The words of a timing (``{"lines": [{"text", "words": [{"text",
    "syllables"?}]}]}``) by the rules; how many changed. ``keep``
    ``None``: nothing is done."""
    if keep is None or german(song):
        return 0
    lines = [line for line in song.get("lines") or []
             if line.get("kind") != "instruction"]
    god = _god_forms(lines)
    phrases = [entry.split() for entry in keep.values() if " " in entry]
    changed = 0
    for line in lines:
        touched = False
        places = list(_places(line))
        named = _named(places, phrases)
        for number, (word, middle, body) in enumerate(places):
            new = named.get(number)
            new = (new if middle else _capital(new)) if new else \
                word_form(body, middle, keep, god)
            if new == body:
                continue
            lead, _body, tail = core(str(word["text"]))
            word["text"] = lead + new + tail
            parts = word.get("syllables") or []
            if parts and str(parts[0].get("text") or ""):
                first = str(parts[0]["text"])
                rest = "".join(str(p.get("text") or "") for p in parts[1:])
                if (first + rest).lower() == (lead + body + tail).lower():
                    # the syllables follow the word, letter for letter
                    whole = word["text"]
                    at = 0
                    for part in parts:
                        size = len(str(part.get("text") or ""))
                        part["text"] = whole[at:at + size]
                        at += size
            changed += 1
            touched = True
        if touched and line.get("words"):
            line["text"] = " ".join(str(w.get("text") or "")
                                    for w in line["words"])
    return changed


def german(song: dict) -> bool:
    words = [core(str(w.get("text") or ""))[1].lower()
             for line in song.get("lines") or []
             for w in line.get("words") or []]
    words = [w for w in words if w]
    return bool(words) and \
        sum(w in GERMAN for w in words) >= GERMAN_SHARE * len(words)


def _named(places: list, phrases: list[list[str]]) -> dict[int, str]:
    """v1.0.208: the words of a line that make up a name of more words on
    the keep list (New York), with the list's form: ``{place: form}``."""
    out: dict[int, str] = {}
    bodies = [body.lower() for _word, _middle, body in places]
    for phrase in phrases:
        wanted = [part.lower() for part in phrase]
        size = len(wanted)
        for start in range(len(bodies) - size + 1):
            # v1.0.210: only where the name has a capital already
            if bodies[start:start + size] == wanted and any(
                    ch.isupper() for _w, _m, body in
                    places[start:start + size] for ch in body):
                for k in range(size):
                    out[start + k] = phrase[k]
    return out


def capitals_inside(song: dict) -> list[tuple[str, str]]:
    """The words with a capital inside a sentence (not "I"): ``[(word,
    line)]``."""
    out = []
    for line in song.get("lines") or []:
        if line.get("kind") == "instruction":
            continue
        for _word, middle, body in _places(line):
            if middle and any(ch.isupper() for ch in body) and \
                    not is_i(body.lower()):
                out.append((body, str(line.get("text") or "")))
    return out


def _timings(folders) -> list[Path]:
    out = []
    for folder in folders:
        folder = Path(folder)
        if folder.is_dir():
            out += sorted(folder.glob("*.timing.json"))
    return out


def scan(folders: list, keep: dict | None = None) -> dict:
    """A task for the computer of the storage: the capitals inside a
    sentence in every timing at 100 %, per word."""
    from . import test_board

    rows: dict[str, dict] = {}
    files = _timings(folders)
    for number, path in enumerate(files, 1):
        if number % 500 == 0:
            test_board.running(CODE, done=number, total=len(files),
                               phase=t("c14_scan"))
        try:
            song = json.loads(path.read_text(encoding="utf-8"))
            moment = path.stat().st_mtime
        except (OSError, ValueError):
            continue
        if german(song):
            continue                      # nouns with a capital: as it is
        seen = set()
        for body, text in capitals_inside(song):
            row = rows.setdefault(body, {"word": body, "count": 0,
                                         "songs": 0, "example": text,
                                         "newest": 0.0})
            row["count"] += 1
            if body not in seen:
                row["songs"] += 1
                seen.add(body)
            if moment > row["newest"]:
                row["newest"], row["example"] = moment, text
    for row in rows.values():
        lower = row["word"].lower()
        row["kept"] = "keep" if keep and lower in keep else \
            "god" if lower in GOD_WORDS else ""
        row["newest"] = time.strftime("%Y-%m-%d",
                                      time.localtime(row["newest"]))
    return {"files": len(files), "rows": sorted(
        rows.values(), key=lambda row: (-row["count"], row["word"]))}


def fix(folders: list, keep: dict, aside: str) -> dict:
    """A task for the computer of the storage: every timing at 100 % by
    the rules (and its ``.txt`` - the lines - when the song has one);
    what is changed is first copied to ``aside``."""
    from . import test_board

    files = _timings(folders)
    songs = words = 0
    for number, path in enumerate(files, 1):
        if number % 200 == 0:
            test_board.running(CODE, done=number, total=len(files),
                               phase=t("c14_fix"))
        try:
            song = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        changed = fix_song(song, keep)
        if not changed:
            continue
        text = path.with_name(path.name[:-len(".timing.json")] + ".txt")
        try:
            target = Path(aside) / path.parent.name
            target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target / path.name)
            path.write_text(json.dumps(song, ensure_ascii=False, indent=1),
                            encoding="utf-8")
            if text.exists():
                old = text.read_text(encoding="utf-8").splitlines()
                new = [str(line.get("text") or "")
                       for line in song.get("lines") or []
                       if line.get("kind") != "instruction"]
                if len(old) == len(new):
                    shutil.copy2(text, target / text.name)
                    text.write_text("\n".join(new) + "\n", encoding="utf-8")
        except OSError as exc:
            logger.warning(t("log_c14_failed"), path.name, exc)
            continue
        songs += 1
        words += changed
    return {"files": len(files), "songs": songs, "words": words}


#: v1.0.210: the folders of a C.14 to put back first (a line each, in
#: config), taken away once done.
RESTORE = "case_restore.txt"


def restore(asides: list, folders: list) -> dict:
    """A task for the computer of the storage: the originals a C.14 put
    aside back in their place (only those that differ - twice is
    nothing)."""
    places = {Path(folder).name: Path(folder) for folder in folders}
    count = 0
    for aside in asides:
        for sub in sorted(Path(aside).iterdir()) if Path(aside).is_dir() \
                else []:
            target = places.get(sub.name)
            if target is None or not sub.is_dir():
                continue
            for path in sorted(sub.iterdir()):
                place = target / path.name
                try:
                    if place.exists() and \
                            place.read_bytes() == path.read_bytes():
                        continue
                    shutil.copy2(path, place)
                    count += 1
                except OSError as exc:
                    logger.warning(t("log_c14_failed"), path.name, exc)
    return {"files": count}


def folders_of(context) -> list[Path]:
    from . import cdg_done, cdg_truth, video_check, video_trial

    videos = Path(video_trial.videos_folder(context))
    return [cdg_done.read_folder(videos / cdg_truth.CD_FOLDER),
            video_check.read_folder(videos)]


def write_list(place: Path, found: dict) -> Path:
    place.mkdir(parents=True, exist_ok=True)
    path = place / LIST
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, LIST_COLUMNS, delimiter=";",
                                extrasaction="ignore")
        writer.writeheader()
        writer.writerows(found.get("rows") or [])
    return path


def run(context, report, cancelled) -> str:
    """C.14: the list of the capitals inside a sentence; with the keep
    list there, every song at 100 % set right first."""
    from . import library, storage_host, test_board, video_trial

    config_dir = Path(context.paths.config_dir)
    keep = load_keep(config_dir)
    folders = [str(folder) for folder in folders_of(context)]
    place = Path(context.paths.root) / "nakijken" / FOLDER
    said = ""
    back = config_dir / RESTORE
    try:
        asides = [line.strip() for line in back.read_text(
            encoding="utf-8-sig").splitlines()
            if line.strip() and not line.startswith("#")]
    except OSError:
        asides = []
    if asides:
        args = {"asides": asides, "folders": folders}
        test_board.running(CODE, phase=t("c14_restore"))
        got = storage_host.ask(context, "c14_restore", args, cancelled,
                               CODE)
        if got is None and not cancelled():
            got = restore(**args)
        if cancelled():
            return t("c14_stopped")
        said = t("c14_restored").format(files=(got or {}).get("files", 0))
        logger.info(said)
        from .housekeeping import done_with

        done_with(back)
    if keep is not None:
        aside = library.aside_of(
            Path(video_trial.videos_folder(context)).parent) / \
            f"case_{time.strftime('%Y%m%d_%H%M')}"
        args = {"folders": folders, "keep": keep, "aside": str(aside)}
        test_board.running(CODE, phase=t("c14_fix"))
        got = storage_host.ask(context, "c14_fix", args, cancelled, CODE)
        if got is None and not cancelled():
            got = fix(**args)
        got = got or {}
        said = (said + " " if said else "") + t("c14_fixed").format(
            songs=got.get("songs", 0),
                                     words=got.get("words", 0),
                                     files=got.get("files", 0), aside=aside)
        logger.info(t("log_c14_fixed"), got.get("songs", 0),
                    got.get("words", 0))
    if cancelled():
        return said or t("c14_stopped")
    args = {"folders": folders, "keep": keep or {}}
    test_board.running(CODE, phase=t("c14_scan"))
    found = storage_host.ask(context, "c14_scan", args, cancelled, CODE)
    if found is None and not cancelled():
        found = scan(**args)
    found = found or {}
    path = write_list(place, found)
    rows = found.get("rows") or []
    text = t("c14_list").format(
        files=found.get("files", 0), words=len(rows),
        places=sum(int(row["count"]) for row in rows),
        open=sum(1 for row in rows if not row.get("kept")), path=path)
    if keep is None:
        text += " " + t("c14_no_keep").format(keep=keep_path(config_dir))
    return (said + "\n\n" + text).strip()
