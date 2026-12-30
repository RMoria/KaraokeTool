"""v1.0.339: Kate (kt), the karaoke player, and the program's part in it.

The owner, 27 December: "Bouw Kate en zeg aan het einde wat ik op de
server moet doen. Graag wel de database daar, sync met de karaoketool db".

Kate is a program for Windows (``app/``, v1.0.341: "stand-alone, niet in
Edge") with a site behind it (``web/``: PHP and the MariaDB of the server)
where the customers, the codes and the page for the guests are. She
fetches the songs from the network storage the server has mounted; this
part

* sends the songs that can be sung from the register to the database of
  the site - after the first time only what changed (:func:`send_songs`;
  what was sent is remembered in ``data/kate_sync.db``);
* takes back what the evenings gathered (:func:`take_back`): how often a
  song was asked and sung (never by whom), what was looked for in vain,
  the approved lyrics (tables ``kate_*`` in the register) and the approved
  requests, which go in line for K.16;
* puts the files for the server ready on the storage (:func:`put_ready`).
"""
from __future__ import annotations

import base64
import gzip
import hashlib
import io
import json
import logging
import re
import shutil
import sqlite3
import tarfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from modules.translations import t

from . import categories, signing

logger = logging.getLogger(__name__)

WEB = Path(__file__).resolve().parent / "web"
#: What is known of the site's database, and what was sent to it.
KNOWN = "kate_sync.db"
#: v1.0.342: another way to send the songs: every one is looked at again.
FORM = 4
#: In the root of the storage: what the owner runs on the server.
READY = "kate_server"
#: The songs are looked at so often, the site asked so often.
SONGS_S, ASK_S, FIRST_S = 1800.0, 300.0, 90.0
PORTION = 400
#: How the site calls the videos the owner bought.
BOUGHT = "bought"
#: And a loose song without its singer, as C.19 made it.
MADE = "made"
MADE_FOLDER = "karaoke"
#: v1.0.367: and with its singer softly (C.26); the site knows it by the
#: number of its voice: 0 none, 1 the singer of the record, 2 softly.
SOFT = "soft"
SOFT_VOICE = 2
#: From this database of the site on.
SOFT_SCHEMA = 4
#: At most so many versions of a song.
VERSIONS = 4
#: What a browser plays.
SOUNDS = (".mp3", ".m4a", ".opus", ".ogg", ".flac", ".wav")
VIDEOS = (".mp4", ".webm", ".m4v")
#: Put back because it was not right: nothing to sing.
NOT_FROM = ("_teruggezet",)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS kate_asked (
    customer TEXT NOT NULL, song_key TEXT NOT NULL, day TEXT NOT NULL,
    asked INTEGER DEFAULT 0, sung INTEGER DEFAULT 0,
    PRIMARY KEY (customer, song_key, day));
CREATE TABLE IF NOT EXISTS kate_missed (
    text TEXT NOT NULL, day TEXT NOT NULL, times INTEGER DEFAULT 0,
    PRIMARY KEY (text, day));
CREATE TABLE IF NOT EXISTS kate_lyrics (
    id INTEGER PRIMARY KEY, song_key TEXT NOT NULL, customer TEXT,
    timing TEXT, at INTEGER);
CREATE TABLE IF NOT EXISTS kate_request (
    id INTEGER PRIMARY KEY, customer TEXT, artist TEXT, title TEXT,
    link TEXT, state TEXT, votes INTEGER, at INTEGER);
