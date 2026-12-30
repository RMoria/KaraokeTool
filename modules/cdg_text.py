"""What was read of a karaoke CD, kept and held against the lyrics
(v1.0.66, C.2/C.3).

Reading a CD+G (:mod:`modules.cdg`) takes a while and is the same every
time, so it is done once per disc and kept beside the discs, in
``cdg_text``:

* ``<disc>.json`` - everything: the lines with their words, times and
  singer, what the reader made of each word before it was corrected,
  which reader read it, and the comparison with the lyrics;
* ``<disc>.txt`` - the text in the form of a karaoke text, with singer
  tags (``[A=Bryn]``, ``[A]``, ``[AB]``). A ``.txt`` the owner changed
  himself is never written over (its hash is kept in the ``.json``).

The comparison has to live with what a disc does that lyrics on the
internet do not: every repeat of a chorus is on the disc, where the
lyrics often write it once; outros, ad-libs and spoken bits ("SPEAK:")
are on the disc and not in the lyrics; a disc breaks a sentence where
the screen ends. So every line of the disc is looked for ANYWHERE in
the lyrics (the best matching piece, :func:`rapidfuzz.fuzz.
partial_ratio_alignment`): found where nothing was found before it is
"match", found again where an earlier line already was it is "repeat"
(a chorus once more - not a fault), found nowhere it is "extra" (only on
the disc). Lines of the lyrics no line of the disc covers are "missing".
Where a line matches, the words take the spelling of the lyrics; the
times stay the disc's.

Nothing of the text goes into logs or reports: numbers and file names
only. The folder stays on this computer.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import time
from collections import Counter
from pathlib import Path
from typing import Sequence

#: The folder beside the discs.
FOLDER = "cdg_text"
OVERVIEW = "overview.csv"
#: A disc line this alike (0-100) to a piece of the lyrics is that piece.
MATCH = 85.0
#: Between this and :data:`MATCH`: probably that piece, read badly.
CLOSE = 65.0
#: A word read with less confidence than this is in doubt.
DOUBT = 80.0
#: The share of the disc's words in matching lines from which a song
#: counts as "ok" (the owner sets the real minimum after the survey).
OK_SHARE = 90.0
_REPEAT_MARK = re.compile(r"(?i)\s*[\(\[]?\s*(?:x\s*\d+|\d+\s*x)\s*[\)\]]?\s*$")


def folder_of(discs_folder: Path) -> Path:
    return Path(discs_folder) / FOLDER


def place_of(discs_folder) -> str:
    """v1.0.219: the place of the readings of a folder of discs in the
    register (:mod:`modules.song_store`): ``karaokecd``,
    ``karaokecd_read`` (beside the discs at 100 %) or ``collection``."""
    name = Path(str(discs_folder).replace("\\", "/")).name.lower()
    return name if name in _PLACES else "collection"


#: The places with a name of their own (C.9's new readings: ``nacontrole``
#: under ``karaokecd_read``); a reading put aside: :data:`ASIDE`.
_PLACES = ("karaokecd", "karaokecd_read", "nacontrole")
_BESIDE = ("karaokecd_read", "nacontrole")
ASIDE = "aside"


def _legacy_path(discs_folder: Path, disc: Path) -> Path:
    """Where a reading was kept as a file before v1.0.219."""
    if place_of(discs_folder) in _BESIDE:
        return Path(discs_folder) / (Path(disc).stem + ".json")
    return folder_of(discs_folder) / (Path(disc).stem + ".json")


def kept_stems(discs_folder: Path) -> set[str]:
    """v1.0.183: the names of the discs that have a kept reading (v1.0.219:
    from the register)."""
    import os

    from . import song_store

    found = {Path(name).stem for name in
             song_store.names(place_of(discs_folder))}
    if song_store.legacy():
        folder = discs_folder if place_of(discs_folder) in _BESIDE \
            else folder_of(discs_folder)
        try:
            found |= {entry.name[:-5] for entry in os.scandir(folder)
                      if entry.name.endswith(".json")
                      and not entry.name.endswith(".timing.json")}
        except OSError:
            pass
    return found


def paths(discs_folder: Path, disc: Path) -> tuple[Path, Path]:
    """The reading's file of before (v1.0.219: in the register now) and
    the karaoke text beside the discs (a file still: the owner may change
    it)."""
    place = folder_of(discs_folder)
    return _legacy_path(discs_folder, disc), \
        place / (Path(disc).stem + ".txt")


def _digest(path: Path) -> str:
    try:
        return hashlib.sha1(Path(path).read_bytes()).hexdigest()
    except OSError:
        return ""


def stamp(disc: Path) -> dict:
    """What says the disc is still the one that was read."""
    info = Path(disc).stat()
    return {"size": info.st_size, "mtime": round(info.st_mtime, 1)}


def _keep(discs_folder: Path, disc: Path, data: dict, source: str,
          at=None) -> bool:
    """A reading into the register, with what says what it is of."""
    from . import song_store

    mark = data.get("disc") or {}
    song = data.get("song") if isinstance(data.get("song"), dict) else {}
    return song_store.put(
        place_of(discs_folder), Path(disc).name, data, source,
        size=mark.get("size"), mtime=mark.get("mtime"),
        reader=str(data.get("reader_version") or ""),
        lines=len(song.get("lines") or []), at=at)


def raw(discs_folder: Path, disc: Path) -> dict | None:
    """v1.0.219: the kept reading of ``disc`` as it is (no look at whether
    the disc changed): from the register; until M.6 swept the files of
    before in, from its file once (then into the register)."""
    from . import song_store

    place, name = place_of(discs_folder), Path(disc).name
    found = song_store.get(place, name)
    if found is not None or not song_store.legacy() or \
            song_store.known(place, name):
        return found if isinstance(found, dict) else None
    target = _legacy_path(discs_folder, disc)
    try:
        found = json.loads(target.read_text(encoding="utf-8"))
        moment = target.stat().st_mtime
    except (OSError, ValueError):
        return None
    if not isinstance(found, dict):
        return None
    _keep(discs_folder, disc, found, "file", at=moment)
    return found


def is_kept(discs_folder: Path, disc: Path, reader: str = "") -> bool:
    """v1.0.81: was ``disc`` read and kept (as :func:`load` would find
    it), without opening the reading (v1.0.219: what the register says of
    it)."""
    return not kept_reason(discs_folder, disc, reader)


#: v1.0.194: why a disc is to be read (again) - :func:`kept_reason`.
NOT_READ, UNREADABLE, NO_LINES, OTHER_DISC, OLD_READER = \
    "none", "unreadable", "no_lines", "stamp", "reader"


def _head(discs_folder: Path, disc: Path):
    """``(size, mtime, reader, lines)`` of the kept reading; ``None``."""
    from . import song_store

    place, name = place_of(discs_folder), Path(disc).name
    found = song_store.head(place, name)
    if found is not None and found[0] is not None and found[3] is not None:
        return found
    data = raw(discs_folder, disc)           # brought in without its head
    if data is None:
        return None
    if song_store.here():
        _keep(discs_folder, disc, data, "file")
    mark = data.get("disc") or {}
    song = data.get("song") if isinstance(data.get("song"), dict) else {}
    return (mark.get("size"), mark.get("mtime"),
            str(data.get("reader_version") or ""),
            len(song.get("lines") or []))


def kept_reason(discs_folder: Path, disc: Path, reader: str = "",
                now: dict | None = None) -> str:
    """``""`` when ``disc`` was read and kept, else why not (v1.0.194, the
    owner, 1 December: 4,500 discs handed out, 1,832 readings more).
    ``now``: the disc's stamp when known (v1.0.219)."""
    found = _head(discs_folder, disc)
    if found is None:
        return NOT_READ
    size, mtime, version, lines = found
    if size is None or mtime is None:
        return UNREADABLE
    # v1.0.96: a disc that read no line at all is read again (the reader
    # now also knows discs that sing by drawing their letters again)
    # v1.0.329 (25 December: 47 discs of C.3 and 1487 of the collection
    # read again at every pass - they hold no line this reader knows):
    # only by another reader
    if not lines and (not reader or str(version).split(":")[0] !=
                      str(reader).split(":")[0]):
        return NO_LINES
    try:
        now = now or stamp(disc)
    except OSError:
        return NOT_READ
    if int(size) != int(now["size"]) or \
            abs(float(mtime) - float(now["mtime"])) > 0.05:
        return OTHER_DISC
    if reader and not _reader_does(str(version).split(":")[0],
                                   str(reader).split(":")[0], disc):
        return OLD_READER
    return ""


