"""New karaoke CDs (v1.0.79: and KaraFun videos) read by themselves
(v1.0.78).

v1.0.105 (the owner: new files only come when Claude has taken them out of
``new``): no hourly look any more, no setting. The program looks once two
minutes after it starts, and when ``new_files.flag`` appears in its config
folder (written after new discs or videos were put in place; the program
removes it and looks once). A look reads the folders in a thread of its own
(the storage can be slow). When ``karaokecd`` or the KaraFun videos hold
something never read, C.3 (K.1) is put first in line: at once when nothing
runs, else ahead of the tests that still wait (:func:`ask`, taken by the
panel's run). C.3 reads only those discs; what it reads completely goes to
``karaokecd_read`` (:mod:`modules.cdg_done`).
"""
from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

FLAG = "new_files.flag"
CODE = "C.3"
#: The tests that go first when something new came (v1.0.79: K.1 too).
FIRST_CODES = ("C.3", "K.1")
FIRST_MS = 120_000
FLAG_LOOK_MS = 300_000       # is the flag there? (a local file)
#: v1.0.149: asked tests left over while nothing runs - looked at this often
LEFTOVER_LOOK_MS = 60_000
#: v1.0.149: the reviewers' answers taken this often (first after the
#: start), never beside the passes that write the same readings
SETTLE_LOOK_MS = 30 * 60_000
SETTLE_FIRST_MS = 180_000
SETTLE_NOT_BESIDE = ("C.9",)
#: v1.0.260 (the owner, 9 December: the answers of C.16 lay unused while
#: C.3 ran for days; after every round of C.16, or at the next start when
#: the program closed meanwhile): a round of C.16 leaves this in
#: ``config``; the answers are taken soon after, and the note goes.
SETTLE_DUE = "settle_due.json"
SETTLE_DUE_LOOK_MS = 60_000

def settle_due_path(context) -> Path:
    return Path(context.paths.config_dir) / SETTLE_DUE


def ask_settle(config_dir: Path, by: str) -> None:
    """v1.0.260: the answers are to be taken (after a round of ``by``)."""
    import json
    import time

    try:
        (Path(config_dir) / SETTLE_DUE).write_text(json.dumps(
            {"by": by, "at": time.time()}), encoding="utf-8")
    except OSError:
        pass


def scan_on_storage(context, videos_folder: Path) -> dict:
    """v1.0.319: ``{"cd": names, "video": names}`` of the answers waiting,
    as the computer of the storage found them (``{}``: none did - then
    they are looked up here)."""
    from . import storage_host

    try:
        got = storage_host.ask(
            context, "settle_scan",
            {"tools_folder": str(Path(videos_folder).parent)},
            lambda: False, SCAN_CODE, wait_taken_s=SCAN_WAIT_S,
            busy_wait_s=SCAN_WAIT_S, keep_free=False)
    except Exception:  # noqa: BLE001 - then here
        logger.debug(t("log_settle_failed"), exc_info=True)
        return {}
    finally:
        try:
            from . import test_board

            test_board.done(SCAN_CODE)
        except Exception:  # noqa: BLE001 - the board is a help
            pass
    if not isinstance(got, dict):
        return {}
    found = got.get("result") if isinstance(got.get("result"), dict) \
        else got
    out = {kind: list(found[kind]) for kind in ("cd", "video")
           if isinstance(found.get(kind), list)}
    if found.get("by_rules"):
        out["by_rules"] = int(found["by_rules"])
    return out


#: v1.0.319: the computer of the storage has this long to take the look.
#: v1.0.326: half an hour (was ten minutes: five of eight times the
#: program then read it all over the network itself).
SCAN_WAIT_S = 1800.0
#: v1.0.319: the look's own code (not C.3's - its board stays its own).
SCAN_CODE = "M.18"


def in_rounds(queue) -> set[str]:
    """v1.0.260: the names (as the rounds' labels begin) of the discs in a
    round that waits or is worked on - a pass of C.3 or C.11 has them."""
    import json

    out = set()
    for folder in (queue.jobs, queue.claimed):
        try:
            paths = list(Path(folder).glob("*.json"))
        except OSError:
            continue
        for path in paths:
            try:
                job = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if not isinstance(job, dict) or not str(
                    job.get("class") or "").startswith("cdg:"):
                continue
            label = str(job.get("label") or "").strip()
            parts = label.split(" ", 2)
            if len(parts) == 3 and parts[0].startswith("#"):
                label = parts[2]          # "#246 C.11 <disc>"
            if label:
                out.add(label.lower())
                # "C.11 <disc>": the code in front, or a disc's own name
                if " " in label:
                    out.add(label.split(" ", 1)[1].lower())
    return out