"""


# ---------------------------------------------------------------------------
# The songs that can be sung
# ---------------------------------------------------------------------------

def below_media(path: str) -> str:
    """``path`` as the server has it: below the folder of the songs."""
    text = str(path).replace("\\", "/")
    found = re.search(r"(?i)(?:^|/)kt_media/(.+)$", text)
    return found.group(1) if found else ""


def version_of(kind: str, place: str, path: str, sound: str,
               timing: str) -> dict | None:
    """What the player needs of a file of the register, or ``None`` when
    it cannot be sung from: ``{"kind", "parts": {"sound": ...}}``."""
    if str(place).startswith(NOT_FROM):
        return None
    from modules import library, sing_along

    if kind in library.KINDS[2:4]:       # the two kinds of video
        # the site calls the ones of a maker "bought"
        kind = BOUGHT if kind == library.KINDS[2] else kind
        parts = {"video": path}
        fits = path.lower().endswith(VIDEOS)
    elif kind == "cdg":
        parts = {"sound": sound, "gfx": path}
        fits = path.lower().endswith(".cdg") and \
            sound.lower().endswith(SOUNDS)
    else:
        if kind == "100" and not timing:
            timing = re.sub(r"\.cdg$", ".timing.json", path)
        parts = {"sound": sound or (path if kind == "mp3" else ""),
                 "timing": timing}
        fits = timing.endswith(".timing.json") and \
            parts["sound"].lower().endswith(SOUNDS)
    parts = {name: below_media(value) for name, value in parts.items()}
    if not fits or not all(parts.values()):
        return None
    out = {"kind": kind, "parts": parts}
    if kind == "mp3" or sing_along.with_singer(path):
        out["voice"] = 1                # the singer of the record sings along
    return out


def _rank(kind: str, place: str) -> tuple:
    """The kinds as the register ranks them; among the discs the owner's
    own before the big collection. An mp3 counts only with times."""
    from modules import library

    return (library.KINDS.index(kind) if kind in library.KINDS else 9,
            place != library.CDS)


def other_names(config_dir: Path) -> dict[str, list[str]]:
    """The ways an artist's name is written wrong or otherwise
    (``artiest_aliassen.txt``), so that he is found by them."""
    from modules import library

    out: dict[str, list[str]] = {}
    try:
        text = (Path(config_dir) / library.ALIASES).read_text(
            encoding="utf-8-sig")
    except OSError:
        return out
    for line in text.splitlines():
        other, sign, name = line.partition("=")
        if sign and other.strip() and not line.startswith("#"):
            out.setdefault(name.strip().lower(), []).append(other.strip())
    return out


def without_singer(sound: str, seen: dict, made_in: str = MADE_FOLDER
                   ) -> str:
    """v1.1.0 of Kate: the karaoke version C.19 made of a loose song
    (``karaoke/`` beside it, the times are the same; ``made_in``: ``soft``,
    the one with its singer softly); empty: none. ``seen``: the folders
    looked in."""
    folder, _, name = str(sound).replace("\\", "/").rpartition("/")
    if not folder or not name:
        return ""
    place = f"{folder}/{made_in}"
    if place not in seen:
        try:
            seen[place] = {path.name.lower() for path in
                           Path(place).iterdir()}
        except OSError:
            seen[place] = set()
    made = name.rpartition(".")[0] + ".mp3"
    return f"{place}/{made}" if made.lower() in seen[place] else ""


def _name(path: str) -> str:
    return str(path).replace("\\", "/").rpartition("/")[2]


def songs(db, names: dict | None = None, tops: dict | None = None,
          soft: bool = True):
    """Every song that can be sung as the site keeps it, by its key:
    ``{"k", "a", "t", "l", "x", "n", "v"}`` and ``"c"``, its kinds
    (:mod:`parts.kate.categories`), when it has any. ``soft``: the versions
    with the singer softly too."""
    names, tops = names or {}, tops or {}
    seen: dict = {}

    def one(key: str, rows: list) -> dict | None:
        found, soft_one, first = [], [], ""
        for row in sorted(rows, key=lambda row: (_rank(row[4], row[5]),
                                                 row[6])):
            made = version_of(row[4], row[5] or "", row[6], row[7] or "",
                              row[8] or "")
            if made is None:
                continue
            first = first or _name(row[6])
            clear, softly = [without_singer(row[7] or row[6], seen, folder)
                             if made.get("voice") and "sound" in
                             made["parts"] else ""
                             for folder in (MADE_FOLDER, SOFT)]
            if clear:
                found.append({"kind": MADE, "parts": {
                    **made["parts"], "sound": below_media(clear)}})
            found.append(made)
            # (after the singer himself: an older player takes the first)
            if clear and softly and soft and not soft_one:
                soft_one.append({"kind": SOFT, "voice": SOFT_VOICE, "parts": {
                    **made["parts"], "sound": below_media(softly)}})
        # one of each kind is enough, the best four
        kinds, kept = set(), []
        for made in found:
            if (made["kind"], made.get("voice")) not in kinds:
                kinds.add((made["kind"], made.get("voice")))
                kept.append(made)
        if not kept:
            return None
        artist = str(rows[0][1] or "")
        # the one with the singer is always among them
        if len(kept) > VERSIONS and not any(
                one.get("voice") for one in kept[:VERSIONS]):
            kept = kept[:VERSIONS - 1] + [
                one for one in kept[VERSIONS:] if one.get("voice")]
        files = [_name(row[6]) for row in rows]
        kinds = categories.kinds(artist, str(rows[0][2] or ""), files,
                                 {str(row[5] or "") for row in rows}, first,
                                 str(rows[0][3] or ""))
        for name in files:
            kinds |= tops.get(name.lower(), 0)
        # (only when there is one: the others need not go to the site again)
        return {**({"c": kinds} if kinds else {}),
                "k": key, "a": artist, "t": str(rows[0][2] or ""),
                "l": str(rows[0][3] or ""),
                "x": " ".join(names.get(artist.lower(), ())[:12]),
                # many makers made it: a song many know
                "n": min(len(rows), 60),
                "v": kept[:VERSIONS] + soft_one}

    held, rows = None, []
    for row in db.execute(
            "SELECT f.song_key, a.name, s.title, s.language, f.kind, "
            "f.place, f.path, f.sound, f.timing FROM file f JOIN song s ON "
            "s.key = f.song_key LEFT JOIN artist a ON a.key = s.artist_key "
            "WHERE f.status = 'present' AND f.double_of = '' AND "
            "(f.kind != 'mp3' OR f.timing != '') ORDER BY f.song_key"):
        if row[0] != held:
            made = one(held, rows) if rows else None
            if made:
                yield made
            held, rows = row[0], []
        rows.append(row)
    made = one(held, rows) if rows else None
    if made:
        yield made


# ---------------------------------------------------------------------------
# The site
# ---------------------------------------------------------------------------

class Site:
    """The questions the program asks of ``kate/`` on the web site."""

    def __init__(self, url: str, key: str) -> None:
        self.url = url.rstrip("/") + "/kate/index.php"
        self._key = key

    def ask(self, action: str, data: dict | None = None, **values):
        address = self.url + "?" + urllib.parse.urlencode(
            {"a": action, **values})
        body = None if data is None else gzip.compress(json.dumps(
            data, ensure_ascii=False).encode("utf-8"), 5)
        request = urllib.request.Request(address, data=body, headers={
            "X-KT-Key": self._key, "User-Agent": "KaraokeTool",
            "Content-Type": "application/octet-stream"})
        with urllib.request.urlopen(request, timeout=90) as answer:
            return json.loads(answer.read().decode("utf-8"))


def _known(data_dir: Path) -> sqlite3.Connection:
    db = sqlite3.connect(str(Path(data_dir) / KNOWN), timeout=30)
    db.executescript(
        "CREATE TABLE IF NOT EXISTS sent (key TEXT PRIMARY KEY, sum TEXT) "
        "WITHOUT ROWID; CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY "
        "KEY, value TEXT);")
    return db


def _meta(db, key: str) -> str:
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return str(row[0]) if row else ""


def _set_meta(db, key: str, value) -> None:
    db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, str(value)))


def send_songs(register, known, site: Site, names: dict | None = None,
               rest_s: float = 0.15, tops: dict | None = None) -> dict:
    """What changed since the last time goes to the site, in portions; a
    database made anew there (another ``epoch``) gets every song."""
    state = site.ask("sync_state")
    epoch = str(state["epoch"])
    # v1.0.360: a site not renewed yet has no place for the kinds
    kinds = int(state.get("schema") or 0) >= 3
    soft = int(state.get("schema") or 0) >= SOFT_SCHEMA
    if _meta(known, "epoch") != epoch:
        known.execute("DELETE FROM sent")
        _set_meta(known, "epoch", epoch)
        _set_meta(known, "looked", "")
        known.commit()
    stamp = "|".join(str(value) for table in ("file", "song")
                     for value in register.execute(
                         f"SELECT MAX(updated), COUNT(*) FROM {table}")
                     .fetchone())
    stamp = f"{FORM}|{kinds}|{soft}|{len(tops or ())}|{stamp}"
    if _meta(known, "looked") == stamp:
        return {"sent": 0, "gone": 0}
    counts = {"sent": 0, "gone": 0}
    known.execute("CREATE TEMP TABLE IF NOT EXISTS here (key TEXT PRIMARY "
                  "KEY) WITHOUT ROWID")
    known.execute("DELETE FROM here")

    def give(rows: list, gone: list, last: bool = False) -> None:
        site.ask("sync_put", {"epoch": epoch, "gone": gone, "last": last,
                              "songs": [row for row, _sum in rows]})
        known.executemany("INSERT OR REPLACE INTO sent VALUES (?, ?)",
                          [(row["k"], total) for row, total in rows])
        known.executemany("DELETE FROM sent WHERE key=?",
                          [(key,) for key in gone])
        known.commit()
        counts["sent"] += len(rows)
        counts["gone"] += len(gone)
        time.sleep(rest_s)              # the window comes first

    waiting: list = []
    for number, row in enumerate(songs(register, names, tops, soft)):
        if not kinds:
            row.pop("c", None)
        total = hashlib.sha1(json.dumps(row, sort_keys=True).encode(
            "utf-8")).hexdigest()[:16]
        known.execute("INSERT OR IGNORE INTO here VALUES (?)", (row["k"],))
        old = known.execute("SELECT sum FROM sent WHERE key=?",
                            (row["k"],)).fetchone()
        if old is None or old[0] != total:
            waiting.append((row, total))
        if len(waiting) >= PORTION:
            give(waiting, [])
            waiting = []
        elif number % 500 == 499:
            time.sleep(0.02)
    gone = [row[0] for row in known.execute(
        "SELECT key FROM sent WHERE key NOT IN (SELECT key FROM here)")]
    if waiting or gone or counts["sent"]:
        give(waiting, gone, last=True)
    _set_meta(known, "looked", stamp)
    known.commit()
    return counts


# ---------------------------------------------------------------------------
# What comes back
# ---------------------------------------------------------------------------

def _wish(row: dict) -> str:
    """The line for K.16: the video when there is a link."""
    link = str(row.get("link") or "")
    if link:
        return link
    name = f"{row.get('artist') or ''} - {row.get('title') or ''}"
    return re.sub(r"\s+", " ", name).strip().lstrip("#")


def put_in_line(config_dir: Path, wish: str) -> bool:
    """``wish`` among the songs with priority (``voorrang.txt``), once."""
    path = Path(config_dir) / "voorrang.txt"
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        text = ""
    if wish in (line.strip() for line in text.splitlines()):
        return False
    path.write_text((text.rstrip() + "\n" if text.strip() else "") + wish +
                    "\n", encoding="utf-8")
    return True


def singable(register, artist: str, title: str) -> str:
    """The key of the song when it can be sung now, else empty."""
    from modules import library

    key = library.key_of(artist, title)
    rows = register.execute(
        "SELECT kind, place, path, sound, timing FROM file WHERE song_key=? "
        "AND status='present' AND double_of=''", (key,)).fetchall()
    return key if any(version_of(row[0], row[1] or "", row[2], row[3] or "",
                                 row[4] or "") for row in rows) else ""


def take_back(register, known, site: Site, config_dir: Path,
              keep_dir: Path) -> dict:
    """The counts, the approved lyrics and the requests of the site into
    the register; a request goes in line for K.16 and is ready once its
    song can be sung."""
    since = int(_meta(known, "asked_at") or 0)
    found = site.ask("sync_get", since=max(0, since - 5))
    register.executescript(_SCHEMA)
    register.executemany(
        "INSERT OR REPLACE INTO kate_asked VALUES (?, ?, ?, ?, ?)",
        [(row["customer"], row["song_key"], row["day"], int(row["asked"]),
          int(row["sung"])) for row in found["asked"]])
    register.executemany(
        "INSERT OR REPLACE INTO kate_missed VALUES (?, ?, ?)",
        [(row["text"], row["day"], int(row["times"]))
         for row in found["missed"]])
    register.executemany(
        "INSERT OR REPLACE INTO kate_lyrics VALUES (?, ?, ?, ?, ?)",
        [(int(row["id"]), row["song_key"], row["customer"], row["timing"],
          int(row["changed"])) for row in found["fixes"]])
    answers = []
    for row in found["requests"]:
        key = singable(register, row["artist"], row["title"])
        state = "done" if key else "making"
        if state == "making" and row["state"] == "approved":
            wish = _wish(row)
            if put_in_line(config_dir, wish):
                logger.info(t("log_kate_request"), wish, row["customer"])
            _keep_lyrics(keep_dir, row)
        if state != row["state"]:
            answers.append({"id": row["id"], "state": state,
                            "song_key": key})
        register.execute(
            "INSERT OR REPLACE INTO kate_request VALUES (?, ?, ?, ?, ?, ?, "
            "?, ?)", (int(row["id"]), row["customer"], row["artist"],
                      row["title"], row["link"], state, int(row["votes"]),
                      int(row["at"])))
    register.commit()
    if answers:
        site.ask("sync_requests", {"requests": answers})
    _set_meta(known, "asked_at", int(found["at"]))
    known.commit()
    return {"asked": len(found["asked"]), "requests": len(answers),
            "lyrics": len(found["fixes"])}


def _keep_lyrics(folder: Path, row: dict) -> None:
    """The lyrics somebody gave with his request, for who mends the text."""
    if not str(row.get("lyrics") or "").strip():
        return
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_",
                  f"{row['artist']} - {row['title']}").strip(" .")[:120]
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.txt").write_text(
        str(row["lyrics"]).replace("\r\n", "\n"), encoding="utf-8-sig",
        newline="\r\n")


# ---------------------------------------------------------------------------
# The files for the server
# ---------------------------------------------------------------------------

def web_files() -> dict[str, Path]:
    """What goes into ``kate/`` on the site: ``{name there: file}``."""
    return {path.name: path for path in sorted(WEB.iterdir())
            if path.is_file()}


def names_file() -> str:
    """``names.json`` on the site: how the owner calls the videos he
    bought, and the fonts the player has."""
    from modules import library

    fonts = Path(__file__).resolve().parents[2] / "assets" / "fonts"
    return json.dumps({
        BOUGHT: library.KINDS[2].capitalize() + "-video's",
        "fonts": sorted(path.stem for path in fonts.glob("*.ttf"))},
        ensure_ascii=False, indent=1)


def installer(root: Path) -> tuple[Path, dict] | None:
    """The newest installer of the player (made by ``app/build.js``, in
    ``updates/kate`` with its ``kate.json``)."""
    folder = Path(root) / "updates" / "kate"
    try:
        note = json.loads((folder / "kate.json").read_text(encoding="utf-8"))
        path = folder / Path(str(note["file"])).name
        if path.stat().st_size == int(note["size"]):
            return path, note
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def put_installer(root: Path, target: Path) -> bool:
    """The installer beside the files for the server: the site gives it to
    new customers and to players that renew themselves. The note goes
    last, so that the site never tells of half a file."""
    found = installer(root)
    if found is None:
        return False
    path, note = found
    try:
        there = json.loads((target / "kate.json").read_text(
            encoding="utf-8"))
        if there == note and (target / path.name).stat().st_size == \
                path.stat().st_size:
            return False
    except (OSError, ValueError):
        pass
    target.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(path, target / f"{path.name}.part")
    (target / f"{path.name}.part").replace(target / path.name)
    (target / "kate.json").write_text(json.dumps(note), encoding="utf-8")
    for old in target.glob("Kate-Setup-*.exe"):
        if old.name != path.name:
            old.unlink(missing_ok=True)
    logger.info(t("log_kate_installer"), note["version"], target)
    return True


def site_files() -> dict[str, bytes]:
    """The files of the site that can renew themselves: Kate's and the page
    above them, by their place there (not ``config.php``)."""
    out = {f"kate/{name}": path.read_bytes()
           for name, path in web_files().items()}
    out["kate/names.json"] = names_file().encode("utf-8")
    out["index.php"] = (WEB.parents[1] / "relay" / "web_relay" /
                        "index.php").read_bytes()
    return out


def site_sum() -> str:
    """As the site counts it (``kate_site_sum`` in ``index.php``)."""
    lines = sorted(f"{name}:{hashlib.sha256(data).hexdigest()}"
                   for name, data in site_files().items())
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:16]


def package(number: int) -> bytes:
    """The files as one ``tar.gz``, with a number that only goes up."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for name, data in {**site_files(), "number": str(
                number).encode()}.items():
            entry = tarfile.TarInfo(name)
            entry.size, entry.mode, entry.mtime = len(data), 0o644, number
            tar.addfile(entry, io.BytesIO(data))
    return out.getvalue()