#: v1.0.353: the names of the discs a mistake of the reader spoilt, put down
#: once (``config``); C.12 reads them again.
AGAIN = "cdg_again.json"
_AGAIN: dict = {"at": None, "names": {}}


def read_again() -> dict:
    """``{name in small letters: name}``."""
    from . import leading_lyrics

    path = leading_lyrics._config() / AGAIN
    try:
        at = path.stat().st_mtime
        if _AGAIN["at"] != at:
            _AGAIN.update(at=at, names={
                str(name).lower(): str(name) for name in json.loads(
                    path.read_text(encoding="utf-8"))})
    except (OSError, ValueError, TypeError):
        _AGAIN.update(at=None, names={})
    return _AGAIN["names"]


def _reader_does(version: str, reader: str, disc: Path) -> bool:
    """Is a reading of ``version`` good enough for ``reader``?"""
    from . import cdg

    if version == reader:
        return True
    return reader == cdg.READER_VERSION and version in cdg.STILL_GOOD and \
        Path(disc).stem.lower() not in read_again()


def adopt_renamed(discs_folder: Path, discs) -> int:
    """v1.0.100 (30 October: 2338 renamed discs read again by C.3): a disc
    without a reading takes the reading of a disc that is gone and had the
    same size and time - the same disc under a new name. Returns how many
    readings moved to their new name (v1.0.219: in the register)."""
    from . import song_store

    place = place_of(discs_folder)
    kept = song_store.names(place)
    present = {Path(disc).name for disc in discs}
    missing = [Path(disc) for disc in discs if Path(disc).name not in kept]
    if not missing:
        return 0
    orphans: dict[tuple, str] = {}
    for name in sorted(kept - present):
        found = song_store.head(place, name)
        if not found or found[0] is None or found[1] is None:
            continue
        if (Path(discs_folder) / name).exists():
            continue
        orphans.setdefault((int(found[0]), float(found[1])), name)
    moved = 0
    for disc in missing:
        try:
            mark = stamp(disc)
            key = (int(mark["size"]), float(mark["mtime"]))
        except (OSError, KeyError, TypeError, ValueError):
            continue
        source = orphans.pop(key, None)
        if source is None:
            continue
        data = song_store.get(place, source) or {}
        data["file"] = Path(disc).name
        song_store.move(place, source, place, Path(disc).name)
        _keep(discs_folder, disc, data, "renamed")
        _old, text = paths(discs_folder, disc)
        old_text = folder_of(discs_folder) / (Path(source).stem + ".txt")
        try:
            if old_text.exists():
                os.replace(old_text, text)
        except OSError:
            pass
        moved += 1
    return moved


