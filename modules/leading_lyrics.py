"""v1.0.327: the lyrics two sites agree on are the right text.

The owner, 25 December: "Als 2 of meer sites het eens zijn over de tekst is
die leading en moet dat als de juiste tekst worden gezien", and "Als een
paar woorden van 2 sites per liedje verschillen, toetsen aan wat is
gehoord/gelezen. Op basis van welke site vaker goed zit, die site voor dat
liedje als leading zetten. Bij gelijk 1 van de 2 kiezen".

* Which site leads a song: :func:`modules.lyrics_fetch.leading`, by the
  words read or heard.
* A song read (a disc, a video) that is not at 100 % yet: every word on the
  place of a word of the leading text is that word (:func:`settle`) -
  ``confirmed`` "sites", what was read stays in ``read``. Only when the song
  fits that text (:data:`FITS`); where the screen shows a whole other line,
  its words stay.
* The songs read before (:func:`waiting`): a part at every look at the
  answers, round after round; the second time only those whose lyrics are
  newer.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Sequence

SITES = "sites"
#: The share of a song's words the leading text must have on their place.
FITS = 0.7
WORDS_LEAST = 30
#: One word between words that are the same stands on its place; of more in
#: a row (another line, or shifted by a word) only those that look alike are
#: taken.
ALIKE = 50.0
_BLANKED = re.compile(r"\*|[A-Za-z]-+\W*$")
_MARKS = " .,!?;:\"()"
STATE = "leading_lyrics.json"
#: Songs taken, and names looked at, at every look.
MOST, LOOK_MOST = 1000, 8000


def _plain(text: str) -> str:
    from . import text_check

    return text_check.plain(str(text)).replace("'", "")


def _put(word: dict, lyric: str) -> bool:
    """``word`` set to the lyrics' word (its capitals and marks kept);
    whether it changed or was still open."""
    from . import text_check
    from .cdg_survey import _cased

    text = str(word.get("text") or "")
    core = text.strip(" .,!?;:\"'()")
    other = lyric.strip(" .,!?;:\"()").replace("''", "'")
    same = "?" not in core and text_check.same_spelling(_plain(text),
                                                        _plain(lyric))
    is_open = not word.get("confirmed") or "?" in core
    if same and not is_open:
        return False
    if not same and other:
        # the marks of the screen; an apostrophe goes with the word
        lead = re.match(r"^[\"(]*", text).group(0)
        tail = re.search(r"[.,!?;:\")]*$", text).group(0).replace("?", "")
        word.setdefault("read", text)
        word["text"] = lead + _cased(other, core or other) + tail
        if "syllables" in word:
            word["syllables"] = [{"text": word["text"],
                                  "start": word.get("start"),
                                  "end": word.get("end")}]
    word.update(confirmed=SITES, filled=SITES)
    for key in ("differs", "short_of", "ocr_differs", "why"):
        word.pop(key, None)
    return True


def settle(words: Sequence[dict], lines: Sequence[str]) -> int:
    """The ``words`` of a song read, put right by the leading text; how
    many it settled (0 when the song does not fit it)."""
    from difflib import SequenceMatcher

    from rapidfuzz import fuzz

    mine = [(word, _plain(word.get("text", ""))) for word in words]
    # a word of unknown signs alone keeps its place
    mine = [(word, plain or "?") for word, plain in mine
            if plain or word.get("text")]
    theirs = [(word, _plain(word)) for line in lines
              for word in str(line).split()]
    theirs = [(word, plain) for word, plain in theirs if plain]
    if len(mine) < WORDS_LEAST or not theirs:
        return 0
    blocks = SequenceMatcher(None, [p for _w, p in mine],
                             [p for _w, p in theirs],
                             autojunk=False).get_opcodes()
    same = sum(a1 - a0 for op, a0, a1, _b0, _b1 in blocks if op == "equal")
    if same < FITS * len(mine):
        return 0
    settled = 0
    for op, a0, a1, b0, b1 in blocks:
        if op not in ("equal", "replace") or a1 - a0 != b1 - b0:
            continue
        shifted = op == "replace" and a1 - a0 > 1
        for (word, plain), (lyric, right) in zip(mine[a0:a1], theirs[b0:b1]):
            if shifted and fuzz.ratio(plain, right) < ALIKE:
                continue
            # a site's own blanking ("f**k", "f-") is no word
            if op == "replace" and _BLANKED.search(lyric):
                continue
            settled += _put(word, lyric)
    return settled


def of_song(artist: str, title: str, words: Sequence[dict]):
    """The leading text of the song (a ``Reference``), or None."""
    from . import lyrics_fetch

    evidence = [_plain(word.get("text", "")) for word in words]
    for one, other in ((artist, title), (title, artist)):
        if not other:
            continue
        found = lyrics_fetch.leading(lyrics_fetch.load_cached(one, other),
                                     evidence)
        if found is not None:
            return found
    return None


def _around(plains: Sequence[str], at: int) -> list[str]:
    return [plains[at + step] if 0 <= at + step < len(plains) else ""
            for step in (-2, -1, 1, 2)]


def uncensor(words: Sequence[dict], texts: Sequence[Sequence[str]]) -> int:
    """v1.0.353 (the owner, 29 December: "**** are censored words; where
    they stand somewhere, just use them"): a word the disc blanked is the
    word any site has between the same words; how many it filled."""
    blanked = [number for number, word in enumerate(words)
               if re.fullmatch(r"[\w']*\*[\w*']*",
                               str(word.get("text") or "").strip(_MARKS))]
    if not blanked:
        return 0
    mine = ["*" if "*" in str(word.get("text") or "") else
            _plain(word.get("text", "")) for word in words]
    sites = []
    for lines in texts:
        theirs = [word for line in lines for word in str(line).split()
                  if _plain(word)]
        sites.append((theirs, [_plain(word) for word in theirs]))
    filled = 0
    for number in blanked:
        core = str(words[number]["text"]).strip(_MARKS)
        letters = re.compile("".join(
            r"[\w']+" if part[0] == "*" else re.escape(part)
            for part in re.findall(r"\*+|[^*]+", core)), re.IGNORECASE)
        beside, votes = _around(mine, number), {}
        for theirs, plains in sites:
            for at, lyric in enumerate(theirs):
                bare = lyric.strip(_MARKS)
                if _BLANKED.search(lyric) or not letters.fullmatch(bare):
                    continue
                same = sum(bool(one) and one == other for one, other in
                           zip(beside, _around(plains, at)))
                if same >= 3 or same == 2 and len(bare) == len(core):
                    votes[bare.lower()] = votes.get(bare.lower(), 0) + same
        if votes:
            best = max(votes, key=lambda word: votes[word])
            _put(words[number], best)
            filled += 1
    return filled


def _all_texts(artist: str, title: str) -> list:
    """The text of every site for the song, by either order of the name."""
    from . import lyrics_fetch

    out = []
    for one, other in ((artist, title), (title, artist)):
        found = lyrics_fetch.load_cached(one, other) if other else None
        if found is not None:
            out += [found.lines, *found.versions.values()]
    return out


def _fill_blanked(words: Sequence[dict], names) -> int:
    if not any("*" in str(word.get("text") or "") for word in words):
        return 0
    return uncensor(words, _all_texts(*names))


def settle_disc(song: dict, numbers: dict, disc: Path) -> int:
    """A disc put right by its leading lyrics (v1.0.328, the owner: one at
    100 % too; a video at 100 % stays as its screen says)."""
    from . import cdg_truth

    words = [word for line in song.get("lines") or []
             if line.get("kind") != "instruction"
             for word in line.get("words") or []
             if word.get("kind") != "instruction"]
    found = of_song(*cdg_truth.search_names(Path(disc)), words)
    settled = 0 if found is None else settle(words, found.lines)
    settled += _fill_blanked(words, cdg_truth.search_names(Path(disc)))
    if settled:
        numbers["sites_words"] = settled
        # the lyrics may have come after the disc was last held against any
        numbers["reference"] = True
    return settled


def settle_video(lines: Sequence[dict], numbers: dict, key: str) -> int:
    """A video not at 100 % put right by its leading lyrics."""
    from . import lyrics_fetch

    words = [word for line in lines for word in line.get("words") or []]
    names = lyrics_fetch.clean_title(Path(key).stem)
    settled = _fill_blanked(words, names)
    if numbers.get("complete") != "yes":
        found = of_song(*names, words)
        settled += 0 if found is None else settle(words, found.lines)
    if settled:
        numbers["sites_words"] = settled
    return settled


# -- the songs read before ----------------------------------------------------

def _lyrics_at(db, artist: str, title: str) -> float:
    """When the lyrics several sites agree on were kept (0: none)."""
    from . import lyrics_fetch, song_store

    for one, other in ((artist, title), (title, artist)):
        key = lyrics_fetch.cache_key(one, other)
        for _step in range(2):
            row = db.execute(
                "SELECT data, fetched_at FROM lyrics WHERE cache_key=? AND "
                "source='reference.json'", (key,)).fetchone()
            if row is not None:
                try:
                    sources = json.loads(song_store._text(row[0]))["sources"]
                except (ValueError, KeyError, TypeError):
                    break
                if len(sources or []) >= 2:
                    return float(row[1] or 1.0)
                break
            other_name = lyrics_fetch.alias_name(key)
            if other_name is None:
                break
            key = lyrics_fetch.cache_key(*other_name)
    return 0.0


def waiting_discs(discs_folder: Path, had=()) -> list[str]:
    """The next discs (names without suffix) besides those in ``had``."""
    from . import cdg_text, cdg_truth, song_store

    found = waiting(_config(), "cd_all", song_store.names(
        cdg_text.place_of(discs_folder)),
        lambda name: cdg_truth.search_names(Path(name)))
    had = set(had)
    return [Path(name).stem for name in found if Path(name).stem not in had]


def settle_read(discs_folder: Path, cancelled=lambda: False) -> dict:
    """v1.0.328 (the owner, 25 December: "gogo" for the discs at 100 %
    with two sites alike): the discs in ``karaokecd_read``, a part each
    time: the reading and its ``.timing.json`` put right. Returns
    ``{"discs", "words"}``."""
    from . import case_rules, cdg_done, cdg_text, cdg_truth, song_store

    target = cdg_done.read_folder(discs_folder)
    out = {"discs": 0, "words": 0}
    for name in waiting(_config(), "cd_read", song_store.names(
            cdg_text.place_of(target)),
            lambda name: cdg_truth.search_names(Path(name))):
        disc = target / name
        if cancelled():
            break
        data = cdg_text.raw(target, disc)
        song, numbers = (data or {}).get("song"), (data or {}).get("compare")
        if not isinstance(song, dict) or not isinstance(numbers, dict):
            continue
        settled = settle_disc(song, numbers, disc)
        timing = target / (disc.stem + ".timing.json")
        if not settled or not disc.is_file() or not timing.is_file():
            continue
        try:
            cdg_text.save(target, disc, song, numbers,
                          str(data.get("reader_version") or ""),
                          str(data.get("artist") or ""),
                          str(data.get("title") or ""))
            made = cdg_done.timing(song)
            case_rules.fix_song(made, case_rules.load_keep(
                case_rules.PROGRAM_CONFIG))
            spare = timing.with_suffix(".tmp")
            spare.write_text(json.dumps(made, ensure_ascii=False, indent=1),
                             encoding="utf-8")
            spare.replace(timing)
        except OSError:
            continue
        out["discs"] += 1
        out["words"] += settled
    return out


def waiting_videos(place: str, had=()) -> list[str]:
    from . import lyrics_fetch, song_store

    found = waiting(_config(), "video", song_store.names(place),
                    lambda name: lyrics_fetch.clean_title(Path(name).stem))
    had = set(had)
    return [Path(name).stem for name in found if Path(name).stem not in had]


def _config() -> Path:
    from .case_rules import PROGRAM_CONFIG

    return Path(PROGRAM_CONFIG)


def waiting(config_dir: Path, kind: str, names: Sequence[str], names_of,
            most: int = MOST) -> list[str]:
    """The next songs of ``names`` to hold against their leading lyrics:
    from where the last look stopped, at most ``most``; a new round takes
    only those whose lyrics came after the last one began."""
    from . import song_store

    db = song_store.connect()
    if db is None or not names:
        return []
    path = Path(config_dir) / STATE
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    mine = dict(state.get(kind) or {})
    after, since = str(mine.get("after") or ""), float(mine.get("since") or 0)
    began = float(mine.get("began") or time.time())
    out, looked = [], 0
    for name in sorted(names):
        if name <= after:
            continue
        if len(out) >= most or looked >= LOOK_MOST:
            break
        looked, after = looked + 1, name
        at = _lyrics_at(db, *names_of(name))
        if at and at > since:
            out.append(name)
    else:
        after, since, began = "", began, time.time()
    state[kind] = {"after": after, "since": since, "began": began}
    try:
        spare = path.with_suffix(".tmp")
        spare.write_text(json.dumps(state), encoding="utf-8")
        spare.replace(path)
    except OSError:
        return []
    return out
