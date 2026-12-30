"""v1.0.263: E.23 - ways of asking the language model, measured on real
reading faults.

The owner, 9 December: "Zoek een mooie set uit om beide varianten te
testen, deze keer graag goed opletten dat het ook nuttige en betrouwbare
resultaten oplevert". v1.0.263 measured the rules of v1.0.261 against the
owner's lyrics corrector per line: both follow the lyrics, also where the
lyrics differ from the disc (right 7 and 11 times of 50 there), the
corrector's sureness said nothing (179 of 185 at 90 or more, 48 % right)
and it took 18 s a line. v1.0.264 (the owner: "Deze 4 meteen bouwen"):
the corrector went; measured now are the rules per word, the same word
asked **neutrally** (where each option comes from not said, the order
turned for half) and the **gate** of the word list without a model
(:func:`gate`).

**The set** (:func:`build_set`, kept in ``nakijken\\llm\\e23_set.json``
so every run asks the same): words of discs at 100 % whose right word
was settled by something else than the lyrics - two reviewers alike
(``task``), a rule they taught (``learned``) or a second reader
(``second``); never a word the lyrics alone put right, so the lyrics
cannot be right by construction. The line must lie well on the lyrics
(:data:`LINE_FIT` of its other words alike), at least
:data:`LINE_LEAST` words; one word a disc per kind. Kinds:

* ``ocr_wrong`` - read wrongly by OCR, the lyrics have the right word;
* ``ocr_wrong_no_lyrics`` - the same kind, the lyrics left out (a song
  without lyrics);
* ``lyrics_differ`` - read right, the lyrics have another word (another
  way to write it, or the site is wrong); like every kind only where the
  words beside it lie on the lyrics' words beside it (:func:`anchored`),
  so the word compared is the one on that place;
* ``both_wrong`` - read wrongly, the lyrics have yet another word;
* ``agree`` - read right and the lyrics alike (nothing to change).

v1.0.265 (the owner: "een nieuwe test maken met verbeteringen"): each
word also keeps what the second reader read on its place (``reader``)
and what settled it (``source``), so the second reader as the gate is
measured too - only on words not settled by that reader itself
(``source`` other than ``second``), else it would be right by
construction. The set file carries :data:`SET_VERSION`; an older one is
made anew.

v1.0.266 (run 3: neutral and the second reader alike 46 of 46 right,
the lyrics' word the second reader read 19 of 19; C.16 asks neutrally
now): the rules way went; measured are the neutral question and the
gates.

**Measured** (:func:`judge`): per way and per kind how often the word on
its place is right; for the gate how many it takes and how many of those
are right - the number that matters for 100 %.
"""
from __future__ import annotations

import csv
import json
import logging
import random
from collections import Counter
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.23"
SET_FILE = "e23_set.json"
RESULT_FILE = "e23.json"
SHEET = "e23.csv"
#: Words of each kind in the set (the control fewer).
PER_KIND = {"ocr_wrong": 50, "ocr_wrong_no_lyrics": 30,
            "lyrics_differ": 50, "both_wrong": 30, "agree": 25}
#: A line counts when this share of its other words is the lyrics' word.
LINE_FIT = 0.7
LINE_LEAST = 4
#: The gate: how far apart the letters of what was read and the lyrics'
#: word may be (E.23, 9 December: 0.5 took 37 % of the words, 86 % right
#: in the mix of the discs).
GATE_COST = 0.5
SEED = 263
#: The same fault at most this often a kind.
SAME_FAULT = 2
#: The form of the set file (v1.0.265: ``reader`` and ``source`` added).
SET_VERSION = 2


def _plain(word) -> str:
    from . import lyric_align

    return lyric_align.plain(str(word or ""))


def independent(word: dict) -> bool:
    """The right word settled by something else than the lyrics."""
    confirmed = str(word.get("confirmed") or "")
    return confirmed.startswith("task") or confirmed == "learned" or \
        bool(word.get("second"))