def move_reading(discs_folder: Path, disc: Path, to_folder: Path,
                 to_name: str) -> bool:
    """v1.0.219: the reading of ``disc`` goes along with it (to 100 %, to
    another name)."""
    from . import song_store

    return song_store.move(place_of(discs_folder), Path(disc).name,
                           place_of(to_folder), to_name)


def drop_reading(discs_folder: Path, disc: Path) -> None:
    from . import song_store

    song_store.remove(place_of(discs_folder), Path(disc).name)


def keep_raw(discs_folder: Path, disc: Path, data: dict,
             source: str = "kept") -> None:
    """v1.0.219: a reading kept as it is (in the register; a computer
    without it keeps its file)."""
    if not _keep(discs_folder, disc, data, source):
        target = _legacy_path(discs_folder, disc)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                          encoding="utf-8")


def put_aside(discs_folder: Path, disc: Path) -> None:
    """v1.0.219: a reading replaced or sent back is kept aside in the
    register (place :data:`ASIDE`, the date before its name) - as its file
    went to ``_to_delete`` before."""
    from . import song_store

    data = raw(discs_folder, disc)
    if data is None:
        return
    name = f"{time.strftime('%Y%m%d')} {place_of(discs_folder)} " \
        f"{Path(disc).name}"
    song_store.put(ASIDE, name, data, "aside")


