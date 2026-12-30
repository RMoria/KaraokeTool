"""v1.0.365: C.24 - one song, one name: the real one.

The owner, 30 December, of "Mississippi Cryin'" and "Mississippi's Cryin'":
"will be the same; look for more that are nearly alike" and "can the program
find out what the real artist and title are, search with the several
possibilities, then turn all into the right one (with a check afterwards),
so we do not keep the different file names".

* :func:`near` - songs nearly alike by name (marks and spaces, an article,
  in'/ing, a slip of the pen), by one artist, or the same title by nearly
  one artist. What was read of them decides: 65 % of the words alike is
  one song (of 4,000 pairs drawn at random the most alike had 64 %).
* the helpers ask LRCLIB, and MusicBrainz when it has room, for every
  spelling (:func:`run_round`; v1.0.367: MusicBrainz said "busy" to nearly
  every question of 30 December); beside them stand KaraFun's catalogue, the
  toplists and our own files.
* :func:`decide` - artist and title each need two of those sources.
* the files get that name (:mod:`modules.song_rename`), so many songs as
  ``config\\echte_namen.json`` allows (``{"rename": 50}``); the list is in
  ``nakijken\\namen\\echte_namen.csv``.
"""
from __future__ import annotations

import csv
import difflib
import hashlib
import json
import logging
import re
import time
import unicodedata
import urllib.parse
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable, Sequence

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.24"
JOB_KIND = "song_names"
JOB_CLASS = "names"
SITE = "musicbrainz"
ASK_URL = "https://musicbrainz.org/ws/2/recording"
LRCLIB, LRCLIB_URL = "lrclib", "https://lrclib.net/api/search"
CONFIG = "echte_namen.json"
LIST = "echte_namen.csv"
A_ROUND = 20
#: So many rounds at a time: a location may ask once a second.
CHAINS = 3
#: Nearly alike, and alike enough to be the name meant.
NEAR, MEANT = 0.88, 0.8
#: The words read of two songs: one song from here; under WEAK never by the
#: name alone.
SAME_TEXT, WEAK_TEXT, SOME_TEXT = 0.65, 0.35, 0.5
TEXT_LEAST = 30
#: Whose files keep the name they came with (KaraFun's name is the key to
#: its video), and count as a source.
KARAFUN = ("karafun", "karafun_read")
#: What stands apart: never renamed, no source.
APART = ("_teruggezet_20261109",)
#: Collections that sing nothing themselves, as "<title> - Minidisco".
TURNED = ("minidisco", "mini disco")

ARTICLES = frozenset(("a", "an", "the", "de", "het", "een", "la", "le",
                      "el"))
_COUNTS = re.compile(r"^(?:part|pt|deel|medley|volume|vol|one|two|three|four|"
                     r"ii|iii|iv|v|\d+\w*)$")
_ONE = {"one": "1", "two": "2", "three": "3", "four": "4", "ii": "2",
        "iii": "3", "iv": "4", "part": "pt", "deel": "pt", "volume": "vol"}


# ------------------------------------------------------------- alike or not

def tokens(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", str(text or "").lower().replace(
        "&", " and "))
    plain = "".join(ch for ch in plain if not unicodedata.combining(ch))
    return re.sub(r"[^a-z0-9]+", " ", re.sub(r"['`’´]", "", plain)).split()


def letters(text: str) -> str:
    return "".join(tokens(text))


def loose(text: str) -> str:
    """The letters without articles, "ing" as "in"."""
    return "".join(re.sub(r"ing$", "in", word) for word in tokens(text)
                   if word not in ARTICLES)


def counts_of(text: str) -> list[str]:
    """What tells two parts of one song apart: numbers, "part", "medley"."""
    return sorted(_ONE.get(word, word) for word in tokens(text)
                  if _COUNTS.match(word))


def alike(one: str, two: str) -> float:
    return difflib.SequenceMatcher(None, one, two, autojunk=False).ratio()


