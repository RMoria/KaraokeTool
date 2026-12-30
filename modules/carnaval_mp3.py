"""v1.0.268: C.18 - the carnival songs (``kt_media\\carnaval_mp3``).

The owner, 11 December: "Op de opslag in kt_media\\carnaval_mp3 heb ik mp3
bestanden geplaatst. Haal daar eerst weg waar we al een versie van hebben.
Er zitten veel Nederland nummers in. Kijk eerst bij welke nummers
songteksten te vinden zijn. [...] De namen van de mp3's moeten worden
opgeschoond. Dat komen er waarschijnlijk meer dubbelen die weg kunnen.
Kleine dingen zoals 3xalaaf en drumroll kunnen ook weg. Verder zijn er
nummers zonder artiest, als dat niet ergens terug te vinden is kunnen ze
ook weg."

In order, on the program's computer (the files stay on the storage; what
goes, goes to ``_to_delete\\carnaval_<date>\\<why>`` beside the media,
never deleted):

1. every name cleaned (:func:`clean_name`): track numbers, "(Officiële
   videoclip)", "(Carnaval 2019)", "HQ", years ... off; without an artist
   in the name the file's own tags, else a title only one artist of the
   register sings; else it goes (``no_artist``);
2. small things (:func:`small`: "3x alaaf", a drum roll) go (``small``);
3. the same song twice: the largest file stays (``double``);
4. a song the register has already (a karaoke of it, or its music
   elsewhere) goes (``known``);
5. the rest renamed "Artist - Title.mp3";
6. their lyrics asked on the helpers (rounds of 20, as C.17) - the songs
   with and without lyrics counted, in ``nakijken\\carnaval\\c18.csv``.

Listening to them (Roformer, Whisper, murmel) to 100 % comes next, the
songs with lyrics first.
"""
from __future__ import annotations

import csv
import json
import logging
import re
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.18"
FOLDER = "carnaval_mp3"
SUFFIXES = (".mp3",)
#: Smaller than this (bytes) is never a song.
SMALL_BYTES = 400 * 1024
#: Names of the small things (with a size under :data:`SHORT_BYTES`).
JUNK = re.compile(r"(?i)alaaf|drum\s*roll|drumroll|tusch|tusj|jingle|"
                  r"applaus|sirene|toeter|intro\b|outro\b|aftellen|"
                  r"countdown|effect|geluid")
SHORT_BYTES = 1500 * 1024
#: v1.0.276 (the owner: "Geen tekst, geen karaoke"): names of music
#: without singing.
INSTRUMENTAL = re.compile(r"(?i)instrumenta|harpsichord|klavecimbel|"
                          r"\bmarch\b|karaoke version|backing track|"
                          r"no vocals")
#: What is no part of a song's name.
_NOISE = re.compile(
    r"(?i)\s*[\(\[][^\)\]]*(?:video|clip|audio|hq|hd|lyric|official|"
    r"offici[eë]le|carnaval|karnaval|vastelaovend|remaster|\b(?:19|20)\d\d"
    r"\b|seizoen|3fm|live|version|edit)[^\)\]]*[\)\]]")
_LEAD = re.compile(r"^\s*(?:[A-Z]_|\(?\d{1,3}\)?\s*[-._)]\s*|\d{1,3}_|"
                   r"\d{2,3}\s+(?=\D))")
_TAIL = re.compile(r"(?i)\s+(?:hq|hd|(?:19|20)\d\d|official video|"
                   r"videoclip|carnaval\s*(?:19|20)\d\d)\s*$")
A_ROUND = 20
PORTION = 500


def media_root(context) -> Path:
    from . import video_trial

    return Path(video_trial.videos_folder(context)).parent


def clean_part(text: str) -> str:
    text = _NOISE.sub("", str(text))
    # a bracket that is never closed (the name was cut off)
    if text.count("(") > text.count(")"):
        text = text[:text.rindex("(")]
    for _ in range(3):
        text = _TAIL.sub("", text)
    return re.sub(r"\s+", " ", text).strip(" -_.")


def clean_name(stem: str) -> tuple[str, str]:
    """``(artist, title)`` of a file name; the artist ``""`` when the
    name has none."""
    from .filesystem import without_pictures

    stem = without_pictures(stem)
    for _ in range(2):
        stem = _LEAD.sub("", stem)
    if "_" in stem and " " not in stem:
        stem = stem.replace("_", " ")
    parts = [part for part in re.split(r"\s+-\s+", stem) if part.strip()]
    if len(parts) >= 2:
        artist, title = parts[0], " - ".join(parts[1:2])
    else:
        artist, title = "", parts[0] if parts else stem
    return clean_part(artist), clean_part(title)