def renew_site(site: Site, config_dir: Path, state: dict) -> str:
    """v1.0.342: a new version of the site goes there by itself, signed;
    the server's own job puts it in within two minutes. What there is to
    say: "" (nothing to do), "sent", "waits", "script" (the owner's script
    has to run once more: it does not know this key yet), or what went
    wrong there."""
    wanted = site_sum()
    if state.get("site") == wanted:
        return "is" if _STATE.pop("sent", None) else ""
    mine = hashlib.sha256(signing.public_pem(config_dir).strip().encode())\
        .hexdigest()[:16]
    if state.get("updater") != mine:
        return "script"
    if state.get("waits"):
        return "waits"
    said = str(state.get("said") or "")
    if _STATE.get("sent") == wanted:
        # tried since this start: once is enough, it says why not
        return said if said.startswith("no") else "waits"
    data = package(int(time.time()))
    site.ask("sync_site", {
        "package": base64.b64encode(data).decode("ascii"),
        "sign": base64.b64encode(signing.sign(config_dir, data)).decode()})
    _STATE["sent"] = wanted
    return "sent"


def look_at_site(site: Site, config_dir: Path) -> None:
    """:func:`renew_site`, and said in the log what became of it."""
    state = site.ask("sync_state")
    did = renew_site(site, config_dir, state)
    if did == "sent":
        logger.info(t("log_kate_site_sent"))
    elif did == "is":
        logger.info(t("log_kate_site_is"))
    elif did == "script":
        _say_once("site", t("log_kate_site_script"), warn=True)
    elif did.startswith("no"):
        _say_once("site", t("log_kate_site_wrong") % did, warn=True)
    if did in ("", "is") and not _STATE.get("paced"):
        pace = site.ask("sync_pace")
        _STATE["paced"] = True
        times = list((pace.get("search") or {}).values()) or [0]
        logger.info(t("log_kate_pace"), sum(times) // len(times),
                    max(times), pace.get("load"))


