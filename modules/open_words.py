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
#: v1.0.138: "answers_haiku" - the second scheduled task (Haiku; on the
#: 100 fixed files 98 % alike with the first where both chose).
FOR_CHAT = "for_chat"
CD = "cd"
VIDEO = "video"
#: v1.0.135: what the answers taught, beside them.
LEARNED = "learned.json"
#: The same offered words answered the same way this often ...
LEARN_LEAST = 20
#: ... and in at least this share of their answers: the program does it.
LEARN_SHARE = 0.99
#: The answers are counted again after this long (s).
LEARN_AGAIN_S = 600.0
_RULES: dict = {}


def home(tools_folder: Path) -> Path:
    return Path(tools_folder) / FOLDER


def _file_name(kind: str, name: str) -> str:
    return f"{kind}_" + re.sub(r'[\\/:*?"<>|]', "_", str(name)) + ".json"


def write_open(tools_folder: Path, kind: str, name: str, words: list
               ) -> bool:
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
        spare = path.with_suffix(".tmp")
        spare.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                         encoding="utf-8")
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


def waiting_answers(tools_folder: Path, kind: str) -> list[str]:
    """v1.0.149 (17 November: 12,733 words of CDs answered alike by two
    reviewers stayed open - the answers came after the disc's last pass,
    and a pass that went on skipped the discs it had done): the names
    whose open words are older than an answer to them."""
    base = home(tools_folder)
    out = []
    try:
        opened = sorted((base / OPEN).glob(f"{kind}_*.json"))
    except OSError:
        return out
    for path in opened:
        try:
            since = path.stat().st_mtime
            newer = any((base / folder / path.name).exists() and
                        (base / folder / path.name).stat().st_mtime > since
                        for folder in ANSWER_FOLDERS)
        except OSError:
            continue
        if not newer:
            continue
        try:
            name = json.loads(path.read_text(encoding="utf-8")).get("name")
        except (OSError, ValueError, AttributeError):
            continue
        if name:
            out.append(str(name))
    return out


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
            "differ": len(differ)}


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


def proven(word: dict) -> bool:
    """v1.0.145: a disc's word that stands without lyrics: chosen by the
    reviewers or learned, or read alike by the text reader (``second``) -
    a word list alone is no proof (v1.0.125)."""
    confirmed = str(word.get("confirmed") or "")
    return confirmed in ("lyrics", "sound", "learned") or \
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
                          "offered": offered, "why": why})
    return words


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