def load(discs_folder: Path, disc: Path, reader: str = "") -> dict | None:
    """What was kept of ``disc``; ``None`` when nothing was, the disc
    changed, or (with ``reader``) it was read with another reader
    version."""
    kept = raw(discs_folder, disc)
    if kept is None:
        return None
    try:
        if kept.get("disc") != stamp(disc):
            return None
    except OSError:
        return None
    # v1.0.68: the version of the reading counts, not which reader
    # (Tesseract or RapidOCR) a computer had
    if reader and str(kept.get("reader_version", "")).split(":")[0] \
            != str(reader).split(":")[0]:
        return None
    return kept


def _plain(text: str) -> str:
    from .lyrics_fetch import normal_words

    return " ".join(normal_words(text))


def clean_reference(lines: Sequence[str]) -> list[str]:
    """The lyrics without "x2"-marks at the end of a line (the repeat is
    found as a repeat anyway)."""
    out = []
    for line in lines:
        line = _REPEAT_MARK.sub("", str(line)).strip()
        if line:
            out.append(line)
    return out


def compare(song: dict, reference: Sequence[str] | None,
            clean: bool = False) -> dict:
    """Every line of the disc against the lyrics; marks the lines in
    ``song`` (``"status"``, ``"score"``) and corrects the spelling of
    matching ones. Returns the numbers."""
    from rapidfuzz import fuzz

    # v1.0.75: directions ("SPEAK:", "Instrumental") are no words of the
    # song; a line is held against the lyrics without them
    originals = [line for line in song["lines"] if line["words"]]
    instruction_lines = sum(1 for line in originals
                            if line.get("kind") == "instruction")
    lines = []
    for line in originals:
        if line.get("kind") == "instruction":
            line["status"] = "instruction"
            continue
        words = [w for w in line["words"] if w.get("kind") != "instruction"]
        if words:
            lines.append({"words": words, "_line": line})
    words_total = sum(len(line["words"]) for line in lines)
    doubtful = sum(1 for line in lines for word in line["words"]
                   if float(word.get("conf", 100)) < DOUBT)
    numbers = {"lines": len(lines), "words": words_total,
               "doubtful": doubtful, "instruction_lines": instruction_lines,
               "backing_lines": sum(1 for line in originals
                                    if line.get("kind") == "backing")}
    if not reference:
        for line in lines:
            line["_line"]["status"] = "unchecked"
        numbers.update(reference=False, status="no_reference")
        return numbers
    ref_lines = clean_reference(reference)
    # the lyrics as one text, and where each of its lines lies in it
    plain_lines = [_plain(line) for line in ref_lines]
    text = ""
    spans = []
    for plain in plain_lines:
        start = len(text)
        text += plain + " "
        spans.append((start, start + len(plain)))
    covered = [False] * len(ref_lines)
    seen: list[tuple[int, int]] = []
    counts = {"match": 0, "repeat": 0, "close": 0, "extra": 0}
    good_words = corrected = 0
    diffs: Counter = Counter()
    adlib_lines = 0
    for view in lines:
        line = view["_line"]
        line_words = view["words"]
        mine = _plain(" ".join(w["text"] for w in line_words))
        if not mine:
            line["status"], line["score"] = "extra", 0.0
            counts["extra"] += 1
            continue
        found = fuzz.partial_ratio_alignment(mine, text)
        score = float(found.score) if found else 0.0
        line["score"] = round(score, 1)
        if score < CLOSE:
            line["status"] = "extra"
            counts["extra"] += 1
            if _is_adlib(" ".join(w["text"] for w in line_words)):
                adlib_lines += 1
            continue
        where = (found.dest_start, found.dest_end)
        again = any(min(b, where[1]) - max(a, where[0])
                    > 0.5 * (where[1] - where[0]) for a, b in seen)
        seen.append(where)
        for number, (a, b) in enumerate(spans):
            if min(b, where[1]) - max(a, where[0]) > 0.5 * (b - a) \
                    or (a <= where[0] < b) or (a < where[1] <= b):
                covered[number] = True
        if score >= MATCH:
            line["status"] = "repeat" if again else "match"
            good_words += len(line_words)
            corrected += _respell({"words": line_words}, ref_lines, spans,
                                  where, clean, diffs)
        else:
            line["status"] = "close"
            # v1.0.163: a line close to the lyrics gets the letters its
            # words miss as well, nothing else
            corrected += _respell({"words": line_words}, ref_lines, spans,
                                  where, clean, diffs, only_short=True)
        counts[line["status"]] += 1
    # A chorus the lyrics write out every time is found at its first
    # copy only; its other copies are not missing.
    for number, flag in enumerate(covered):
        if not flag and any(
                covered[k] and fuzz.ratio(plain_lines[number],
                                          plain_lines[k]) >= MATCH
                for k in range(len(plain_lines))):
            covered[number] = True
    missing = sum(1 for flag in covered if not flag)
    share = 100.0 * good_words / words_total if words_total else 0.0
    numbers.update(counts)
    numbers.update(diff_spelling=diffs["spelling"], diff_word=diffs["word"],
                   adlib_lines=adlib_lines)
    numbers.update(reference=True, missing=missing,
                   reference_lines=len(ref_lines), corrected=corrected,
                   match_share=round(share, 1),
                   status="ok" if share >= OK_SHARE and missing
                   <= 0.1 * len(ref_lines) else "check")
    return numbers