def _say_once(what: str, text: str, warn: bool = False) -> None:
    if _STATE.get(f"once_{what}") != text:
        _STATE[f"once_{what}"] = text
        logger.log(logging.WARNING if warn else logging.INFO, "%s", text)


def make_files(folder: Path, raw: dict, relay, config_dir: Path) -> int:
    """The web files of the relay with Kate's, and the script that puts
    everything right on the server, in ``folder``; how many."""
    folder = Path(folder)
    raw = dict(raw, kate_key=signing.public_pem(config_dir))
    count = len(relay.server_files(folder, raw))
    for name, path in web_files().items():
        target = folder / "kate" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        count += 1
    (folder / "kate" / "names.json").write_text(names_file(),
                                                encoding="utf-8")
    return count + 1


def web_sum(raw: dict) -> str:
    """Changes when a file for the server or its settings change."""
    digest = hashlib.sha1()
    relay = WEB.parents[1] / "relay"
    for path in [*web_files().values(), relay / "server_setup.sh.in",
                 *sorted((relay / "web_relay").iterdir())]:
        digest.update(path.name.encode("utf-8") + path.read_bytes())
    digest.update(names_file().encode("utf-8"))
    digest.update(json.dumps([raw.get("server"), hashlib.sha256(str(
        raw.get("key")).encode()).hexdigest()], sort_keys=True).encode())
    return digest.hexdigest()[:16]