def kind_of_pair(one: str, two: str) -> str:
    """"name": but for marks, an article or in'/ing the same; "near": a
    letter or a word; "" not one song."""
    if counts_of(one) != counts_of(two):
        return ""
    return "name" if loose(one) == loose(two) else "near"


def _close(texts: list[tuple[str, str]], least: float) -> Iterable[tuple]:
    """The pairs of ``(key, letters)`` at least so much alike."""
    for at, (key, mine) in enumerate(texts):
        for other, his in texts[at + 1:]:
            if abs(len(mine) - len(his)) > max(4, len(mine) * 0.2):
                continue
            if mine == his:
                yield key, other
                continue
            match = difflib.SequenceMatcher(None, mine, his, autojunk=False)
            if match.real_quick_ratio() >= least and \
                    match.quick_ratio() >= least and match.ratio() >= least:
                yield key, other


def near(songs: Sequence[tuple[str, str, str]], cancelled=lambda: False
         ) -> list[tuple[str, str, str]]:
    """``[(key, key, "name" | "near")]`` of ``(key, artist key, title)``."""
    by_artist, by_title = defaultdict(list), defaultdict(dict)
    for key, artist, title in songs:
        mine = letters(title)
        if artist and len(mine) >= 4:
            by_artist[artist].append((key, mine, title))
        bare = "".join(word for word in tokens(title)
                       if word not in ARTICLES)
        if artist and len(bare) >= 5:
            by_title[(bare, tuple(counts_of(title)))].setdefault(artist, key)
    out = []
    for rows in by_artist.values():
        if cancelled():
            return out
        if 1 < len(rows) <= 1500:
            titles = {key: title for key, _mine, title in rows}
            for one, two in _close([row[:2] for row in rows], NEAR):
                kind = kind_of_pair(titles[one], titles[two])
                if kind:
                    out.append((one, two, kind))
    for artists in by_title.values():
        if 1 < len(artists) <= 60 and not cancelled():
            rows = [(key, letters(artist)) for artist, key in
                    artists.items()]
            out += [(one, two, "near") for one, two in _close(rows, 0.85)
                    if counts_of(one.partition(" - ")[0]) ==
                    counts_of(two.partition(" - ")[0])]
    return out


def text_share(one: Counter, two: Counter) -> float | None:
    """How much of the shorter text the other has; None: too little read."""
    small = min(sum(one.values()), sum(two.values()))
    return sum((one & two).values()) / small if small >= TEXT_LEAST else None


def one_song(kind: str, share: float | None) -> bool:
    if share is None:
        return kind == "name"
    if share >= SAME_TEXT:
        return True
    return share >= (WEAK_TEXT if kind == "name" else SOME_TEXT)


def words_read(db, key: str) -> Counter:
    """The words read of a song, of its fullest reading."""
    from . import song_store

    best: Counter = Counter()
    for (name,) in db.execute("SELECT DISTINCT name FROM file WHERE "
                              "song_key=? AND status='present' LIMIT 4",
                              (key,)).fetchall():
        for (blob,) in db.execute(
                "SELECT data FROM reading WHERE name=? AND place IN "
                "('karaokecd', 'karaokecd_read', 'karafun') AND data IS NOT "
                "NULL LIMIT 1", (name,)).fetchall():
            found: list = []
            _words_in(song_store.unpack(blob), found)
            words = Counter(filter(None, map(letters, found)))
            if sum(words.values()) > sum(best.values()):
                best = words
        if sum(best.values()) > 60:
            break
    return best


def _words_in(data, out: list) -> None:
    if not isinstance(data, dict):
        return
    if isinstance(data.get("lines"), list):
        for line in data["lines"]:
            if isinstance(line, dict) and line.get("kind") not in (
                    "instruction", "title"):
                out += [str(word.get("text") or "") for word in
                        line.get("words") or [] if isinstance(word, dict)]
        return
    for value in data.values():
        _words_in(value, out)