_ASKED: list[str] = []
_FIRST: set[str] = set()
_TRIED: set[str] = set()
#: v1.0.326 (24 December: after every start the one disc that cannot be
#: read counted as new, and C.3 did its 47 open discs again): what was
#: asked for, kept for a while.
TRIED_FILE = Path(__file__).resolve().parents[1] / "config" / \
    "cdg_watch_tried.json"
TRIED_KEEP_S = 14 * 86400.0


def _tried_before() -> dict:
    try:
        found = json.loads(TRIED_FILE.read_text(encoding="utf-8"))
        return {str(name): float(at) for name, at in found.items()
                if time.time() - float(at) < TRIED_KEEP_S}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def _tried(names: set) -> bool:
    """Was everything of ``names`` asked for before? Written down."""
    before = _tried_before()
    if names <= (_TRIED | set(before)):
        return True
    _TRIED.update(names)
    now = time.time()
    before.update({name: before.get(name, now) for name in names})
    try:
        TRIED_FILE.write_text(json.dumps(before, indent=1,
                                         ensure_ascii=False),
                              encoding="utf-8")
    except OSError:
        pass
    return False
_LOCK = threading.Lock()


def new_discs(discs_folder: Path) -> list[Path]:
    """The discs of the folder that were never read."""
    from . import cdg_text, cdg_truth

    discs = list(cdg_truth.cd_files(Path(discs_folder).parent))
    # v1.0.100: a renamed disc keeps its reading
    try:
        moved = cdg_text.adopt_renamed(discs_folder, discs)
        if moved:
            logger.info(t("log_cdg_renamed_kept"), moved)
    except OSError:
        pass
    kept = cdg_text.kept_stems(discs_folder)     # v1.0.219: the register
    return [disc for disc in discs if Path(disc).stem not in kept]


def ask(code: str = CODE, first: bool = True) -> None:
    """Put a test in line of the run that goes on: first (it begins
    beside what runs), or (v1.0.82) after the tests that wait."""
    with _LOCK:
        if code not in _ASKED:
            _ASKED.append(code)
        if first:
            _FIRST.add(code)
        else:
            _FIRST.discard(code)


def has_asked() -> bool:
    """v1.0.296: is a test waiting to be put in line?"""
    with _LOCK:
        return bool(_ASKED)


def take_asked() -> list[str]:
    with _LOCK:
        out = list(_ASKED)
        _ASKED.clear()
    return out


def is_first(code: str) -> bool:
    """v1.0.82: was this test asked to go first (C.3 for new discs, or
    a start file that says ``"first": true``)?"""
    with _LOCK:
        return code in _FIRST or code in FIRST_CODES


def asked_first(code: str) -> bool:
    """v1.0.203: asked to go first now (not only by kind, as C.3 and
    K.1 always are)."""
    with _LOCK:
        return code in _FIRST


def done_first(code: str) -> None:
    with _LOCK:
        _FIRST.discard(code)


def scan(context) -> dict:
    """The folder work of a look, with no window and no state: the names of
    the discs never read and of the new KaraFun videos. It may be slow
    (the folders lie on the storage); v1.0.105: never on the window's
    thread - on 2 November the window stood still for twenty minutes in
    ``rglob`` of an unreachable storage."""
    from . import cdg_truth, video_check, video_makers, video_trial
    from . import work_queue

    folder = video_trial.videos_folder(context)
    # v1.0.217: the library in step first (new files put there outside
    # the program); the lists below come from it - no scan of the folders
    from . import library

    try:
        library.sync(context)
    except Exception:  # noqa: BLE001 - then the library as it is
        logger.exception(t("log_library_failed"), "-")
    discs = new_discs(Path(folder) / cdg_truth.CD_FOLDER)
    try:
        makers = video_makers.load(work_queue.queue_for(context))
    except Exception:  # noqa: BLE001 - the makers are a help
        makers = {}
    videos = video_check.new_videos(folder, makers)
    return {"discs": [disc.name for disc in discs],
            "videos": [str(video) for video in videos],
            # v1.0.183: when the newest came, to see whether a run that
            # goes on took it already
            "newest": {CODE: _newest(discs),
                       video_check.CODE: _newest(videos)}}