def put_ready(raw: dict, relay, storage: Path, known,
              config_dir: Path) -> Path | None:
    """The files for the server on the network storage, which the server
    has mounted: there the owner starts one script. Only when something
    changed since the last time."""
    total = web_sum(raw) + signing.public_pem(config_dir)[-60:-30].strip()
    target = Path(storage) / READY
    if _meta(known, "ready") == total and (
            target / relay.SCRIPT_NAME).exists():
        return None
    make_files(target, raw, relay, config_dir)
    _set_meta(known, "ready", total)
    known.commit()
    logger.info(t("log_kate_ready"), target)
    return target


# ---------------------------------------------------------------------------
# Beside the window
# ---------------------------------------------------------------------------

_STATE: dict = {"said": None, "last": ""}


def _say(key: str, *values) -> None:
    """Once, until it is something else."""
    text = t(key) % values if values else t(key)
    _STATE["last"] = text
    if _STATE["said"] != key:
        _STATE["said"] = key
        logger.info("%s", text)


def once(root: Path, config_dir: Path, storage: Path | None, relay,
         with_songs: bool) -> None:
    """One look: the files for the server, the songs, what comes back."""
    from modules import library, song_db

    raw = relay.read_raw(root / "config" / relay.CONFIG)
    path = song_db.path_of(config_dir)
    if not raw.get("url") or not raw.get("key") or not Path(path).exists():
        return
    known = _known(Path(path).parent)
    register = None
    try:
        if storage is not None:
            put_ready(raw, relay, storage, known, config_dir)
            put_installer(root, Path(storage) / READY)
        if raw.get("enabled") is False:
            return
        site = Site(raw["url"], raw["key"])
        try:
            register = library.connect(path)
            register.executescript(_SCHEMA)
            if with_songs or _STATE.get("sent"):
                look_at_site(site, config_dir)
            if with_songs:
                counts = send_songs(register, known, site,
                                    other_names(config_dir),
                                    tops=categories.lists(config_dir))
                if counts["sent"] or counts["gone"]:
                    logger.info(t("log_kate_sent"), counts["sent"],
                                counts["gone"])
            take_back(register, known, site, config_dir,
                      root / "nakijken" / "kate")
            _say("log_kate_on")
        except urllib.error.HTTPError as exc:
            _say("log_kate_not_there" if exc.code == 404
                 else "log_kate_refused", *(() if exc.code == 404
                                            else (exc.code,)))
        except (OSError, ValueError, KeyError) as exc:
            _say("log_kate_no_site", str(exc)[:120])
    finally:
        if register is not None:
            register.close()
        known.close()