def _is_adlib(text: str) -> bool:
    from .cdg_glyphs import is_adlib

    return is_adlib(text)


def _lengthened(read: str, wanted: str) -> str:
    """The lyrics' word in the place of the disc's, with the disc's
    punctuation around it and its capitals."""
    lead = re.match(r"^\W*", read).group(0)
    tail = re.search(r"\W*$", read[len(lead):]).group(0)
    core = re.sub(r"^\W+|\W+$", "", wanted) or wanted
    middle = read[len(lead):len(read) - len(tail)] if tail else \
        read[len(lead):]
    if middle.isupper() and len(middle) > 1:
        core = core.upper()
    elif middle[:1].isupper():
        core = core[:1].upper() + core[1:]
    return lead + core + tail


def _respell(line: dict, ref_lines: Sequence[str], spans, where,
             clean: bool = False, diffs: Counter | None = None,
             only_short: bool = False) -> int:
    """The words of a matching line in the spelling of the lyrics; the
    reader's own word is kept under ``"read"``."""
    import difflib

    from . import text_check
    from .lyrics_fetch import normal_words

    pieces: list[str] = []
    for number, (a, b) in enumerate(spans):
        if b > where[0] and a < where[1]:
            pieces += ref_lines[number].split()
    if not pieces:
        return 0
    words = line["words"]
    a_plain = [" ".join(normal_words(w["text"])) for w in words]
    b_plain = [" ".join(normal_words(w)) for w in pieces]
    matcher = difflib.SequenceMatcher(a=a_plain, b=b_plain, autojunk=False)
    changed = 0
    for kind, a0, a1, b0, b1 in matcher.get_opcodes():
        if kind not in ("equal", "replace") or a1 - a0 != b1 - b0:
            continue
        for offset in range(a1 - a0):
            word = words[a0 + offset]
            wanted = pieces[b0 + offset]
            # v1.0.163 (the owner asked why the discs were not held against
            # the lyrics - C.10: 61,800 words at 100 % read "exactly" a
            # letter or two short, "te" for "the", while both readers and
            # the lyrics at that place have the letters): the lyrics' word
            if kind == "replace" and word.get("exact") and text_check.short_of(
                    text_check.plain(word["text"]),
                    text_check.plain(wanted)):
                word.setdefault("read", word["text"])
                word["text"] = _lengthened(word["text"], wanted)
                word["filled"] = "lyrics_short"
                word["confirmed"] = "lyrics"
                word["conf"] = max(float(word.get("conf", 0)), 90.0)
                changed += 1
                if diffs is not None:
                    diffs["spelling"] += 1
                continue
            if only_short:
                continue
            # v1.0.73: a word read exactly from its glyphs is what the
            # disc says - only a clean version takes the lyrics' word
            if word.get("exact") and not clean:
                # v1.0.75: what kind of difference the disc has
                if diffs is not None and kind == "replace":
                    alike = difflib.SequenceMatcher(
                        a=a_plain[a0 + offset],
                        b=b_plain[b0 + offset]).ratio()
                    diffs["spelling" if alike >= 0.75 else "word"] += 1
                continue
            if kind == "replace":
                alike = difflib.SequenceMatcher(
                    a=a_plain[a0 + offset], b=b_plain[b0 + offset]).ratio()
                # v1.0.70 (the owner): a clean version takes the words of
                # the lyrics back, also where the disc says another word
                if alike < 0.5 and float(word.get("conf", 100)) >= DOUBT \
                        and not clean:
                    continue
            if word["text"] != wanted:
                word.setdefault("read", word["text"])
                word["text"] = wanted
                changed += 1
            # v1.0.98 (C.3, 29 October: 34628 words with a glyph of two
            # possible letters and 38966 with an unknown glyph): a word
            # not read exactly that stands where the lyrics have a word
            # it looks like, in a line found in the lyrics, is that word
            if not word.get("exact") and not word.get("filled"):
                read = " ".join(normal_words(word.get("read",
                                                      word["text"])))
                alike = difflib.SequenceMatcher(
                    a=read.replace("?", ""), b=b_plain[b0 + offset]).ratio()
                if kind == "equal" or alike >= POSITION_ALIKE:
                    word["filled"] = "position"
                    word["confirmed"] = "lyrics"
                    word["conf"] = max(float(word.get("conf", 0)), 90.0)
    return changed