def groups(db, cancelled=lambda: False, told=lambda n, of: None
           ) -> list[list[str]]:
    """The keys of the songs that are one, and by themselves those whose
    name needs tidying (:func:`untidy`)."""
    songs = db.execute(
        "SELECT s.key, s.artist_key, s.title FROM song s WHERE EXISTS "
        "(SELECT 1 FROM file f WHERE f.song_key=s.key AND "
        "f.status='present')").fetchall()
    pairs = near(songs, cancelled)
    read: dict[str, Counter] = {}

    def words(key: str) -> Counter:
        if key not in read:
            read[key] = words_read(db, key)
        return read[key]

    root: dict[str, str] = {}

    def top(key: str) -> str:
        while root.setdefault(key, key) != key:
            key = root[key]
        return key

    for number, (one, two, kind) in enumerate(pairs):
        if number % 100 == 0:
            told(number, len(pairs))
            if cancelled():
                return []
        if top(one) != top(two) and one_song(
                kind, text_share(words(one), words(two))):
            root[top(one)] = top(two)
    found = defaultdict(list)
    for key in list(root):
        found[top(key)].append(key)
    out = [sorted(keys) for keys in found.values() if len(keys) > 1]
    taken = {key for keys in out for key in keys}
    alone = defaultdict(list)
    for key, name in db.execute("SELECT song_key, name FROM file WHERE "
                                "status='present'"):
        if key not in taken and (not name.isascii() or
                                 "disco" in name.lower()) and untidy(name):
            alone[key].append(name)
    out += [[key] for key in alone]
    return sorted(out)


def untidy(name: str) -> bool:
    """A file name with pictures in it, or "<title> - Minidisco"."""
    from . import library
    from .filesystem import without_pictures

    stem = library.stem_of(name)
    return without_pictures(stem) != stem or turned(stem)


def turned(stem: str) -> bool:
    last = stem.rpartition(" - ")[2]
    return bool(stem.rpartition(" - ")[0]) and \
        " ".join(tokens(last)) in TURNED


# --------------------------------------------------------- what others say

def _phrase(text: str) -> str:
    return '"' + re.sub(r'[\\"]', " ", text) + '"'


def _first_artist(artist: str) -> str:
    """Who sings, without the guests."""
    return re.split(r"(?i)\s+(?:feat|ft|featuring|with|met|vs)\b\.?|\s*[&,;]",
                    str(artist), maxsplit=1)[0].strip() or str(artist)


def meant(found: str, spellings: Iterable[str]) -> bool:
    mine = letters(found)
    return bool(mine) and any(
        mine == letters(text) or (counts_of(found) == counts_of(text) and
                                  alike(mine, letters(text)) >= MEANT)
        for text in spellings)


def ask_musicbrainz(spellings: Sequence[Sequence[str]], fetch) -> list[list]:
    """``[[artist, title, recordings]]`` that can be meant by one of the
    spellings, the most recorded first."""
    from . import library

    counts: Counter = Counter()
    artists = [library.in_order(artist) for artist, _title in spellings]
    titles = [title for _artist, title in spellings]
    for artist, title in list(dict.fromkeys(zip(artists, titles)))[:4]:
        query = f"recording:{_phrase(title)}"
        if artist:
            query += f" AND artist:{_phrase(_first_artist(artist))}"
        answer = json.loads(fetch(ASK_URL + "?" + urllib.parse.urlencode(
            {"query": query, "fmt": "json", "limit": 50})))
        for item in answer.get("recordings") or []:
            name = str(item.get("title") or "")
            who = "".join(str(credit.get("name") or "") +
                          str(credit.get("joinphrase") or "")
                          for credit in item.get("artist-credit") or []
                          if isinstance(credit, dict))
            if meant(name, titles) and meant(who, artists):
                counts[(who, name)] += 1
    return [[artist, title, count] for (artist, title), count in
            counts.most_common(12)]