def reader_gate(line: dict, word: dict, answer: dict | None = None) -> str:
    """v1.0.264 (E.23, the owner's "4 meteen bouwen": the word list and the
    second reader as the gate, the language model one vote more): the
    word to settle a disc's word on without the reviewers, or ``""``.

    * the lyrics' word when the second reader read it too and what the
      letters read is no word while the lyrics' word is - the lyrics and
      a reader apart from the letters agree on a real word;
    * the second reader's word when the language model chose it too and
      it is not what the letters read (two votes, one of them a reader of
      the disc itself)."""
    read = _plain(str(word.get("text", "")))
    reader = _plain(_reader_word(line, word))
    if not reader or reader == read:
        return ""
    lyric = _plain(str(word.get("differs") or ""))
    known = known_words()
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
    :func:`learned`); how many words they settled."""
    from . import cdg_glyphs

    given = found.get("answers") or {}
    settled = 0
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
            both = both_read(line, word, choice)
            if not both and not agreed(answer, rules, cd_offered(line, word)):
                continue
            # v1.0.261: a word none of the readers gave (the language
            # model's own correction) only when two answers chose it
            if not choice or (_plain(choice) not in offered and
                              int(answer.get("votes") or 1) < OWN_WORD_LEAST):
                continue
            text = choice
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
    return settled


# -- KaraFun videos ------------------------------------------------------------

def video_word_id(line: dict, index: int) -> str:
    return f"{float(line.get('appear') or 0.0):.2f}:{index}"


def video_offered(word: dict) -> list[str]:
    offered = [str(word.get("text", ""))]
    for other in (word.get("differs"), word.get("read")):
        if other and _plain(other) not in {_plain(o) for o in offered}:
            offered.append(str(other))
    return offered


def video_open(lines: list) -> list:
    """The open words of a finished video (its ``lines`` as
    :func:`modules.karafun_check.check` gives them)."""
    words = []
    for line in lines or []:
        row = line.get("words") or []
        for index, word in enumerate(row):
            if word.get("confirmed"):
                continue
            offered = video_offered(word)
            words.append({
                "id": video_word_id(line, index),
                "line": " ".join(
                    f"[[{w.get('text', '')}]]" if n == index
                    else str(w.get("text", "")) for n, w in enumerate(row)),
                "read": str(word.get("text", "")), "offered": offered,
                "why": "differs" if word.get("differs") else "unconfirmed"})
    return words


def video_settle(lines: list, given: dict, rules: dict | None = None
                 ) -> int:
    """The answers for a video: only a choice among what was offered;
    v1.0.135: and what the answers taught (``rules``)."""
    settled = 0
    for line in lines or []:
        for index, word in enumerate(line.get("words") or []):
            if word.get("confirmed"):
                continue
            answer = (given or {}).get(video_word_id(line, index))
            choice = str((answer or {}).get("choice") or "").strip()
            if choice and not agreed(answer, rules, video_offered(word)):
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
            if _plain(choice) not in offered and \
                    int(answer.get("votes") or 1) < OWN_WORD_LEAST:
                continue
            if _plain(choice) != _plain(str(word.get("text", ""))):
                word["read"] = word.get("text", "")
                word["text"] = choice
            word["confirmed"] = "task"
            word.pop("differs", None)
            settled += 1
    return settled


# -- v1.0.135: what the answers taught ----------------------------------------

def rule_key(offered) -> str:
    """The offered words, plain and in their order, as one key."""
    return "|".join(_plain(str(o)) for o in offered)


def _settle(word: dict, choice: str, offered: list) -> bool:
    """``word`` set to the offered word ``choice`` (plain) by a rule."""
    text = next((str(o) for o in offered if _plain(o) == choice), "")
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


def count_answers(tools_folder: Path) -> dict:
    """Every answer file not counted yet (or changed since) counted into
    ``learned.json`` by the words offered then; the ledger."""
    folder = home(tools_folder)
    path = folder / LEARNED
    data = _load_learned(path)
    seen, pairs = data["seen"], data["pairs"]
    changed = False
    files = []
    for place in ANSWER_FOLDERS:
        if place == LLM_ANSWERS:
            continue
        try:
            files += [p for p in (folder / place).glob("*.json")
                      if not p.name.startswith("_")]
        except OSError:
            pass
    for answer_file in files:
        try:
            stamp = round(answer_file.stat().st_mtime, 1)
        except OSError:
            continue
        # v1.0.137: the task's answers by their name (as before), the
        # others by their folder too
        where = answer_file.name if answer_file.parent.name == ANSWERS \
            else f"{answer_file.parent.name}/{answer_file.name}"
        if seen.get(where) == stamp:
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
            spare = path.with_suffix(".tmp")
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


def learned(tools_folder: Path) -> dict:
    """The rules the answers taught (counted again every
    :data:`LEARN_AGAIN_S`)."""
    where = str(home(tools_folder))
    kept = _RULES.get(where)
    now = time.monotonic()
    if kept is not None and now - kept[0] < LEARN_AGAIN_S:
        return kept[1]
    rules = rules_of(count_answers(tools_folder).get("pairs") or {})
    second_order_later(tools_folder)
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
    rule = (rules or {}).get(rule_key(offered))
    return bool(rule) and rule == _plain(str(answer.get("choice") or ""))