def small(path: Path, size: int) -> bool:
    return size < SMALL_BYTES or (size < SHORT_BYTES and
                                  bool(JUNK.search(Path(path).stem)))


def song_key(artist: str, title: str) -> str:
    from . import library

    return f"{library.norm(artist)} - {library.norm(title)}"


def from_tags(path: Path) -> str:
    from . import song_tags

    tags = song_tags.current_tags(path) or {}
    return clean_part(tags.get("artist") or tags.get("album_artist") or "")


def sole_artist(db, title: str) -> str:
    """The artist of a title only one artist of the register sings."""
    from . import library

    rows = db.execute("SELECT DISTINCT a.name FROM song s JOIN artist a "
                      "ON a.key = s.artist_key WHERE s.key LIKE ?",
                      (f"% - {library.norm(title)}",)).fetchall()
    return str(rows[0][0]) if len(rows) == 1 else ""


def known(db, key: str, folder: Path) -> bool:
    """Has the register a karaoke version of this song already?"""
    from . import library

    for (path,) in db.execute(
            "SELECT path FROM file WHERE song_key = ? AND status = "
            f"'present' AND {library.KARAOKE}", (key,)):
        if FOLDER not in str(path).lower():
            return True
    return False


def plan(files: list[tuple[Path, int]], db, tags=from_tags) -> list[dict]:
    """Per file what happens: ``{"path", "artist", "title", "key",
    "why"}`` (``why`` empty: it stays)."""
    rows = []
    for path, size in files:
        artist, title = clean_name(path.stem)
        why = ""
        if small(path, size):
            why = "small"
        elif INSTRUMENTAL.search(path.stem):
            why = "instrumental"
        elif not artist:
            artist = tags(path) or (sole_artist(db, title) if db else "")
            if not artist:
                why = "no_artist"
        rows.append({"path": path, "size": size, "artist": artist,
                     "title": title, "key": song_key(artist, title),
                     "why": why})
    best: dict = {}
    for row in rows:
        if row["why"]:
            continue
        other = best.get(row["key"])
        if other is None or row["size"] > other["size"]:
            if other is not None:
                other["why"] = "double"
            best[row["key"]] = row
        else:
            row["why"] = "double"
    for row in rows:
        if not row["why"] and db is not None and \
                known(db, row["key"], row["path"].parent):
            row["why"] = "known"
    return rows


def carry_out(rows: list[dict], folder: Path, aside: Path) -> dict:
    """The plan done: files aside, the rest renamed. The counts."""
    from . import library

    counts: dict = {}
    for row in rows:
        path = row["path"]
        why = row["why"]
        try:
            if why:
                target = aside / why / path.name
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    target = target.with_name(
                        f"{target.stem}_{int(time.time())}{target.suffix}")
                library.move(path, target)
            else:
                name = re.sub(r'[\\/:*?"<>|]', "_",
                              f"{row['artist']} - {row['title']}") + \
                    path.suffix.lower()
                target = folder / name
                if target != path and not target.exists():
                    library.move(path, target)
                    row["path"] = target
        except OSError as exc:
            logger.warning(t("log_c18_move_failed"), path, exc)
            why = "error"
        counts[why or "stays"] = counts.get(why or "stays", 0) + 1
    return counts


#: v1.0.337 (26 December: after every start of the program C.18 began at
#: its first song again - of 475 rounds in ten days 213 had been done
#: before, one of them nine times): which songs were asked when; not again
#: within a week.
ASKED = "c18_asked.json"
ASKED_DAYS = 7


def asked_lately(config_dir: Path, now: float | None = None) -> dict:
    """``{song: when it was asked}`` of the last :data:`ASKED_DAYS`."""
    now = time.time() if now is None else now
    try:
        found = json.loads((Path(config_dir) / ASKED).read_text(
            encoding="utf-8"))
        return {str(key): float(at) for key, at in found.items()
                if now - float(at) < ASKED_DAYS * 86400}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def keep_asked(config_dir: Path, asked: dict) -> None:
    try:
        (Path(config_dir) / ASKED).write_text(json.dumps(asked),
                                              encoding="utf-8")
    except OSError as exc:
        logger.debug(t("log_c18_move_failed"), ASKED, exc)