def ask_lrclib(spellings: Sequence[Sequence[str]], fetch) -> list[list]:
    """The same of LRCLIB, where many people put songs in: the name that
    most of them gave."""
    from . import library

    counts: Counter = Counter()
    artists = [library.in_order(artist) for artist, _title in spellings]
    titles = [title for _artist, title in spellings]
    asks = [{"track_name": title, "artist_name": _first_artist(artist)}
            if artist else {"q": title}
            for artist, title in list(dict.fromkeys(zip(artists, titles)))[
                :4]]
    asks.append({"q": f"{_first_artist(artists[0])} {titles[0]}".strip()})
    for number, ask in enumerate(asks):
        if number and number == len(asks) - 1 and counts:
            break                       # (free words: only when nothing yet)
        hits = json.loads(fetch(LRCLIB_URL + "?" +
                                urllib.parse.urlencode(ask)))
        for hit in hits if isinstance(hits, list) else ():
            if not isinstance(hit, dict):
                continue
            who, name = (str(hit.get(key) or "") for key in
                         ("artistName", "trackName"))
            if meant(name, titles) and meant(who, artists):
                counts[(who, name)] += 1
    return [[artist, title, count] for (artist, title), count in
            counts.most_common(12)]


#: MusicBrainz says "503, again in a second" now and then, also to who
#: asks once a second: so often asked again before it counts.
AGAIN = 6


def _polite_fetch(url: str, stop=None, sleep=time.sleep, site: str = SITE,
                  waits: bool = True) -> str:
    """One question in the turn of this location; ``waits`` False: not at
    all when the site is at rest."""
    import urllib.request

    from . import __version__, site_pace

    waited = 0.0
    for attempt in range(AGAIN):
        while True:
            wait = site_pace.turn(site)
            if wait is not None:
                break
            if not waits or waited > 1800 or (stop is not None and stop()):
                raise OSError(t("c24_site_rests"))
            sleep(15.0)
            waited += 15.0
        sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={
                    "User-Agent": f"KaraokeTool/{__version__} (private use)",
                    "Accept": "application/json"}), timeout=30) as answer:
                text = answer.read().decode("utf-8")
            site_pace.note(site, True)
            return text
        except Exception as exc:
            status, after = site_pace.refusal(exc)
            # v1.0.366 (30 December: the pace took a "503, in a second" for
            # a limit of 16 questions an hour)
            if status == 503 and attempt + 1 < AGAIN:
                sleep(max(2.0 * (attempt + 1), min(60.0, after or 0.0)))
                continue
            site_pace.note(site, False, status, after)
            raise
    raise OSError(t("c24_site_rests"))


def run_round(job: dict, queue, stop) -> dict:
    """On a helper (a light one can do it): the spellings of some songs
    asked. What went wrong is left out: asked another time."""
    from . import site_pace

    site_pace.use(getattr(queue, "root", None))
    out, wrong = {}, ""
    for name, spellings in job["payload"]["songs"]:
        if stop is not None and stop():
            return {"cancelled": True}
        try:
            out[name] = {LRCLIB: ask_lrclib(
                spellings, lambda url: _polite_fetch(url, stop,
                                                     site=LRCLIB))}
        except Exception as exc:  # noqa: BLE001 - one song
            wrong = f"{type(exc).__name__}: {exc}"[:200]
            continue
        try:
            out[name][SITE] = ask_musicbrainz(
                spellings, lambda url: _polite_fetch(url, stop, waits=False))
        except Exception as exc:  # noqa: BLE001 - the other answered
            logger.debug(t("log_c24_brainz"), exc)
    return {"names": out, "wrong": wrong}


# ----------------------------------------------------------------- deciding

def tidy(text: str) -> str:
    """A name as it can stand in the name of a file."""
    out = unicodedata.normalize("NFC", str(text or ""))
    for old, new in (("’", "'"), ("‘", "'"), ("ʼ", "'"), ("´", "'"),
                     ("`", "'"), ("“", ""), ("”", ""), ('"', ""),
                     ("‐", "-"), ("‑", "-"), ("–", "-"), ("—", "-"),
                     ("…", "..."), ("/", "-"), ("\\", "-"), ("|", "-"),
                     (":", ""), ("?", ""), ("*", ""), ("<", ""), (">", ""),
                     ("(", ""), (")", ""), ("[", ""), ("]", ""),
                     ("{", ""), ("}", "")):
        out = out.replace(old, new)
    out = re.sub(r"\s+-\s+", "-", re.sub(r"\s+", " ", out))
    return out.strip()


