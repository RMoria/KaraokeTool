"""v1.0.157: a test of the queue in a process of its own.

The owner (23 November): "Taken worden wel opgepakt, maar het
hoofdprogramma is te druk ... subprocessen". The order he set for the
program: 1. the window stays current and answers (the stop button),
2. handing out and taking in rounds, also for the helpers, 3. rounds of
its own. A test that hands out rounds (C.10, K.6, E.3 ...) did all of its
bookkeeping in a thread of the program: judging every answer, copying the
next discs, looking at the queue - pure Python that holds the GIL, so the
window waited. Here the whole test runs in a child process; the program
only shows what the child tells it.

The program (:func:`run`) starts ``python -m modules.test_child job.json
--test=C.10`` (the code in the command line, so it can be told apart in
Task Manager), writes a line of its state to the child's input every
second (stop, pause, stop after the round, stop before, how many tests
run) and reads the child's output: protocol lines (they start with
:data:`MARK`) for the bars, the board of tests, the "tail" of the test
(nothing of it waits any more: the next test may begin), what it does
besides its rounds, and at the end its result. Every other line is put in
the log.

The child writes its log lines to the program's log of the day, marked
with its code. When the program is gone (its input ends, or no state line
came for :data:`ORPHAN_S`) the child pauses: it finishes the round of its
own it is on, takes no new one and ends; the test goes on at the next
start, as a pause always did.
"""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from .translations import t

#: under its own name, also when it runs as ``__main__``
logger = logging.getLogger("modules.test_child")

#: Starts every protocol line of the child.
MARK = "\x1e"
#: The tests that run in a child: tests whose work is handing out rounds
#: and taking in the answers. Others follow once these run well (the
#: owner: a new trick on a small part first). ``config/test_child.json``
#: (``{"codes": [...]}``, or ``{"enabled": false}``) overrides it without
#: a new version.
CODES = ("C.10", "K.6", "E.3", "E.13", "E.14", "E.15",
         # v1.0.158: after C.10, E.3 and K.6 ran well in their own process
         "C.3", "C.9", "K.1", "K.5",
         # v1.0.165: fetching the originals
         "K.7",
         # v1.0.167: the golden yardstick, the KaraFun subtitles
         "K.8", "K.9",
         # v1.0.168: the colour reader; v1.0.169: the CD collection
         "K.10", "C.11",
         # v1.0.171: the subtitles of film songs
         "K.11", "K.12",
         # v1.0.182: the CDs at 100 % read again
         "C.12",
         # v1.0.196: the fixed yardstick of CDs; v1.0.199: of KaraFun
         "C.13", "K.13",
         # v1.0.206: the capitals of the songs at 100 %
         "C.14",
         # v1.0.215: a script on a helper; v1.0.230: the LLM on Pav
         "E.17", "E.18",
         # v1.0.232: the lyrics of the songs that have none
         "C.15",
         # v1.0.237: help for the problem words
         "E.19",
         # v1.0.242: what else the language model can do
         "E.20",
         # v1.0.243: its rounds for the program
         "C.16",
         # v1.0.248: the problem words by the text around them
         "E.21",
         # v1.0.249: learning the timing from its own measurements
         "E.22",
         # v1.0.254: every site's text of a song
         "C.17",
         # v1.0.263: two ways of asking the language model
         "E.23",
         # v1.0.291 (16 December: C.19 laid 3,700 songs again in the
         # program itself - the window stood still and no round went
         # out for an hour): every test of its own since
         "C.18", "C.19", "C.20", "V.1", "K.14", "E.24",
         # v1.0.293: the carnival lyrics by what was heard
         "C.21", "C.23", "C.24", "C.25", "C.26",
         # v1.0.295: the trials of the update check
         "E.25", "E.26", "E.27", "E.28", "E.29", "E.32",
         # v1.0.337: the songs heard timed
         "E.33", "E.34", "E.35", "E.36",
         # v1.0.350: the open words read by two readers more
         "C.22")