def _newest(paths) -> float:
    found = 0.0
    for path in paths:
        try:
            info = Path(path).stat()
        except OSError:
            continue
        found = max(found, info.st_mtime, info.st_ctime)
    return found


#: v1.0.183: per test, when the newest file it was asked for came.
_NEWEST: dict[str, float] = {}


def newest(code: str) -> float:
    with _LOCK:
        return _NEWEST.get(code, 0.0)


def decide(found: dict) -> tuple[list[str], int]:
    """From a :func:`scan`: the tests to ask for and how many new things
    there are. What cannot be read stays new, but is not asked again and
    again."""
    from . import video_check

    wanted, count = [], 0
    with _LOCK:
        for code, moment in (found.get("newest") or {}).items():
            if moment:
                _NEWEST[code] = max(_NEWEST.get(code, 0.0), float(moment))
    names = set(found.get("discs") or ())
    if names and not _tried(names):
        wanted.append(CODE)
        count += len(names)
    names = set(found.get("videos") or ())
    if names and not _tried(names):
        wanted.append(video_check.CODE)
        count += len(names)
    return wanted, count


def act(window, wanted: list[str], count: int) -> int:
    """The tests asked for, or started when nothing runs (the window's
    thread)."""
    if not wanted:
        return 0
    if window.tests_busy():
        for code in wanted:
            ask(code)
        # v1.0.127: the tests asked (10 November: the KaraFun download's
        # K.3 was logged as "new karaoke CDs ... C.3")
        logger.info(t("log_cdg_watch_asked"), count, ", ".join(wanted))
    else:
        window.start_tests_by_code(wanted)
        logger.info(t("log_cdg_watch_started"), count, ", ".join(wanted))
    return count