def start(window) -> None:
    """A watcher of the window: Kate's database kept up, in a thread."""
    from modules import carnaval_mp3, plugins, run_code

    relay = plugins.registry().relay
    if relay is None or _STATE.get("thread") is not None:
        return
    context = window._context
    root = Path(run_code.program_root())

    def work() -> None:
        time.sleep(FIRST_S)
        looked = 0.0
        while True:
            due = not looked or time.monotonic() - looked >= SONGS_S
            try:
                try:
                    media = Path(carnaval_mp3.media_root(context))
                    storage = media.parent if media.is_dir() else None
                except (OSError, AttributeError, TypeError):
                    storage = None
                once(root, Path(context.paths.config_dir), storage, relay,
                     due)
            except Exception:  # noqa: BLE001 - the player, never the run
                logger.debug("kate", exc_info=True)
            if due:
                looked = time.monotonic()
            time.sleep(ASK_S)

    _STATE["thread"] = threading.Thread(target=work, daemon=True,
                                        name="kate")
    _STATE["thread"].start()


def build_group(parent=None, context=None):
    """Kate in the settings: how it stands, and the way to its pages."""
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import (QFileDialog, QGroupBox, QHBoxLayout,
                                   QLabel, QMessageBox, QPushButton,
                                   QVBoxLayout)

    from modules import plugins, run_code

    group = QGroupBox(t("kate_group"), parent)
    layout = QVBoxLayout(group)
    note = QLabel(t("kate_note").format(folder=READY))
    note.setWordWrap(True)
    layout.addWidget(note)
    state = QLabel(_STATE["last"] or t("kate_no_look"))
    state.setWordWrap(True)
    layout.addWidget(state)
    relay = plugins.registry().relay

    def config() -> Path:
        return Path(run_code.program_root()) / "config"

    def raw() -> dict:
        return relay.read_raw(config() / relay.CONFIG) if relay else {}

    def go(where: str) -> None:
        found = raw()
        address = str(found.get("url") or "").rstrip("/")
        if where and found.get("key"):      # the owner's page: his key
            where += "&" + urllib.parse.urlencode({"k": found["key"]})
        if address:
            QDesktopServices.openUrl(QUrl(address + "/kate/" + where))

    def files() -> None:
        folder = QFileDialog.getExistingDirectory(group,
                                                  t("kate_files_where"))
        if not folder or relay is None:
            return
        try:
            count = make_files(Path(folder), raw(), relay, config())
        except (OSError, relay.RelayError) as exc:
            QMessageBox.warning(group, t("kate_group"), str(exc))
            return
        state.setText(t("kate_files_made").format(count=count,
                                                  folder=folder))

    row = QHBoxLayout()
    for label, action in ((t("kate_customers"), lambda: go("?beheer")),
                          (t("kate_files"), files)):
        button = QPushButton(label)
        button.clicked.connect(lambda _on=False, act=action: act())
        button.setEnabled(relay is not None)
        row.addWidget(button)
    row.addStretch(1)
    layout.addLayout(row)
    return group


