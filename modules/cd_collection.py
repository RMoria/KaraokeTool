"""C.11 - the owner's collection of karaoke CDs on the storage (v1.0.169).

The owner, 24 November: the collection (about 93,000 files) does not fit
on the laptop; "Het liefst heb ik het op 1 schijf zodat iedereen erbij
kan" - ``G:\\kt_media\\cd_collectie`` on the storage (Pav's disks, for the
others ``\\\\10.0.0.242\\g\\kt_media\\cd_collectie``). "Het programma moet
wel gaan vergelijken en dubbele weghalen ... ook op basis van
bestandsgrootte. ... meerdere versies van hetzelfde lied mogen blijven
staan", and "Ook subdirs maken voor de 'vreemde' talen ... wel eerst
uitlezen. Map aanmaken en verplaatsen pas bij 10 of meer. Engels en
Nederlands dus laten staan".

* **Doubles** (:func:`doubles`): a disc of the collection that we have
  already (``karaokecd`` or ``karaokecd_read``): the same size and the
  same bytes, and its sound of the same size; the name does not count
  (the names changed). It goes with its sound to ``_dubbel`` in the
  collection (a move on the same disk); ``dubbelen.csv`` says where it
  stands already. Another version of a song is other bytes and stays.
* **Reading**: a portion of the discs not read yet (v1.0.172: 500 a run,
  :mod:`modules.portions`; the first run was a trial of 200) read as C.3 reads (:func:`modules.cdg_survey.run`):
  the helpers on the network read them on the storage itself, the others
  get a copy per round. What was read stays in ``karaokecd\\cdg_text``;
  nothing of the collection moves to ``karaokecd_read``. A disc with the
  name of one we have (another version) waits: the text is kept by name.
* **Languages** (:func:`sort_languages`): once read, the language of every
  disc is known; a language other than English and Dutch with ten discs
  or more gets a folder of its own in the collection, and its discs move
  there with their sound (``talen.csv``).

Nothing is ever removed from the collection.
"""
from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
import time
from collections import Counter, defaultdict
from pathlib import Path, PureWindowsPath

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.11"
CONFIG = "cd_collection.json"
FOLDER = "cd_collectie"
DOUBLES = "_dubbel"
DOUBLES_LIST = "dubbelen.csv"
LANGUAGES_LIST = "talen.csv"
#: These languages stay where they are.
STAY = ("en", "nl")
#: A language gets a folder of its own from this many discs.
LEAST_FOR_FOLDER = 10
SOUNDS = (".mp3", ".wav", ".ogg", ".flac", ".m4a")