def _pick(votes: dict[str, list[tuple[str, float]]], same
          ) -> tuple[str, list[str], bool]:
    """``(the name as written, who said it, sure)``: every source one vote
    for the name it has most, two needed and more than any other name."""
    sides: dict[str, list[str]] = defaultdict(list)
    forms: dict[str, dict[str, str]] = defaultdict(dict)
    for source, names in votes.items():
        weight: Counter = Counter()
        written: dict[str, Counter] = defaultdict(Counter)
        for name, count in names:
            if same(name):
                weight[same(name)] += count
                written[same(name)][name] += count
        if not weight:
            continue
        (first, most), *rest = weight.most_common(2)
        if rest and rest[0][1] == most:
            continue                    # it does not know either
        sides[first].append(source)
        forms[first][source] = written[first].most_common(1)[0][0]
    if not sides:
        return "", [], False
    order = sorted(sides, key=lambda side: -len(sides[side]))
    best = order[0]
    sure = len(sides[best]) >= 2 and (
        len(order) < 2 or len(sides[order[1]]) < len(sides[best]))
    written = next(forms[best][source] for source in
                   ("musicbrainz", "karafun", "toplists", "lrclib", "ours")
                   if source in forms[best])
    return tidy(written), sides[best], sure


def who(name: str) -> str:
    """The letters of an artist: "Beatles, The" is "The Beatles", and a
    guest is a guest however it is written."""
    from . import library

    text = re.sub(r"(?i)\b(?:featuring|feat|ft|with|and)\b\.?|[&,;+]", " ",
                  library.in_order(name).replace("&", " and "))
    words = tokens(text)
    return "".join(words[1:] if words[:1] == ["the"] and len(words) > 1
                   else words)


def decide(votes: dict[str, list[tuple[str, str, float]]]) -> dict:
    """``{"artist", "title", "by", "sure"}`` of what each source calls it:
    ``{source: [(artist, title, how often)]}``."""
    from . import library

    artist, by_artist, sure_artist = _pick(
        {source: [(library.in_order(row[0]), row[2]) for row in rows]
         for source, rows in votes.items()}, who)
    title, by_title, sure_title = _pick(
        {source: [(row[1], row[2]) for row in rows]
         for source, rows in votes.items()}, letters)
    return {"artist": artist, "title": title,
            "by": sorted(set(by_artist) & set(by_title)) or
            sorted(set(by_artist) | set(by_title)),
            "sure": bool(artist and title and sure_artist and sure_title)}