CONFIG = "test_child.json"
#: Switched on by the program (gui.run_gui); tests run in-process.
ENABLED = False
#: True inside the child.
IN_CHILD = False
#: Seconds between two state lines of the program.
STATE_EVERY_S = 1.0
#: No state line for this long: the program is gone.
ORPHAN_S = 60.0
#: After the program went, the child pauses; when it still runs this
#: much later, it ends what it started and itself (the round it had goes
#: back to the line when its beats stop).
ORPHAN_END_S = 60.0
#: After a stop, what the test started and still runs this much later is
#: ended (the program's hard stop did this before).
STOP_HARD_S = 30.0
#: The kinds of result.
OK, PAUSED, STOPPED_EARLY, FAILED = "ok", "paused", "stopped_early", \
    "failed"
#: The board calls the child passes on.
BOARD_CALLS = ("running", "run_number", "waiting", "done", "forget",
               "after", "taken_over")


class ChildFailed(RuntimeError):
    """The child ended without a result, or its test failed."""


class ChildOrphaned(ChildFailed):
    """v1.0.197: the child ended itself because it heard nothing of the
    program for a while (2 December: C.11, short of memory, did not hear
    it for a minute) - the program is there: the test begins again."""


#: The code a child ends with when it heard nothing of the program.
ORPHAN_EXIT = 3
#: ... and how often such a test begins again in one go.
AGAIN_TIMES = 3


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def codes(config_dir: Path | None = None) -> tuple[str, ...]:
    """The codes that run in a child (:data:`CODES`, or what
    ``config/test_child.json`` says)."""
    if config_dir is not None:
        try:
            found = json.loads((Path(config_dir) / CONFIG).read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            found = None
        if isinstance(found, dict):
            if found.get("enabled") is False:
                return ()
            if isinstance(found.get("codes"), list):
                return tuple(str(code) for code in found["codes"])
    return CODES


def wanted(code: str, config_dir: Path | None = None) -> bool:
    # v1.0.172: a test only the new code has runs in a child always
    return ENABLED and not IN_CHILD and (code in codes(config_dir) or
                                         code in _hot_codes())


def _hot_codes() -> set[str]:
    from . import hot_code, test_panel

    try:
        known = {action.code for action in test_panel.runnable_actions()
                 if not action.hot}
        return {item["code"] for item in hot_code.extra_actions(known)}
    except Exception:  # noqa: BLE001 - no new code is no reason to fail
        return set()


# ---------------------------------------------------------------- program

def program_state(cancelled, code: str = "") -> dict:
    """What the child must know of the program, now."""
    from . import test_board, work_queue

    return {"cancel": bool(cancelled()),
            "pause": work_queue.pausing(),
            "stop_all": work_queue.stopping_all(),
            "finish": work_queue.finishing(),
            "stop_before": work_queue.STOP_BEFORE,
            "local_off": work_queue.LOCAL_OFF,
            "install_waiting": work_queue.INSTALL_WAITING,
            "resting": work_queue.resting(skip=code),
            "running_count": test_board.running_count()}


def command(job_file: Path, code: str) -> list[str]:
    return [sys.executable, "-m", "modules.test_child", str(job_file),
            f"--test={code}"]


def run(action, context, report, cancelled, scope: str = "all",
        target: str | None = None) -> str:
    """``action`` run in a child; returns its text like the function would,
    raises :class:`modules.work_queue.Paused` /
    :class:`modules.work_queue.StoppedEarly` as it would, and
    :class:`ChildFailed` when it failed."""
    from . import proc, test_board, test_panel, work_queue

    code = action.code
    folder = Path(context.paths.logs_dir) / "children"
    folder.mkdir(parents=True, exist_ok=True)
    # v1.0.163: what a child that was ended left behind
    for old in folder.glob("*.json"):
        try:
            if time.time() - old.stat().st_mtime > 24 * 3600:
                old.unlink()
        except OSError:
            pass
    job_file = folder / f"{_safe(code)}_{os.getpid()}_{time.time_ns()}.json"
    paths = context.paths
    job = {"code": code, "root": str(paths.root),
           "output_base": str(getattr(paths, "output_base", "") or ""),
           "scope": scope, "remeasure": bool(test_panel.REMEASURE),
           "target": target}
    job_file.write_text(_dumps(job), encoding="utf-8")
    # v1.0.172: the newest code made ready runs the test
    from . import hot_code

    app_root = hot_code.child_root()
    if app_root != hot_code.program_root():
        logger.info(t("log_hot_child"), code, app_root.name)
    process = subprocess.Popen(
        command(job_file, code), stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        encoding="utf-8", errors="replace", env=proc.child_env(None),
        cwd=str(app_root), **proc.no_window_kwargs())
    logger.info(t("log_child_started"), code, process.pid)
    done = threading.Event()

    def tell() -> None:
        while not done.is_set():
            try:
                process.stdin.write(
                    _dumps(program_state(cancelled, code)) + "\n")
                process.stdin.flush()
            except (OSError, ValueError):
                return
            done.wait(STATE_EVERY_S)

    teller = threading.Thread(target=tell, daemon=True,
                              name=f"child-state-{code}")
    teller.start()
    result: dict = {}
    last_report: list = []
    try:
        for line in process.stdout:
            line = line.rstrip("\r\n")
            if not line.startswith(MARK):
                if line.strip():
                    logger.info(t("log_child_line"), code, line)
                continue
            try:
                body = json.loads(line[len(MARK):])
            except ValueError:
                continue
            if "report" in body:
                last_report[:] = list(body["report"])
                report(*body["report"])
            elif "where" in body:
                # v1.0.176: quiet - where it is, on its last bar
                where, minutes = body["where"]
                parts = (last_report + [0, "", 0, 0])[:4] if last_report \
                    else [0, code, 0, 0]
                report(parts[0], t("child_busy_in").format(
                    label=parts[1], where=where, minutes=minutes),
                    parts[2], parts[3])
            elif "board" in body:
                name, args, kwargs = body["board"]
                if name in BOARD_CALLS:
                    getattr(test_board, name)(*args, **kwargs)
            elif "tail" in body:
                if work_queue.NEWEST[0] == f"action:{code}":
                    (work_queue.TAIL.set if body["tail"]
                     else work_queue.TAIL.clear)()
            elif "doing" in body:
                work_queue.note_other_doing(code, body["doing"])
            elif "resting" in body:
                work_queue.note_other_resting(code, bool(body["resting"]))
            elif "result" in body:
                result = body["result"]
    finally:
        done.set()
        try:
            process.stdin.close()
        except OSError:
            pass
        try:
            process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            pass
        work_queue.note_other_doing(code, "")
        work_queue.note_other_resting(code, False)
        try:
            job_file.unlink()
        except OSError:
            pass
    logger.info(t("log_child_ended"), code, process.returncode,
                result.get("kind", "-"))
    test_panel._SANITY_ALARMS.extend(result.get("alarms") or [])
    kind = result.get("kind")
    if kind == OK:
        return str(result.get("text", ""))
    if kind == PAUSED:
        raise work_queue.Paused()
    if kind == STOPPED_EARLY:
        raise work_queue.StoppedEarly(str(result.get("text", "")))
    failure = ChildOrphaned if process.returncode == ORPHAN_EXIT \
        else ChildFailed
    raise failure(str(result.get("text") or t("child_no_result").format(
        code=code, exit=process.returncode)))


def _safe(text: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in str(text))[:20]


# ------------------------------------------------------------------ child

class _Program:
    """The program's state as the child last heard it."""

    def __init__(self) -> None:
        self.state: dict = {}
        self.heard = time.monotonic()
        self.gone = False
        self.lock = threading.Lock()

    def cancelled(self) -> bool:
        with self.lock:
            return bool(self.state.get("cancel") or
                        self.state.get("stop_all"))


def _apply(state: dict) -> None:
    from . import work_queue

    for key, yes, no in (("pause", work_queue.request_pause,
                          work_queue.clear_pause),
                         ("stop_all", work_queue.request_stop_all,
                          work_queue.clear_stop_all),
                         ("finish", work_queue.request_finish,
                          work_queue.clear_finish)):
        (yes if state.get(key) else no)()
    work_queue.STOP_BEFORE = state.get("stop_before")
    work_queue.LOCAL_OFF = bool(state.get("local_off"))
    work_queue.INSTALL_WAITING = bool(state.get("install_waiting"))
    work_queue.note_other_resting("program", bool(state.get("resting")))


def _listen(program: _Program, say) -> None:
    """The state lines of the program; the end of them: it is gone."""
    from . import work_queue

    def orphan(why: str) -> None:
        if not program.gone:
            program.gone = True
            logger.warning(t("log_child_orphan"), why)
            work_queue.request_pause()
            _later(ORPHAN_END_S, True)

    stopping = [False]

    def watch() -> None:
        while not program.gone:
            time.sleep(5)
            if time.monotonic() - program.heard > ORPHAN_S:
                orphan("silent")

    threading.Thread(target=watch, daemon=True).start()
    for line in sys.stdin:
        try:
            state = json.loads(line)
        except ValueError:
            continue
        if not isinstance(state, dict):
            continue
        with program.lock:
            program.state = state
            program.heard = time.monotonic()
        if not program.gone:
            _apply(state)
        if (state.get("cancel") or state.get("stop_all")) and \
                not stopping[0]:
            stopping[0] = True
            _later(STOP_HARD_S, False)
    orphan("closed")


def _later(seconds: float, leave: bool) -> None:
    timer = threading.Timer(seconds, _end_hard, args=(leave,))
    timer.daemon = True     # an ending test does not wait for it
    timer.start()


def _end_hard(leave: bool) -> None:
    from . import proc

    try:
        if proc.terminate_all():
            logger.warning(t("log_child_hard"))
    except Exception:  # noqa: BLE001 - ending, whatever happens
        pass
    if leave:
        logging.shutdown()
        os._exit(ORPHAN_EXIT)


#: v1.0.176 (the owner, 26 November: a rule - the window always shows
#: what the program is busy with; K.10 counted for an hour without a
#: word): a test that reported nothing for
#: this long gets the place in its code where it is, on its bar.
QUIET_S = 20.0


def where_now(thread_id: int | None = None) -> str:
    """``module.function`` of our own code the test's thread is in now
    (the innermost), ``""`` when none."""
    thread_id = threading.main_thread().ident if thread_id is None \
        else thread_id
    frame = sys._current_frames().get(thread_id)
    while frame is not None:
        path = frame.f_code.co_filename.replace("\\", "/")
        if ("/modules/" in path or "/private/" in path) and \
                not path.endswith(("/test_child.py", "/translations.py")):
            return f"{Path(path).stem}.{frame.f_code.co_name}"
        frame = frame.f_back
    return ""


#: v1.0.187: a quiet test says where it is in the log this often (min).
LOG_WHERE_MIN = 5


def stack_now(thread_id: int | None = None, depth: int = 6) -> str:
    """The innermost frames of our own code, one line (for the log)."""
    thread_id = threading.main_thread().ident if thread_id is None \
        else thread_id
    frame = sys._current_frames().get(thread_id)
    out = []
    while frame is not None and len(out) < depth:
        path = frame.f_code.co_filename.replace("\\", "/")
        if "/modules/" in path or "/private/" in path:
            out.append(f"{Path(path).stem}.{frame.f_code.co_name}:"
                       f"{frame.f_lineno}")
        frame = frame.f_back
    return " < ".join(out) or "-"


def _tell(say, stop: threading.Event, heard=None) -> None:
    """What the program shows of this test besides its bars: the tail,
    what it does besides its rounds, whether it finishes here; v1.0.176:
    where it is when it says nothing (``heard``: the moment of its last
    report)."""
    from . import work_queue

    last: dict = {}
    said_where = ("", -1)
    logged = [-1]
    while not stop.wait(0.5):
        now = {"tail": work_queue.TAIL.is_set(),
               "doing": work_queue.doing_now(own=True),
               "resting": work_queue.resting(own=True)}
        for key, value in now.items():
            if last.get(key) != value:
                say({key: value})
        last = now
        if heard is None:
            continue
        quiet = time.monotonic() - heard[0]
        if quiet < QUIET_S:
            said_where = ("", -1)
            logged[0] = -1
            continue
        where = where_now()
        minutes = int(quiet // 60)
        if where and (where, minutes) != said_where:
            # v1.0.187 (30 November: C.11 stood still for ten minutes and
            # the log said nothing of where): in the log as well - at
            # once, and every LOG_WHERE_MIN minutes
            # (v1.0.188: once at the start of the silence and then every
            # LOG_WHERE_MIN minutes - a waiting loop changes place every
            # half second)
            # (v1.0.192: and only after a minute of silence - 867 lines
            # on 30 November of tests silent for half a minute)
            if minutes >= 1 and (logged[0] < 0 or
                                 minutes >= logged[0] + LOG_WHERE_MIN):
                logged[0] = minutes
                logger.info(t("log_child_quiet_where"), minutes, where,
                            stack_now())
            said_where = (where, minutes)
            say({"where": [where, minutes]})


def _build_context(job: dict):
    from . import config as config_module
    from . import filesystem, model_register, translations
    from .pipeline import AppContext

    root = Path(job["root"])
    plain = filesystem.ProjectPaths(root=root)
    try:
        config = config_module.load_config(plain.config_file)
    except config_module.ConfigError:
        config = config_module.default_config()
    translations.set_language(config.interface.language)
    model_register.apply_settings(config.models)
    model_register.apply_disabled()
    base = filesystem.output_base_from(config.advanced.output_dir)
    paths = filesystem.ProjectPaths(root=root, output_base=base)
    store = filesystem.ProjectStore(paths.project_file, writable=False,
                                    quiet=True)
    return AppContext(config=config, paths=paths, store=store)


def _set_up(context, job: dict) -> None:
    """What the program sets up at its start and the test leans on."""
    from . import (apart, cdg_survey, cuda, result_store, shared_work,
                   test_panel, work_queue)

    try:
        cuda.use_card_file(context.paths.config_dir / "cuda.json")
    except Exception:  # noqa: BLE001 - the card is a nicety here
        pass
    queue = work_queue.queue_for(context)
    shared_work.use_queue(queue.root)
    result_store.configure(result_store.location(
        work_queue.data_root(queue)),
        pending=queue.root / result_store.PENDING)
    work_queue.ISOLATE_OWN_ROUNDS = True
    work_queue.use_own_round_lock(queue.root)
    cdg_survey.LEARN_APART = True
    apart.ENABLED = True
    test_panel.limit_to(job.get("scope") or "all")
    test_panel.REMEASURE = bool(job.get("remeasure"))
    try:
        from . import memory_watch

        memory_watch.start()
    except Exception:  # noqa: BLE001 - a watch, never the test
        pass


def _log_to_day(context, code: str) -> None:
    from . import logger as log_setup

    log_setup.setup_logging(Path(context.paths.logs_dir))
    marked = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | " + f"[{code}] " +
        "%(name)s | %(message)s")
    for handler in logging.getLogger().handlers:
        if isinstance(handler, logging.FileHandler):
            handler.setFormatter(marked)
        else:
            # the output is the program's: only the protocol goes there
            logging.getLogger().removeHandler(handler)


def _find(job: dict):
    import importlib

    from . import test_panel

    if job.get("target"):
        module_name, _sep, name = str(job["target"]).partition(":")
        return getattr(importlib.import_module(module_name), name)
    for action in test_panel.runnable_actions():
        if action.code == job["code"]:
            return action.function
    raise ChildFailed(t("child_unknown").format(code=job["code"]))


def list_actions() -> list[dict]:
    """v1.0.172: the tests of this code (for :mod:`modules.hot_code`)."""
    from . import test_panel

    return [{"code": action.code, "name": t(action.name_key),
             "hint": t(action.explanation_key)}
            for action in test_panel.runnable_actions() if not action.hot]


def main(argv=None) -> int:
    global IN_CHILD
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--list"]:
        print(json.dumps(list_actions(), ensure_ascii=False))
        return 0
    job = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    IN_CHILD = True
    import importlib

    importlib.import_module("modules.test_child").IN_CHILD = True
    code = str(job["code"])
    out_lock = threading.Lock()
    real_out = sys.stdout

    def say(body: dict) -> None:
        with out_lock:
            try:
                real_out.write(MARK + _dumps(body) + "\n")
                real_out.flush()
            except (OSError, ValueError):
                pass

    from . import test_board, test_panel, work_queue

    program = _Program()
    context = _build_context(job)
    _log_to_day(context, code)
    logger.info(t("log_child_begins"), code, os.getpid())
    _set_up(context, job)
    for name in BOARD_CALLS:
        original = getattr(test_board, name)

        def passed(*a, _name=name, _original=original, **k):
            _original(*a, **k)
            say({"board": [_name, list(a), k]})

        setattr(test_board, name, passed)

    def running_count() -> int:
        with program.lock:
            return int(program.state.get("running_count") or 1)

    test_board.running_count = running_count
    threading.Thread(target=_listen, args=(program, say),
                     daemon=True).start()
    stop = threading.Event()
    heard = [time.monotonic()]
    threading.Thread(target=_tell, args=(say, stop, heard),
                     daemon=True).start()

    def report(*parts) -> None:
        heard[0] = time.monotonic()
        say({"report": list(parts)})

    kind, text = FAILED, ""
    try:
        function = _find(job)
        text = _again_when_the_net_was_gone(
            lambda: function(context, report, program.cancelled),
            program.cancelled, code)
        kind = OK
    except work_queue.Paused:
        kind = PAUSED
    except work_queue.StoppedEarly as exc:
        kind, text = STOPPED_EARLY, str(exc)
    except Exception as exc:  # noqa: BLE001 - the program gets the reason
        logger.exception(t("log_test_failed"), code)
        kind, text = FAILED, f"{type(exc).__name__}: {exc}"[:500]
    stop.set()
    time.sleep(0.6)
    say({"tail": work_queue.TAIL.is_set()})
    say({"result": {"kind": kind, "text": str(text or ""),
                    "alarms": list(test_panel._SANITY_ALARMS)}})
    logger.info(t("log_child_ends"), code, kind)
    logging.shutdown()
    return 0 if kind != FAILED else 1


#: v1.0.350 (29 December: storage and internet gone for six minutes, and
#: E.35 ended after eight of its ten turns): a test that fails on the
#: network begins again after this long, so many times.
NET_WAIT_S, NET_TRIES = 300.0, 4
_NET = re.compile(r"WinError (53|59|64|67|121|1231|1232|10051|10053|10054|"
                  r"10060|10065)\b|Retrying \(Retry|urlopen error|"
                  r"getaddrinfo failed|disk I/O error")


def _again_when_the_net_was_gone(run, cancelled, code: str,
                                 sleep=time.sleep) -> str:
    for number in range(NET_TRIES + 1):
        try:
            return run()
        except Exception as exc:  # noqa: BLE001 - only the network
            if number == NET_TRIES or not _NET.search(str(exc)):
                raise
            logger.warning(t("log_test_net"), code, number + 1, NET_TRIES,
                           str(exc)[:160])
            until = time.monotonic() + NET_WAIT_S
            while time.monotonic() < until and not cancelled():
                sleep(5.0)
    return ""


def _selftest(context, report, cancelled):
    """For the tests: reports, tells the board, says its tail, and waits
    for a stop or ends."""
    from . import test_board, work_queue

    report(0, "child", 1, 2)
    test_board.running("X.1", 1, 2)
    work_queue.TAIL.set()
    work_queue.set_doing("busy")
    end = time.monotonic() + 20
    while time.monotonic() < end:
        if cancelled():
            return "stopped"
        if work_queue.pausing():
            raise work_queue.Paused()
        if os.environ.get("KT_CHILD_SELFTEST") == "quick":
            return "done " + str(test_board.running_count())
        time.sleep(0.1)
    return "timeout"


if __name__ == "__main__":
    sys.exit(main())