def start(window) -> None:
    from PySide6.QtCore import QTimer

    box: dict = {"thread": None, "found": None}

    def work() -> None:
        # v1.0.105: the folders are read beside the window
        try:
            box["found"] = scan(window._context)
        except Exception:  # noqa: BLE001 - a look, never the window
            logger.exception(t("log_cdg_watch_failed"))
            box["found"] = {}

    def collect() -> None:
        """The window's thread, every few seconds: take what the scan
        found."""
        thread = box["thread"]
        if thread is None or thread.is_alive():
            return
        box["thread"] = None
        found, box["found"] = box["found"], None
        if found:
            try:
                wanted, count = decide(found)
                act(window, wanted, count)
            except Exception:  # noqa: BLE001 - a look, never the window
                logger.exception(t("log_cdg_watch_failed"))
        poller.stop()

    def tick() -> None:
        if box["thread"] is not None:           # still looking: not twice
            return
        box["thread"] = threading.Thread(target=work, daemon=True,
                                         name="cdg_watch_scan")
        box["thread"].start()
        poller.start()

    def flag_look() -> None:
        """A flag in the config folder asks for one look (a local file)."""
        flag = Path(window._context.paths.config_dir) / FLAG
        if not flag.exists():
            return
        try:
            flag.unlink()
        except OSError:
            return
        tick()

    def leftover() -> None:
        """v1.0.149 (16 November: K.3 for 14 new videos was asked while
        E.2 hung, and never began): what was asked while a run ended, and
        nothing runs now - it begins."""
        if window.tests_busy():
            return
        asked = take_asked()
        if asked:
            started = window.start_tests_by_code(asked)
            logger.info(t("log_cdg_watch_leftover"),
                        ", ".join(started) or "-")

    settling: dict = {"thread": None}

    def settle_work() -> None:
        from . import cdg_survey, cdg_truth, test_board, video_trial

        due = settle_due_path(window._context)
        was_due = due.exists()
        try:
            from . import work_queue

            folder = video_trial.videos_folder(window._context)
            # v1.0.260: beside C.3 too - the discs its rounds hold now are
            # left for it
            busy = in_rounds(work_queue.queue_for(window._context))
            # v1.0.317: the discs of the CD collection too
            from . import cd_collection

            try:
                collection = cd_collection.folder_of(window._context)
            except Exception:  # noqa: BLE001 - then the library says it
                collection = None

            def say(done: int, total: int, so_far: dict) -> None:
                logger.info(t("log_settle_progress"), done, total,
                            so_far["discs"], so_far["words"],
                            so_far["no_disc"])

            # v1.0.319 (the owner: on Pav, no traffic on the network):
            # the answers waiting are looked up by the computer of the
            # storage; without one, here
            scanned = scan_on_storage(window._context, Path(folder))
            if scanned.get("by_rules"):
                logger.info(t("log_settle_rules"), scanned["by_rules"])
            found = cdg_survey.settle_answers(
                Path(folder) / cdg_truth.CD_FOLDER,
                lambda: any(test_board.is_running(code)
                            for code in SETTLE_NOT_BESIDE), skip=busy,
                elsewhere=[collection] if collection else [], say=say,
                waiting=scanned.get("cd"))
        except Exception:  # noqa: BLE001 - a help, never the window
            logger.exception(t("log_settle_failed"))
            return
        if found.get("storage_gone"):
            logger.warning(t("log_settle_gone"), found["storage_gone"])
        elif was_due:
            try:
                due.unlink()
            except OSError:
                pass
        if found.get("discs") or found.get("unreadable") or \
                found.get("no_disc") or was_due:
            logger.info(t("log_settle_done"), found["discs"],
                        found["words"], found["complete"], found["moved"],
                        found["unreadable"], found["no_disc"])
        if found.get("complete_collection"):
            logger.info(t("log_settle_collection"),
                        found["complete_collection"])
        if found.get("by_sites"):
            logger.info(t("log_settle_sites"), found["by_sites"])
        try:
            from . import leading_lyrics, site_pace

            read = leading_lyrics.settle_read(
                Path(folder) / cdg_truth.CD_FOLDER,
                lambda: any(test_board.is_running(code)
                            for code in SETTLE_NOT_BESIDE))
            if read["discs"]:
                logger.info(t("log_settle_read"), read["discs"],
                            read["words"])
            # the times of the lyrics sites, per location
            site_pace.sheet(Path(window._context.paths.root) / "nakijken" /
                            "songteksten" / "sites_pace.csv",
                            site_pace.all_places())
        except Exception:  # noqa: BLE001 - a help, never the window
            logger.exception(t("log_settle_failed"))
        # v1.0.316: the answers to videos too, not only at K.1's pass
        try:
            from . import video_check

            seen = video_check.settle_answers(
                folder, lambda: any(test_board.is_running(code)
                                    for code in SETTLE_NOT_BESIDE +
                                    (video_check.CODE,)),
                waiting=scanned.get("video"))
        except Exception:  # noqa: BLE001 - a help, never the window
            logger.exception(t("log_settle_failed"))
            return
        if seen.get("videos"):
            logger.info(t("log_settle_videos_done"), seen["videos"],
                        seen["words"], seen["complete"], seen["moved"])

    def settle() -> None:
        """v1.0.149: the answers of the reviewers taken now and then, not
        only by the next pass of C.3."""
        from . import test_board

        thread = settling["thread"]
        if thread is not None and thread.is_alive():
            return
        if any(test_board.is_running(code) for code in SETTLE_NOT_BESIDE):
            return
        settling["thread"] = threading.Thread(target=settle_work,
                                              daemon=True,
                                              name="answers_settle")
        settling["thread"].start()

    poller = QTimer(window)
    poller.setInterval(3000)
    poller.timeout.connect(collect)
    timer = QTimer(window)
    timer.setInterval(FLAG_LOOK_MS)
    timer.timeout.connect(flag_look)
    timer.start()
    QTimer.singleShot(FIRST_MS, tick)
    window._cdg_watch_timer = timer             # kept with the window
    asked = QTimer(window)
    asked.setInterval(LEFTOVER_LOOK_MS)
    asked.timeout.connect(leftover)
    asked.start()
    window._cdg_watch_asked = asked
    settler = QTimer(window)
    settler.setInterval(SETTLE_LOOK_MS)
    settler.timeout.connect(settle)
    settler.start()

    def settle_if_due() -> None:
        if settle_due_path(window._context).exists():
            settle()

    due_look = QTimer(window)
    due_look.setInterval(SETTLE_DUE_LOOK_MS)
    due_look.timeout.connect(settle_if_due)
    due_look.start()
    window._cdg_watch_settle_due = due_look
    QTimer.singleShot(SETTLE_FIRST_MS, settle)
    window._cdg_watch_settle = settler
