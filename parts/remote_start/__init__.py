"""Tests started by a file (v1.0.56, B771; a public part since v1.0.255).

The owner is often away from the laptop while the program runs; Claude
can put files in the program's folder but cannot press its buttons. A
file ``start.json`` in ``kt_work/commands`` is the button:

    {"tests": ["1.5.16", "1.5.22"], "scope": "set", "remeasure": false}

The window looks every ten seconds. When it runs nothing, it starts the
tests exactly as if they were ticked in the panel; when it is busy, the
file waits until it is not. v1.0.82: when it is busy, the tests are put
in line of the run that goes on - after the tests that wait, or with
``"first": true`` ahead of them (they begin beside what runs; a new C.3
when new discs came, for instance). Then the file is moved aside and an answer
is written beside it (``start.done.json``): what was started, or why
not. Only test codes of the panel are taken; nothing else can be asked
this way. ``status.json`` beside them says every ten seconds whether the
window is busy and with what, so it can be read from afar.

v1.0.57 (B775): ``restart.json`` (any content) restarts the program, so
that an update takes effect from afar too. Only when the window runs
nothing (else the file waits; v1.0.294: ``{"now": true}`` restarts at
once, the tests pause and go on in the new window): it starts the program anew the way
``KaraokeToolGUI.bat`` does - that file itself, so a changed setup is
installed first - writes ``restart.done.json`` and closes. The new
window writes its status (with its version) at once. A ``start.json``
lying beside it is left for the new window.

v1.0.63 (B798): ``"local": false`` in ``start.json``: this computer does
no rounds itself (the helpers do them) - for tests begun from afar, also
through the web site (the relay brings the file here).

v1.0.62 (B797): ``stop.json`` stops the tests at a moment, as the Stop
button does: ``{"at": "2026-10-18 07:30"}`` (empty: at once). The laptop
that holds the program goes away at times; what is done until then is
kept, the rest of the rounds wait. ``stop.done.json`` says when.
v1.0.113: every test, running and waiting, and none goes on at the next
start. v1.0.174: ``{"tests": ["K.1"]}`` stops only those tests
(:mod:`modules.test_hold`); the others go on.

v1.0.129: ``close.json`` (any content): the program finishes its own
round, takes no new one and closes (before a reboot); the tests go on at
the next start. ``close.done.json`` says when.

Home use only: this part is never published.
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from modules.housekeeping import done_with
from modules.translations import t

logger = logging.getLogger(__name__)

LOOK_MS = 10_000
COMMAND = "start.json"
ANSWER = "start.done.json"
STATUS = "status.json"
RESTART = "restart.json"
RESTART_ANSWER = "restart.done.json"
STOP = "stop.json"
#: v1.0.129 (10 November, the owner: Windows wants a reboot - "programma
#: uitzetten na huidige. Tests laten hervatten na mijn handmatige start"):
#: the program finishes its own round, takes no new one and closes; the
#: tests go on at the next start.
CLOSE = "close.json"
CLOSE_ANSWER = "close.done.json"
STOP_ANSWER = "stop.done.json"


def stop_moment(path: Path) -> float | None:
    """B797: when the tests should stop (seconds since the epoch), from
    ``stop.json``; ``None`` without the file. An empty or unreadable
    moment means now."""
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8") or "{}")
        at = str((data or {}).get("at") or "").strip()
        if at:
            return time.mktime(time.strptime(at, "%Y-%m-%d %H:%M"))
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return time.time()


def stop_codes(path: Path) -> list[str]:
    """v1.0.174: the tests ``stop.json`` names (none: every test)."""
    try:
        data = json.loads(path.read_text(encoding="utf-8") or "{}")
        codes = (data or {}).get("tests") or []
    except (OSError, ValueError, TypeError, AttributeError):
        return []
    return [str(code) for code in codes] if isinstance(codes, list) else []


def stop_due(window, folder: Path, now: float | None = None) -> bool:
    """B797: stop the tests when the moment in ``stop.json`` has come."""
    path = folder / STOP
    moment = stop_moment(path)
    now = time.time() if now is None else now
    if moment is None or now < moment:
        return False
    busy = window.tests_busy()
    codes = stop_codes(path)
    if codes:
        from modules import test_hold

        test_hold.stop(codes)
        done_with(path)
        _write(folder / STOP_ANSWER, {
            "at": time.strftime("%Y-%m-%d %H:%M:%S"), "stopped": busy,
            "tests": codes})
        return False
    # v1.0.113: every test, running and waiting, and none at the next
    # start (a stop let the waiting tests begin anyway)
    from modules import test_panel, work_queue

    work_queue.request_stop_all()
    context = getattr(window, "_context", None)
    if context is not None:
        test_panel.forget_running(context.paths.logs_dir)
    if busy:
        window._stop_current()
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    done_with(path)
    _write(folder / STOP_ANSWER, {"at": stamp, "stopped": busy})
    logger.info(t("log_remote_stopped"), stamp)
    return busy


def folder_of(window) -> Path:
    from modules import work_queue

    return work_queue.queue_for(window._context).root / "commands"


def _raw_first(path: Path) -> bool:
    try:
        return bool(json.loads(path.read_text(encoding="utf-8")).get(
            "first"))
    except (OSError, ValueError, AttributeError):
        return False


def version_reached(path: Path, have: str | None = None) -> bool:
    """v1.0.255 (the owner: tests start by themselves after an install):
    a command with ``"from_version"`` waits, left in place, until the
    program is at least that version."""
    try:
        wanted = str(json.loads(path.read_text(encoding="utf-8")).get(
            "from_version") or "")
    except (OSError, ValueError, AttributeError):
        return True
    if not wanted:
        return True
    from modules import __version__, work_queue

    return work_queue.version_key(have or __version__) >= \
        work_queue.version_key(wanted)


#: v1.0.255: a start for a version to come; an older program never reads
#: it (it would start it at once).
NEXT = "start.next.json"


def take_next(folder: Path) -> bool:
    """:data:`NEXT` becomes the command once its version runs and no
    other command waits."""
    pending = Path(folder) / NEXT
    if not pending.is_file() or (Path(folder) / COMMAND).exists() or \
            not version_reached(pending):
        return False
    try:
        pending.replace(Path(folder) / COMMAND)
    except OSError:
        return False
    return True


def read_command(path: Path) -> dict | None:
    """The command, checked; ``None`` when there is none. Raises
    ``ValueError`` for a file that is not a command."""
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("tests"), list):
        raise ValueError(t("remote_start_bad"))
    return {"tests": [str(code) for code in data["tests"]],
            "scope": str(data.get("scope") or "all"),
            "remeasure": bool(data.get("remeasure")),
            # v1.0.63 (B798): does this computer compute along?
            "local": bool(data.get("local", True))}


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_suffix(".tmp")
    spare.write_text(json.dumps(data, indent=1, ensure_ascii=False),
                     encoding="utf-8")
    spare.replace(path)


_STATUS_THREAD: list = []
#: v1.0.138: the window waits this long for the status file at most (s).
STATUS_WAIT_S = 0.5


def write_status(logs_dir: Path, folder: Path, busy: bool) -> None:
    """The status file: what runs now."""
    from modules import __version__, test_panel

    try:
        running = test_panel.interrupted(logs_dir)
    except Exception:  # noqa: BLE001 - only a look
        running = None
    # v1.0.198 (the owner: what runs, readable without the log): every
    # test and action on the board with its phase and count, the work an
    # update waits for, and whether an update waits
    try:
        from modules import test_board, update_hold, work_queue

        board = [{key: entry.get(key) for key in (
            "code", "state", "phase", "done", "total", "left_s", "run")}
            for entry in test_board.snapshot()]
        # v1.0.321: the time the board shows, also of a test that says none
        for row, entry in zip(board, test_board.snapshot()):
            if row["state"] == test_board.RUNNING and \
                    row["left_s"] is None and row["code"] == entry["code"]:
                row["left_s"] = round(test_board.estimate(entry)[0])
        holds = update_hold.holding(folder)
        install = bool(work_queue.INSTALL_WAITING)
    except Exception:  # noqa: BLE001 - only a look
        board, holds, install = [], [], False
    try:
        _write(folder / STATUS, {
            "at": time.strftime("%Y-%m-%d %H:%M:%S"), "busy": busy,
            "version": __version__,
            "tests": (running or {}).get("codes") if busy else [],
            "board": board, "update_waits_for": holds,
            "update_waiting": install,
            # v1.0.299: everything pauses until this moment (0: no pause)
            "paused_until": _pause_end(folder)})
    except OSError:
        # v1.0.110 (3 November, 11 times "Opdrachtbestand niet gelezen"):
        # the status is held a moment (the web site sends it on); it is
        # written again at the next look - the command is still looked at
        pass


def look(window, folder: Path) -> None:
    """One look: the status, and a command when the window is free."""
    busy = window.tests_busy()
    # imported here, never first in the thread (Qt)
    from modules import test_panel
    assert test_panel
    # v1.0.138 (13 November: the window stood still for up to 13 s while
    # this read and wrote its files on a busy disk): the status is written
    # beside the window, one at a time
    if not (_STATUS_THREAD and _STATUS_THREAD[0].is_alive()):
        import threading

        thread = threading.Thread(
            target=write_status, args=(window._context.paths.logs_dir,
                                       folder, busy), daemon=True)
        _STATUS_THREAD[:] = [thread]
        thread.start()
        # a quick disk is done at once; a slow one no longer holds the window
        thread.join(STATUS_WAIT_S)
    if stop_due(window, folder):
        return
    if (folder / CLOSE).exists():
        close_when_done(window, folder, busy)
        return                       # a start waits for the next start
    if (folder / RESTART).exists():
        # v1.0.294 (the owner, 17 December: restart while tests run): with
        # "now" it restarts at once - the tests pause and go on in the new
        # window, as at an update
        if not busy or _wants_now(folder / RESTART):
            restart(window, folder)
        return                       # a start waits for the new window
    pause_command(window, folder)
    path = folder / COMMAND
    take_next(folder)
    if not version_reached(path):
        return                       # v1.0.255: waits for its version
    try:
        command = read_command(path)
    except (OSError, ValueError) as exc:
        _write(folder / ANSWER, {"at": time.strftime("%Y-%m-%d %H:%M:%S"),
                                 "started": [], "why": str(exc)})
        done_with(path)
        return
    if command is None:
        return
    if busy:
        # v1.0.82 (the owner: tests to the helpers while this program
        # finishes one; switching during a test): put in line of the run
        # that goes on - ``"first": true`` ahead of the tests that wait
        add = getattr(window, "add_tests_by_code", None)
        if add is None:
            return                               # waits, as before
        first = bool(_raw_first(path))
        added = add(command["tests"], first=first)
        remember(window, added, first)
        _write(folder / ANSWER, {
            "at": time.strftime("%Y-%m-%d %H:%M:%S"), "added": added,
            "first": first, "unknown": [code for code in command["tests"]
                                        if code not in added]})
        done_with(path)
        logger.info(t("log_remote_added"), ", ".join(added) or "-")
        return
    # B798: no question in the window: the command says it
    window._remote_local = command["local"]
    started = window.start_tests_by_code(command["tests"], command["scope"],
                                         command["remeasure"])
    busy_now = getattr(window, "tests_busy", None)
    if not started and busy_now is not None and busy_now():
        # v1.0.296: the last test was still ending - put in line instead
        # of thrown away
        add = getattr(window, "add_tests_by_code", None)
        if add is not None:
            started = add(command["tests"], first=False)
    unknown = [code for code in command["tests"] if code not in started]
    _write(folder / ANSWER, {
        "at": time.strftime("%Y-%m-%d %H:%M:%S"), "started": started,
        "unknown": unknown, "scope": command["scope"],
        "remeasure": command["remeasure"], "local": command["local"]})
    done_with(path)
    logger.info(t("log_remote_started"), ", ".join(started) or "-")


def remember(window, codes, first: bool = False) -> None:
    """v1.0.320 (24 December: C.16 put in line at 10:25 was gone after the
    update of 10:54 - it waited in memory only): on record at once, so a
    restart begins it too."""
    from modules import test_panel

    try:
        logs_dir = window._context.paths.logs_dir
        for code in codes:
            test_panel.add_running(logs_dir, code, first=first)
    except Exception:  # noqa: BLE001 - a help, never the start file
        logger.debug("remember", exc_info=True)


#: v1.0.299: a pause of everything from afar (``{"minutes": 60}``), and
#: its end.
PAUSE = "pause.json"
RESUME = "resume.json"


def _pause_end(folder: Path) -> str:
    from modules import work_queue

    try:
        until = work_queue.Queue(Path(folder).parent).paused_until()
    except Exception:  # noqa: BLE001 - only a look
        return ""
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(until)) \
        if until else ""


def pause_command(window, folder: Path) -> str:
    """``pause.json`` / ``resume.json`` in the command folder: everything
    pauses for the minutes asked (default 60), or goes on now. What was
    done (``"pause"``, ``"resume"`` or ``""``)."""
    from modules import work_queue

    if not (folder / RESUME).exists() and not (folder / PAUSE).exists():
        return ""
    queue = work_queue.queue_for(window._context).ensure()
    done = ""
    if (folder / RESUME).exists():
        queue.resume_all()
        done_with(folder / RESUME)
        (folder / PAUSE).unlink(missing_ok=True)
        logger.info(t("log_pause_over"))
        return "resume"
    if (folder / PAUSE).exists():
        try:
            minutes = float(json.loads((folder / PAUSE).read_text(
                encoding="utf-8")).get("minutes") or
                work_queue.PAUSE_DEFAULT_MIN)
        except (OSError, ValueError, AttributeError, TypeError):
            minutes = float(work_queue.PAUSE_DEFAULT_MIN)
        until = queue.pause_all(minutes)
        done_with(folder / PAUSE)
        logger.info(t("log_pause_all"), round(minutes),
                    time.strftime("%H:%M", time.localtime(until)))
        done = "pause"
    return done


def app_folder() -> Path:
    import modules

    return Path(modules.__file__).resolve().parent.parent


def launch_command(folder: Path | None = None) -> list[str]:
    """How the program is started anew: ``KaraokeToolGUI.bat`` on
    Windows (it checks the setup first), else ``KaraokeTool.py``."""
    import sys

    from modules import proc

    folder = folder or app_folder()
    if proc.is_windows():
        return ["cmd.exe", "/c", str(folder / "KaraokeToolGUI.bat")]
    return [sys.executable, str(folder / "KaraokeTool.py")]


def _wants_now(path: Path) -> bool:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(found, dict) and bool(found.get("now"))


def restart(window, folder: Path) -> bool:
    """B775: start the program anew and close this window."""
    from modules import __version__, proc

    now = time.strftime("%Y-%m-%d %H:%M:%S")
    done_with(folder / RESTART)
    try:
        proc.launch_detached(launch_command(), cwd=str(app_folder()))
    except OSError as exc:
        _write(folder / RESTART_ANSWER, {"at": now, "restarted": False,
                                         "why": str(exc)})
        logger.warning(t("log_remote_restart_failed"), exc)
        return False
    _write(folder / RESTART_ANSWER, {"at": now, "restarted": True,
                                     "from_version": __version__})
    logger.info(t("log_remote_restart"), __version__)
    window.close()
    return True


def close_when_done(window, folder: Path, busy: bool) -> bool:
    """v1.0.129: ``close.json``: while tests run, "stop after the current
    round" (once); when nothing runs any more, close - the tests that
    were paused go on at the next start. True when it closed."""
    if busy:
        if not getattr(window, "_closing_asked", False):
            window._closing_asked = True
            window._finish_tests()
            logger.info(t("log_remote_close_asked"))
        return False
    now = time.strftime("%Y-%m-%d %H:%M:%S")
    done_with(folder / CLOSE)
    _write(folder / CLOSE_ANSWER, {"at": now, "closed": True})
    logger.info(t("log_remote_closed"))
    window.close()
    return True


def start(window) -> None:
    from PySide6.QtCore import QTimer

    folder = folder_of(window)
    folder.mkdir(parents=True, exist_ok=True)
    timer = QTimer(window)
    timer.setInterval(LOOK_MS)

    def tick() -> None:
        try:
            look(window, folder)
        except Exception:  # noqa: BLE001 - a look, never the window
            logger.exception(t("log_remote_failed"))

    timer.timeout.connect(tick)
    timer.start()
    QTimer.singleShot(0, tick)          # B775: the status at once
    window._remote_start_timer = timer          # kept alive with the window


def register(registry) -> None:
    registry.watchers.append(start)


TRANSLATIONS = {
    "nl": {
        "log_remote_close_asked": "Sluiten gevraagd (close.json): de eigen ronde wordt afgemaakt, er komt geen nieuwe; daarna sluit het programma",
        "log_remote_closed": "Programma gesloten op verzoek (close.json); de tests gaan verder bij de volgende start",
        "remote_start_bad": "Geen geldig opdrachtbestand (verwacht: tests als lijst)",
        "log_remote_started": "Tests gestart via het opdrachtbestand: %s",
        "log_remote_added": "Tests via het opdrachtbestand in de rij gezet: %s",
        "log_remote_failed": "Opdrachtbestand niet gelezen",
        "log_remote_restart": "Herstart via het opdrachtbestand (was versie %s)",
        "log_remote_restart_failed": "Herstart via het opdrachtbestand lukte niet: %s",
        "log_remote_stopped": "Tests gestopt via het opdrachtbestand (%s)",
    },
    "en": {
        "log_remote_close_asked": "Close asked (close.json): the own round is finished, no new one is taken; then the program closes",
        "log_remote_closed": "Program closed on request (close.json); the tests go on at the next start",
        "remote_start_bad": "Not a valid command file (expected: tests as a list)",
        "log_remote_started": "Tests started through the command file: %s",
        "log_remote_added": "Tests put in line through the command file: %s",
        "log_remote_failed": "Command file not read",
        "log_remote_stopped": "Tests stopped through the command file (%s)",
        "log_remote_restart": "Restart through the command file (was version %s)",
        "log_remote_restart_failed": "Restart through the command file failed: %s",
    },
}
