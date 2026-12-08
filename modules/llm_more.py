"""v1.0.242: E.20 - what else the language model on Pav can do.

The owner, 7 December, after E.18 (7B): "Nu we het model toch hebben,
bedenk wat we er nog meer mee kunnen doen als verbetering" and "Test het
model met alles wat je voorstelde (behalve parodie regels aanpassen, daar
vanaf blijven)".

On Pav, kept for it alone as for E.18 (:func:`modules.llm_trial.send`),
the 7B model is asked, each part with the truth known:

* **belongs** - are found lyrics those of the song (artist and title)? The
  song's own, another song of the same artist, any other song;
* **language** - the language from the name and a dozen words (the songs
  whose disc says the language), beside langdetect on the same words;
  **doubt_language** - the songs M.8 left in doubt (no truth: the answers
  are looked over);
* **artists** - the misspelt artists looked over
  (``config\\artiest_tikfouten_nagekeken.txt``: "ja"/"nee");
* **turned** - the names looked over as maybe turned round
  (``config\\omgedraaid.txt``: "omdraaien"/"blijft");
* **junk** - lyrics with lines put in that are not sung (adverts, credits,
  chords, site texts): which lines go;
* **chorus** - lyrics where a repeated part is replaced by "Repeat chorus":
  which lines are meant;
* **titles** - titles with karaoke words, disc numbers, versions added,
  beside the program's own rule; **real_titles** - file names of the
  register with such parts (no truth: looked over);
* **hearing** - a word of a disc at 100 % among words that sound alike,
  chosen from the line without lyrics.

Right per part and seconds a question: the log and ``nakijken\\llm\\e20.json``.
"""
from __future__ import annotations

import json
import logging
import random
import re
import zlib
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.20"
EACH = 100
_WORD = re.compile(r"[^\W\d_]+")

#: Lines that are not sung, as sites put them in.
JUNK = ("Submit Corrections", "Writer(s): John Miller, Anna Brooks",
        "Lyrics licensed and provided by LyricFind", "Am  G  C  F",
        "Thanks to Maria for these lyrics", "Visit www.songlyricsworld.com",
        "Advertisement", "Copyright 1987 Sony Music Publishing",
        "You might also like", "12 Contributors", "Embed",
        "G      D       Em     C", "Report a problem with the lyrics",
        "Translations: Español, Deutsch")
#: What karaoke files add to a title.
NOISE = ("{t} (Karaoke Version)", "{t} [CB Karaoke]",
         "{t} (In the Style of {a})", "SC8125-04 - {t}", "{t} - Karaoke",
         "{t} (Instrumental)", "{t} (Vocal Version)", "{t} [Sunfly]",
         "{t} (Made Popular By {a})", "ZZK 1203-07 {t}",
         "{t} (Karaoke) [With Lead Vocal]", "{t} {{Minus One}}")


def _lines(blob) -> list[str]:
    """The lines of a stored lyric."""
    try:
        raw = zlib.decompress(blob).decode("utf-8")
    except (zlib.error, UnicodeDecodeError, TypeError):
        return []
    try:
        found = json.loads(raw)
    except ValueError:
        return [line.strip() for line in raw.splitlines() if line.strip()]
    if isinstance(found, dict):
        return [str(line).strip() for line in found.get("lines") or []
                if isinstance(line, str) and line.strip()]
    return []


def _lyrics(db, count: int) -> list[tuple]:
    """``(song key, artist key, artist name, title, lines)`` of songs with
    lyrics of 12 lines or more."""
    out = []
    for key, artist_key, name, title, blob in db.execute(
            "SELECT s.key, s.artist_key, a.name, s.title, l.data FROM song s "
            "JOIN artist a ON a.key = s.artist_key JOIN lyrics l ON "
            "l.song_key = s.key AND l.data IS NOT NULL WHERE l.source = "
            "'reference.json' OR l.chosen = 1 GROUP BY s.key LIMIT ?",
            (count,)):
        lines = _lines(blob)
        # a site's own lines kept with the text (a date "added 17 years
        # ago" first, "last changed" last): not used here, the truth would
        # not be clean
        if any(line[:1].isdigit() for line in lines[:3] + lines[-2:]):
            continue
        if len(lines) >= 12:
            out.append((key, artist_key, name or artist_key,
                        title or key.partition(" - ")[2], lines))
    return out