class Said:
    """What is here already of a song: our files, KaraFun's catalogue,
    LRCLIB's answers and the toplists."""

    def __init__(self, db, config_dir: Path) -> None:
        self.db = db
        self.tops: dict[str, tuple[str, str]] = {}
        from . import library

        try:
            with open(Path(config_dir) / "toplijsten.csv",
                      encoding="utf-8-sig", newline="") as sheet:
                for row in csv.DictReader(sheet, delimiter=";"):
                    name = (row.get("artiest") or "", row.get("titel") or "")
                    if all(name):
                        self.tops[f"{who(name[0])}|{loose(name[1])}"] = name
        except (OSError, csv.Error):
            pass
        self._names = library.names_of

    def spellings(self, keys: Sequence[str]) -> list[tuple[str, str]]:
        """Every way our files write it, the most used first."""
        rows = self.ours(keys) or self.karafun(keys)
        return [(artist, title) for artist, title, _count in rows]

    def _files(self, keys, karafun: bool) -> list[tuple[str, str, int]]:
        from . import library

        counts: Counter = Counter()
        for key in keys:
            for path, place in self.db.execute(
                    "SELECT path, place FROM file WHERE song_key=? AND "
                    "status='present'", (key,)):
                if place in APART or (place in KARAFUN) != karafun:
                    continue
                artist, title = self._names(path)
                if turned(library.stem_of(path)):
                    artist, title = title, artist
                if title:
                    counts[(artist, title)] += 1
        return [(artist, title, count) for (artist, title), count in
                counts.most_common()]

    def ours(self, keys) -> list[tuple[str, str, int]]:
        return self._files(keys, False)

    def karafun(self, keys) -> list[tuple[str, str, int]]:
        return self._files(keys, True)

    def lrclib(self, spellings) -> list[tuple[str, str, int]]:
        from . import lyrics_fetch, song_store

        out = []
        for artist, title in spellings:
            row = self.db.execute(
                "SELECT data FROM lyrics WHERE cache_key=? AND "
                "source='lrclib.json'",
                (lyrics_fetch.cache_key(artist, title),)).fetchone()
            data = song_store.unpack(row[0]) if row and row[0] else None
            if isinstance(data, dict) and meant(
                    str(data.get("trackName") or ""),
                    [name for _a, name in spellings]) and meant(
                    str(data.get("artistName") or ""),
                    [name for name, _t in spellings]):
                out.append((str(data["artistName"]), str(data["trackName"]),
                            1))
        return out

    def toplists(self, spellings) -> list[tuple[str, str, int]]:
        found = {self.tops[key] for key in (
            f"{who(artist)}|{loose(title)}" for artist, title in spellings)
            if key in self.tops}
        return [(artist, title, 1) for artist, title in sorted(found)]

    def votes(self, keys: Sequence[str], asked: dict | list | None) -> dict:
        spellings = self.spellings(keys)
        # (of v1.0.366: MusicBrainz's answers alone)
        if not isinstance(asked, dict):
            asked = {SITE: asked or []}
        out = {"musicbrainz": [tuple(row) for row in asked.get(SITE) or []],
               "karafun": self.karafun(keys),
               "toplists": self.toplists(spellings),
               LRCLIB: [tuple(row) for row in asked.get(LRCLIB) or []] or
               self.lrclib(spellings), "ours": self.ours(keys)}
        return {source: rows for source, rows in out.items() if rows}


def decided(said: Said, keys: Sequence[str],
            asked: dict | list | None) -> dict:
    """:func:`decide`, and for a name that only needs tidying the name
    itself without the pictures."""
    from . import library

    found = decide(said.votes(keys, asked))
    if not found["sure"] and len(keys) == 1:
        rows = said.ours(keys)
        if len(rows) == 1:
            artist, title, _count = rows[0]
            found = {"artist": tidy(library.in_order(artist)),
                     "title": tidy(title), "by": ["tidied"],
                     "sure": bool(artist and title)}
    if found["sure"]:
        # (the name is read back as the register does; two artists under
        # one name stay apart)
        key = library.key_of(found["artist"], found["title"])
        if library.split_name(library.artist_norm(found["artist"]),
                              found["title"]) or library.key_of(
                *library.names_of(f"{found['artist']} - {found['title']}"
                                  ".cdg")) != key:
            found["sure"] = False
        found["key"] = key
    return found


# --------------------------------------------------------------- the test

