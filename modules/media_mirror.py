"""v1.0.157: the karaoke media copied to the extra storage (the NAS).

The owner (23 November): "testen voornamelijk via de extra opslag ...
kopie van alle cdg, karafun en andere video's (ook meteen als backup, dus
nieuwe synchroniseren). Helper op het netwerk zouden via ip toegang tot de
opslag moeten hebben."

* **The copy.** The folder of the karaoke videos (with the CDs, KaraFun
  and what was read of them) and the KaraFun videos that were put aside
  go to ``kt_media`` on the storage (``\\\\10.0.0.242\\g\\kt_media``: the
  ``home`` of ``config/relay.json``, or ``target`` in
  ``config/media_mirror.json``). New and changed files are copied, nothing
  is ever removed there: it is a backup too. It runs in a process of its
  own (``python -m modules.media_mirror <root>``), at a low priority, when
  the program starts and every :data:`EVERY_S`, and says in the log what
  it copied.
* **The rounds.** A round that reads a disc or a video carries where its
  copy on the storage is (:meth:`Mirror.tag`); a helper on the network
  reads it from there (wired, beside the laptop on wifi) when it has the
  same size and time, else from the work folder as before
  (:func:`modules.local_copy.fetched`). Helpers over the web keep the
  relay.

v1.0.177 (the owner, 27 November: the laptop's disk 98 % full - "Bouw
alles in ... Laat lopen de volgende keer dat het programma start. Als dan
de opslag niet bereikbaar is, volgende keer ... weer proberen"): **the
move** (:func:`move`, ``config/storage_move.json``, ``"enabled": true``).
After a copy, a group whose every file is on the storage as it is here
is *switched*: the program reads and writes it there from then on
(:func:`switched`) - the media (``karaokevideo`` with KaraFun and the
CDs, ``karaokecd_read``, ``karafun_read``: they hang together) and the
small copies of the videos (``video_clips``). Then every file here that
is there the same is removed here; what is not there yet waits for the
next copy. An unreachable storage is tried again at the next copy (at
every start and every hour), until done or ``"enabled": false``.
**The login** (:func:`login`): ``config/storage_login.json`` (user and
password, from the settings) is given to Windows for the storage when it
does not answer; the program puts it in its work folder for the helpers
of the share (never on the web site, never in a log).
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path, PureWindowsPath

from .translations import t

logger = logging.getLogger("modules.media_mirror")

CONFIG = "media_mirror.json"
RELAY_CONFIG = "relay.json"
FOLDER = "kt_media"
#: The copy runs again this long after the last one ended.
EVERY_S = 3600.0
#: Files never copied.
SKIP_NAMES = {"thumbs.db", "desktop.ini"}
SKIP_SUFFIXES = (".part", ".tmp")
#: A file's time may differ this much (file systems round it).
SAME_TIME_S = 2.0


def target_of(config_dir: Path) -> str | None:
    """Where the copy goes, as the program writes it (``None``: no
    storage configured)."""
    config_dir = Path(config_dir)
    try:
        own = json.loads((config_dir / CONFIG).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        own = None
    if isinstance(own, dict):
        if own.get("enabled") is False:
            return None
        if own.get("target"):
            return str(own["target"])
    try:
        relay = json.loads((config_dir / RELAY_CONFIG).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return None
    home = relay.get("home") if isinstance(relay, dict) else None
    return str(PureWindowsPath(str(home), FOLDER)) if home else None


#: v1.0.158: the small copies of the videos the rounds of K.1 and E.3
#: read (``kt_data/video/clips``), on the storage under this name.
CLIPS = "video_clips"


#: v1.0.177: the folders of what was read, beside the videos folder.
READ_FOLDERS = ("karaokecd_read", "karafun_read")


def sources_of(videos_folder: Path, clips: Path | None = None
               ) -> dict[str, Path]:
    """``{name on the storage: folder here}``."""
    videos_folder = Path(videos_folder)
    out = {videos_folder.name or "karaokevideo": videos_folder}
    # v1.0.177: and what was read
    for name in READ_FOLDERS:
        if (videos_folder.parent / name).is_dir():
            out[name] = videos_folder.parent / name
    aside = videos_folder.parent / "_to_delete" / "karafun_read_videos"
    if aside.is_dir():
        out["karafun_read_videos"] = aside
    if clips is not None:
        out[CLIPS] = Path(clips)
    return out


def clips_of(context) -> Path:
    from . import video_trial, work_queue

    return Path(os.path.normpath(
        video_trial.data_dir(work_queue.queue_for(context)) / "clips"))


def _join(target: str, *parts: str) -> str:
    if target.startswith("\\\\") or ":" in target[:3]:
        return str(PureWindowsPath(target, *parts))
    return str(Path(target, *parts))


class Mirror:
    """Where a file here has its copy on the storage."""

    def __init__(self, target: str | None, sources: dict[str, Path]):
        self.target = target
        self.sources = {name: Path(folder) for name, folder in
                        sources.items()}

    @classmethod
    def for_context(cls, context) -> "Mirror":
        from . import video_trial

        return cls(target_of(context.paths.config_dir),
                   sources_of(video_trial.local_videos_folder(context),
                              clips_of(context)))

    def tag_relative(self, payload: dict, key: str, queue_root: Path
                     ) -> dict:
        """:meth:`tag` for a file named relative to the work folder
        (``../kt_data/video/clips/...``)."""
        return self.tag(payload, key, Path(os.path.normpath(
            Path(queue_root) / str(payload[key]))))

    def path_of(self, path: Path) -> str | None:
        if not self.target:
            return None
        # v1.0.169: a file that lies on the storage already (the CD
        # collection) is read there
        if str(path).lower().startswith(str(self.target).lower()):
            return str(path)
        path = Path(path)
        for name, folder in self.sources.items():
            try:
                rest = path.relative_to(folder)
            except ValueError:
                continue
            return _join(self.target, name, *rest.parts)
        return None

    def tag(self, payload: dict, key: str, source: Path) -> dict:
        """``payload`` with where the copy of ``source`` (whose copy in
        the work folder is ``payload[key]``) is on the storage."""
        where = self.path_of(source)
        if where is None:
            return payload
        try:
            stat = Path(source).stat()
        except OSError:
            return payload
        if str(where).lower() == str(source).lower():
            return payload           # it lies there already (v1.0.177)
        mirror = dict(payload.get("mirror") or {})
        mirror[str(payload[key])] = {"path": where, "size": stat.st_size,
                                     "mtime": round(stat.st_mtime, 1)}
        payload["mirror"] = mirror
        return payload


# ----------------------------------------------------------------- the copy

def _skip(name: str) -> bool:
    lower = name.lower()
    return lower in SKIP_NAMES or lower.endswith(SKIP_SUFFIXES)


def same(source_stat, target: Path) -> bool:
    try:
        there = target.stat()
    except OSError:
        return False
    return there.st_size == source_stat.st_size and \
        abs(there.st_mtime - source_stat.st_mtime) <= SAME_TIME_S


def sync(sources: dict[str, Path], target: str, cancelled=lambda: False,
         say=None, look=None) -> dict:
    """Copy what is new or changed; never remove. Returns the counts."""
    counts = {"files": 0, "copied": 0, "bytes": 0, "failed": 0}
    began = time.monotonic()
    for name, folder in sources.items():
        folder = Path(folder)
        if not folder.is_dir():
            continue
        for here, dirs, files in os.walk(folder):
            dirs.sort()
            if cancelled():
                return counts
            rest = Path(here).relative_to(folder)
            for file_name in sorted(files):
                if _skip(file_name):
                    continue
                source = Path(here) / file_name
                counts["files"] += 1
                if look is not None and counts["files"] % 500 == 0:
                    look(counts)
                goal = Path(_join(target, name, *rest.parts, file_name))
                try:
                    stat = source.stat()
                    if same(stat, goal):
                        continue
                    goal.parent.mkdir(parents=True, exist_ok=True)
                    part = goal.with_name(goal.name + ".part")
                    shutil.copy2(source, part)
                    os.replace(part, goal)
                except OSError as exc:
                    counts["failed"] += 1
                    if counts["failed"] <= 20:
                        logger.warning(t("log_mirror_failed"), source, exc)
                    continue
                counts["copied"] += 1
                counts["bytes"] += stat.st_size
                if say is not None and counts["copied"] % 100 == 0:
                    say(counts)
    counts["seconds"] = round(time.monotonic() - began, 1)
    return counts


def _low_priority() -> None:
    if sys.platform.startswith("win"):
        try:
            import ctypes

            below_normal = 0x00004000
            handle = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.kernel32.SetPriorityClass(handle, below_normal)
        except Exception:  # noqa: BLE001 - a nicety
            pass
    else:
        try:
            os.nice(10)
        except OSError:
            pass


def main(argv=None) -> int:
    from . import filesystem, translations
    from . import logger as log_setup

    args = list(sys.argv[1:] if argv is None else argv)
    root = Path(args[0])
    paths = filesystem.ProjectPaths(root=root)
    from . import config as config_module

    try:
        config = config_module.load_config(paths.config_file)
        translations.set_language(config.interface.language)
    except config_module.ConfigError:
        pass
    log_setup.setup_logging(Path(paths.logs_dir))
    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.FileHandler):
            handler.setFormatter(logging.Formatter(
                "%(asctime)s | %(levelname)-8s | [mirror] %(name)s | "
                "%(message)s"))
    _low_priority()
    target = target_of(paths.config_dir)
    if not target:
        logger.info(t("log_mirror_none"))
        return 0
    from . import test_child

    sources = Mirror.for_context(
        test_child._build_context({"root": str(root)})).sources
    logger.info(t("log_mirror_begins"), target,
                ", ".join(str(folder) for folder in sources.values()))
    login(paths.config_dir, target)
    try:
        Path(target).mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        logger.warning(t("log_mirror_unreachable"), target, exc)
        if move_state(paths.config_dir).get("enabled"):
            logger.info(t("log_move_later"))
        return 2

    def say(counts: dict) -> None:
        logger.info(t("log_mirror_progress"), counts["copied"],
                    counts["bytes"] / 1e9, counts["files"])
        look(counts)

    # v1.0.182 (the owner: such actions get a number and show how far
    # they are in the window): M.1, through a small file the program reads
    progress_file = Path(paths.logs_dir) / PROGRESS
    known = int(move_state(paths.config_dir).get("files") or 0)

    def look(counts: dict) -> None:
        write_progress(progress_file, "copy", counts["files"], known,
                       copied=counts["copied"], gb=counts["bytes"] / 1e9)

    write_progress(progress_file, "copy", 0, known)
    counts = sync(sources, target, say=say, look=look)
    logger.info(t("log_mirror_done"), counts["files"], counts["copied"],
                counts["bytes"] / 1e9, counts["failed"],
                counts.get("seconds", 0))
    _remember_files(paths.config_dir, counts["files"])
    # v1.0.177: and what is there the same goes here
    try:
        move(sources, target, paths.config_dir,
             tell=lambda phase, done: write_progress(
                 progress_file, phase, done, counts["files"]))
    except Exception:  # noqa: BLE001 - the next copy tries again
        logger.exception(t("log_storage_move_failed"))
    write_progress(progress_file, "done", counts["files"], counts["files"],
                   copied=counts["copied"], gb=counts["bytes"] / 1e9)
    logging.shutdown()
    return 0


# -------------------------------------------------------- in the program

_STARTED = {"process": None, "ended": 0.0}


def start(root: Path) -> None:
    """Keep the copy going from the program: now, and every
    :data:`EVERY_S` after the last one ended (never two at once)."""
    from . import proc

    from . import filesystem

    logs_dir = filesystem.ProjectPaths(root=Path(root)).logs_dir

    def keep() -> None:
        while True:
            # v1.0.182: M.1 on the board
            try:
                show_progress(logs_dir)
            except Exception:  # noqa: BLE001 - a look, never the copy
                pass
            process = _STARTED["process"]
            if process is not None and process.poll() is None:
                time.sleep(20)
                continue
            if process is not None:
                _STARTED["process"] = None
                _STARTED["ended"] = time.monotonic()
            if _STARTED["ended"] and \
                    time.monotonic() - _STARTED["ended"] < EVERY_S:
                time.sleep(60)
                continue
            try:
                _STARTED["process"] = subprocess.Popen(
                    [sys.executable, "-m", "modules.media_mirror",
                     str(root), "--media-mirror"],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    cwd=str(Path(__file__).resolve().parents[1]),
                    env=proc.child_env(None), **proc.no_window_kwargs())
            except OSError as exc:
                logger.warning(t("log_mirror_start_failed"), exc)
                _STARTED["ended"] = time.monotonic()
            time.sleep(60)

    import atexit

    atexit.register(stop)
    threading.Thread(target=keep, daemon=True, name="media-mirror").start()


def stop() -> None:
    """The program closes: the copy goes too (it goes on where it was at
    the next start)."""
    process = _STARTED["process"]
    if process is not None and process.poll() is None:
        try:
            process.terminate()
        except OSError:
            pass



# -------------------------------------------------- v1.0.177: the move

MOVE = "storage_move.json"
LOGIN = "storage_login.json"
#: The groups that move together, by their names on the storage.
GROUPS = {"media": ("karaokevideo",) + READ_FOLDERS, "clips": (CLIPS,)}


def program_config() -> Path:
    return Path(__file__).resolve().parents[1] / "config"


def move_state(config_dir: Path | None = None) -> dict:
    try:
        found = json.loads((Path(config_dir or program_config()) / MOVE)
                           .read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _save_move(config_dir: Path, state: dict) -> None:
    path = Path(config_dir) / MOVE
    try:
        part = path.with_name(path.name + ".part")
        part.write_text(json.dumps(state, indent=1), encoding="utf-8")
        part.replace(path)
    except OSError as exc:
        logger.warning(t("log_move_failed_state"), exc)


def switched(name: str, config_dir: Path | None = None) -> str | None:
    """Where ``name`` (``karaokevideo``, ``karafun_read``, ...,
    ``video_clips``) is read and written now when its group moved to the
    storage; ``None`` when it is here."""
    config_dir = Path(config_dir or program_config())
    state = move_state(config_dir)
    group = next((key for key, names in GROUPS.items() if name in names),
                 None)
    if group is None or not (state.get("switched") or {}).get(group):
        return None
    target = target_of(config_dir)
    return _join(target, name) if target else None


def _files(folder: Path):
    for here, dirs, files in os.walk(folder):
        dirs.sort()
        for file_name in sorted(files):
            if not _skip(file_name):
                yield Path(here) / file_name


def move(sources: dict[str, Path], target: str, config_dir: Path,
         cancelled=lambda: False, tell=lambda phase, done: None) -> dict:
    """Switch each group whose files are all on the storage, then remove
    here what is there the same. Returns ``{group: freed bytes}``."""
    state = move_state(config_dir)
    if not state.get("enabled"):
        return {}
    state.setdefault("switched", {})
    state.setdefault("done", {})
    freed: dict[str, int] = {}
    for group, names in GROUPS.items():
        folders = {name: Path(sources[name]) for name in names
                   if name in sources and Path(sources[name]).is_dir()}
        if not folders or cancelled():
            continue
        if not state["switched"].get(group):
            waiting = 0
            looked = 0
            for name, folder in folders.items():
                for source in _files(folder):
                    looked += 1
                    if looked % 500 == 0:
                        tell(f"check {group}", looked)
                    rest = source.relative_to(folder).parts
                    try:
                        if not same(source.stat(),
                                    Path(_join(target, name, *rest))):
                            waiting += 1
                    except OSError:
                        waiting += 1
            if waiting:
                logger.info(t("log_move_waiting"), group, waiting)
                continue
            state["switched"][group] = time.strftime("%Y-%m-%d %H:%M")
            _save_move(config_dir, state)
            logger.info(t("log_move_switched"), group, target)
        gone, left, cleared = 0, 0, 0
        for name, folder in folders.items():
            for source in _files(folder):
                if cancelled():
                    break
                cleared += 1
                if cleared % 500 == 0:
                    tell(f"clear {group}", cleared)
                rest = source.relative_to(folder).parts
                try:
                    stat = source.stat()
                    if not same(stat, Path(_join(target, name, *rest))):
                        left += 1
                        continue
                    source.unlink()
                    gone += stat.st_size
                except OSError:
                    left += 1
            for here, dirs, files in sorted(os.walk(folder), reverse=True):
                if Path(here) != folder and not dirs and not files:
                    try:
                        os.rmdir(here)
                    except OSError:
                        pass
        freed[group] = gone
        logger.info(t("log_move_freed"), group, gone / 1e9, left)
        if not left and not cancelled():
            state["done"][group] = time.strftime("%Y-%m-%d %H:%M")
        state["freed_gb"] = round(float(state.get("freed_gb") or 0) +
                                  gone / 1e9, 1)
        _save_move(config_dir, state)
    return freed


def login_of(folder: Path) -> dict:
    try:
        found = json.loads((Path(folder) / LOGIN).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) and found.get("user") else {}


def share_of(target: str) -> str:
    """``\\\\server\\share`` of a path on the storage."""
    parts = [part for part in str(target).replace("/", "\\").split("\\")
             if part]
    return "\\\\" + "\\".join(parts[:2]) if len(parts) >= 2 else ""


def login(folder: Path, target: str | None, run=None) -> bool:
    """Give Windows the user and password of ``folder/storage_login.json``
    for the storage when it does not answer. Never logs the password."""
    found = login_of(folder)
    if not found or not sys.platform.startswith("win"):
        return False
    share = share_of(target) if target else str(found.get("share") or "")
    if not share or _answers(share):
        return False
    from . import proc

    run = run or (lambda args: subprocess.run(
        args, capture_output=True, text=True, errors="replace", timeout=60,
        **proc.no_window_kwargs()))
    try:
        result = run(["net", "use", share, str(found.get("password") or ""),
                      f"/user:{found['user']}", "/persistent:yes"])
    except (OSError, subprocess.SubprocessError):
        logger.warning(t("log_storage_login_failed"), share)
        return False
    good = getattr(result, "returncode", 1) == 0
    (logger.info if good else logger.warning)(
        t("log_storage_login") if good else t("log_storage_login_failed"),
        share)
    return good


def _answers(path: str, wait_s: float = 8.0) -> bool:
    found = []

    def look() -> None:
        try:
            found.append(Path(path).exists())
        except OSError:
            found.append(False)

    thread = threading.Thread(target=look, daemon=True)
    thread.start()
    thread.join(wait_s)
    return bool(found and found[0])


def publish_login(config_dir: Path, queue_root: Path) -> None:
    """The login for the helpers of the share, in the work folder (the
    relay never sends this file)."""
    found = login_of(config_dir)
    path = Path(queue_root) / LOGIN
    try:
        if found:
            found["share"] = share_of(target_of(config_dir) or "")
            path.write_text(json.dumps(found), encoding="utf-8")
        elif path.exists():
            path.unlink()
    except OSError:
        pass




# ------------------------------------------- v1.0.182: M.1 in the window

PROGRESS = "storage_progress.json"
BOARD_CODE = "M.1"


def write_progress(path: Path, phase: str, done: int, total: int,
                   **more) -> None:
    try:
        part = Path(path).with_name(Path(path).name + ".part")
        part.write_text(json.dumps(dict(
            more, phase=phase, done=int(done), total=int(total),
            at=time.time())), encoding="utf-8")
        part.replace(path)
    except OSError:
        pass


def _remember_files(config_dir: Path, files: int) -> None:
    """How many files the copy looks at, for the bar next time."""
    state = move_state(config_dir)
    if state:
        state["files"] = int(files)
        _save_move(config_dir, state)


#: A progress older than this is of a copy that is no more.
PROGRESS_FRESH_S = 900.0


def show_progress(logs_dir: Path, now: float | None = None) -> None:
    """The copy on the board of the window (M.1)."""
    from . import test_board

    now = time.time() if now is None else now
    try:
        found = json.loads((Path(logs_dir) / PROGRESS).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return
    if not isinstance(found, dict):
        return
    phase = str(found.get("phase") or "")
    if phase == "done" or now - float(found.get("at") or 0) > \
            PROGRESS_FRESH_S:
        if test_board.is_running(BOARD_CODE):
            test_board.done(BOARD_CODE)
        return
    words = phase.split(" ", 1)
    names = {"copy": t("m1_copy"), "check": t("m1_check"),
             "clear": t("m1_clear")}
    text = names.get(words[0], words[0]) + (
        f" {words[1]}" if len(words) > 1 else "")
    if found.get("copied"):
        text += " " + t("m1_copied").format(
            copied=found["copied"], gb=float(found.get("gb") or 0))
    test_board.running(BOARD_CODE, done=int(found.get("done") or 0),
                       total=int(found.get("total") or 0) or None,
                       phase=text)


# v1.0.180 (28 November: under 1.0.177-1.0.179 the copy stopped at once,
# every hour, with nothing in the log - this ran before :func:`login` was
# defined): the last lines of the module
if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException:  # noqa: BLE001 - said, then gone
        logger.exception(t("log_mirror_crashed"))
        logging.shutdown()
        sys.exit(3)
