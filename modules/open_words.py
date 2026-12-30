"""The words still open after reading, handed to a helper outside the
program and taken back (v1.0.130).

The owner, 10 November: "na het splitsen moet wat overblijft naar de
scheduled task om te kijken of die het kan oplossen ... een nakijklijst
was in het begin bij een paar video's te doen, nu zijn er teveel voor mij
... dat moet de task zoveel mogelijk doen en anders aan de 'duurdere'
chat doorgeven via bestand".

Beside the program's folder, in ``nakijken_taak``:

* ``open/<kind>_<name>.json`` - written here: the words of one disc or
  video that are not read for certain, each with its line, the lyrics'
  line when there is one, and the answers to choose from (what was read,
  the lyrics' word, what the text reader read). v1.0.145: never a whole
  text - of a disc without lyrics too only its words in doubt.
* ``answers/<kind>_<name>.json`` - written by the scheduled task (or by
  the chat, for what the task passed on in ``for_chat``): per word a
  ``choice``.

An answer is taken only when the program can stand for it: a choice must
be one of the answers offered (v1.0.145: suggestions went with the whole
texts). Such a word is confirmed by ``"task"``.

v1.0.135 (the owner: "hoe het is opgelost ergens doorgeven zodat het ...
in het programma kan komen"): every answer is counted once in
``learned.json`` by the words that were offered; offered words that got
the same choice at least :data:`LEARN_LEAST` times and in
:data:`LEARN_SHARE` of the answers are settled by the program itself
(confirmed ``"learned"``) and no longer go to the task.
"""
from __future__ import annotations

import functools
import json
import re
import time
from collections import Counter
from pathlib import Path

FOLDER = "nakijken_taak"
OPEN = "open"
ANSWERS = "answers"
#: v1.0.137 (the owner, 13 November: Codex does the same work beside the
#: scheduled task): every folder of answers, the task's first. A word two
#: of them answered differently is not taken (:func:`answers`).
ANSWER_FOLDERS = (ANSWERS, "answers_haiku", "answers_haiku2",
                  "answers_codex", "answers_copilot", "answers_llm")
#: v1.0.243 (E.18/E.20: the language model on Pav chooses well, not
#: always): its answers are one vote among the others, and never teach a
#: rule (:func:`count_answers`); v1.0.245: two when it chose the lyrics'
#: word (:func:`_weight`).
LLM_ANSWERS = "answers_llm"
#: v1.0.141 (the owner: 100 % has to be reliable; the tasks and Codex
#: agreed on 91 % of 5931 words): a word is confirmed by answers when this
#: many folders chose it alike, or one did and a learned rule agrees.
AGREE_LEAST = 2
#: v1.0.261: a word none of the readers gave (the language model's own
#: correction) is taken when this many answers chose it.
OWN_WORD_LEAST = 2
#: v1.0.142 (the owner: second reviews matter for a reliable 100 %): the
#: files answered once, fewest open words first - those come to 100 %
#: soonest with a second answer. Written beside the open files for the
#: second reviewers.
SECOND_ORDER = "_tweede_volgorde.txt"
#: v1.0.312 (the owner, 23 December: with lyrics and no clear choice
#: after the Haiku review, the lyrics win): a word the Haiku review
#: answered for, still open after the answers, is the lyrics' word.
REVIEWED = ("answers_haiku", "answers_haiku2")
#: v1.0.138: "answers_haiku" - the second scheduled task (Haiku; on the
#: 100 fixed files 98 % alike with the first where both chose).
FOR_CHAT = "for_chat"
CD = "cd"
VIDEO = "video"
#: v1.0.135: what the answers taught, beside them.
LEARNED = "learned.json"
#: The same offered words answered the same way this often ...
#: (v1.0.326, the owner, 24 December: use what the Haiku reviewers solved.
#: Measured on their 254,997 answers, half to learn and half to test: 20
#: times settles 35.6 % at 99.74 %, 10 times 44.0 % at 99.63 %.)
LEARN_LEAST = 10
#: v1.0.326: what is less sure counts as a second vote beside one answer:
#: the same words answered alike this often and in this share ...
HINT_LEAST, HINT_SHARE = 5, 0.95
#: ... or the same letters taken for others, in this many answers, over
#: this many different words, in this share (on words never seen before
#: 97.5 % right alone).
LETTER_LEAST, LETTER_WORDS, LETTER_SHARE = 10, 3, 0.97
#: What the language model answered alike this often is a rule when the
#: reviewers said the same at least so often and never something else.
LLM_LEAST, LLM_BESIDE = 50, 3
LEARNED_LLM = "learned_llm.json"
#: The rules as last counted, on this computer (the storage away).
RULES_FILE = Path(__file__).resolve().parents[1] / "config" / \
    "learned_rules.json"
#: Open discs gone over again with the rules, once a day this many.
RULES_DONE = "_rules_done.json"
RULES_A_DAY = 3000
#: One more: every open disc is looked at anew (v1.0.347: words in pieces).
RULES_VERSION = 2
#: ... and in at least this share of their answers: the program does it.
LEARN_SHARE = 0.99
#: The answers are counted again after this long (s).
LEARN_AGAIN_S = 600.0
_RULES: dict = {}


def home(tools_folder: Path) -> Path:
    return Path(tools_folder) / FOLDER


def _file_name(kind: str, name: str) -> str:
    return f"{kind}_" + re.sub(r'[\\/:*?"<>|]', "_", str(name)) + ".json"