def run(context, report, cancelled) -> str:
    from . import (__version__, cdg_survey, library, song_db, test_board,
                   work_queue)

    folder = media_root(context) / FOLDER
    try:
        files = [(path, path.stat().st_size) for path in folder.iterdir()
                 if path.is_file() and path.suffix.lower() in SUFFIXES]
    except OSError:
        return t("c18_no_folder").format(folder=folder)
    test_board.running(CODE, phase=t("c18_phase_names"))
    db = library.connect(song_db.path_of(context.paths.config_dir))
    try:
        rows = plan(files, db)
    finally:
        db.close()
    aside = library.aside_of(folder.parent) / \
        f"carnaval_{time.strftime('%Y%m%d')}"
    counts = carry_out(rows, folder, aside)
    logger.info(t("log_c18_cleaned"), json.dumps(counts))
    staying = [row for row in rows if not row["why"]]
    # the lyrics, on the helpers
    from . import lyrics_fetch

    config = Path(context.paths.config_dir)
    lately = asked_lately(config)
    songs = []
    for row in staying:
        if lyrics_fetch.cache_key(row["artist"], row["title"]) in lately:
            continue
        # v1.0.327: and those with lyrics no name was looked at for
        found = lyrics_fetch.load_cached(row["artist"], row["title"])
        if found is None or lyrics_fetch.doubtful(found):
            songs.append([lyrics_fetch.cache_key(row["artist"],
                                                 row["title"]),
                          row["artist"], row["title"]])
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__, False,
                                     kinds={cdg_survey.LYRICS_KIND})
    from . import lyrics_sites

    # v1.0.328: the owner's choice of sites goes along
    sources = list(lyrics_sites.active_sources() or [])
    rounds = []
    for start in range(0, len(songs), A_ROUND):
        part = songs[start:start + A_ROUND]
        rounds.append({
            "id": work_queue.job_id(f"lyrics|{CODE}|{version}|"
                                    f"{part[0][0]}|{len(part)}"),
            "kind": cdg_survey.LYRICS_KIND, "class": "lyrics", "needs": [],
            "label": f"{CODE} {t('lyrics_round')} {part[0][1]}"[:60],
            "payload": {"songs": part, "sources": sources}})
    portion = PORTION // A_ROUND
    given = {"at": portion, "answered": 0}

    def feed() -> list | None:
        if given["at"] >= len(rounds):
            return None
        some = rounds[given["at"]:given["at"] + portion]
        given["at"] += len(some)
        return some

    def on_answer(answer: dict) -> None:
        given["answered"] += 1
        result = (answer.get("result") or {}).get("result") or \
            answer.get("result") or {}
        try:
            cdg_survey.keep_lyrics(result, drop=True)
        except Exception:  # noqa: BLE001 - one round, not the test
            logger.exception(t("log_cdg_lyrics_keep_failed"),
                             (answer.get("job") or {}).get("id"))
        if "failed" not in result:
            for song in ((answer.get("job") or {}).get("payload") or
                         {}).get("songs") or []:
                lately[song[0]] = time.time()
            keep_asked(config, lately)
        test_board.running(CODE, done=given["answered"], total=len(rounds),
                           phase=t("c18_phase_lyrics"))

    if rounds:
        test_board.running(CODE, done=0, total=len(rounds),
                           phase=t("c18_phase_lyrics"))
        work_queue.run_jobs(queue, rounds[:portion], version,
                            {cdg_survey.LYRICS_KIND:
                             cdg_survey.run_lyrics_round},
                            on_answer, cancelled, test=CODE, feed=feed,
                            feed_kinds=[cdg_survey.LYRICS_KIND])
    with_lyrics = 0
    out = Path(context.paths.root) / "nakijken" / "carnaval"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "c18.csv", "w", encoding="utf-8-sig",
              newline="") as sheet:
        writer = csv.writer(sheet, delimiter=";")
        writer.writerow(["file", "artist", "title", "why", "lyrics"])
        for row in rows:
            found = "" if row["why"] else (
                "yes" if lyrics_fetch.load_cached(row["artist"], row["title"])
                is not None else "no")
            with_lyrics += found == "yes"
            writer.writerow([row["path"].name, row["artist"], row["title"],
                             row["why"], found])
    # v1.0.272: C.19 once more, for the songs that got their lyrics now
    from . import portions

    portions.again(queue.root, "C.19")
    # v1.0.271: how the lyrics sites answered, per computer
    lyrics_fetch.health_sheet(Path(context.paths.root) / "nakijken" /
                              "songteksten" / "sites.csv")
    return t("c18_done").format(
        files=len(rows), small=counts.get("small", 0),
        none=counts.get("no_artist", 0),
        double=counts.get("double", 0), known=counts.get("known", 0),
        stay=len(staying), lyrics=with_lyrics,
        without=len(staying) - with_lyrics, aside=aside)