def belongs(found: list[tuple], rng) -> list[dict]:
    by_artist: dict = {}
    for row in found:
        by_artist.setdefault(row[1], []).append(row)
    items = []
    rows = list(found)
    rng.shuffle(rows)
    for n, (key, artist_key, name, title, lines) in enumerate(rows):
        if len(items) >= 2 * EACH:
            break
        same_artist = [row for row in by_artist[artist_key]
                       if row[0] != key]
        kind = n % 4
        if kind == 1 and same_artist:
            other = rng.choice(same_artist)
            items.append({"id": key, "artist": name, "title": title,
                          "lyric": " ".join(other[4]), "same": False,
                          "kind": "same_artist"})
        elif kind == 3:
            other = rng.choice(rows)
            if other[1] == artist_key:
                continue
            items.append({"id": key, "artist": name, "title": title,
                          "lyric": " ".join(other[4]), "same": False,
                          "kind": "other"})
        else:
            items.append({"id": key, "artist": name, "title": title,
                          "lyric": " ".join(lines), "same": True,
                          "kind": "own"})
    return items


def languages(db, rng, detect=None) -> list[dict]:
    """Songs whose disc says the language: the name and 12 words."""
    from . import song_language

    rows = db.execute(
        "SELECT s.key, a.name, s.title, s.language, l.data FROM song s JOIN "
        "artist a ON a.key = s.artist_key JOIN lyrics l ON l.song_key = "
        "s.key AND l.data IS NOT NULL WHERE s.language_from = 'disc' AND "
        "s.language != '' GROUP BY s.key LIMIT 3000").fetchall()
    rng.shuffle(rows)
    # the languages other than English first: they are the hard ones
    rows.sort(key=lambda row: row[3] == "en")
    items = []
    for key, name, title, language, blob in rows:
        words = _WORD.findall(song_language.text_of(blob))
        if len(words) < 30:
            continue
        start = rng.randrange(0, len(words) - 12)
        text = " ".join(words[start:start + 12])
        item = {"id": key, "artist": name, "title": title, "text": text,
                "truth": language[:2]}
        if detect:
            item["detect"] = (detect(text) or "")[:2]
        items.append(item)
        if len(items) >= EACH:
            break
    return items


def doubt_languages(db, root: Path) -> list[dict]:
    """The songs M.8 left in doubt (``nakijken\\taal\\twijfel.csv``), with
    40 words of their lyrics or reading."""
    import csv

    from . import song_language

    path = Path(root) / "nakijken" / "taal" / "twijfel.csv"
    try:
        rows = list(csv.reader(path.read_text(
            encoding="utf-8-sig").splitlines(), delimiter=";"))
    except OSError:
        return []
    items = []
    for row in rows[1:]:
        if len(row) < 2:
            continue
        key = row[0]
        blob = db.execute(
            "SELECT data FROM lyrics WHERE song_key=? AND data IS NOT NULL "
            "UNION ALL SELECT r.data FROM reading r JOIN file f ON f.name = "
            "r.name COLLATE NOCASE WHERE f.song_key=? AND r.data IS NOT NULL "
            "LIMIT 1", (key, key)).fetchone()
        words = _WORD.findall(song_language.text_of(blob[0])) if blob else []
        items.append({"id": key, "artist": key.partition(" - ")[0],
                      "title": row[1], "text": " ".join(words[:40]),
                      "truth": "", "m8": row[4] if len(row) > 4 else ""})
    return items


def artist_pairs(config_dir: Path) -> list[dict]:
    from . import library

    try:
        text = (Path(config_dir) / library.TYPOS_REVIEWED).read_text(
            encoding="utf-8-sig")
    except OSError:
        return []
    items = []
    for line in text.splitlines():
        what, sep, pair = line.split("#", 1)[0].partition("|")
        if not sep or "=" not in pair:
            continue
        a, b = (part.strip() for part in pair.split("=", 1))
        what = what.strip().lower()
        if what in ("ja", "nee") and a and b:
            items.append({"id": f"{a} = {b}", "a": a, "b": b,
                          "same": what == "ja"})
    return items