def allowed(config_dir: Path) -> dict:
    try:
        found = json.loads((Path(config_dir) / CONFIG).read_text(
            encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _spent(config_dir: Path) -> None:
    """What was allowed is done: more after the check."""
    data = dict(allowed(config_dir), rename=0, undo=[])
    (Path(config_dir) / CONFIG).write_text(json.dumps(data, indent=1),
                                           encoding="utf-8")


def group_id(keys: Sequence[str]) -> str:
    return hashlib.sha1("|".join(keys).encode("utf-8")).hexdigest()[:16]


def run(context, report, cancelled) -> str:
    from . import __version__, library, song_db, song_rename, test_board
    from . import work_queue

    config_dir = Path(context.paths.config_dir)
    allow = allowed(config_dir)
    if allow.get("undo"):
        count = song_rename.undo(context, allow["undo"], cancelled)
        _spent(config_dir)
        return t("c24_undone").format(files=count)
    queue = work_queue.queue_for(context).ensure()
    store = work_queue.data_root(queue) / "names"
    store.mkdir(parents=True, exist_ok=True)
    kept = store / "musicbrainz.json"
    try:
        asked = json.loads(kept.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        asked = {}
    db = library.connect(song_db.path_of(config_dir))
    try:
        test_board.running(CODE, phase=t("c24_phase_look"))
        found = groups(db, cancelled, lambda n, of: test_board.running(
            CODE, done=n, total=of, phase=t("c24_phase_look")))
        if cancelled():
            return t("c24_stopped")
        said = Said(db, config_dir)
        todo = [[group_id(keys), said.spellings(keys)] for keys in found
                if not isinstance(asked.get(group_id(keys)), dict)]
        _ask_all(queue, __version__, [item for item in todo if item[1]],
                 asked, kept, cancelled)
        test_board.running(CODE, phase=t("c24_phase_decide"))
        rows = []
        for keys in found:
            if cancelled():
                return t("c24_stopped")
            what = decided(said, keys, asked.get(group_id(keys)))
            rows.append(dict(what, keys=keys, files=song_rename.plan(
                db, keys, what) if what["sure"] else {},
                spellings=said.spellings(keys)))
    finally:
        db.close()
        test_board.done(CODE)
    write_list(Path(context.paths.root) / "nakijken" / "namen", rows)
    ready = [row for row in rows if row["files"]]
    done = song_rename.carry_out(context, sorted(ready, key=lambda row:
                                 group_id(row["keys"]))[
        :int(allow.get("rename") or 0)], cancelled) \
        if allow.get("rename") else {"songs": 0, "files": 0, "left": {}}
    if allow.get("rename"):
        _spent(config_dir)
    return t("c24_done").format(
        groups=len(rows), sure=sum(row["sure"] for row in rows),
        ready=len(ready), songs=done["songs"], files=done["files"],
        left=len(done["left"]))


def _ask_all(queue, version_now: str, todo: list, asked: dict, kept: Path,
             cancelled) -> None:
    from . import test_board, work_queue

    if not todo:
        return
    version = work_queue.run_version(queue, CODE, version_now, False,
                                     kinds={JOB_KIND})
    jobs: list[dict] = []
    for start in range(0, len(todo), A_ROUND):
        part = todo[start:start + A_ROUND]
        jobs.append({
            "id": work_queue.job_id(f"{CODE}|{version}|{part[0][0]}|"
                                    f"{len(part)}"),
            "kind": JOB_KIND, "class": JOB_CLASS, "needs": [],
            "label": f"{CODE} {' - '.join(part[0][1][0])}"[:60],
            "payload": {"songs": part}})
        # the place asks once a second, however many computers it has
        if len(jobs) > CHAINS:
            jobs[-1]["after"] = [jobs[-1 - CHAINS]["id"]]
    count = {"n": 0}

    def on_answer(answer: dict) -> None:
        asked.update((answer.get("result") or {}).get("names") or {})
        count["n"] += 1
        spare = kept.with_suffix(".tmp")
        spare.write_text(json.dumps(asked), encoding="utf-8")
        spare.replace(kept)
        test_board.running(CODE, done=count["n"], total=len(jobs),
                           phase=t("c24_phase_ask"))

    test_board.running(CODE, done=0, total=len(jobs),
                       phase=t("c24_phase_ask"))
    work_queue.run_jobs(queue, jobs, version, {JOB_KIND: run_round},
                        on_answer, cancelled, test=CODE)


def write_list(folder: Path, rows: list[dict]) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / LIST, "w", encoding="utf-8-sig", newline="") as sheet:
        writer = csv.writer(sheet, delimiter=";")
        writer.writerow(["sure", "artist", "title", "by", "spellings",
                         "files", "new names"])
        for row in sorted(rows, key=lambda row: (not row["sure"],
                                                 row["keys"])):
            writer.writerow([
                "yes" if row["sure"] else "no", row["artist"], row["title"],
                "+".join(row["by"]), " | ".join(
                    " - ".join(name) for name in row["spellings"]),
                " | ".join(row["files"]), " | ".join(row["files"].values())])
