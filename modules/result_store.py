"""One place where separations and transcriptions are kept (v1.0.35).

A separation with a Roformer model costs an hour a song on a processor,
a Whisper transcription minutes; the tests, the helpers and the ordinary
work made the same ones again and again. Now every separation (Demucs,
Roformer, a blend) and every Whisper transcription that is made is kept
here, and asked for here before it is made again - by the program and by
every helper, through the share.

Where: ``kt_data/store`` next to the work queue (on the laptop), set once
with :func:`configure` - in the environment, so a round in a process of
its own finds it too. Without it nothing is kept and nothing is looked up.

What decides that a result can be used again is what it was made from
and how: the audio itself (its checksum, never its name), the way of
separating with its models and the Demucs version, or the Whisper model,
language, prompt and decoding options. Beside every result its
``meta.json`` says that and more: the song or file, the program version,
when and on which computer it was made, how big it is. ``index.md`` lists
everything that is kept, written anew at every addition.

The laptop's disk: when less than :data:`LOW_SPACE_MB` is free there, it
is said (the owner's wish; no room shortage is expected).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import socket
import threading
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

#: The environment variable that names the store.
ENV = "KT_STORE"
#: Below this much free room on the store's disk, it is said.
LOW_SPACE_MB = 500.0
#: Said at most this often.
_SAY_EVERY_S = 600.0
SEPARATIONS = "separations"
TRANSCRIPTIONS = "transcriptions"
#: v1.0.60 (B792): what a step in between gives (the words laid by
#: WhisperX or MMS), kept as JSON.
PIECES = "pieces"
KINDS = (SEPARATIONS, TRANSCRIPTIONS, PIECES)
#: v1.0.66: set (by a helper that works through the web site) when the
#: store at home is reached through the relay: the local store is then a
#: copy of what was fetched from there, and what is made here goes there
#: too. Its value is for the private part that carries it.
REMOTE_ENV = "KT_STORE_REMOTE"
#: B792: where a result goes when the store cannot be written (next to
#: the work queue); the program moves it on later.
PENDING_ENV = "KT_STORE_PENDING"
PENDING = "store_pending"
#: B792: the store keeps this share of its disk free, removing what is
#: least worth keeping first.
FREE_SHARE = 0.05
#: Something used this recently is never removed.
KEEP_RECENT_S = 3600.0
USED = "used.txt"
#: How long a look at whether the store is there counts.
REACH_S = 300.0
#: v1.0.102: tries, a moment apart, before the store counts as away.
REACH_TRIES = 3
REACH_WAIT_S = 5.0
INDEX_MD = "index.md"
INDEX_JSON = "index.json"
META = "meta.json"

_LOCK = threading.Lock()
_SUMS: dict = {}
_SAID = {"at": -1e9}


def configure(path: Path | str | None,
              pending: Path | str | None = None) -> None:
    """Use ``path`` as the store (``None``: no store); ``pending``: where
    a result goes when the store cannot be written (B792)."""
    if path is None:
        os.environ.pop(ENV, None)
    else:
        os.environ[ENV] = str(path)
    if pending is not None:
        os.environ[PENDING_ENV] = str(pending)
    _REACH.clear()


def pending_root() -> Path | None:
    value = os.environ.get(PENDING_ENV, "").strip()
    return Path(value) if value else None


_REACH: dict[str, tuple[float, bool]] = {}


def reachable(base: Path | None = None) -> bool:
    """B792: whether the store is there now (looked at once per
    :data:`REACH_S`: a share that is away can take long to say so)."""
    base = base or root()
    if base is None:
        return False
    now = time.monotonic()
    known = _REACH.get(str(base))
    if known is not None and now - known[0] < REACH_S:
        return known[1]
    # v1.0.102 (the owner: the storage is there, only the network is
    # busy now and then - wait a moment and try again)
    there = False
    for attempt in range(REACH_TRIES):
        try:
            there = Path(base).is_dir()
            if not there:
                # a store not made yet (the first time): made now, when
                # the disk it goes on is there
                Path(base).mkdir(parents=True, exist_ok=True)
                there = Path(base).is_dir()
        except OSError:
            there = False
        if there:
            break
        if attempt + 1 < REACH_TRIES:
            time.sleep(REACH_WAIT_S)
    _REACH[str(base)] = (time.monotonic(), there)
    return there


def _bases() -> list[Path]:
    out = []
    for base in (root(), pending_root()):
        if base is not None and base not in out and reachable(base):
            out.append(base)
    return out


def _remote():
    """v1.0.66: the store at home through the web site, or ``None``."""
    if not os.environ.get(REMOTE_ENV, "").strip():
        return None
    try:
        from . import plugins

        relay = plugins.registry().relay
        return relay.store_remote() if relay is not None else None
    except Exception:  # noqa: BLE001 - without it the store is local only
        logger.exception(t("log_store_remote_failed"), "-")
        return None


def _find(relative: Path) -> Path | None:
    """B792: the complete folder ``relative`` in the store, or where it
    waits to go there. v1.0.66: for a helper through the web site also
    fetched from the store at home when it is there."""
    found = _find_here(relative)
    if found is not None:
        return found
    remote = _remote()
    base = root()
    if remote is None or base is None or not reachable(base):
        return None
    try:
        if remote.fetch(Path(relative).as_posix(), base):
            logger.info(t("log_store_remote_fetched"),
                        Path(relative).as_posix())
            return _find_here(relative)
    except OSError as exc:
        logger.warning(t("log_store_remote_failed"), exc)
    return None


def _find_here(relative: Path) -> Path | None:
    for base in _bases():
        folder = base / relative
        try:
            if (folder / META).is_file():
                _note_used(folder)
                return folder
        except OSError:
            continue
    return None


def _send(relative: Path, base: Path) -> None:
    """v1.0.66: what a helper through the web site made, to the store at
    home as well."""
    remote = _remote()
    if remote is None:
        return
    try:
        if remote.send(Path(relative).as_posix(), base):
            logger.info(t("log_store_remote_sent"),
                        Path(relative).as_posix())
    except OSError as exc:
        logger.warning(t("log_store_remote_failed"), exc)


def _note_used(folder: Path) -> None:
    try:
        (Path(folder) / USED).write_text(
            time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
    except OSError:
        pass


def _keep(relative: Path, write) -> bool:
    """B792: ``write(folder)`` makes the complete folder ``relative`` in
    the store; when that fails, in the pending folder beside the work
    queue (the program moves it on, :func:`flush_pending`)."""
    # v1.0.66: here only - what was just made is not fetched again
    if _find_here(relative) is not None:
        return True
    # v1.0.299 (the owner: nothing sent while everything pauses): not
    # kept - it is made again when it is needed
    try:
        from . import work_queue

        if work_queue.paused_here():
            return False
    except Exception:  # noqa: BLE001 - not known: kept as always
        pass
    base = root()
    error: Exception | None = None
    if base is not None and reachable(base):
        try:
            if write(base / relative):
                _after_adding()
                _send(relative, base)
                return True
        except OSError as exc:
            error = exc
    pending = pending_root()
    if pending is not None and pending != base:
        try:
            if write(pending / relative):
                logger.info(t("log_store_pending"), relative.as_posix())
                return True
        except OSError as exc:
            error = exc
    if error is not None:
        logger.warning(t("log_store_not_kept"), error)
    return False


#: v1.0.44 (B728): beside the data, the place of the store when it is
#: kept elsewhere (a disk in the network: the owner's choice in the
#: settings) - one line, the folder.
LOCATION_FILE = "store_location.txt"


_SAID_AWAY: set[str] = set()


def location(data_root: Path) -> Path:
    """Where the store is: the folder named in ``store_location.txt`` when
    this computer reaches it (the laptop and every helper ask the same
    file), else ``store`` beside the data."""
    data_root = Path(data_root)
    try:
        named = (data_root / LOCATION_FILE).read_text(
            encoding="utf-8").strip()
    except OSError:
        named = ""
    if named:
        try:
            if Path(named).is_dir():
                return Path(named)
        except OSError:
            pass
        # v1.0.53: said once per run, not at every look
        if named not in _SAID_AWAY:
            _SAID_AWAY.add(named)
            logger.warning(t("log_store_location_away"), named)
        # v1.0.60 (B792): still the place chosen - what is made meanwhile
        # waits beside the work queue and goes there later (it went into
        # the data folder before, 8.5 GB on the laptop)
        return Path(named)
    return data_root / "store"


def set_location(data_root: Path, folder: str) -> str | None:
    """The owner's choice of a place for the store; ``None`` when it is
    good, else why not. An empty choice is the place beside the data."""
    target = Path(data_root) / LOCATION_FILE
    folder = str(folder or "").strip()
    if not folder:
        try:
            target.unlink(missing_ok=True)
        except OSError as exc:
            return str(exc)
        return None
    probe = Path(folder) / ".kt_store_probe"
    try:
        Path(folder).mkdir(parents=True, exist_ok=True)
        probe.write_text("1", encoding="utf-8")
        probe.unlink()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(folder + "\n", encoding="utf-8")
    except OSError as exc:
        return str(exc)
    return None


def root() -> Path | None:
    value = os.environ.get(ENV, "").strip()
    return Path(value) if value else None


def _version() -> str:
    try:
        from . import __version__

        return str(__version__)
    except Exception:  # noqa: BLE001 - only a note
        return ""


def checksum(path: Path) -> str:
    """The checksum of an audio file, made once per file as it is."""
    path = Path(path)
    try:
        info = path.stat()
    except OSError:
        return ""
    key = (str(path), info.st_size, info.st_mtime_ns)
    with _LOCK:
        if key in _SUMS:
            return _SUMS[key]
    digest = hashlib.sha1()
    try:
        with path.open("rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                digest.update(block)
    except OSError:
        return ""
    value = digest.hexdigest()
    with _LOCK:
        if len(_SUMS) > 256:
            _SUMS.clear()
        _SUMS[key] = value
    return value


def _key(recipe: dict) -> str:
    text = json.dumps(recipe, sort_keys=True, ensure_ascii=False,
                      default=str)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:20]


def _size(folder: Path) -> int:
    total = 0
    for path in Path(folder).rglob("*"):
        try:
            if path.is_file():
                total += path.stat().st_size
        except OSError:
            continue
    return total


def _write_meta(folder: Path, kind: str, recipe: dict,
                describe: dict | None, extra: dict | None = None) -> None:
    meta = {"kind": kind, "recipe": recipe, "describe": describe or {},
            "program_version": _version(),
            "made": time.strftime("%Y-%m-%d %H:%M:%S"),
            "computer": socket.gethostname(),
            "bytes": _size(folder)}
    if extra:
        meta["extra"] = extra
    (Path(folder) / META).write_text(json.dumps(meta, ensure_ascii=False,
                                                indent=1, default=str),
                                     encoding="utf-8")


# -- separations ------------------------------------------------------------------

def separation_recipe(audio: Path, way) -> dict | None:
    """What a separation is made from: the audio, the way (its tag holds
    the models), and the Demucs version when Demucs takes part."""
    from . import separation

    if root() is None:
        return None
    audio_sum = checksum(audio)
    if not audio_sum:
        return None
    recipe = {"audio": audio_sum, "way": way.tag}
    if "demucs" in separation.backends(way):
        recipe["demucs"] = separation._demucs_version()
    return recipe


def _separation_folder(recipe: dict) -> Path:
    return Path(SEPARATIONS) / recipe["audio"][:16] / _key(recipe)


def get_stems(audio: Path, way, into: Path) -> dict[str, Path] | None:
    """The kept stems of this separation as wav files in ``into``, or
    ``None`` (not kept, no store, or the share away)."""
    from .stem_store import StemStore

    recipe = separation_recipe(audio, way)
    folder = _find(_separation_folder(recipe)) if recipe else None
    if folder is None:
        return None
    try:
        stems = StemStore(folder.parent).get(folder.name, Path(into))
    except OSError:
        return None
    if stems and "vocals" in stems and "instrumental" in stems:
        logger.info(t("log_store_used"), way.tag, Path(audio).name)
        return stems
    return None


def put_stems(audio: Path, way, stems: dict,
              describe: dict | None = None) -> bool:
    """Keep the stems of a separation that was just made."""
    from .stem_store import StemStore

    recipe = separation_recipe(audio, way)
    if not recipe:
        return False

    def write(folder: Path) -> bool:
        folder.parent.mkdir(parents=True, exist_ok=True)
        kept = StemStore(folder.parent).put(folder.name, {
            name: path for name, path in stems.items()
            if isinstance(path, (str, Path))})
        if not kept:
            return False
        _write_meta(folder, SEPARATIONS, recipe,
                    dict({"file": Path(audio).name}, **(describe or {})))
        return True

    return _keep(_separation_folder(recipe), write)


# -- transcriptions -----------------------------------------------------------------

def transcript_recipe(audio: Path, settings, language: str | None,
                      prompt: str | None, start: float = 0.0,
                      end: float | None = None) -> dict | None:
    """What a transcription is made from: the audio, the part of it, the
    model, the language, the prompt and the decoding options."""
    from . import whisper

    if root() is None:
        return None
    audio_sum = checksum(audio)
    if not audio_sum:
        return None
    recipe = {"audio": audio_sum, "model": settings.model,
              "language": language or "auto",
              "prompt": hashlib.sha1((prompt or "").encode("utf-8"))
              .hexdigest()[:16],
              "decode": whisper.decode_options(settings),
              "slice": [round(float(start), 3),
                        None if end is None else round(float(end), 3)],
              "faster_whisper": whisper._package_version("faster-whisper")}
    # v1.0.56 (B769): a transcription asked of a device or compute type of
    # its own (not ``auto``) is kept apart: 1.5.23's float32 check got the
    # int8 run back. The usual ``auto`` keeps its key, so nothing kept so
    # far is made again.
    if settings.device != "auto" or settings.compute_type != "auto":
        recipe["compute"] = f"{settings.device}/{settings.compute_type}"
    else:
        # v1.0.57 (B773): float32 on the processor, switched on, is kept
        # apart from the int8 runs kept so far
        try:
            resolved = whisper._resolve_device(settings)
        except Exception:  # noqa: BLE001 - then as before
            resolved = None
        if resolved == ("cpu", "float32"):
            recipe["compute"] = "cpu/float32"
    return recipe


def _transcript_folder(recipe: dict) -> Path:
    return Path(TRANSCRIPTIONS) / recipe["audio"][:16] / _key(recipe)


def get_transcript(recipe: dict | None):
    """``(segments, extra)`` of a kept transcription, or ``None``."""
    from . import whisper

    folder = _find(_transcript_folder(recipe)) if recipe else None
    if folder is None:
        return None
    try:
        segments = whisper.load_segments(folder / "segments.json")
        meta = json.loads((folder / META).read_text(encoding="utf-8"))
    except (OSError, ValueError, whisper.WhisperError):
        return None
    logger.info(t("log_store_used"), recipe.get("model", ""),
                (meta.get("describe") or {}).get("file", ""))
    return segments, dict(meta.get("extra") or {})


def put_transcript(recipe: dict | None, segments, describe: dict | None,
                   extra: dict | None = None) -> bool:
    from . import whisper

    if not recipe:
        return False

    def fill(spare: Path) -> None:
        whisper.save_segments(tuple(segments), spare / "segments.json")
        _write_meta(spare, TRANSCRIPTIONS, recipe, describe, extra)

    return _keep(_transcript_folder(recipe),
                 lambda folder: _write_settled(folder, fill))


def _write_settled(folder: Path, fill) -> bool:
    """Make ``folder`` beside itself first, then put it in place whole."""
    from .filesystem import settle_folder

    spare = folder.with_name(folder.name + f".{os.getpid()}.tmp")
    try:
        shutil.rmtree(spare, ignore_errors=True)
        spare.mkdir(parents=True, exist_ok=True)
        fill(spare)
    except OSError:
        shutil.rmtree(spare, ignore_errors=True)
        raise
    return settle_folder(spare, folder, META)


# -- steps in between (v1.0.60, B792) ----------------------------------------------

#: The version of each step whose result is kept: raised when the step
#: changes, so a result of the old step is not used again.
STEP_VERSIONS = {"whisperx_words": 1, "mms_words": 1}


def package_version(name: str) -> str:
    """The installed version of a package, ``""`` when not there."""
    try:
        from importlib.metadata import version

        return str(version(name))
    except Exception:  # noqa: BLE001
        return ""


def _digest(value) -> str:
    text = json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def piece_recipe(step: str, audio: Path, **parts) -> dict | None:
    """What a step in between is made from: the audio, the step and its
    version, and its inputs (``parts``: lists and texts by their
    checksum)."""
    if root() is None:
        return None
    audio_sum = checksum(audio)
    if not audio_sum:
        return None
    recipe = {"step": step, "step_version": STEP_VERSIONS.get(step, 1),
              "audio": audio_sum}
    for name, value in parts.items():
        recipe[name] = value if isinstance(value, (str, int, float)) \
            or value is None else _digest(value)
    return recipe


def _piece_folder(recipe: dict) -> Path:
    return Path(PIECES) / recipe["audio"][:16] / _key(recipe)


def get_piece(recipe: dict | None):
    """The kept result of a step in between, or ``None``."""
    folder = _find(_piece_folder(recipe)) if recipe else None
    if folder is None:
        return None
    try:
        value = json.loads((folder / "value.json").read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return None
    logger.info(t("log_store_used"), recipe.get("step", ""),
                folder.parent.name)
    return value


def put_piece(recipe: dict | None, value, describe: dict | None = None,
              seconds: float | None = None) -> bool:
    """Keep the result of a step in between (JSON)."""
    if not recipe:
        return False

    def fill(spare: Path) -> None:
        (spare / "value.json").write_text(
            json.dumps(value, ensure_ascii=False, default=str),
            encoding="utf-8")
        _write_meta(spare, PIECES, recipe, describe,
                    {"seconds": seconds} if seconds is not None else None)

    return _keep(_piece_folder(recipe),
                 lambda folder: _write_settled(folder, fill))


def kept_piece(step: str, audio: Path, make, describe: dict | None = None,
               **parts):
    """B792: the result of a step from the store when it was made
    before, else made now (``make()``) and kept."""
    try:
        recipe = piece_recipe(step, audio, **parts)
    except Exception:  # noqa: BLE001 - the store never breaks a step
        recipe = None
    if recipe is not None:
        found = get_piece(recipe)
        if found is not None:
            return found
    began = time.monotonic()
    value = make()
    if recipe is not None and value is not None:
        try:
            put_piece(recipe, value, describe,
                      round(time.monotonic() - began, 1))
        except Exception:  # noqa: BLE001 - only keeping
            logger.debug(t("log_store_not_kept"), step, exc_info=True)
    return value


# -- the list, and the room ------------------------------------------------------------

def entries(base: Path | None = None) -> list[dict]:
    """Everything kept, from the ``meta.json`` files."""
    base = base or root()
    if base is None:
        return []
    out = []
    # v1.0.340: what the index of before knows is not read again - a
    # result is written once
    known: dict = {}
    try:
        known = {entry["folder"]: entry for entry in json.loads(
            (base / INDEX_JSON).read_text(encoding="utf-8"))}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    for kind in KINDS:
        for meta in sorted((base / kind).glob(f"*/*/{META}")):
            folder = meta.parent.relative_to(base).as_posix()
            data = known.get(folder)
            if data is None:
                try:
                    data = json.loads(meta.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
            data["folder"] = folder
            out.append(data)
    return out


def write_index(base: Path | None = None) -> None:
    """``index.json`` and a readable ``index.md`` of what is kept."""
    base = base or root()
    if base is None:
        return
    found = entries(base)
    rows = ["# " + t("store_index_title"), "",
            t("store_index_intro").format(
                count=len(found),
                size=f"{sum(int(e.get('bytes', 0)) for e in found) / 1e6:.0f}"),
            "", t("store_index_cols"), "| --- | --- | --- | --- | --- | --- "
            "| ---: |"]
    kinds = {SEPARATIONS: t("store_kind_separations"),
             TRANSCRIPTIONS: t("store_kind_transcriptions"),
             PIECES: t("store_kind_pieces")}
    for entry in sorted(found, key=lambda e: (e.get("kind", ""),
                                             e.get("made", ""))):
        recipe = entry.get("recipe") or {}
        what = recipe.get("way") or recipe.get("step") or " ".join(
            str(part) for part in (recipe.get("model"),
                                   recipe.get("language")) if part)
        if recipe.get("demucs"):
            what += f" (Demucs {recipe['demucs']})"
        rows.append(
            f"| {kinds.get(entry.get('kind', ''), '-')} | "
            f"{(entry.get('describe') or {}).get('file', '-')} | {what} | "
            f"{entry.get('program_version', '-')} | "
            f"{entry.get('made', '-')} | {entry.get('computer', '-')} | "
            f"{int(entry.get('bytes', 0)) / 1e6:.1f} MB |")
    try:
        (base / INDEX_JSON).write_text(json.dumps(found, ensure_ascii=False,
                                                  indent=1, default=str),
                                       encoding="utf-8")
        (base / INDEX_MD).write_text("\n".join(rows) + "\n",
                                     encoding="utf-8")
    except OSError as exc:
        logger.warning(t("log_store_not_kept"), exc)


def free_mb(base: Path | None = None) -> float | None:
    base = base or root()
    if base is None:
        return None
    try:
        probe = base if base.exists() else base.parent
        return shutil.disk_usage(probe).free / 1e6
    except OSError:
        return None


def low_space(base: Path | None = None,
              limit_mb: float = LOW_SPACE_MB) -> float | None:
    """The free room in MB when it is below ``limit_mb``, else ``None``."""
    free = free_mb(base)
    return free if free is not None and free < limit_mb else None


def say_if_low(force: bool = False) -> str | None:
    """Say it (log, at most every ten minutes) when the store's disk is
    nearly full; the text, or ``None`` when there is room."""
    free = low_space()
    if free is None:
        return None
    text = t("store_low_space").format(free=f"{free:.0f}",
                                       limit=f"{LOW_SPACE_MB:.0f}",
                                       where=root())
    if force or time.monotonic() - _SAID["at"] >= _SAY_EVERY_S:
        _SAID["at"] = time.monotonic()
        logger.warning(t("log_store_low_space"), f"{free:.0f}", root())
    return text


#: v1.0.75: the store is tidied and its index written at most this often,
#: beside the work, never in the step that keeps something. On 21 October
#: every kept piece read all the store's ``meta.json`` over the network:
#: a 12 s slice took Whisper 20 s, and then 13 minutes went by.
INDEX_EVERY_S = 1800.0
_INDEX = {"dirty": False, "at": -1e18, "busy": False}
_INDEX_LOCK = threading.Lock()


def _after_adding() -> None:
    """Something was kept: tidy and write the index later (see
    :data:`INDEX_EVERY_S`)."""
    _INDEX["dirty"] = True
    index_if_due()
    say_if_low()


def tidy_and_index() -> None:
    try:
        tidy()
    except Exception:  # noqa: BLE001 - tidying never breaks keeping
        logger.debug(t("log_store_not_kept"), "tidy", exc_info=True)
    write_index()


def _alone() -> None:
    """v1.0.340 (27 December: twelve times in five minutes the window
    stood still while the index of the whole store was made beside it):
    :func:`tidy_and_index` in a process of its own; it finds the store
    through the environment, as every child does."""
    import sys

    from . import proc

    proc.run([sys.executable, "-m", "modules.result_store"], timeout=3600,
             cwd=str(Path(__file__).resolve().parents[1]))


def index_if_due(now: float | None = None, wait: bool = False,
                 force: bool = False) -> bool:
    """Tidy the store and write its index in a thread of its own when
    something was kept and the last time was :data:`INDEX_EVERY_S` ago
    (``force``: now). Returns whether it began."""
    now = time.monotonic() if now is None else now
    with _INDEX_LOCK:
        if _INDEX["busy"] or not (_INDEX["dirty"] or force):
            return False
        if not force and now - _INDEX["at"] < INDEX_EVERY_S:
            return False
        _INDEX.update(busy=True, dirty=False, at=now)

    def work() -> None:
        try:
            if wait:
                tidy_and_index()
            else:
                _alone()
        except Exception:  # noqa: BLE001
            logger.debug(t("log_store_not_kept"), "index", exc_info=True)
        finally:
            _INDEX["busy"] = False

    if wait:
        work()
    else:
        threading.Thread(target=work, name="store-index",
                         daemon=True).start()
    return True


# -- room: the least worth keeping goes (v1.0.60, B792) -------------------------------

def _used_at(entry: dict, base: Path) -> float:
    folder = base / entry["folder"]
    for name in (USED, META):
        try:
            return (folder / name).stat().st_mtime
        except OSError:
            continue
    return 0.0


def _what(entry: dict) -> tuple:
    recipe = entry.get("recipe") or {}
    return (entry.get("kind", ""), recipe.get("audio", ""),
            recipe.get("way") or recipe.get("step") or recipe.get("model")
            or "", recipe.get("language", ""))


def tidy(base: Path | None = None, share: float = FREE_SHARE,
         usage=shutil.disk_usage, now: float | None = None) -> int:
    """When less than ``share`` of the store's disk is free: remove what
    is least worth keeping until it is - first results a newer one of
    the same kind made of the same audio stands beside (an older version
    of a step), then what was used longest ago. Nothing used in the last
    :data:`KEEP_RECENT_S`. Returns how many went."""
    base = base or root()
    if base is None:
        return 0
    try:
        room = usage(base)
    except OSError:
        return 0
    if room.free >= share * room.total:
        return 0
    now = time.time() if now is None else now
    found = entries(base)
    newest: dict[tuple, str] = {}
    for entry in found:
        key = _what(entry)
        if str(entry.get("made", "")) > newest.get(key, ""):
            newest[key] = str(entry.get("made", ""))
    order = sorted(found, key=lambda entry: (
        0 if str(entry.get("made", "")) < newest[_what(entry)] else 1,
        _used_at(entry, base)))
    gone = 0
    freed = 0
    for entry in order:
        if now - _used_at(entry, base) < KEEP_RECENT_S:
            continue
        folder = base / entry["folder"]
        shutil.rmtree(folder, ignore_errors=True)
        if folder.exists():
            continue
        gone += 1
        freed += int(entry.get("bytes", 0))
        try:
            room = usage(base)
        except OSError:
            break
        if room.free >= share * room.total:
            break
    if gone:
        logger.warning(t("log_store_tidied"), gone,
                       f"{freed / 1e6:.0f}")
    return gone


# -- what waits beside the work queue goes on (v1.0.60, B792) -----------------------

def flush_pending(sources=None) -> int:
    """Move what waits in the pending folder (and ``sources``: an old
    store beside the data) into the store, when the store is there.
    Returns how many results moved."""
    from .filesystem import settle_folder

    base = root()
    if base is None or not reachable(base):
        return 0
    moved = 0
    for source in [pending_root()] + list(sources or ()):
        if source is None or Path(source) == base:
            continue
        source = Path(source)
        for kind in KINDS:
            try:
                metas = sorted((source / kind).glob(f"*/*/{META}"))
            except OSError:
                continue
            for meta in metas:
                folder = meta.parent
                target = base / folder.relative_to(source)
                try:
                    if not (target / META).is_file():
                        spare = target.with_name(
                            target.name + f".{os.getpid()}.tmp")
                        shutil.rmtree(spare, ignore_errors=True)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copytree(folder, spare)
                        if not settle_folder(spare, target, META):
                            continue
                    shutil.rmtree(folder, ignore_errors=True)
                    moved += 1
                except OSError as exc:
                    logger.warning(t("log_store_not_kept"), exc)
                    return moved
    if moved:
        logger.info(t("log_store_flushed"), moved, base)
        _INDEX["dirty"] = True              # v1.0.340: with its next turn
    return moved


_KEEPER: dict = {}


def start_keeper(queue, legacy: Path | None = None,
                 every_s: float = 300.0) -> None:
    """B792: in the program, every few minutes: what waits goes on to the
    store, and a helper that cannot reach the store is named in the log
    (once, until it can again)."""
    if _KEEPER.get("thread") is not None:
        return
    away: set[str] = set()

    def keep() -> None:
        while True:
            try:
                flush_pending([legacy] if legacy else None)
                index_if_due()                  # v1.0.75
                for status in queue.active_workers():
                    name = str(status.get("worker", ""))
                    if status.get("store") is False and name not in away:
                        away.add(name)
                        # v1.0.192 (1 December: BarWin10 was named with
                        # the program's store; it had lost the laptop):
                        # the place the helper itself looked
                        logger.warning(t("log_store_away_worker"), name,
                                       status.get("store_at") or root())
                    elif status.get("store") and name in away:
                        away.discard(name)
            except Exception:  # noqa: BLE001 - keeping, never failing
                logger.debug(t("log_store_not_kept"), "keeper",
                             exc_info=True)
            time.sleep(every_s)

    thread = threading.Thread(target=keep, name="store-keeper",
                              daemon=True)
    _KEEPER["thread"] = thread
    thread.start()


if __name__ == "__main__":
    tidy_and_index()