#: A word with what is inside it ("can't", "rock'n'roll" stay whole).
_WORD = __import__("re").compile(r"[^\W_]+(?:['\u2019][^\W_]+)*")


def source(word: dict) -> str:
    """What settled the word: ``task``, ``learned`` or ``second``."""
    confirmed = str(word.get("confirmed") or "")
    if confirmed.startswith("task"):
        return "task"
    return "learned" if confirmed == "learned" else "second"


def _words(text: str) -> list[str]:
    return _WORD.findall(str(text))


def _lyric_lines(reference) -> list[list[str]]:
    return [_words(line) for line in reference.lines if _words(line)]


def anchored(placed: list, alike: list, i: int) -> bool:
    """The word lies on its place for sure: its neighbours lie on the
    lyrics' words next to its own and are those words (a line that only
    fits loosely gives no word to judge)."""
    j = placed[i]
    if j is None:
        return False
    for k, step in ((i - 1, -1), (i + 1, 1)):
        if 0 <= k < len(placed) and not (placed[k] == j + step and
                                         alike[k]):
            return False
    return True


def candidates(disc: dict, reference) -> list[dict]:
    """Every word of a disc at 100 % that fits a kind, with its context."""
    from . import lyric_align

    song = disc.get("song") or {}
    from .open_words import _reader_word

    kept = [(line, [w for w in line.get("words") or []
                    if w.get("kind") != "instruction" and
                    str(w.get("text") or "")])
            for line in song.get("lines") or [] if isinstance(line, dict)]
    kept = [(line, words) for line, words in kept if words]
    lines = [words for _, words in kept]
    lyric_lines = _lyric_lines(reference) if reference is not None else []
    plain_lines = [{_plain(w) for w in words} for words in lyric_lines]
    out = []

    def ocr(words: list[dict]) -> list[str]:
        return [str(w.get("read") or w.get("text")) for w in words]

    for number, words in enumerate(lines):
        if len(words) < LINE_LEAST or not lyric_lines:
            continue
        final = [str(w.get("text")) for w in words]
        # the lyric line with most words alike, and its neighbours: laying
        # a line on the whole text word for word takes too long
        mine = {_plain(w) for w in final}
        best = max(range(len(lyric_lines)),
                   key=lambda n: len(mine & plain_lines[n]))
        first = max(0, best - 1)
        flat, line_of = [], []
        for n in range(first, min(len(lyric_lines), best + 2)):
            flat.extend(lyric_lines[n])
            line_of.extend([n] * len(lyric_lines[n]))
        placed = lyric_align.align(final, flat)
        alike = [j is not None and _plain(flat[j]) == _plain(final[i])
                 for i, j in enumerate(placed)]
        for i, word in enumerate(words):
            truth = final[i]
            if len(_plain(truth)) < 2 or not independent(word):
                continue
            others = [ok for k, ok in enumerate(alike) if k != i]
            if not others or sum(others) / len(others) < LINE_FIT or \
                    not anchored(placed, alike, i):
                continue
            j = placed[i]
            lyric = flat[j] if j is not None else ""
            read = str(word.get("read") or truth)
            changed = _plain(read) != _plain(truth)
            same = bool(lyric) and _plain(lyric) == _plain(truth)
            if changed and same:
                kinds = ["ocr_wrong", "ocr_wrong_no_lyrics"]
            elif not changed and lyric and not same:
                kinds = ["lyrics_differ"]
            elif changed and lyric and not same:
                kinds = ["both_wrong"]
            elif not changed and same:
                kinds = ["agree"]
            else:
                continue
            ocr_line = ocr(words)
            for kind in kinds:
                shown = kind != "ocr_wrong_no_lyrics"
                out.append({
                    "kind": kind, "at": i, "read": read, "truth": truth,
                    "lyric": lyric if shown else "",
                    "reader": _reader_word(kept[number][0], word),
                    "source": source(word),
                    "line_a": " ".join(ocr_line),
                    "final_line": " ".join(final),
                    "line_marked": " ".join(
                        f"[[{w}]]" if k == i else w
                        for k, w in enumerate(ocr_line))})
    return out