def register(registry) -> None:
    registry.settings.append(build_group)
    registry.watchers.append(start)


TRANSLATIONS = {
    "nl": {
        "kate_group": "Kate, de afspeler",
        "kate_note": "Kate is een eigen programma voor Windows. Klanten, koppelregels, aanvragen en het installatiebestand staan op de pagina Klanten van de website. De bestanden voor de server zet het programma zelf klaar in de map {folder} in de root van de opslag; voer daar op de server kt_server_setup.sh uit.",
        "kate_no_look": "Nog niet met de website gesproken.",
        "kate_customers": "Klanten...",
        "kate_files": "Serverbestanden in een andere map...",
        "kate_files_where": "Map voor de serverbestanden",
        "kate_files_made": "{count} bestanden gemaakt in {folder}",
        "relay_sh_54": "map voor Kate gemaakt ($KATE_DB)",
        "relay_sh_55": "geen map $KATE_DB voor Kate",
        "relay_sh_56": "PHP kan met MariaDB werken (mysqli)",
        "relay_sh_57": "PHP mist mysqli: dnf install $PHPPKG",
        "relay_sh_58": "Kate in de webmap gezet",
        "relay_sh_59": "Kate ontbreekt of is oud in de webmap",
        "relay_sh_60": "Kate antwoordt",
        "relay_sh_61": "Kate antwoordt niet goed: $KATE",
        "relay_sh_62": "MariaDB antwoordt root niet zonder wachtwoord (proef: mysql -e 'SELECT 1')",
        "relay_sh_63": "de database van Kate is er ($KATE_NAME in MariaDB)",
        "relay_sh_64": "database $KATE_NAME gemaakt in MariaDB, met een eigen gebruiker",
        "relay_sh_65": "Kate kan niet in haar database $KATE_NAME",
        "relay_sh_66": "elke nacht een kopie van de database van Kate op de opslag",
        "relay_sh_67": "geen nachtelijke kopie van de database van Kate",
        "relay_sh_69": "deze serverbestanden kennen de sleutel van Kate niet: laat KaraokeTool ze opnieuw maken",
        "relay_sh_70": "nieuwe versies van de site zetten zichzelf voortaan neer",
        "relay_sh_71": "nieuwe versies van de site zetten zichzelf nog niet neer",
        "relay_sh_72": "nieuwe versies van de site zetten zichzelf neer",
        "log_kate_site_sent": "Kate: nieuwe versie van de site gestuurd; de server zet hem binnen een paar minuten neer",
        "log_kate_site_is": "Kate: de nieuwe versie van de site staat erop",
        "log_kate_site_script": "Kate: voer op de server een keer kt_server_setup.sh uit; daarna werkt de site zichzelf bij",
        "log_kate_site_wrong": "Kate: de server nam de nieuwe versie van de site niet over (%s); de oude blijft staan",
        "log_kate_pace": "Kate: zoeken op de server duurt gemiddeld %s ms, hoogstens %s ms (drukte %s)",
        "relay_sh_68": "de nachtelijke kopie van de database van Kate staat klaar",
        "log_kate_request": "Kate: aangevraagd liedje in de voorrangslijst: %s (%s)",
        "log_kate_ready": "Kate: bestanden voor de server klaargezet in %s",
        "log_kate_installer": "Kate: installatiebestand %s klaargezet in %s",
        "log_kate_sent": "Kate: %s liedjes naar de database op de website, %s weggehaald",
        "log_kate_on": "Kate: de database op de website is bij",
        "log_kate_not_there": "Kate staat nog niet op de website (kt_server_setup.sh op de server uitvoeren)",
        "log_kate_refused": "Kate: de website weigert (%s)",
        "log_kate_no_site": "Kate: de website is niet te bereiken (%s)",
    },
    "en": {
        "kate_group": "Kate, the player",
        "kate_note": "Kate is a program of her own for Windows. Customers, coupling lines, requests and the installer are on the page Customers of the web site. The program puts the files for the server in the folder {folder} in the root of the storage by itself; run kt_server_setup.sh from there on the server.",
        "kate_no_look": "Did not speak with the web site yet.",
        "kate_customers": "Customers...",
        "kate_files": "Server files in another folder...",
        "kate_files_where": "Folder for the server files",
        "kate_files_made": "{count} files made in {folder}",
        "relay_sh_54": "folder for Kate made ($KATE_DB)",
        "relay_sh_55": "no folder $KATE_DB for Kate",
        "relay_sh_56": "PHP can work with MariaDB (mysqli)",
        "relay_sh_57": "PHP lacks mysqli: dnf install $PHPPKG",
        "relay_sh_58": "Kate put in the web folder",
        "relay_sh_59": "Kate is missing or old in the web folder",
        "relay_sh_60": "Kate answers",
        "relay_sh_61": "Kate does not answer well: $KATE",
        "relay_sh_62": "MariaDB does not answer root without a password (try: mysql -e 'SELECT 1')",
        "relay_sh_63": "Kate's database is there ($KATE_NAME in MariaDB)",
        "relay_sh_64": "database $KATE_NAME made in MariaDB, with a user of its own",
        "relay_sh_65": "Kate cannot get into her database $KATE_NAME",
        "relay_sh_66": "every night a copy of Kate's database on the storage",
        "relay_sh_67": "no nightly copy of Kate's database",
        "relay_sh_69": "these server files do not know Kate's key: have KaraokeTool make them again",
        "relay_sh_70": "new versions of the site put themselves in from now on",
        "relay_sh_71": "new versions of the site do not put themselves in yet",
        "relay_sh_72": "new versions of the site put themselves in",
        "log_kate_site_sent": "Kate: a new version of the site sent; the server puts it in within a few minutes",
        "log_kate_site_is": "Kate: the new version of the site is in",
        "log_kate_site_script": "Kate: run kt_server_setup.sh on the server once; after that the site renews itself",
        "log_kate_site_wrong": "Kate: the server did not take the new version of the site (%s); the old one stays",
        "log_kate_pace": "Kate: a search on the server takes %s ms on average, %s ms at most (load %s)",
        "relay_sh_68": "the nightly copy of Kate's database is set",
        "log_kate_request": "Kate: a requested song among those with priority: %s (%s)",
        "log_kate_ready": "Kate: files for the server put ready in %s",
        "log_kate_installer": "Kate: installer %s put ready in %s",
        "log_kate_sent": "Kate: %s songs to the database on the web site, %s removed",
        "log_kate_on": "Kate: the database on the web site is up to date",
        "log_kate_not_there": "Kate is not on the web site yet (run kt_server_setup.sh on the server)",
        "log_kate_refused": "Kate: the web site refuses (%s)",
        "log_kate_no_site": "Kate: the web site cannot be reached (%s)",
    },
}