#: v1.0.98: how much a word not read exactly must look like the lyrics'
#: word in its place to be taken as that word.
POSITION_ALIKE = 0.6


#: v1.0.158 (the owner, the golden set): a song whose words are almost
#: all in capitals is written in capitals; our text follows the rules of
#: a sentence then.
CAPITALS_SHARE = 0.8
#: "I" and its contractions.
_I_FORMS = {"i", "i'm", "i'll", "i'd", "i've"}


def _core(text: str) -> tuple[str, str, str]:
    lead = re.match(r"^[^\w']*", text).group(0)
    tail = re.search(r"[^\w']*$", text[len(lead):]).group(0)
    return lead, text[len(lead):len(text) - len(tail)], tail


def in_capitals(song: dict) -> bool:
    cores = [_core(str(w.get("text", "")))[1] for line in
             song.get("lines") or [] for w in line.get("words") or []]
    cores = [c for c in cores if sum(ch.isalpha() for ch in c) > 1]
    return bool(cores) and sum(c.isupper() for c in cores) >= \
        CAPITALS_SHARE * len(cores)


def case_map(reference: Sequence[str] | None) -> dict[str, str]:
    """How the lyrics write a word inside a line (not its first word):
    lower case -> the form they use most."""
    seen: dict[str, Counter] = {}
    for line in reference or []:
        for word in str(line).split()[1:]:
            core = _core(word)[1]
            if core:
                seen.setdefault(core.lower(), Counter())[core] += 1
    return {key: forms.most_common(1)[0][0] for key, forms in seen.items()}


def sentence_case(song: dict, reference: Sequence[str] | None = None
                  ) -> int:
    """v1.0.158 (the owner, the golden set: capitals at the start of a line
    missing, and songs in capitals with capitals in odd places): every
    line begins with a capital, "I" is "I", a name the lyrics write with
    a capital keeps it; in a song in capitals every other word is small
    (a word the lyrics write so stays). Returns how many words changed."""
    capitals = in_capitals(song)
    known = case_map(reference) if reference else {}
    changed = 0
    for line in song.get("lines") or []:
        if line.get("kind") == "instruction":
            continue
        first = True
        for word in line.get("words") or []:
            if word.get("kind") == "instruction":
                continue
            text = str(word.get("text", ""))
            lead, core, tail = _core(text)
            if not core:
                continue
            lower = core.lower()
            if lower in _I_FORMS:
                new = "I" + core[1:].lower()
            elif word.get("case") or (reference and lower in known):
                new = known.get(lower, core) if reference else core
                if reference and lower in known:
                    word["case"] = "lyrics"
            elif capitals:
                new = lower
            else:
                new = core
            if first:
                new = new[:1].upper() + new[1:]
            first = False
            if new != core:
                word["text"] = lead + new + tail
                changed += 1
    return changed


#: Letters a reader takes for one another (the golden set: "aii" for
#: "all", "glvlng" for "giving", "lng" for "ing").
_LOOK_ALIKE = "ilI1|"
_MOST_SWAPS = 7