def build_set(db, per_kind: dict | None = None, seed: int = SEED,
              most_discs: int = 4000, skip_discs=()) -> list[dict]:
    """The set: one word a disc per kind, discs in a fixed random order.
    v1.0.297: ``skip_discs`` - discs of another set left out (E.29)."""
    from . import cdg_truth, lyrics_fetch, song_store

    per_kind = dict(per_kind or PER_KIND)
    rows = db.execute("SELECT name, data FROM reading WHERE place = "
                      "'karaokecd_read' AND data IS NOT NULL").fetchall()
    rng = random.Random(seed)
    rng.shuffle(rows)
    chosen: dict[str, list] = {kind: [] for kind in per_kind}
    # the same fault ("AII" for "All") at most twice a kind: a set of
    # many sorts of faults, not one sort many times
    pairs: Counter = Counter()
    skip = {str(disc) for disc in skip_discs}
    for name, blob in rows[:most_discs]:
        if all(len(chosen[k]) >= n for k, n in per_kind.items()):
            break
        if str(name) in skip:
            continue
        disc = song_store.unpack(blob)
        if not isinstance(disc, dict):
            continue
        reference = lyrics_fetch.load_cached(
            *cdg_truth.search_names(Path(str(disc.get("file") or name))))
        if reference is None or not reference.lines:
            continue
        found = candidates(disc, reference)
        rng.shuffle(found)
        taken = set()
        for item in found:
            kind = item["kind"]
            pair = (kind, item["read"].lower(), item["truth"].lower())
            if kind in taken or len(chosen[kind]) >= per_kind[kind] or \
                    pairs[pair] >= SAME_FAULT:
                continue
            taken.add(kind)
            pairs[pair] += 1
            item["disc"] = str(name)
            chosen[kind].append(item)
    out = []
    for kind in per_kind:
        out.extend(chosen[kind])
    for number, item in enumerate(out):
        item["id"] = f"{number + 1:03d}"
    return out


def gate(item: dict) -> str:
    """The word list as the gate, without a model (E.23 measures it): the
    lyrics' word when what was read is no word, the lyrics' word is one,
    they are not two ways to write one word and their letters are close
    (letters a reader confuses cheaper); else ``""``."""
    from . import lyric_align, open_words, text_check

    read, lyric = item["read"], item["lyric"]
    known = open_words.known_words()
    if not lyric or not known or _plain(read) in known or \
            _plain(lyric) not in known or \
            text_check.spelled_alike(read, lyric) or \
            lyric_align.word_cost(read, lyric) > GATE_COST:
        return ""
    return lyric


def reader_gate(item: dict) -> str:
    """The second reader as the gate: the lyrics' word when the second
    reader read it, what was read first differs and is no word, and the
    lyrics' word is one; else ``""``."""
    from . import open_words

    read, lyric, reader = item["read"], item["lyric"], item.get("reader")
    known = open_words.known_words()
    if not lyric or not reader or not known or \
            _plain(reader) != _plain(lyric) or _plain(read) == _plain(lyric) \
            or _plain(read) in known or _plain(lyric) not in known:
        return ""
    return lyric