def turned_names(config_dir: Path) -> list[dict]:
    from . import library

    decided = library.reviewed(config_dir)
    items = [{"id": key, "name": key, "turned": True}
             for key in sorted(decided["turn"])]
    items += [{"id": key, "name": key, "turned": False}
              for key in sorted(decided["keep"])]
    return items


def junk(found: list[tuple], rng) -> list[dict]:
    items = []
    for key, _a, _n, _t, lines in found[:EACH // 2 * 3]:
        lines = lines[:40]
        given = list(lines)
        put = sorted(rng.sample(range(len(given) + 1), rng.randint(0, 3)),
                     reverse=True)
        for at in put:
            given.insert(at, rng.choice(JUNK))
        bad = [n for n, line in enumerate(given, 1) if line in JUNK]
        items.append({"id": key, "lines": given, "junk": bad})
        if len(items) >= EACH // 2:
            break
    return items


def chorus(found: list[tuple]) -> list[dict]:
    """A part of 2 lines or more that comes twice: the second time "Repeat
    chorus" in its place."""
    items = []
    for key, _a, _n, _t, lines in found:
        lines = lines[:45]
        done = False
        for size in (4, 3, 2):
            for first in range(len(lines) - size):
                block = lines[first:first + size]
                for later in range(first + size, len(lines) - size + 1):
                    if lines[later:later + size] == block:
                        given = lines[:later] + ["Repeat chorus"] + \
                            lines[later + size:]
                        items.append({"id": key, "lines": given,
                                      "at": later + 1, "first": first + 1,
                                      "last": first + size})
                        done = True
                        break
                if done:
                    break
            if done:
                break
        if len(items) >= EACH // 2:
            break
    return items


def titles(found: list[tuple], rng) -> list[dict]:
    from . import library

    items = []
    for key, _a, name, title, _lines in found:
        if not title or len(title) < 3:
            continue
        given = rng.choice(NOISE).format(t=title, a=name)
        truth = " ".join(re.sub(r"[^\w]+", " ", title).lower().split())
        rule = " ".join(re.sub(r"[^\w]+", " ", library.names_of(
            f"x/{name} - {given}.cdg")[1]).lower().split())
        items.append({"id": key, "artist": name, "given": given,
                      "truth": truth, "rule": rule == truth})
        if len(items) >= EACH:
            break
    return items


def real_titles(db, rng) -> list[dict]:
    rows = db.execute(
        "SELECT f.name, a.name FROM file f JOIN song s ON s.key = f.song_key "
        "JOIN artist a ON a.key = s.artist_key WHERE f.status = 'present' "
        "AND (f.name LIKE '%(%' OR f.name LIKE '%[%') LIMIT 5000").fetchall()
    rng.shuffle(rows)
    items = []
    for name, artist in rows[:EACH // 2]:
        stem = name.rsplit(".", 1)[0]
        given = stem.split(" - ", 1)[1] if " - " in stem else stem
        items.append({"id": name, "artist": artist, "given": given,
                      "truth": ""})
    return items


def sound_key(word: str) -> str:
    """Roughly how a word sounds: letters heard alike made one."""
    key = word.lower()
    for old, new in (("ph", "f"), ("ck", "k"), ("ij", "ei"), ("ou", "au"),
                     ("dt", "t"), ("th", "t"), ("ch", "g"), ("c", "k"),
                     ("z", "s"), ("v", "f"), ("w", "v"), ("y", "i"),
                     ("q", "k"), ("x", "ks")):
        key = key.replace(old, new)
    key = re.sub(r"(.)\1+", r"\1", key)
    if len(key) > 3 and key.endswith("e"):
        key = key[:-1]                       # a silent e at the end
    return key[:1] + re.sub(r"[aeiou]+", "a", key[1:])


def hearing(db, rng, words_of=None) -> list[dict]:
    from . import language_packs, llm_trial

    words_of = words_of or language_packs.words
    items = []
    keys: dict = {}
    for item in llm_trial.problems(db, words=EACH * 2, splits=0,
                                   seed=242)["words"]:
        language = item.get("language") or "en"
        if language not in keys:
            index: dict = {}
            try:
                for word in words_of(language) or ():
                    if word.isalpha() and len(word) >= 3:
                        index.setdefault(sound_key(word), []).append(word)
            except Exception:  # noqa: BLE001 - no list for the language
                index = {}
            keys[language] = index
        truth = item["truth"]
        alike = [w for w in keys[language].get(sound_key(truth), [])
                 if w.lower() != truth.lower()]
        if not alike:
            continue
        choices = rng.sample(alike, min(3, len(alike))) + [truth.lower()]
        rng.shuffle(choices)
        items.append({"id": item["key"], "language": language,
                      "before": item["before"], "line": item["line"],
                      "choices": choices, "truth": truth})
        if len(items) >= EACH:
            break
    return items


def build(context, seed: int = 20) -> dict:
    from . import language_packs, library, song_db

    rng = random.Random(seed)
    config_dir = Path(context.paths.config_dir)
    db = library.connect(song_db.path_of(config_dir))
    try:
        found = _lyrics(db, 3000)
        rng.shuffle(found)
        more = {
            "belongs": belongs(found, rng),
            "language": languages(db, rng, language_packs.detect),
            "doubt_language": doubt_languages(db, context.paths.root),
            "artists": artist_pairs(config_dir),
            "turned": turned_names(config_dir),
            "junk": junk(found, rng),
            "chorus": chorus(found),
            "titles": titles(found, rng),
            "real_titles": real_titles(db, rng),
            "hearing": hearing(db, rng),
        }
    finally:
        db.close()
    return more


def baselines(more: dict) -> dict:
    """What the program gets without the model, where it can be told."""
    out = {}
    language = more.get("language") or []
    out["language_detect"] = sum(item.get("detect") == item["truth"]
                                 for item in language)
    out["titles_rule"] = sum(bool(item.get("rule"))
                             for item in more.get("titles") or [])
    out["artists_yes"] = sum(item["same"] for item in
                             more.get("artists") or [])
    out["turned_yes"] = sum(item["turned"] for item in
                            more.get("turned") or [])
    out["hearing_chance"] = round(sum(1 / len(item["choices"]) for item in
                                      more.get("hearing") or []))
    return out


def run(context, report, cancelled) -> str:
    from . import download_route, llm_trial

    root = Path(context.paths.root)
    more = build(context)
    if not any(more.values()):
        return t("e20_nothing")
    answer = llm_trial.send(
        context, cancelled, CODE, {"model": llm_trial.MODEL, "more": more},
        t("e20_running").format(host=t("llm_a_card"), items=sum(
            len(items) for items in more.values())), t("e20_hold"))
    if isinstance(answer, str):
        return answer.replace("E.18", CODE)
    found = (download_route._result(answer) if answer else {}) or {}
    result = found.get("result") or {}
    base = baselines(more)
    place = root / "nakijken" / "llm"
    place.mkdir(parents=True, exist_ok=True)
    (place / "e20.json").write_text(json.dumps(
        {"host": llm_trial.chosen["host"], "baselines": base, **found}, indent=1),
        encoding="utf-8")
    if not answer:
        return t("e17_not_taken").format(host=llm_trial.chosen["host"])
    if result.get("error"):
        return t("e18_failed").format(why=result.get("error")).replace(
            "E.18", CODE)

    def part(name: str) -> str:
        return f"{result.get(f'{name}_right', 0)}/" \
            f"{result.get(f'{name}_asked', 0)}"

    text = t("e20_done").format(
        belongs=part("belongs"), language=part("language"),
        detect=base["language_detect"], artists=part("artists"),
        artists_yes=base["artists_yes"], turned=part("turned"),
        turned_yes=base["turned_yes"], junk=part("junk"),
        chorus=part("chorus"), titles=part("titles"),
        rule=base["titles_rule"], hearing=part("hearing"),
        chance=base["hearing_chance"],
        doubt=len(more.get("doubt_language") or []),
        real=len(more.get("real_titles") or []),
        fetch=result.get("fetch_s"))
    logger.info(t("log_e20_done"), text)
    return text