def settings(config_dir: Path) -> dict:
    try:
        found = json.loads((Path(config_dir) / CONFIG).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        found = {}
    return found if isinstance(found, dict) else {}


def folder_of(context) -> Path | None:
    """Where the collection is: ``folder`` in ``config/cd_collection.json``,
    else ``cd_collectie`` in the copy of the media on the storage."""
    from . import media_mirror

    own = settings(context.paths.config_dir).get("folder")
    if own:
        return Path(str(own))
    target = media_mirror.target_of(context.paths.config_dir)
    if not target:
        return None
    return Path(str(PureWindowsPath(target, FOLDER))) \
        if target.startswith("\\\\") or ":" in target[:3] \
        else Path(target) / FOLDER


def _sha1(path: Path) -> str:
    digest = hashlib.sha1()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


#: v1.0.183: the sizes the folder's listing gave (no question per file
#: over the network: C.11 took 4 hours to begin on 28 November).
SIZES: dict[str, int] = {}
MTIMES: dict[str, float] = {}
#: v1.0.184 (29 November: the start of C.11 read the discs of the same
#: size over the network every time - hours): the hash of a disc kept by
#: its path, size and time.
SHA_FILE = "_sha.json"


def index(folder: Path) -> dict[str, list[Path]]:
    """The files at the top of a folder by their name without extension
    (lower case) - read once: the collection holds tens of thousands."""
    out: dict[str, list[Path]] = defaultdict(list)
    try:
        for entry in os.scandir(folder):
            if entry.is_file():
                path = Path(entry.path)
                out[path.stem.lower()].append(path)
                try:
                    info = entry.stat()
                    SIZES[str(path)] = info.st_size
                    MTIMES[str(path)] = info.st_mtime
                except OSError:
                    pass
    except OSError:
        pass
    return out


def size_of(path: Path) -> int:
    found = SIZES.get(str(path))
    return Path(path).stat().st_size if found is None else found


def _sound(disc: Path, files: dict | None = None) -> Path | None:
    parts = (files or index(disc.parent)).get(disc.stem.lower(), ())
    return next((part for part in parts
                 if part.suffix.lower() in SOUNDS), None)


def discs_in(folder: Path, files: dict | None = None) -> list[Path]:
    """The discs at the top of the collection (not those in ``_dubbel``
    or in a language's folder)."""
    files = index(folder) if files is None else files
    return sorted(part for parts in files.values() for part in parts
                  if part.suffix.lower() == ".cdg")


def ours(videos_folder: Path) -> list[Path]:
    """The discs we have: ``karaokecd`` and ``karaokecd_read``."""
    from . import cdg_done, cdg_truth

    discs = Path(videos_folder) / cdg_truth.CD_FOLDER
    out = []
    for place in (discs, cdg_done.read_folder(discs)):
        try:
            out += [entry for entry in place.iterdir() if entry.is_file()
                    and entry.suffix.lower() == ".cdg"]
        except OSError:
            continue
    return out


def _move_with_sound(disc: Path, target: Path, files: dict | None = None
                     ) -> list[str]:
    """``disc`` and every file of its name to ``target`` (never over
    another file). Returns what moved."""
    target.mkdir(parents=True, exist_ok=True)
    moved = []
    for part in sorted((files or index(disc.parent)).get(
            disc.stem.lower(), ())):
        goal = target / part.name
        if goal.exists():
            continue
        os.replace(part, goal)
        moved.append(part.name)
    return moved


def doubles(collection: Path, mine: list[Path], cancelled=lambda: False,
            say=lambda text: None, files: dict | None = None,
            kept: Path | None = None) -> list[dict]:
    """The discs of the collection we have already, moved to
    :data:`DOUBLES`. Returns ``[{"file", "same_as"}]``. v1.0.184:
    ``kept`` - the file the hashes are kept in from run to run."""
    from . import test_board

    by_size: dict[int, list[Path]] = defaultdict(list)
    for number, disc in enumerate(mine, 1):
        if number % 500 == 0:
            test_board.running(CODE, done=number, total=len(mine),
                               phase=t("c11_ours"))
        try:
            info = disc.stat()
            by_size[info.st_size].append(disc)
            MTIMES[str(disc)] = info.st_mtime
            SIZES[str(disc)] = info.st_size
        except OSError:
            continue
    hashes = _load_hashes(kept)
    new = [0]

    def sha(path: Path) -> str:
        # v1.0.185: the same key here and on the computer of the storage
        key = f"{Path(path).parent.name}/{Path(path).name}|" \
            f"{size_of(path)}|{round(MTIMES.get(str(path), 0), 1)}"
        if key not in hashes:
            hashes[key] = _sha1(path)
            new[0] += 1
            if new[0] % 500 == 0:
                _save_hashes(kept, hashes)
        return hashes[key]

    found = []
    files = index(collection) if files is None else files
    everything = discs_in(collection, files)
    for number, disc in enumerate(everything, 1):
        if cancelled():
            break
        if number % 500 == 0:
            test_board.running(CODE, done=number, total=len(everything),
                               phase=t("c11_doubles"))
        if number % 2000 == 0:
            say(f"{number}/{len(everything)}")
        try:
            size = size_of(disc)
            if size not in by_size:
                continue
            same = [other for other in by_size.get(size, ())
                    if sha(other) == sha(disc)]
        except OSError:
            continue
        if not same:
            continue
        sound, theirs = _sound(disc, files), _sound(same[0])
        try:
            if sound is not None and theirs is not None and \
                    sound.stat().st_size != theirs.stat().st_size:
                continue
            _move_with_sound(disc, collection / DOUBLES, files)
        except OSError as exc:
            logger.warning(t("log_collection_move_failed"), disc.name, exc)
            continue
        found.append({"file": disc.name, "same_as": str(same[0])})
    if new[0]:
        _save_hashes(kept, hashes)
    if found:
        _append(collection / DOUBLES_LIST, ("file", "same_as"), found)
    return found


def _load_hashes(path: Path | None) -> dict:
    if path is None:
        return {}
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _save_hashes(path: Path | None, hashes: dict) -> None:
    if path is None:
        return
    try:
        part = Path(path).with_name(Path(path).name + ".part")
        part.write_text(json.dumps(hashes), encoding="utf-8")
        part.replace(path)
    except OSError:
        pass


def _append(path: Path, columns, rows) -> None:
    new = not path.exists()
    with path.open("a", encoding="utf-8-sig" if new else "utf-8",
                   newline="") as handle:
        writer = csv.DictWriter(handle, columns, delimiter=";",
                                extrasaction="ignore")
        if new:
            writer.writeheader()
        writer.writerows(rows)


def to_read(collection: Path, discs_folder: Path, mine: list[Path],
            portion: int, files: dict | None = None
            ) -> tuple[list[Path], int]:
    """The next discs of the collection to read, and how many wait
    because we have a disc of that name (another version). v1.0.183: a
    disc whose reading is not even there is not opened to see."""
    from . import cdg, cdg_text

    from . import test_board

    names = {disc.name.lower() for disc in mine}
    kept = cdg_text.kept_stems(discs_folder)
    out, waiting = [], 0
    everything = discs_in(collection, files)
    for number, disc in enumerate(everything, 1):
        if number % 2000 == 0:
            test_board.running(CODE, done=number, total=len(everything),
                               phase=t("c11_to_read"))
        if disc.name.lower() in names:
            waiting += 1
            continue
        if len(out) >= portion or (disc.stem in kept and cdg_text.is_kept(
                discs_folder, disc, cdg.READER_VERSION)):
            continue
        out.append(disc)
    return out, waiting


def sort_languages(collection: Path, spoken: dict[str, str]) -> dict:
    """The discs of a language other than :data:`STAY` with at least
    :data:`LEAST_FOR_FOLDER` discs (read so far) to a folder of that
    language. Returns ``{language: moved}``."""
    files = index(collection)
    here = {disc.name: disc for disc in discs_in(collection, files)}
    # v1.0.170: only the discs of the collection count (not ours)
    counts = Counter(language for name, language in spoken.items()
                     if name in here and language and language not in STAY)
    # those in their folder already count too
    for language in {value for value in spoken.values()
                     if value and value not in STAY}:
        place = collection / language
        if place.is_dir():
            counts[language] += sum(1 for entry in place.iterdir()
                                    if entry.suffix.lower() == ".cdg")
    moved: dict[str, int] = {}
    rows = []
    for name, language in sorted(spoken.items()):
        if name not in here or not language or language in STAY or \
                counts[language] < LEAST_FOR_FOLDER:
            continue
        try:
            if _move_with_sound(here[name], collection / language, files):
                moved[language] = moved.get(language, 0) + 1
                rows.append({"file": name, "language": language,
                             "at": time.strftime("%Y-%m-%d %H:%M")})
        except OSError as exc:
            logger.warning(t("log_collection_move_failed"), name, exc)
    if rows:
        _append(collection / LANGUAGES_LIST, ("file", "language", "at"),
                rows)
    return moved


def cdg_done_read(discs_folder: Path) -> Path:
    from . import cdg_done

    return cdg_done.read_folder(discs_folder)


def _prepare_here(collection: Path, discs_folder: Path, mine: list,
                  cancelled, say) -> tuple[list, list, int]:
    from . import test_board

    test_board.running(CODE, phase=t("c11_listing"))
    files = index(collection)                  # v1.0.183: read once
    found = doubles(collection, mine, cancelled, say, files,
                    collection / SHA_FILE)
    if found:
        files = index(collection)
    everything, waiting = to_read(collection, discs_folder, mine,
                                  len(discs_in(collection, files)), files)
    return found, everything, waiting


def prepare(collection: str, discs_folder: str, ours: list) -> dict:
    """v1.0.185: the start of C.11 as a task for the computer of the
    storage (:mod:`modules.storage_host`): doubles aside, what is still to
    be read. Paths as that computer has them; names back."""
    mine = []
    for folder in ours:
        try:
            mine += [entry for entry in Path(folder).iterdir()
                     if entry.is_file() and entry.suffix.lower() == ".cdg"]
        except OSError:
            continue
    found, everything, waiting = _prepare_here(
        Path(collection), Path(discs_folder), mine, lambda: False,
        lambda text: None)
    return {"doubles": found, "to_read": [disc.name for disc in everything],
            "waiting": waiting}


def run(context, report, cancelled) -> str:
    from . import cdg_survey, cdg_truth, video_trial

    collection = folder_of(context)
    if collection is None or not Path(collection).is_dir():
        return t("c11_no_folder").format(folder=collection or FOLDER)
    collection = Path(collection)
    videos_folder = video_trial.videos_folder(context)
    discs_folder = Path(videos_folder) / cdg_truth.CD_FOLDER
    from . import portions, storage_host, work_queue

    # v1.0.185: the start done by the computer the storage hangs on
    report(0, f"{CODE} {t('c11_doubles')}", 0, 1)
    there = storage_host.ask(context, "c11_prepare", {
        "collection": str(collection), "discs_folder": str(discs_folder),
        "ours": [str(discs_folder), str(cdg_done_read(discs_folder))]},
        cancelled, CODE)
    if there is not None:
        found = list(there["doubles"])
        everything = [collection / name for name in there["to_read"]]
        waiting = int(there["waiting"])
    else:
        found, everything, waiting = _prepare_here(
            collection, discs_folder, ours(videos_folder), cancelled,
            lambda text: report(0, f"{CODE} {text}", 0, 1))
    queue_root = work_queue.queue_for(context).ensure().root
    # v1.0.172: portions of portions.SIZE (500). v1.0.182 (the owner: on
    # to the next 500 when the first is nearly done, so the line never
    # runs dry): the next portion is taken while the last rounds of this
    # one go out, in the same run
    size = int(settings(context.paths.config_dir).get("portion")
               or portions.SIZE)
    chosen, name, left = portions.take(queue_root, CODE, everything, size)
    rest = list(everything[len(chosen):])
    names = [name]

    def more() -> list:
        if not rest:
            return []
        part, next_name, _left = portions.take(queue_root, CODE, rest, size)
        del rest[:len(part)]
        names.append(next_name)
        return part

    parts = [t("c11_report").format(
        doubles=len(found), place=collection / DOUBLES,
        portion=len(chosen), waiting=waiting)]
    if chosen and not cancelled():
        parts.append(cdg_survey.run(context, report, cancelled,
                                    chosen=chosen, code=CODE, fonts=False,
                                    more=more))
    if rest and not cancelled():
        portions.again(queue_root, CODE)
    parts.append(t("c11_portions").format(
        names=", ".join(names), done=len(everything) - len(rest),
        left=len(rest)))
    if not cancelled():
        moved = sort_languages(collection,
                               cdg_survey.load_languages(discs_folder))
        parts.append(t("c11_languages").format(
            moved=", ".join(f"{language}: {count}" for language, count
                            in sorted(moved.items())) or "-",
            least=LEAST_FOR_FOLDER))
    return "\n\n".join(parts)