def judge(items: list[dict], answers: dict) -> dict:
    """The answers (``{id: {"neutral": [word, s]}}``) held against the
    truth, per way and kind."""
    rows = []
    per: dict = {}

    def count(key: str, kind: str, field: str, value: int = 1) -> None:
        per.setdefault(key, {}).setdefault(kind, Counter())[field] += value
        per[key].setdefault("all", Counter())[field] += value

    for item in items:
        got = answers.get(item["id"]) or {}
        kind, truth = item["kind"], _plain(item["truth"])
        neutral, neutral_s = (list(got.get("neutral") or []) + ["", 0])[:2]
        gated = gate(item)
        count("neutral", kind, "asked")
        count("neutral", kind, "right", _plain(neutral) == truth)
        count("gate", kind, "asked")
        count("gate", kind, "taken", bool(gated))
        count("gate", kind, "taken_right", bool(gated) and
              _plain(gated) == truth)
        # v1.0.265: the second reader, only where it did not settle the
        # word itself
        if item.get("source", "second") != "second":
            by_reader = reader_gate(item)
            count("reader_gate", kind, "asked")
            count("reader_gate", kind, "taken", bool(by_reader))
            count("reader_gate", kind, "taken_right", bool(by_reader) and
                  _plain(by_reader) == truth)
            reader = _plain(item.get("reader"))
            backed = bool(reader) and _plain(neutral) == reader != \
                _plain(item["read"])
            count("neutral_reader", kind, "asked")
            count("neutral_reader", kind, "taken", backed)
            count("neutral_reader", kind, "taken_right",
                  backed and reader == truth)
        both = bool(gated) and _plain(gated) == _plain(neutral)
        count("neutral_gate", kind, "asked")
        count("neutral_gate", kind, "taken", both)
        count("neutral_gate", kind, "taken_right", both and
              _plain(gated) == truth)
        rows.append([item["id"], kind, item["read"], item["truth"],
                     item["lyric"], neutral,
                     _plain(neutral) == truth, gated,
                     item.get("reader", ""), item.get("source", ""),
                     round(float(neutral_s or 0), 1)])
    return {"per": {way: {kind: dict(counts) for kind, counts in kinds.items()}
                    for way, kinds in per.items()}, "rows": rows}