def write_open(tools_folder: Path, kind: str, name: str, words: list,
               note: str = "") -> bool:
    """The open words of ``name``; nothing open: its file goes. True when
    a file was written."""
    path = home(tools_folder) / OPEN / _file_name(kind, name)
    try:
        if not words:
            path.unlink(missing_ok=True)
            return False
        path.parent.mkdir(parents=True, exist_ok=True)
        (home(tools_folder) / ANSWERS).mkdir(exist_ok=True)
        (home(tools_folder) / FOR_CHAT).mkdir(exist_ok=True)
        data = {"kind": kind, "name": name, "words": words}
        # v1.0.293 (the owner, 16 December: lyrics found under the title
        # but of another artist may count; the language model is told
        # they may not be right there): whose performance the lyrics are
        if note:
            data["lyrics_other"] = note
        text = json.dumps(data, ensure_ascii=False, indent=1)
        # v1.0.268: the same words are not written again - a newer file
        # is asked again by C.16
        try:
            if path.read_text(encoding="utf-8") == text:
                return False
        except OSError:
            pass
        spare = path.with_suffix(".tmp")
        spare.write_text(text, encoding="utf-8")
        spare.replace(path)
        return True
    except OSError:
        return False


def _one_answer(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(
            data.get("answers", {}), dict):
        return None
    return {"answers": {str(key): value for key, value in
                        (data.get("answers") or {}).items()
                        if isinstance(value, dict)}}


def _same(a: dict, b: dict) -> bool:
    return _plain(str(a.get("choice") or "")) == \
        _plain(str(b.get("choice") or ""))


#: v1.0.316 (23 December: the answers of 42,831 reviewed files were not
#: taken since the day before - every pass looked up each open file in
#: every folder of answers over the network, and began again after each
#: stop): what was taken, by file name, with the time of its newest answer.
SETTLED = "_verwerkt_v2.json"


def _times(folder: Path, prefix: str) -> dict:
    """``{file name: modified}`` of one folder, in one listing (on Windows
    the listing carries the times - no look-up per file)."""
    import os

    out = {}
    try:
        with os.scandir(folder) as found:
            for entry in found:
                if entry.name.startswith(prefix) and \
                        entry.name.endswith(".json"):
                    try:
                        out[entry.name] = entry.stat().st_mtime
                    except OSError:
                        continue
    except OSError:
        pass
    return out


def settled_ledger(tools_folder: Path) -> dict:
    try:
        found = json.loads((home(tools_folder) / SETTLED).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def keep_settled(tools_folder: Path, ledger: dict) -> None:
    path = home(tools_folder) / SETTLED
    try:
        spare = path.with_suffix(".tmp")
        spare.write_text(json.dumps(ledger, ensure_ascii=False),
                         encoding="utf-8")
        spare.replace(path)
    except OSError:
        pass


def waiting_files(tools_folder: Path, kind: str) -> dict:
    """``{file name: newest answer}`` of the open files of ``kind`` with an
    answer newer than the open words and than what was taken of it."""
    base = home(tools_folder)
    prefix = f"{kind}_"
    opened = _times(base / OPEN, prefix)
    newest: dict = {}
    for folder in ANSWER_FOLDERS:
        for name, at in _times(base / folder, prefix).items():
            if name in opened and at > newest.get(name, 0.0):
                newest[name] = at
    ledger = settled_ledger(tools_folder)
    return {name: at for name, at in sorted(newest.items())
            if at > opened[name] and at > float(ledger.get(name) or 0.0)}


def waiting_answers(tools_folder: Path, kind: str) -> list[str]:
    """v1.0.149 (17 November: 12,733 words of CDs answered alike by two
    reviewers stayed open - the answers came after the disc's last pass,
    and a pass that went on skipped the discs it had done): the names
    whose open words are older than an answer to them (v1.0.316: and not
    taken since, :data:`SETTLED`)."""
    base = home(tools_folder)
    out = []
    for file_name in waiting_files(tools_folder, kind):
        # v1.0.319 (24 December: 45 minutes after every start reading
        # 38,000 files over the network for their names): the name is in
        # the file's own name; only one with a sign that may stand for
        # another (``_``) is read
        name = file_name[len(kind) + 1:-len(".json")]
        if "_" in name:
            try:
                name = json.loads((base / OPEN / file_name).read_text(
                    encoding="utf-8")).get("name")
            except (OSError, ValueError, AttributeError):
                continue
        if name:
            out.append(str(name))
    return out


def scan(tools_folder: str, kinds=("cd", "video")) -> dict:
    """v1.0.319 (the owner, 24 December: "maken dat het gebeurt op pav.
    Dan is er geen netwerkverkeer"): task, on the computer of the
    storage - the names with answers waiting, per kind. v1.0.320: it
    counts the answers and lists what the second reviewers take there
    too (both read every file)."""
    place = Path(tools_folder)
    count_answers(place)
    count_answers(place, model=True)
    clear_spares(home(place) / OPEN)
    second_order_later(place)
    out = {kind: waiting_answers(place, kind) for kind in kinds}
    # v1.0.326: and the discs the rules settle without a new answer
    if CD in out:
        had = set(out[CD])
        more = [name for name in rule_names(place) if name not in had]
        more += [name for name in _once_more(place)
                 if name not in had and name not in more]
        out[CD] += [name for name in more if name not in out[CD]]
        if more:
            out["by_rules"] = len(more)
    return out


#: v1.0.347: discs to be gone over once more, also complete ones (a list of
#: names; it goes once they were).
ONCE_MORE = "_once_more.json"


def _once_more(tools_folder: Path, most: int = 3000) -> list[str]:
    path = home(tools_folder) / ONCE_MORE
    try:
        since = path.stat().st_mtime
        names = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    done = settled_ledger(tools_folder)
    left = [str(name) for name in names
            if float(done.get(_file_name(CD, str(name))) or 0.0) < since]
    if not left:
        try:
            path.unlink()
        except OSError:
            pass
    return left[:most]


def mark_settled(tools_folder: Path, kind: str, names,
                 ledger: dict | None = None) -> dict:
    """The answers of ``names`` taken: written down with the time of now
    (an answer that comes later is taken again)."""
    ledger = settled_ledger(tools_folder) if ledger is None else ledger
    now = time.time()
    for name in names:
        ledger[_file_name(kind, name)] = now
    keep_settled(tools_folder, ledger)
    return ledger


def answers(tools_folder: Path, kind: str, name: str) -> dict:
    """What was answered for ``name``: ``{"answers": {id: {...}}}``;
    empty when nothing (readable) is there.

    v1.0.137: from every folder of :data:`ANSWER_FOLDERS`. A word answered
    in one folder is taken; answered alike in several, too; answered
    differently, not (it stays open)."""
    return _merged(home(tools_folder), _file_name(kind, name))


def _merged(base: Path, file_name: str) -> dict:
    """:func:`answers` of one file name."""
    found = [(folder, one) for folder, one in (
        (folder, _one_answer(base / folder / file_name))
        for folder in ANSWER_FOLDERS) if one is not None]
    if not found:
        return {}
    reviewed = any(folder in REVIEWED for folder, _one in found)
    merged: dict = {}
    differ: set = set()
    votes: dict = {}
    for folder, one in found:
        for key, value in one["answers"].items():
            # v1.0.264 (E.23: the language model follows the lyrics, also
            # where they differ from the disc): every answer one vote
            weight = 1
            if key in merged and not _same(merged[key], value):
                differ.add(key)
            elif key in merged:
                votes[key] = votes.get(key, 0) + weight
            else:
                votes[key] = weight
            merged.setdefault(key, dict(value))
    for key, value in merged.items():
        value["votes"] = votes.get(key, 1)
    return {"answers": {key: value for key, value in merged.items()
                        if key not in differ},
            "differ": len(differ), "reviewed": reviewed}


def lyrics_wins(word: dict) -> bool:
    """v1.0.312: ``word`` set to the lyrics' word, when it has one."""
    lyric = str(word.get("differs") or word.get("short_of") or "").strip()
    if not lyric:
        return False
    if _plain(lyric) != _plain(str(word.get("text", ""))):
        word["read"] = word.get("text", "")
        word["text"] = lyric
    for key in ("differs", "short_of", "ocr_differs", "why"):
        word.pop(key, None)
    return True


def _plain(text: str) -> str:
    from . import text_check

    return text_check.plain(str(text)).replace("'", "")


# -- karaoke CDs ---------------------------------------------------------------

def cd_word_id(line: dict, word: dict) -> str:
    return f"{float(line.get('start') or 0.0):.2f}:{int(word.get('x0', 0))}"


def _marked(line: dict, word: dict) -> str:
    return " ".join(f"[[{w.get('text', '')}]]" if w is word
                    else str(w.get("text", ""))
                    for w in line.get("words") or [])


def _reader_word(line: dict, word: dict) -> str:
    if "x0" not in word:
        return ""
    theirs = [other for other in line.get("ocr") or [] if "x0" in other
              and min(word["x1"], other["x1"]) -
              max(word["x0"], other["x0"]) > 0]
    return " ".join(str(other.get("read", other.get("text", "")))
                    for other in theirs)


def cd_offered(line: dict, word: dict) -> list[str]:
    """The answers offered for a word of a disc: what was read, the
    lyrics' word, the word it is short of, what the text reader read."""
    offered = [str(word.get("text", ""))]
    for other in (word.get("differs"), word.get("short_of"),
                  _reader_word(line, word)):
        if other and _plain(other) not in {_plain(o) for o in offered}:
            offered.append(str(other))
    return offered


def _more(word: dict, offered: list) -> dict:
    """``{"more": [...]}``: what the readers of C.22 read besides (apart
    from ``offered``: the learned rules know the words by that list)."""
    had = {_plain(one) for one in offered}
    out = []
    for one in word.get("readers") or ():
        if _plain(str(one)) not in had:
            had.add(_plain(str(one)))
            out.append(str(one))
    return {"more": out} if out else {}


def proven(word: dict) -> bool:
    """v1.0.145: a disc's word that stands without lyrics: chosen by the
    reviewers or learned, or read alike by the text reader (``second``) -
    a word list alone is no proof (v1.0.125)."""
    confirmed = str(word.get("confirmed") or "")
    # v1.0.347: the gate too - two votes, one of them a reader of the disc
    return confirmed in ("lyrics", "sound", "learned", "heard",
                         "reader_gate", "two_readers") or \
        confirmed.startswith("task") or bool(word.get("second"))


def cd_open(song: dict, has_lyrics: bool) -> list:
    """The open words of a disc as they go to the task. v1.0.145 (the
    owner, 16 November: the tasks refused the whole texts): never the
    whole text; of a disc without lyrics also each word that is read but
    not :func:`proven`."""
    from .cdg_glyphs import counts_as_read

    words = []
    for line in song.get("lines") or []:
        for word in line.get("words") or []:
            if counts_as_read(word) and (has_lyrics or proven(word)):
                continue
            offered = cd_offered(line, word)
            why = "differs" if word.get("differs") else \
                "short" if word.get("short_of") else \
                "reader" if word.get("ocr_differs") else \
                str(word.get("why") or "unconfirmed")
            words.append({"id": cd_word_id(line, word),
                          "line": _marked(line, word),
                          "read": str(word.get("text", "")),
                          "offered": offered, "why": why,
                          **_more(word, offered)})
    return words


#: v1.0.316 (the owner, 23 December: why are files practically
#: unreadable? 747 of 38,109 open discs had half or more of their open
#: words in glyphs the table does not know - a font it never learned,
#: mostly where no lyrics fit to learn it from; THM Karaoke 71 of its 94
#: heavy): such a disc goes to no reviewer - what they see is no text -
#: and is written down in :data:`UNREADABLE` instead.
UNREADABLE = "_onleesbaar.json"
UNREADABLE_LEAST = 20
UNREADABLE_SHARE = 0.5


def rubbish(text: str) -> bool:
    """A read word that is no word: no two letters in a row, or a sign no
    word has."""
    text = str(text)
    return not re.search(r"[^\W\d_]{2}", text) or \
        bool(re.search(r"[^\w'\u2019,.!?()\-\"&]", text))


def unreadable(words: list) -> bool:
    """The open words of a disc are no text: many, half or more of them
    in unknown glyphs and half or more no word."""
    if len(words) < UNREADABLE_LEAST:
        return False
    unknown = sum(1 for word in words if word.get("why") == "unknown")
    junk = sum(1 for word in words if rubbish(word.get("read", "")))
    return unknown >= UNREADABLE_SHARE * len(words) and \
        junk >= UNREADABLE_SHARE * len(words)


def keep_unreadable(tools_folder: Path, name: str, words: list) -> None:
    """``name`` written down as unreadable (with its numbers), or taken
    off when ``words`` is empty."""
    path = home(tools_folder) / UNREADABLE
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(found, dict):
            found = {}
    except (OSError, ValueError):
        found = {}
    if words:
        found[str(name)] = {
            "words": len(words),
            "unknown": sum(1 for w in words if w.get("why") == "unknown"),
            "at": time.strftime("%Y-%m-%d %H:%M")}
    elif str(name) not in found:
        return
    else:
        found.pop(str(name))
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_suffix(".tmp")
        spare.write_text(json.dumps(found, ensure_ascii=False, indent=1),
                         encoding="utf-8")
        spare.replace(path)
    except OSError:
        pass


_KNOWN: list = []


def known_words() -> frozenset:
    """v1.0.264: the words of the word lists (English and Dutch), once;
    empty when they cannot be had (the gate then never opens)."""
    if not _KNOWN:
        from . import language_packs

        found: set = set()
        for code in ("en", "nl"):
            try:
                found |= set(language_packs.words(code))
            except Exception:  # noqa: BLE001 - no list, no gate
                pass
        _KNOWN.append(frozenset(_plain(w) for w in found))
    return _KNOWN[0]


def seen_so(word: dict, choice: str) -> bool:
    """v1.0.350: did one of the two readers of C.22 read this too?"""
    return bool(_plain(choice)) and _plain(choice) in {
        _plain(str(one)) for one in word.get("readers") or ()}


def reader_gate(line: dict, word: dict, answer: dict | None = None) -> str:
    """v1.0.264 (E.23, the owner's "4 meteen bouwen": the word list and the
    second reader as the gate, the language model one vote more): the
    word to settle a disc's word on without the reviewers, or ``""``.

    * the lyrics' word when the second reader read it too and what the
      letters read is no word while the lyrics' word is - the lyrics and
      a reader apart from the letters agree on a real word;
    * the second reader's word when the language model chose it too and
      it is not what the letters read (two votes, one of them a reader of
      the disc itself).

    v1.0.347: the second reader's word in pieces ("lig ht") is the whole
    word; and the letters mended (:func:`modules.whole_words.sure`)."""
    from . import whole_words

    read = _plain(str(word.get("text", "")))
    said = _reader_word(line, word)
    reader = _plain(said)
    if not reader or reader == read:
        return ""
    lyric = _plain(str(word.get("differs") or ""))
    known = known_words()
    if known:
        mended = whole_words.sure(str(word.get("text", "")), said, lyric)
        if mended:
            return mended
    if " " in reader and whole_words.known(reader):
        reader = reader.replace(" ", "")
        if reader == read:
            return "" if lyric else str(word.get("text", ""))
    if lyric and reader == lyric and known and read not in known and \
            lyric in known:
        return str(word.get("differs"))
    choice = _plain(str((answer or {}).get("choice") or ""))
    if choice and choice == reader:
        return str((answer or {}).get("choice"))
    return ""


def both_read(line: dict, word: dict, choice: str) -> bool:
    """v1.0.143: one reviewer chose what the disc's letters and the text
    reader both read - two machine readings of the disc itself, made apart
    from each other, and a reviewer: that counts as two."""
    mine = _plain(str(word.get("text", "")))
    return bool(mine) and _plain(choice) == mine and \
        _plain(_reader_word(line, word)) == mine


def cd_settle(song: dict, found: dict, rules: dict | None = None) -> int:
    """The answers for a disc taken where the program can stand for
    them, and (v1.0.135) what the answers taught (``rules``, from
    :func:`learned`); how many words they settled. v1.0.312: after the
    Haiku review (``found["reviewed"]``) a word still open is the lyrics'
    word (:func:`lyrics_wins`)."""
    settled = _cd_answers(song, found, rules)
    if found.get("reviewed"):
        settled += _cd_lyrics(song)
    return settled


def _cd_lyrics(song: dict) -> int:
    from . import cdg_glyphs

    settled = 0
    for line in song.get("lines") or []:
        for word in line.get("words") or []:
            if cdg_glyphs.counts_as_read(word) or not lyrics_wins(word):
                continue
            word["syllables"] = [{"text": word["text"],
                                  "start": word.get("start"),
                                  "end": word.get("end")}]
            word.update(confirmed="lyrics_after_review",
                        filled="lyrics_after_review")
            settled += 1
    return settled


def _pieces_joined(song: dict) -> int:
    """v1.0.347: what the rules and the reviewers settled with a word in
    pieces ("I n"; 6,200 words of 22,470 discs) written whole."""
    from .whole_words import whole

    joined = 0
    for line in song.get("lines") or []:
        for word in line.get("words") or []:
            text = str(word.get("text") or "")
            if " " not in text or word.get("confirmed") not in (
                    "learned", "task", "task_read", "reader_gate"):
                continue
            one = whole(text)
            if one != text:
                word["text"] = one
                word["syllables"] = [{"text": one, "start": word.get("start"),
                                      "end": word.get("end")}]
                joined += 1
    return joined


def _bare(text: str) -> str:
    """``text`` without accents."""
    import unicodedata

    return "".join(ch for ch in unicodedata.normalize("NFD", text)
                   if not unicodedata.combining(ch))


def _sites_mended(song: dict) -> int:
    """v1.0.347: a word proven by "another site" that had nothing there
    ("whllte" beside the lyrics' "white"; :func:`modules.text_check.alike`)
    is the lyrics' word when the second reader read that too, and open
    again when it is no word."""
    import difflib

    from . import whole_words

    mended = 0
    if not known_words():
        return 0
    for line in song.get("lines") or []:
        for word in line.get("words") or []:
            right = _plain(str(word.get("other_site") or ""))
            text = _plain(str(word.get("text") or ""))
            if not right or right == text or \
                    word.get("confirmed") != "lyrics":
                continue
            if _bare(right) == _bare(text):         # (only its accents)
                continue
            reader = whole_words.marked(whole_words.joined(
                _reader_word(line, word)), str(word.get("text") or ""))
            if _plain(reader) == right:
                word.update(read=word.get("text", ""), text=reader,
                            filled="lyrics")
                word["syllables"] = [{"text": reader,
                                      "start": word.get("start"),
                                      "end": word.get("end")}]
            elif _plain(reader) != text and not whole_words.known(text) \
                    and whole_words.known(right) and \
                    difflib.SequenceMatcher(None, text, right).ratio() > 0.5:
                word.pop("confirmed")
                word["differs"] = str(word["other_site"])
            else:
                continue
            word.pop("other_site")
            mended += 1
    return mended


def _marks_gone(lines) -> int:
    """v1.0.352 (29 December: "nothi?n'" and "Agai?n" stood proven, for the
    same letters were chosen): a proven word keeps no "?" inside; the one
    nobody can tell is open again."""
    from . import whole_words

    if not known_words():
        return 0
    done = 0
    for line in lines or []:
        for word in line.get("words") or []:
            text = str(word.get("text") or "")
            if not word.get("confirmed") or \
                    not whole_words.marked_inside(text):
                continue
            new = whole_words.unmarked(text, (
                word.get("differs"), word.get("short_of"), word.get("read"),
                word.get("other_site"), _reader_word(line, word)))
            if new:
                word["text"] = new
                if "syllables" in word:
                    word["syllables"] = [{"text": new,
                                          "start": word.get("start"),
                                          "end": word.get("end")}]
            else:
                word.pop("confirmed")
            done += 1
    return done


def _cd_answers(song: dict, found: dict, rules: dict | None) -> int:
    from . import cdg_glyphs, whole_words

    given = found.get("answers") or {}
    settled = _pieces_joined(song) + _sites_mended(song)
    for line in song.get("lines") or []:
        for word in line.get("words") or []:
            if cdg_glyphs.counts_as_read(word):
                continue
            answer = given.get(cd_word_id(line, word))
            gate = reader_gate(line, word, answer)
            if gate:
                if _plain(gate) != _plain(str(word.get("text", ""))):
                    word["read"] = word.get("text", "")
                    word["text"] = gate
                word["syllables"] = [{"text": word["text"],
                                      "start": word.get("start"),
                                      "end": word.get("end")}]
                word.update(confirmed="reader_gate", filled="reader_gate")
                for key in ("differs", "short_of", "ocr_differs", "why"):
                    word.pop(key, None)
                settled += 1
                continue
            if not given and not rules:
                continue
            if not answer:
                choice = (rules or {}).get(rule_key(cd_offered(line, word)))
                if choice and _settle(word, choice, cd_offered(line, word)):
                    word["syllables"] = [{"text": word["text"],
                                          "start": word.get("start"),
                                          "end": word.get("end")}]
                    for key in ("short_of", "ocr_differs", "why"):
                        word.pop(key, None)
                    settled += 1
                continue
            offered = {_plain(str(word.get("text", "")))}
            offered |= {_plain(other) for other in (
                word.get("differs"), word.get("short_of"),
                _reader_word(line, word)) if other}
            choice = str(answer.get("choice") or "").strip()
            seen = seen_so(word, choice)
            both = seen or both_read(line, word, choice)
            if not both and not agreed(answer, rules, cd_offered(line, word)):
                continue
            # v1.0.261: a word none of the readers gave (the language
            # model's own correction) only when two answers chose it
            if not choice or (_plain(choice) not in offered and not seen and
                              int(answer.get("votes") or 1) < OWN_WORD_LEAST):
                continue
            text = whole_words.whole(choice)
            if _plain(text) != _plain(str(word.get("text", ""))):
                word["read"] = word.get("text", "")
                word["text"] = text
                word["syllables"] = [{"text": text,
                                      "start": word.get("start"),
                                      "end": word.get("end")}]
            word.update(confirmed="task_read" if both else "task",
                        filled="task")
            for key in ("differs", "short_of", "ocr_differs", "why"):
                word.pop(key, None)
            settled += 1
    return settled + _marks_gone(song.get("lines"))


# -- KaraFun videos ------------------------------------------------------------

def video_ids(lines) -> list[list[str]]:
    """The ids of the words of every line. v1.0.350 (29 December: both
    readers sure of "there's Christmas" where "as long" stood): lines that
    come on the screen together had the same ids, so an answer could go to
    the other line; the first keeps them, the others have their height
    too."""
    out, had = [], set()
    for line in lines or []:
        start = f"{float(line.get('appear') or 0.0):.2f}"
        place = ""
        if start in had:
            box = line.get("box") or [0, len(out)]
            place = f"@{int(box[1])}"
        had.add(start)
        out.append([f"{start}:{index}{place}"
                    for index in range(len(line.get("words") or []))])
    return out


def video_offered(word: dict) -> list[str]:
    offered = [str(word.get("text", ""))]
    for other in (word.get("differs"), word.get("read")):
        if other and _plain(other) not in {_plain(o) for o in offered}:
            offered.append(str(other))
    return offered


def video_open(lines: list) -> list:
    """The open words of a finished video (its ``lines`` as
    :func:`modules.video_check.check` gives them)."""
    words = []
    for line, ids in zip(lines or [], video_ids(lines)):
        row = line.get("words") or []
        for index, word in enumerate(row):
            if word.get("confirmed"):
                continue
            offered = video_offered(word)
            words.append({
                "id": ids[index],
                "line": " ".join(
                    f"[[{w.get('text', '')}]]" if n == index
                    else str(w.get("text", "")) for n, w in enumerate(row)),
                "read": str(word.get("text", "")), "offered": offered,
                "why": "differs" if word.get("differs") else "unconfirmed",
                **_more(word, offered)})
    return words


def video_settle(lines: list, given: dict, rules: dict | None = None,
                 reviewed: bool = False) -> int:
    """The answers for a video: only a choice among what was offered;
    v1.0.135: and what the answers taught (``rules``); v1.0.312: after the
    Haiku review a word still open is the lyrics' word."""
    settled = _video_answers(lines, given, rules)
    if reviewed:
        for line in lines or []:
            for word in line.get("words") or []:
                if not word.get("confirmed") and lyrics_wins(word):
                    word["confirmed"] = "lyrics_after_review"
                    settled += 1
    return settled


def _video_answers(lines: list, given: dict, rules: dict | None) -> int:
    settled = 0
    for line, ids in zip(lines or [], video_ids(lines)):
        for index, word in enumerate(line.get("words") or []):
            if word.get("confirmed"):
                continue
            answer = (given or {}).get(ids[index])
            choice = str((answer or {}).get("choice") or "").strip()
            seen = seen_so(word, choice)
            if choice and not seen and \
                    not agreed(answer, rules, video_offered(word)):
                continue
            if not choice:
                learned_choice = (rules or {}).get(
                    rule_key(video_offered(word)))
                if learned_choice and _settle(word, learned_choice,
                                              video_offered(word)):
                    settled += 1
                continue
            offered = {_plain(other) for other in (
                word.get("text"), word.get("differs"), word.get("read"))
                if other}
            if _plain(choice) not in offered and not seen and \
                    int(answer.get("votes") or 1) < OWN_WORD_LEAST:
                continue
            if _plain(choice) != _plain(str(word.get("text", ""))):
                word["read"] = word.get("text", "")
                word["text"] = choice
            word["confirmed"] = "task"
            word.pop("differs", None)
            settled += 1
    return settled + _marks_gone(lines)


# -- v1.0.135: what the answers taught ----------------------------------------

def rule_key(offered) -> str:
    """The offered words, plain and in their order, as one key."""
    return "|".join(_plain(str(o)) for o in offered)


def _settle(word: dict, choice: str, offered: list) -> bool:
    """``word`` set to the offered word ``choice`` (plain) by a rule."""
    from .whole_words import whole

    text = whole(next((str(o) for o in offered if _plain(o) == choice), ""))
    if not text:
        return False
    if _plain(text) != _plain(str(word.get("text", ""))):
        word["read"] = word.get("text", "")
        word["text"] = text
    word.update(confirmed="learned", filled="learned")
    word.pop("differs", None)
    return True


def _load_learned(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault("seen", {})
    data.setdefault("pairs", {})
    return data


def count_answers(tools_folder: Path, model: bool = False) -> dict:
    """Every answer file not counted yet (or changed since) counted into
    ``learned.json`` by the words offered then; the ledger. v1.0.326:
    ``model`` - the answers of the language model, apart
    (:data:`LEARNED_LLM`): it never teaches itself."""
    folder = home(tools_folder)
    path = folder / (LEARNED_LLM if model else LEARNED)
    data = _load_learned(path)
    seen, pairs = data["seen"], data["pairs"]
    changed = False
    # v1.0.320 (24 December: ten minutes of work, then half an hour of
    # nothing - every answer file looked up over the network, one by one,
    # each ten minutes): one listing per folder; an answer whose open file
    # is gone has nothing to pair with and is not read
    opened_now = _times(folder / OPEN, "")
    files = []
    for place in ANSWER_FOLDERS:
        if (place == LLM_ANSWERS) != model:
            continue
        files += [(folder / place / name, round(at, 1)) for name, at in
                  _times(folder / place, "").items()
                  if not name.startswith("_") and name in opened_now]
    for answer_file, stamp in files:
        # v1.0.137: the task's answers by their name (as before), the
        # others by their folder too
        where = answer_file.name if answer_file.parent.name == ANSWERS \
            else f"{answer_file.parent.name}/{answer_file.name}"
        before = seen.get(where)
        if isinstance(before, (int, float)) and abs(before - stamp) < 2.0:
            continue
        try:
            given = json.loads(answer_file.read_text(encoding="utf-8"))
            opened = json.loads((folder / OPEN / answer_file.name)
                                .read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue        # its open file is gone: nothing to pair with
        seen[where] = stamp
        changed = True
        offered = {str(w.get("id")): w.get("offered") or []
                   for w in opened.get("words") or [] if isinstance(w, dict)}
        for word_id, answer in ((given or {}).get("answers") or {}).items():
            if not isinstance(answer, dict):
                continue
            choice = _plain(str(answer.get("choice") or "").strip())
            words = offered.get(str(word_id))
            if not choice or not words or choice not in {
                    _plain(str(o)) for o in words}:
                continue
            tally = pairs.setdefault(rule_key(words), {})
            tally[choice] = int(tally.get(choice, 0)) + 1
    if changed:
        try:
            import os

            spare = path.with_name(f"{path.stem}_{os.getpid()}.tmp")
            spare.write_text(json.dumps(data, ensure_ascii=False),
                             encoding="utf-8")
            spare.replace(path)
        except OSError:
            pass
    return data


def rules_of(pairs: dict, least: int = LEARN_LEAST,
             share: float = LEARN_SHARE) -> dict:
    """Offered words -> the choice the answers made for them, where they
    agree enough."""
    out = {}
    for key, tally in pairs.items():
        counts = Counter({k: int(v) for k, v in (tally or {}).items()})
        total = sum(counts.values())
        if total < least:
            continue
        choice, most = counts.most_common(1)[0]
        if most / total >= share:
            out[key] = choice
    return out


def letters_of(offered) -> str:
    """Where the first two offered words differ, as one key ("" when they
    do not)."""
    words = [_plain(str(word)) for word in list(offered)[:2]]
    if len(words) < 2 or not all(words) or words[0] == words[1]:
        return ""
    return _letters(*words)


@functools.lru_cache(maxsize=200_000)
def _letters(one: str, two: str) -> str:
    import difflib

    return ";".join(f"{one[i:j]}>{two[x:y]}" for tag, i, j, x, y in
                    difflib.SequenceMatcher(None, one, two, autojunk=False)
                    .get_opcodes() if tag != "equal")


class Rules(dict):
    """The sure rules (offered words -> choice); ``hints`` and ``letters``
    only count beside an answer (:func:`agreed`)."""

    def __init__(self, sure=(), hints=None, letters=None) -> None:
        super().__init__(sure)
        self.hints, self.letters = dict(hints or {}), dict(letters or {})

    def hint(self, offered) -> str:
        found = self.get(rule_key(offered)) or \
            self.hints.get(rule_key(offered))
        if found:
            return found
        side = self.letters.get(letters_of(offered))
        return "" if side is None else _plain(str(list(offered)[side]))


def letter_rules(pairs: dict) -> dict:
    """Letters taken for others -> which of the two offered words is
    right (0, 1)."""
    tally: dict = {}
    for number, (key, votes) in enumerate(pairs.items()):
        if number % 500 == 499:
            time.sleep(0.002)           # (the window goes first)
        offered = key.split("|")
        letters = letters_of(offered)
        if not letters:
            continue
        row = tally.setdefault(letters, [0, 0, 0])
        row[0] += int((votes or {}).get(offered[0], 0))
        row[1] += int((votes or {}).get(offered[1], 0))
        row[2] += 1
    return {letters: int(row[1] > row[0]) for letters, row in tally.items()
            if row[2] >= LETTER_WORDS and sum(row[:2]) >= LETTER_LEAST and
            max(row[:2]) / sum(row[:2]) >= LETTER_SHARE}


def all_rules(pairs: dict, model: dict | None = None) -> Rules:
    """``pairs``: what the reviewers chose; ``model``: what the language
    model did - a rule only where the reviewers never said otherwise."""
    sure = rules_of(pairs)
    for key, choice in rules_of(model or {}, LLM_LEAST).items():
        votes = pairs.get(key) or {}
        if key not in sure and set(votes) == {choice} and \
                int(votes[choice]) >= LLM_BESIDE:
            sure[key] = choice
    return Rules(sure, rules_of(pairs, HINT_LEAST, HINT_SHARE),
                 letter_rules(pairs))


def _keep_rules(rules: Rules) -> None:
    try:
        text = json.dumps({"sure": rules, "hints": rules.hints,
                           "letters": rules.letters}, ensure_ascii=False)
        if RULES_FILE.exists() and RULES_FILE.read_text(
                encoding="utf-8") == text:
            return
        spare = RULES_FILE.with_suffix(".tmp")
        spare.write_text(text, encoding="utf-8")
        spare.replace(RULES_FILE)
    except OSError:
        pass


def _rules_here() -> Rules:
    try:
        found = json.loads(RULES_FILE.read_text(encoding="utf-8"))
        return Rules(found["sure"], found["hints"], found["letters"])
    except (OSError, ValueError, KeyError, TypeError):
        return Rules()


def _pieces_settle(words: list, model_file: Path) -> bool:
    """Would :func:`reader_gate` settle one of these open words now: the
    letters mended are the second reader's word, or the language model
    said the word that one has in pieces?"""
    from . import whole_words

    pieces = {}
    for word in words:
        read, *others = [str(o) for o in word.get("offered") or [""]]
        if any(whole_words.sure(read, other) for other in others):
            return True
        for other in others:
            if " " in _plain(other) and whole_words.known(other):
                pieces[str(word.get("id"))] = _plain(other).replace(" ", "")
    if not pieces:
        return False
    given = (_one_answer(model_file) or {}).get("answers") or {}
    return any(_plain(str((given.get(key) or {}).get("choice") or "")) ==
               whole for key, whole in pieces.items())


def rule_names(tools_folder: Path, most: int = RULES_A_DAY) -> list[str]:
    """v1.0.326: discs whose open words the rules settle now though no new
    answer came, once a day at most ``most`` (on the computer of the
    storage: it reads the open files)."""
    base = home(tools_folder)
    path = base / RULES_DONE
    try:
        kept = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        kept = {}
    if not isinstance(kept, dict):
        kept = {}
    today = time.strftime("%Y-%m-%d")
    fresh = kept.get("rules") != RULES_VERSION
    if kept.get("day") == today and not fresh:
        return []
    rules = learned(tools_folder)
    done = {} if fresh else dict(kept.get("done") or {})
    names: list[str] = []
    if rules or known_words():
        for file_name, at in sorted(_times(base / OPEN, f"{CD}_").items()):
            if len(names) >= most:
                break
            if done.get(file_name) == round(at):
                continue
            try:
                data = json.loads((base / OPEN / file_name).read_text(
                    encoding="utf-8"))
            except (OSError, ValueError):
                continue
            done[file_name] = round(at)
            if data.get("name") and any(
                    rules.get(rule_key(word.get("offered") or []))
                    for word in data.get("words") or []) or \
                    data.get("name") and _pieces_settle(
                        data.get("words") or [],
                        base / LLM_ANSWERS / file_name):
                names.append(str(data["name"]))
    try:
        spare = path.with_suffix(".tmp")
        spare.write_text(json.dumps({"day": today, "rules": RULES_VERSION,
                                     "done": done},
                                    ensure_ascii=False), encoding="utf-8")
        spare.replace(path)
    except OSError:
        return []
    return names


def clear_spares(folder: Path, older_s: float = 86400.0) -> int:
    """Half written files (``.tmp``) of a program that was stopped."""
    count = 0
    try:
        for path in Path(folder).glob("*.tmp"):
            try:
                if time.time() - path.stat().st_mtime > older_s:
                    path.unlink()
                    count += 1
            except OSError:
                continue
    except OSError:
        pass
    return count


def learned(tools_folder: Path) -> dict:
    """The rules the answers taught (counted again every
    :data:`LEARN_AGAIN_S`)."""
    where = str(home(tools_folder))
    kept = _RULES.get(where)
    now = time.monotonic()
    if kept is not None and now - kept[0] < LEARN_AGAIN_S:
        return kept[1]
    pairs = count_answers(tools_folder).get("pairs") or {}
    if pairs:
        rules = all_rules(pairs, _load_learned(
            home(tools_folder) / LEARNED_LLM)["pairs"])
        _keep_rules(rules)
    else:
        # nothing there: the storage is away
        rules = Rules() if home(tools_folder).is_dir() else _rules_here()
    _RULES[where] = (now, rules)
    return rules


#: v1.0.194 (1 December: the interim pass of C.11 stood half an hour in
#: second_order - every open file and its answers read, every ten minutes,
#: while it handed out nothing): the list of the second reviewers is made
#: beside the work, once in this long at most.
SECOND_ORDER_EVERY_S = 3600.0
_LATER: dict = {}


def second_order_later(tools_folder: Path,
                       every_s: float = SECOND_ORDER_EVERY_S):
    """:func:`write_second_order` in a thread of its own, when none runs
    and the last began ``every_s`` ago or more; the thread (or ``None``)."""
    import threading

    where = str(home(tools_folder))
    found = _LATER.get(where)
    now = time.monotonic()
    if found is not None and (found[1].is_alive() or
                              now - found[0] < every_s):
        return None
    thread = threading.Thread(target=write_second_order,
                              args=(tools_folder,), daemon=True,
                              name="second-order")
    _LATER[where] = (now, thread)
    thread.start()
    return thread


def _names(folder: Path) -> set:
    try:
        return {p.name for p in folder.glob("*.json")
                if not p.name.startswith("_")}
    except OSError:
        return set()


def second_order(tools_folder: Path) -> list[str]:
    """The open files with a word one reviewer answered and no other,
    fewest open words first (then by name). v1.0.149: by the words, from
    whichever folder the one answer came (it was: a file a first reviewer
    answered and no second one)."""
    folder = home(tools_folder)
    ranked = []
    for name in sorted(_names(folder / OPEN)):
        try:
            data = json.loads((folder / OPEN / name).read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            continue
        words = data.get("words") or []
        given = _merged(folder, name).get("answers") or {}
        if any(int((given.get(str(word.get("id"))) or {}).get("votes")
                   or 0) == 1 and given[str(word.get("id"))].get("choice")
               for word in words):
            ranked.append((len(words), name))
    return [name for _, name in sorted(ranked)]


def write_second_order(tools_folder: Path) -> int:
    """:func:`second_order` as a list of names, one a line; how many."""
    names = second_order(tools_folder)
    path = home(tools_folder) / SECOND_ORDER
    try:
        spare = path.with_suffix(".tmp")
        spare.write_text("".join(f"{n}\n" for n in names), encoding="utf-8")
        spare.replace(path)
    except OSError:
        pass
    return len(names)


def agreed(answer: dict, rules: dict | None, offered: list) -> bool:
    """v1.0.141: an answer the program may stand for: chosen alike by
    :data:`AGREE_LEAST` folders, or by one with a learned rule that
    chooses the same (an answer without "votes" is from before: one)."""
    if int(answer.get("votes") or 1) >= AGREE_LEAST:
        return True
    rule = rules.hint(offered) if isinstance(rules, Rules) else \
        (rules or {}).get(rule_key(offered))
    return bool(rule) and rule == _plain(str(answer.get("choice") or ""))
