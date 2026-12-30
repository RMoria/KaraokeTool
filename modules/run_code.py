"""The code of a test travels with its work (v1.0.32).

Until v1.0.31 a round was tied to the exact version of the program that
made it: a helper that had updated left the rounds of the test that was
running alone, and a test that was still going could be cut off by an
update. Now every run of rounds puts a copy of the program's code
(``modules``) in the queue, and every round says which copy it belongs
to. A helper fetches that copy once, to its own disk, and does the round
with it, in a process of its own: the code of the test is not in the
helper any more, so the program and the helpers can be updated at any
moment - bug fixes, new options - and a test that is going on does not
notice. The copy goes when no round of it is left.

Besides the copy a run gets a number (the sequence number of the test,
in ``runs``) that the program and the helpers show, and a record: which
test it is, which version began it, which copy it uses. A test that is
started again while its run is not finished carries on with that run -
same copy, same version label - so a program that was closed, or
updated, picks the answers that stayed in the queue up again.

Standard library only, apart from the program's own proc and texts.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable

from . import proc
from .translations import t

logger = logging.getLogger(__name__)

#: Where the copies lie in the queue folder, and the records of the runs.
CODE_DIR = "code"
RUNS_DIR = "runs"
#: The script that does one round from a copy; it lies in ``tools`` of the
#: program and is copied next to ``modules``.
RUNNER = "round_runner.py"
#: A copy nobody refers to that is younger than this stays (a run that is
#: being put out right now).
KEEP_NEW_S = 3600.0
#: A run nobody touched for this long is not carried on with any more.
STALE_RUN_S = 14 * 86400.0
#: How long a round gets to stop politely after a stop before its
#: process is ended.
STOP_GRACE_S = 90.0
#: v1.0.106: a working folder of a round (or a copy being made) older
#: than this is a leftover: no round runs that long.
ROUND_LEFTOVER_S = 2 * 86400.0
#: What a copy leaves out of the program's folders: the code only.
_SKIP = ("__pycache__",)


def _read_json(path: Path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _write_json(path: Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_name(path.name + f".{os.getpid()}.tmp")
    spare.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(spare, path)


def program_root() -> Path:
    """The folder of the program (or of the helper's ``app``) this code
    lies in."""
    return Path(__file__).resolve().parents[1]


# -- the copy of the code ---------------------------------------------------

def _code_files(root: Path) -> list[Path]:
    out = []
    # v1.0.46 (B735): the private parts travel with the code too - the
    # helpers are the owner's own computers; v1.0.255: the public parts
    for folder in ("modules", "private", "parts"):
        for base in sorted((root / folder).rglob("*.py")):
            if not any(part in _SKIP for part in base.parts):
                out.append(base)
    return out


def code_id(root: Path | None = None) -> str:
    """The name of this code: what it says, so equal code is one copy."""
    root = Path(root or program_root())
    digest = hashlib.sha1()
    for path in _code_files(root):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
    runner = root / "tools" / RUNNER
    if runner.exists():
        digest.update(runner.read_bytes())
    return digest.hexdigest()[:12]


def publish_code(queue_root: Path, root: Path | None = None) -> str:
    """Put the program's code in the queue (once per content); returns
    the name of the copy."""
    root = Path(root or program_root())
    name = code_id(root)
    target = Path(queue_root) / CODE_DIR / name
    if (target / "manifest.json").exists():
        try:
            os.utime(target, None)
        except OSError:
            pass
        return name
    spare = Path(queue_root) / CODE_DIR / f".{name}.{os.getpid()}.tmp"
    shutil.rmtree(spare, ignore_errors=True)
    for path in _code_files(root):
        goal = spare / path.relative_to(root)
        goal.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, goal)
    runner = root / "tools" / RUNNER
    if runner.exists():
        shutil.copy2(runner, spare / RUNNER)
    _write_json(spare / "manifest.json", {"code": name, "at": time.time()})
    try:
        os.replace(spare, target)
    except OSError:
        # Another computer put the same copy there first.
        shutil.rmtree(spare, ignore_errors=True)
        if not (target / "manifest.json").exists():
            raise
    return name


def _link(source: Path, target: Path) -> bool:
    """A folder of the program, seen from the copy: a junction on Windows
    (no rights needed), a symbolic link elsewhere."""
    try:
        if sys.platform.startswith("win"):
            import _winapi                            # type: ignore

            _winapi.CreateJunction(str(source), str(target))
        else:
            os.symlink(source, target, target_is_directory=True)
        return True
    except (OSError, ImportError, AttributeError):
        return False


def fetch_code(queue_root: Path, name: str, local_root: Path,
               app_root: Path | None = None) -> Path:
    """The copy ``name`` on this computer's own disk, ready to run: the
    code from the queue, and next to it the folders of this computer's
    program (tools, bin, models, environments ...) as links, so the code
    finds them where it expects them. Raises ``FileNotFoundError`` when
    the queue has no such copy."""
    app_root = Path(app_root or program_root())
    local_root = Path(local_root)
    ready = local_root / name
    if (ready / ".ready").exists():
        try:
            os.utime(ready / ".ready", None)
        except OSError:
            pass
        return ready
    source = Path(queue_root) / CODE_DIR / name
    if not (source / "manifest.json").exists():
        raise FileNotFoundError(t("err_round_code_missing").format(name=name))
    spare = local_root / f".{name}.{os.getpid()}.{time.time_ns()}.tmp"
    _remove(spare)
    shutil.copytree(source, spare)
    for entry in sorted(app_root.iterdir()):
        if entry.is_dir() and entry.name != "modules" \
                and not entry.name.startswith(".") \
                and entry.name not in _SKIP:
            if not (spare / entry.name).exists():
                _link(entry, spare / entry.name)
    (spare / ".ready").write_text("1", encoding="utf-8")
    if (ready / ".ready").exists():
        _remove(spare)                    # another lane was first
        return ready
    _remove(ready)                        # what is left of a failed copy
    try:
        os.replace(spare, ready)
    except OSError:
        _remove(spare)
        if not (ready / ".ready").exists():
            raise
    return ready


def _remove(folder: Path) -> None:
    """A copy taken away without ever following a link into the program."""
    if folder.is_dir():
        _unlink_links(folder)
        shutil.rmtree(folder, ignore_errors=True)


def _referenced(queue_root: Path) -> set[str]:
    """The copies a round (waiting, claimed or answered) or an open run
    still refers to."""
    names: set[str] = set()
    root = Path(queue_root)
    for folder in ("jobs", "claimed", "done"):
        for path in (root / folder).glob("*.json"):
            data = _read_json(path)
            if isinstance(data, dict):
                job = data.get("job") if "job" in data else data
                if isinstance(job, dict) and job.get("code"):
                    names.add(str(job["code"]))
    for path in (root / RUNS_DIR).glob("*.json"):
        record = _read_json(path)
        if isinstance(record, dict) and record.get("state") == "open" \
                and record.get("code"):
            names.add(str(record["code"]))
    return names


def tidy_code(queue_root: Path, now: float | None = None) -> list[str]:
    """Take away the copies nothing refers to any more (and that are not
    brand new). The copies are moved to ``_gone`` first so a helper that
    just looks does not find half a folder; returns what went."""
    now = time.time() if now is None else now
    base = Path(queue_root) / CODE_DIR
    if not base.is_dir():
        return []
    keep = _referenced(queue_root)
    gone = []
    for folder in sorted(base.iterdir()):
        if not folder.is_dir() or folder.name in keep:
            continue
        try:
            if folder.name.startswith("."):
                if now - folder.stat().st_mtime < KEEP_NEW_S * 6:
                    continue
            elif now - folder.stat().st_mtime < KEEP_NEW_S:
                continue
        except OSError:
            continue
        shutil.rmtree(folder, ignore_errors=True)
        gone.append(folder.name)
    return gone


def tidy_local(queue_root: Path, local_root: Path,
               now: float | None = None, unused_s: float = 7 * 86400.0
               ) -> list[str]:
    """On a helper: the copies on its own disk that the queue no longer
    has, or that nobody used for a week, go."""
    now = time.time() if now is None else now
    local_root = Path(local_root)
    if not local_root.is_dir():
        return []
    try:
        reachable = (Path(queue_root) / CODE_DIR).is_dir()
    except OSError:
        return []
    gone = []
    for folder in sorted(local_root.iterdir()):
        if not folder.is_dir():
            continue
        if folder.name.startswith("."):
            # v1.0.106 (3 November: on BarWin10 31 rounds fell over at the
            # end since 1 November - every start of its extra lane took the
            # working folder of the round its cpu lane was doing for a copy
            # the queue no longer had): the working folder of a round
            # (``.round_<pid>_<ns>``) or a copy being made (``.<name>.tmp``)
            # is no copy; only one left long ago goes
            try:
                left = now - folder.stat().st_mtime > ROUND_LEFTOVER_S
            except OSError:
                continue
            if left:
                _remove(folder)
                gone.append(folder.name)
            continue
        try:
            used = (folder / ".ready").stat().st_mtime \
                if (folder / ".ready").exists() else folder.stat().st_mtime
        except OSError:
            continue
        absent = reachable and not (Path(queue_root) / CODE_DIR /
                                    folder.name).exists()
        if absent or now - used > unused_s:
            _remove(folder)
            gone.append(folder.name)
    return gone


def _unlink_links(folder: Path) -> None:
    """A junction is taken away as a link: rmtree must never follow it
    into the program."""
    for entry in folder.iterdir():
        try:
            if entry.is_symlink() or _is_junction(entry):
                entry.unlink() if entry.is_symlink() else os.rmdir(entry)
        except OSError:
            pass


def _is_junction(path: Path) -> bool:
    try:
        return bool(getattr(os.path, "isjunction", lambda p: False)(path))
    except OSError:
        return False


# -- the runs ---------------------------------------------------------------

def _run_files(queue_root: Path) -> list[Path]:
    return sorted((Path(queue_root) / RUNS_DIR).glob("run_*.json"))


def _of_kinds(record: dict, kinds) -> bool:
    """v1.0.115: a test with two parts (C.3 and K.1: reading, then the
    last pass) has a run per part - the part is known by its kinds."""
    if not kinds:
        return True
    return bool(set(record.get("kinds") or ()) & set(kinds))


def open_run(queue_root: Path, test: str,
             now: float | None = None, kinds=None) -> dict | None:
    """The run of ``test`` that is not finished (and not abandoned);
    ``kinds``: of that part of the test only."""
    now = time.time() if now is None else now
    best = None
    for path in _run_files(queue_root):
        record = _read_json(path)
        if not isinstance(record, dict) or record.get("test") != test \
                or record.get("state") != "open" or \
                not _of_kinds(record, kinds):
            continue
        if now - float(record.get("touched", 0)) > STALE_RUN_S:
            continue
        if not (Path(queue_root) / CODE_DIR / str(record.get("code")) /
                "manifest.json").exists():
            continue
        if best is None or record["seq"] > best["seq"]:
            best = record
    return best


def start_run(queue_root: Path, test: str, version: str, code: str,
              kinds=(), run: str = "") -> dict:
    """A new run, with the next number."""
    folder = Path(queue_root) / RUNS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    seq = 1
    for path in _run_files(queue_root):
        try:
            seq = max(seq, int(path.stem.split("_")[1]) + 1)
        except (IndexError, ValueError):
            continue
    while True:
        path = folder / f"run_{seq:04d}.json"
        try:
            handle = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            seq += 1
            continue
        os.close(handle)
        break
    record = {"seq": seq, "test": test, "version": version, "code": code,
              "run": run, "kinds": sorted(set(kinds)), "state": "open",
              "started": time.time(), "touched": time.time()}
    _write_json(path, record)
    return record


def _save(queue_root: Path, record: dict) -> None:
    _write_json(Path(queue_root) / RUNS_DIR / f"run_{record['seq']:04d}.json",
                record)


def touch_run(queue_root: Path, record: dict) -> None:
    record["touched"] = time.time()
    try:
        _save(queue_root, record)
    except OSError:
        pass


def finish_run(queue_root: Path, record: dict, state: str = "done") -> None:
    """The run is over (``done``), or was given up (``closed``)."""
    record["state"] = state
    record["touched"] = time.time()
    try:
        _save(queue_root, record)
    except OSError:
        pass


def close_runs(queue_root: Path, test: str, kinds=None) -> list[dict]:
    """Give up the open runs of a test (the owner wants it measured
    anew); the records given up."""
    closed = []
    for path in _run_files(queue_root):
        record = _read_json(path)
        if isinstance(record, dict) and record.get("test") == test \
                and record.get("state") == "open" and \
                _of_kinds(record, kinds):
            finish_run(queue_root, record, "closed")
            closed.append(record)
    return closed


def run_state(queue_root: Path, run: str) -> str:
    """The state of the run with this id (``open``, ``done``,
    ``closed``), or "" when unknown."""
    for path in _run_files(queue_root):
        record = _read_json(path)
        if isinstance(record, dict) and str(record.get("run")) == str(run):
            return str(record.get("state") or "")
    return ""


def run_version(queue_root: Path, test: str, current: str,
                fresh: bool = False, kinds=None) -> str:
    """The version label a test works with: that of its open run - it
    carries on with the code it began with - else the current one.
    ``fresh`` (measure again) gives the open run up first."""
    if fresh:
        close_runs(queue_root, test, kinds)
        return current
    record = open_run(queue_root, test, kinds=kinds)
    return str(record["version"]) if record else current


# -- doing a round from a copy ------------------------------------------------

#: v1.0.44 (B723): a line of a round that sounds like an error is also
#: written in the helper's log, so it can be read on the laptop later.
_ERROR_LINE = ("Traceback", "Error", "Exception", "error:", "Fatal")


#: v1.0.45: a round's own warnings (its console lines start with the
#: level) are written in the helper's log too - they were only in the
#: window.
_LEVEL_LINE = ("WARNING", "ERROR", "CRITICAL")


def _forward(process: subprocess.Popen, say: Callable[[str], None],
             heard: list | None = None,
             clock: Callable[[], float] = time.monotonic) -> None:
    stacks = None
    for line in process.stdout or ():
        text = line.rstrip()
        if heard is not None:
            heard[0] = clock()
        # v1.0.344 (the owner, 28 December: strange lines in Pav's log): the
        # stacks of a round that hangs go into a file of their own
        if text == t("log_round_stacks"):
            stacks = _stacks_file()
            if stacks is not None:
                logger.warning(t("log_round_stacks_in"), stacks)
        if text and stacks is not None:
            _add_line(stacks, text)
        elif text:
            say(text)
            if text.startswith(_LEVEL_LINE) or \
                    any(mark in text for mark in _ERROR_LINE):
                logger.warning(t("log_round_line"), text[:500])
            else:
                logger.debug(t("log_round_line"), text[:500])


#: v1.0.344: where every thread of a hanging round was.
STACKS_FILE, STACKS_MOST = "hung_rounds.log", 500_000


def _stacks_file() -> Path | None:
    """Beside the log this process writes; begun anew when it got long."""
    for handler in logging.getLogger().handlers + logger.handlers:
        where = getattr(handler, "baseFilename", "")
        if where:
            path = Path(where).with_name(STACKS_FILE)
            try:
                if path.is_file() and path.stat().st_size > STACKS_MOST:
                    path.unlink()
            except OSError:
                pass
            _add_line(path, time.strftime("== %Y-%m-%d %H:%M:%S"))
            return path
    return None


def _add_line(path: Path, text: str) -> None:
    try:
        with path.open("a", encoding="utf-8") as handle:
            handle.write(text + "\n")
    except OSError:
        pass


def _was_at(here: Path) -> str:
    """What the script of a round last said it was doing."""
    from . import helper_script

    try:
        return str(json.loads(helper_script.phase_path(here).read_text(
            encoding="utf-8")).get("text") or "")
    except (OSError, ValueError, AttributeError):
        return ""


def timed(line: str) -> str:
    """v1.0.352 (the owner, 29 December: the time before every message, not
    before some): a line of a round with the time and the lane, as the
    helper's own."""
    if re.match(r"\d\d:\d\d|\d{4}-\d\d-\d\d", line):
        return line
    lane = os.environ.get("KT_LANE", "")
    return " ".join(part for part in (
        time.strftime("%H:%M:%S"), f"[{lane}]" if lane else "", line) if part)


def _say_line(line: str) -> None:
    line = timed(line)
    if sys.stdout is not None:
        try:
            print(line, flush=True)
            return
        except (OSError, ValueError):
            pass
    logger.info(t("log_round_line"), line)


def run_round(job: dict, queue_root: Path, stop: Callable[[], bool],
              local_root: Path, app_root: Path | None = None,
              say: Callable[[str], None] = _say_line,
              python: str | None = None,
              grace_s: float = STOP_GRACE_S,
              limit_s: float | None = None,
              clock: Callable[[], float] = time.monotonic,
              stall_s: float | None = None,
              cpu: Callable[[int], float | None] | None = None,
              system: Callable[[], tuple | None] | None = None,
              memory: Callable[[int], float | None] | None = None) -> dict:
    """One round with the code it came with, in a process of its own.
    The answer is what the round gives; a round whose process died gives
    ``{"failed": ..., "crashed": True}``, one that was stopped
    ``{"cancelled": True}``. v1.0.44 (B723): one that runs longer than
    ``limit_s`` hangs - it is stopped and handed on to another worker
    (``{"failed": ..., "release": True, "too_long": True}``).

    v1.0.59 (B780): a round that says nothing and computes nothing for
    ``stall_s`` (default :data:`STALL_S`) hangs too, long before its time
    is up: the processor time of its process and everything it started
    (``cpu``, :func:`modules.proc.tree_cpu_seconds`) grew by less than
    :data:`STALL_CPU_S` in that time. It is stopped and handed on the same
    way (``"stalled": True``).

    v1.0.60 (B789): every :data:`STALL_LOOK_S` the memory of the round's
    process tree is looked at (``memory``,
    :func:`modules.proc.tree_rss_mb`); the most it held goes with the
    answer as ``peak_mb``, so rounds of that class only go to computers
    with room for it."""
    memory = memory or proc.tree_rss_mb
    stall_s = STALL_S if stall_s is None else stall_s
    cpu = cpu or proc.tree_cpu_seconds
    system = system or proc.system_cpu_times
    code = job.get("code")
    if not code:
        # A round of an older program (a test that began before this
        # version): it has no copy with it, so it is done with the code
        # of this computer - still in a process of its own.
        here = Path(app_root or program_root())
        if not (here / "tools" / RUNNER).exists():
            return {"failed": "this round has no code with it"}
        code = "own"
        runner = here / "tools" / RUNNER
    else:
        try:
            here = fetch_code(queue_root, str(code), local_root, app_root)
        except (OSError, FileNotFoundError) as exc:
            return {"failed":
                    f"the code of the round is not there: {exc}"[:300]}
        runner = here / RUNNER
    work = Path(local_root) / f".round_{os.getpid()}_{time.time_ns()}"
    work.mkdir(parents=True, exist_ok=True)
    job_file, answer_file = work / "job.json", work / "answer.json"
    stop_file = work / "stop"
    _write_json(job_file, job)
    env = dict(os.environ)
    env["PYTHONPATH"] = str(here)
    env["PYTHONUNBUFFERED"] = "1"
    env["KT_ROUND_CODE"] = str(code)
    process = proc.start(
        [python or proc.hidden_console_python(), str(runner),
         str(job_file), str(queue_root), str(answer_file), str(stop_file)],
        cwd=str(here), env=env)
    heard = [clock()]
    reader = threading.Thread(target=_forward,
                              args=(process, say, heard, clock), daemon=True)
    reader.start()
    asked_at = None
    began = clock()
    too_long = False
    stalled = ""
    samples: list = []
    paused = 0.0
    last_tick = clock()
    peak = [0.0, None]          # most MB held, moment last looked
    said_long = False
    from . import round_room

    room = round_room.Watch(job)
    no_room = False
    try:
        while True:
            try:
                process.wait(timeout=1.0)
                break
            except subprocess.TimeoutExpired:
                pass
            if room.look(lambda: memory(process.pid)):
                no_room = True
                proc.kill_tree(process)
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    pass
                break
            tick = clock()
            if tick - last_tick > PAUSED_GAP_S:
                # B780: the computer slept: what it did not do then is
                # no sign of a hang, and that time is not the round's
                paused += tick - last_tick
                heard[0] = tick
                samples.clear()
            last_tick = tick
            _note_memory(process.pid, tick, peak, memory)
            if stall_s:
                stalled = _stalled(process.pid, tick, heard[0], samples,
                                   stall_s, cpu, system)
                too_long = bool(stalled)
            over = limit_s is not None and tick - began - paused > limit_s
            if over and not too_long and _still_working(
                    samples, tick, stall_s) and \
                    tick - began - paused <= limit_s * HARD_LIMIT_FACTOR:
                # v1.0.62 (B795): past its time but still computing - a
                # long round, not a hung one: it goes on (the progress
                # watch of B780 still stops it the moment it stalls)
                if not said_long:
                    said_long = True
                    logger.info(t("log_round_long_busy"),
                                job.get("label", ""),
                                round(limit_s / 60))
                over = False
            if too_long or over:
                too_long = True
                # v1.0.60 (B788): first where it stands, into the log
                _ask_stacks(process, stop_file)
                proc.kill_tree(process)
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    pass
                break
            if stop():
                if asked_at is None:
                    asked_at = time.monotonic()
                    try:
                        stop_file.write_text("1", encoding="utf-8")
                    except OSError:
                        pass
                elif time.monotonic() - asked_at > grace_s:
                    proc.kill_tree(process)
                    process.wait(timeout=30)
                    break
    except BaseException:
        proc.kill_tree(process)
        raise
    finally:
        proc.finished(process)
        reader.join(timeout=5.0)
    answer = _read_json(answer_file)
    shutil.rmtree(work, ignore_errors=True)
    if no_room:
        logger.warning(t("log_round_no_room"), job.get("label", ""))
        return {"failed": t("err_round_no_room"), "release": True,
                "no_room": True}
    if stalled:
        minutes = round((CROWDED_S if stalled == "crowded" else stall_s)
                        / 60)
        if stalled == "crowded":
            logger.warning(t("log_round_crowded"), job.get("label", ""),
                           minutes)
            why = t("err_round_crowded").format(minutes=minutes)
        else:
            logger.warning(t("log_round_stalled"), job.get("label", ""),
                           minutes)
            at = _was_at(here)
            if at:
                logger.warning(t("log_round_was_at"), at)
            why = t("err_round_stalled").format(minutes=minutes)
        return {"failed": why, "release": True, "too_long": True,
                "stalled": stalled}
    if too_long:
        logger.warning(t("log_round_too_long"), job.get("label", ""),
                       round((limit_s or 0) / 60))
        return {"failed": t("err_round_too_long").format(
            minutes=round((limit_s or 0) / 60)), "release": True,
            "too_long": True}
    if isinstance(answer, dict):
        if peak[0] > 0:
            answer["peak_mb"] = round(peak[0])
        return answer
    if stop():
        return {"cancelled": True}
    return {"failed": "the round's process stopped abruptly "
                      f"(exit {process.returncode})", "crashed": True}


#: v1.0.62 (B795): a round past its time that still computes goes on up
#: to this many times its time.
HARD_LIMIT_FACTOR = 3.0


def _still_working(samples: list, now: float, stall_s) -> bool:
    """B795: did the round compute at least :data:`STALL_CPU_S` in the
    last ``stall_s``? (From the samples the progress watch keeps; without
    them: no.)"""
    if not stall_s or not samples:
        return False
    old = [entry for entry in samples if now - entry[0] >= stall_s]
    if not old:
        return False
    return samples[-1][1] - old[-1][1] >= STALL_CPU_S


def _note_memory(pid: int, now: float, peak: list, memory) -> None:
    """B789: keep the most memory the round held (looked at once per
    :data:`STALL_LOOK_S`)."""
    if peak[1] is not None and now - peak[1] < STALL_LOOK_S:
        return
    peak[1] = now
    try:
        held = memory(pid)
    except Exception:  # noqa: BLE001 - a measure only
        held = None
    if held and held > peak[0]:
        peak[0] = float(held)


#: v1.0.60 (B788): how long a round gets to write its stacks.
STACKS_WAIT_S = 10.0


def _ask_stacks(process, stop_file: Path) -> None:
    """Ask a round that is about to be stopped where its threads are
    (``round_runner`` writes them to its output, which goes to the log)."""
    wanted = Path(str(stop_file) + ".dump")
    try:
        wanted.write_text("1", encoding="utf-8")
    except OSError:
        return
    waited = 0.0
    while waited < STACKS_WAIT_S and wanted.exists() and \
            process.poll() is None:
        time.sleep(0.5)
        waited += 0.5


#: v1.0.59 (B780): a round silent this long ...
STALL_S = 15 * 60.0
#: ... that computed less than this many processor seconds meanwhile
#: hangs (a working round computes many minutes in that time; a GPU
#: round still keeps a processor thread busy).
STALL_CPU_S = 3.0
#: How often the processor time is looked at.
STALL_LOOK_S = 30.0
#: B780: the computer counts as fully busy from this share of all its
#: processor time, and a round starved there gets this long.
BUSY_SHARE = 0.9
CROWDED_S = 45 * 60.0
#: B780: the helper itself stood still this long (standby, a restart of
#: Windows that was undone): the watch begins again, and that time does
#: not count towards the round's limit.
PAUSED_GAP_S = 90.0


def _stalled(pid: int, now: float, last_line: float, samples: list,
             stall_s: float, cpu, system=None) -> str:
    """B780: ``"hung"`` when the round has been silent and idle for
    ``stall_s``; ``"crowded"`` when it has been silent and idle for
    :data:`CROWDED_S` while the computer as a whole was nearly fully
    busy (something else took it all - waited for longer, not taken for
    a hang); else ``""``. ``samples`` keeps ``(moment, processor seconds
    of the round, busy and total seconds of the computer)`` between
    calls."""
    if samples and now - samples[-1][0] < STALL_LOOK_S:
        return ""
    used = cpu(pid)
    if used is None:
        return ""
    whole = (system or (lambda: None))() or (None, None)
    samples.append((now, float(used), whole[0], whole[1]))
    longest = max(stall_s, CROWDED_S)
    # keep one sample from before the longest window, drop older ones
    while len(samples) > 1 and now - samples[1][0] >= longest:
        samples.pop(0)
    if now - last_line < stall_s:
        return ""
    old = [entry for entry in samples if now - entry[0] >= stall_s]
    if not old or used - old[-1][1] >= STALL_CPU_S:
        return ""
    start = old[-1]
    if whole[0] is not None and start[2] is not None and \
            whole[1] - start[3] > 0:
        share = (whole[0] - start[2]) / (whole[1] - start[3])
        if share >= BUSY_SHARE:
            older = [entry for entry in samples
                     if now - entry[0] >= CROWDED_S]
            if now - last_line >= CROWDED_S and older and \
                    used - older[-1][1] < STALL_CPU_S:
                return "crowded"
            return ""
    return "hung"


class SnapshotKinds:
    """The handlers of a helper: it knows no kind of round itself - every
    round is done with the code that came with it (:func:`run_round`)."""

    def __init__(self, queue_root: Path, local_root: Path,
                 app_root: Path | None = None,
                 wrap: Callable[[Callable], Callable] | None = None) -> None:
        self.queue_root = Path(queue_root)
        self.local_root = Path(local_root)
        self.app_root = app_root
        self.wrap = wrap

    def _handler(self, job: dict, queue, stop) -> dict:
        from . import work_queue

        try:
            speeds = queue.read_speeds()
        except Exception:  # noqa: BLE001 - no speeds: the long limit
            speeds = {}
        return run_round(job, self.queue_root, stop, self.local_root,
                         self.app_root,
                         limit_s=work_queue.round_limit(speeds, job))

    def wrapped(self, wrap: Callable[[Callable], Callable]
                ) -> "SnapshotKinds":
        """Wrapped once more (v1.0.33: the mixed lane, then the guard
        against faults of the environment): the wraps add up."""
        inner = self.wrap
        both = wrap if inner is None else (lambda handler: wrap(inner(handler)))
        return SnapshotKinds(self.queue_root, self.local_root,
                             self.app_root, both)

    def __contains__(self, kind) -> bool:
        return bool(kind)

    def get(self, kind, default=None):
        if not kind:
            return default
        return self.wrap(self._handler) if self.wrap else self._handler

    def __getitem__(self, kind):
        return self.get(kind)