def run(context, report, cancelled, model: str = "", code: str = CODE,
        result_file: str = RESULT_FILE, sheet: str = SHEET,
        set_file: str = SET_FILE, make_set=None) -> str:
    """E.23; v1.0.295: E.26 asks the same with another ``model``, its
    answers in files of its own. v1.0.297: E.29 with a set of its own
    (``set_file``, made by ``make_set(db)``)."""
    from . import download_route, library, llm_trial, song_db

    root = Path(context.paths.root)
    place = root / "nakijken" / "llm"
    place.mkdir(parents=True, exist_ok=True)
    kept = place / set_file
    try:
        stored = json.loads(kept.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        stored = {}
    # v1.0.265: a set of an older form is made anew
    items = stored.get("items") if isinstance(stored, dict) and \
        stored.get("version") == SET_VERSION else []
    if not items:
        db = library.connect(song_db.path_of(context.paths.config_dir))
        try:
            items = make_set(db) if make_set is not None else build_set(db)
        finally:
            db.close()
        if not items:
            return t("e23_no_words")
        kept.write_text(json.dumps({"version": SET_VERSION, "items": items},
                                   ensure_ascii=False, indent=1),
                        encoding="utf-8")
    kinds = Counter(item["kind"] for item in items)
    logger.info(t("log_e23_set"), len(items),
                ", ".join(f"{kind} {n}" for kind, n in kinds.items()))
    asked = [{key: item[key] for key in ("id", "read", "lyric",
                                         "line_marked")} for item in items]
    answer = llm_trial.send(
        context, cancelled, code,
        {"model": model or llm_trial.MODEL, "rules_trial": asked},
        t("e23_running").format(host=t("llm_a_card"), words=len(items)))
    if isinstance(answer, str):
        return answer.replace("E.18", code)
    found = (download_route._result(answer) if answer else {}) or {}
    result = found.get("result") or {}
    if not answer:
        return t("e17_not_taken").format(host=llm_trial.chosen["host"])
    if result.get("error"):
        return t("e18_failed").format(why=result.get("error")).replace(
            "E.18", code)
    judged = judge(items, result.get("rules_answers") or {})
    (place / result_file).write_text(json.dumps(
        {"host": llm_trial.chosen["host"], "model": result.get("model"),
         "set": dict(kinds), "per": judged["per"],
         "s_neutral": result.get("rules_s_neutral"),
         # v1.0.297: each word's answer, to put models together (E.29)
         "answers": {row[0]: row[5] for row in judged["rows"]}}, indent=1),
        encoding="utf-8")
    with open(place / sheet, "w", encoding="utf-8-sig", newline="") as out:
        writer = csv.writer(out, delimiter=";")
        writer.writerow(["id", "kind", "read", "truth", "lyric", "neutral",
                         "neutral_right", "gate", "reader", "source",
                         "s_neutral"])
        writer.writerows(judged["rows"])
    text = summary(judged["per"], len(items))
    logger.info(t("log_e23_done"), text)
    return text


def summary(per: dict, asked: int) -> str:
    neutral = (per.get("neutral") or {}).get("all") or {}
    gated = (per.get("gate") or {}).get("all") or {}
    more = {way: (per.get(way) or {}).get("all") or {}
            for way in ("neutral_gate", "reader_gate", "neutral_reader")}
    return t("e23_done").format(
        asked=asked, neutral=neutral.get("right", 0), gate=gated.get("taken", 0),
        gate_right=gated.get("taken_right", 0)) + " " + t("e23_more").format(
        both=more["neutral_gate"].get("taken", 0),
        both_right=more["neutral_gate"].get("taken_right", 0),
        reader=more["reader_gate"].get("taken", 0),
        reader_right=more["reader_gate"].get("taken_right", 0),
        backed=more["neutral_reader"].get("taken", 0),
        backed_right=more["neutral_reader"].get("taken_right", 0),
        fair=more["reader_gate"].get("asked", 0))


#: v1.0.269: the version E.23 last went in line for.
AFTER_UPDATE = "e23_after_update.json"


def question_stamp(root: Path) -> str:
    """v1.0.274: what E.23 measures - the way the model is asked and the
    set (``tools/llm_host.py``, this module); a build that changes neither
    measures nothing new (14 December: five builds, each two hours of Pav
    for the same 118 of 185). v1.0.321: of ``llm_host`` only what
    :func:`rules_trial` there uses - C.16's and K.16's own code there
    changes nothing for E.23."""
    import hashlib

    digest = hashlib.sha256()
    try:
        digest.update(used_source((Path(root) / "tools" / "llm_host.py")
                                  .read_text(encoding="utf-8"),
                                  "rules_trial").encode("utf-8"))
        digest.update(Path(__file__).read_text(encoding="utf-8")
                      .encode("utf-8"))
    except (OSError, SyntaxError):
        pass
    return digest.hexdigest()[:16]


def used_source(source: str, name: str) -> str:
    """The code of ``name`` in ``source`` and of everything at its top
    level that it uses, directly or through another."""
    import ast

    places: dict = {}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            places[node.name] = node
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            for target in getattr(node, "targets", None) or [node.target]:
                if isinstance(target, ast.Name):
                    places[target.id] = node
    wanted, seen = [name], set()
    while wanted:
        found = wanted.pop()
        if found in seen or found not in places:
            continue
        seen.add(found)
        wanted += [node.id for node in ast.walk(places[found])
                   if isinstance(node, ast.Name)]
    return "\n".join(ast.get_source_segment(source, places[found]) or ""
                     for found in sorted(seen))


def due_after_update(config_dir: Path, version: str) -> bool:
    """Is this (``version``: a :func:`question_stamp`) new for E.23? Then
    it is marked (once)."""
    from . import test_hold

    # v1.0.353: nor while C.16 is held (the owner had stopped it on Pav, and
    # E.23 loaded the language model there after the update)
    if {CODE, "C.16"} & set(test_hold.held(Path(config_dir))):
        return False
    path = Path(config_dir) / AFTER_UPDATE
    try:
        if json.loads(path.read_text(encoding="utf-8")).get("version") == \
                version:
            return False
    except (OSError, ValueError, AttributeError):
        pass
    try:
        path.write_text(json.dumps({"version": version}), encoding="utf-8")
    except OSError:
        return False
    return True