def fix_look_alike(song: dict, known) -> int:
    """v1.0.158: a word nobody confirmed that is no known word, but is
    exactly one when its i, l, I and 1 are taken for one another, becomes
    that word (in the case it had). Returns how many changed."""
    import itertools

    changed = 0
    for line in song.get("lines") or []:
        for word in line.get("words") or []:
            if word.get("confirmed") or word.get("kind"):
                continue
            lead, core, tail = _core(str(word.get("text", "")))
            if re.fullmatch("0{2,}", core):
                # v1.0.353 (the owner: "will hardly ever be 00"): a sound
                word.setdefault("read", word["text"])
                word["text"] = lead + "o" * len(core) + tail
                word["fixed"] = "look_alike"
                changed += 1
                continue
            places = [k for k, ch in enumerate(core) if ch in _LOOK_ALIKE]
            if not places or len(places) > _MOST_SWAPS or \
                    core.lower() in known:
                continue
            found = set()
            for choice in itertools.product("il", repeat=len(places)):
                chars = list(core.lower())
                for place, letter in zip(places, choice):
                    chars[place] = letter
                candidate = "".join(chars)
                if candidate in known:
                    found.add(candidate)
            if len(found) != 1:
                continue
            right = found.pop()
            rest = "".join(ch for ch in core if ch not in _LOOK_ALIKE)
            if (rest or core).isupper():
                right = right.upper()
            elif core[:1].isupper():
                right = right[:1].upper() + right[1:]
            word.setdefault("read", word["text"])
            word["text"] = lead + right + tail
            word["fixed"] = "look_alike"
            changed += 1
    return changed


def karaoke_text(song: dict) -> str:
    """The disc as a karaoke text, with singer tags."""
    out = []
    for code, name in sorted((song.get("singers") or {}).items()):
        out.append(f"[{code}={name}]")
    if out:
        out.append("")
    current = ""
    for line in song["lines"]:
        # v1.0.158 (the owner: "INSTRUMENTAL", a count-down, "4 bar" are
        # no text of the song)
        if not line["words"] or line.get("kind") == "instruction":
            continue
        singer = line.get("singer", "")
        if singer != current:
            out.append(f"[{singer}]" if singer else "[-]")
            current = singer
        out.append(" ".join(word["text"] for word in line["words"]
                            if word.get("kind") != "instruction"))
    return "\n".join(out) + "\n"


def save(discs_folder: Path, disc: Path, song: dict, numbers: dict,
         reader: str, artist: str, title: str) -> str:
    """The reading into the register (v1.0.219; a computer without it - a
    helper - keeps its file as before) and the ``.txt`` beside the discs;
    returns ``"own"`` when the owner's own ``.txt`` was left alone, else
    ``"written"``."""
    from . import song_store

    song.pop("unknown_pieces", None)   # v1.0.104: kept in the ledger
    target, text_path = paths(discs_folder, disc)
    text_path.parent.mkdir(parents=True, exist_ok=True)
    before = raw(discs_folder, disc) or {}
    own = text_path.exists() and before.get("text_sha1") \
        and _digest(text_path) != before["text_sha1"]
    sentence_case(song)
    # v1.0.232: and the capitals by the rules of C.14, as it comes in
    from . import case_rules

    case_rules.apply_new(song)
    if not own:
        text_path.write_text(karaoke_text(song), encoding="utf-8")
    data = {"disc": stamp(disc), "file": Path(disc).name,
            "artist": artist, "title": title,
            "reader_version": reader, "song": song, "compare": numbers,
            "text_sha1": before.get("text_sha1") if own
            else _digest(text_path)}
    if not _keep(discs_folder, disc, data, "read"):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                          encoding="utf-8")
    return "own" if own else "written"


#: The columns of the overview.
COLUMNS = ("file", "artist", "title", "duet", "clean", "singers", "lines", "words",
           "font", "language", "exact_share", "exact_words", "verified_words",
           "glyph_words", "unknown_glyphs", "filled_lyrics", "filled_other",
           "open_words", "confirmed_words", "checked_words",
           "done_share", "complete",
           "diff_spelling", "diff_word",
           "adlib_lines", "instruction_lines", "backing_lines",
           "match_share", "match", "repeat", "close", "extra", "missing",
           "reference_lines", "corrected", "doubtful", "status",
           "lyrics_site", "reader", "own_text")


def write_overview(discs_folder: Path, rows: Sequence[dict]) -> Path:
    """One line per disc, for Excel (``;`` and a BOM, as Dutch Excel
    wants it)."""
    target = folder_of(discs_folder) / OVERVIEW
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, delimiter=";",
                                extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in COLUMNS})
    return target
