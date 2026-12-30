"""Work shared out over the computers in the owner's network (v1.0.18).

The long tests ran on one laptop: 1.5.14 was five days of separating
and listening. The owner has more computers, one with an NVIDIA card,
and a shared folder on the laptop (``\\\\10.0.0.18\\Tools``). This is
the simplest thing that lets them all help: a folder of small jobs.

The laptop (the program, running a test) puts every round of the test
in ``kt_work/jobs`` as one JSON file, with the files it needs next to
it. Any computer running the helper (``tools/helper.py``) - the laptop
itself too - takes one by moving it to ``claimed``, works on it, writes
the answer to ``done`` and takes the next; with nothing to do it waits
until something comes. The laptop gathers the answers into the test as
if it had worked them out itself.

Why a folder and not a server: it needs nothing but the share the owner
already has - no port to open, no service to install, nothing that
talks over the network except Windows file sharing - and every step
leaves a file that can be looked at.

The rules that make it safe:

* **one job, one worker.** Taking a job is a rename, and a rename of a
  file that is already gone fails, so of two computers reaching for
  the same job one gets it and the other takes the next.
* **nothing is lost.** A worker that is working says so every
  :data:`HEARTBEAT_S` seconds, by counting up in a file next to its
  job. The laptop watches that count on its own clock (the computers'
  clocks need not agree): when it has not moved for :data:`STALE_S`,
  the job goes back into the queue. A worker that is stopped puts its
  job back itself.
* **the code travels with the work** (v1.0.32). A job carries the name
  of a copy of the program's code in the queue (:mod:`modules.run_code`)
  and the number of its run; a worker takes a job of any version and does
  it with that copy, in a process of its own. The program and the
  helpers can be updated at any moment: a test that is going on keeps
  the code it began with, until its last round is done.

Standard library only, so a helper that has nothing else yet can read
it.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import statistics
import re
import sys
import shutil
import socket
import threading
import time
from concurrent.futures.process import BrokenProcessPool
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import run_code, site_pace

#: The queue folder's name.
QUEUE_NAME = "kt_work"
#: v1.0.23 (B650): the queue folder lives in the program's ``helper``
#: folder, next to ``install_helper.bat`` (the owner's choice), not next
#: to the program folder in ``Tools``. Helpers of v1.0.20 to v1.0.22 still
#: work in the old place for a while: the program reads their answers
#: from it and tells them to update (see :class:`_Legacy`).
QUEUE_HOME = "helper"
#: How often a working worker says it is still at it. v1.0.28 (B665): the
#: owner's numbers - a sign every five minutes, and half an hour without
#: one counts as stopped: a long round on a busy share was put back while
#: its helper still worked on it.
HEARTBEAT_S = 300.0
#: v1.0.128: the program's own round goes back to the helpers when it takes
#: this many times its expected time, and at least OWN_HANG_LEAST_S.
OWN_HANG_TIMES = 10.0
#: v1.0.130: when the leftovers of a queue folder were last tidied.
_TIDIED: dict = {}
#: v1.0.144: when the lost helpers of a queue folder were last looked for.
_FORGOTTEN: dict = {}
#: v1.0.145: the removed helpers already logged (the web site keeps saying
#: it for a few minutes).
_REMOVED_SAID: set = set()
OWN_HANG_LEAST_S = 1800.0


def own_hang_s(expected: float | None) -> float:
    """How long the program's own round may take before it goes back."""
    return max(OWN_HANG_LEAST_S, OWN_HANG_TIMES * float(expected or 0.0))


def say_where(thread: threading.Thread, job: dict) -> None:
    """v1.0.128: where a round that stood still is, in the log (its
    thread's stack), and that it goes back."""
    import sys
    import traceback

    frame = sys._current_frames().get(thread.ident or -1)
    where = "".join(traceback.format_stack(frame)[-8:]) if frame else "-"
    logging.getLogger(__name__).warning(
        _text("log_own_round_hung"), job.get("label", job.get("id")), where)
#: A claimed job whose worker has not said anything for this long goes
#: back into the queue.
STALE_S = 1800.0
#: v1.0.100: a claim whose worker went on to other things comes back
#: after this long without a beat.
ORPHAN_S = 180.0
#: v1.0.221 (the owner, 4 December: Ede-I fell asleep during an update,
#: the Ninkears are off at night): a claim whose computer said nothing at
#: all - no beat and no status - for this long comes back (not only after
#: :data:`STALE_S`).
GONE_S = 600.0
#: v1.0.100: a .tmp file in the queue this old is a leftover.
TMP_LEFTOVER_S = 3600.0
#: v1.0.28: how often a working worker writes its status (what it does,
#: how long it still takes) - between two signs, for the count and the
#: end time on the laptop.
STATUS_S = 30.0
#: A worker's status older than this: it is gone.
WORKER_FRESH_S = 120.0
#: v1.0.89: a worker's status this old is taken away.
STALE_WORKER_S = 7 * 24 * 3600.0
STALE_EXTRA_S = 24 * 3600.0
#: v1.0.69: a helper through the web site is seen here by way of the
#: relay, which keeps its status this long (``index.php``,
#: KT_WORKER_FRESH_S); its copy here is as fresh as the relay's.
RELAY_FRESH_S = 600.0
#: How long a worker with nothing to do waits before it looks again.
IDLE_S = 15.0
#: Between two looks of the program longer than this, the counts start
#: afresh (see :meth:`Queue.requeue_stale`).
_LOOK_GAP_S = 60.0
#: The exit code of a helper that needs the newer program from the share.
UPDATE_EXIT = 3
#: v1.0.28 (B666): the program's sign that the helpers may stop once
#: there is nothing left for them.
STOP_HELPERS = "stop_helpers.json"
#: v1.0.67: what the owner asks of every helper from the program's
#: buttons "program + helpers": ``{"command": "stop" | "finish" |
#: "before" | "", "moment": <for before>, "at": <when>}``. Never removed
#: (the web site would keep a removed file): taken back is command "".
HELPERS_COMMAND = "helpers_command.json"
#: v1.0.230 (the owner, 4 December: the LLM test on Pav alone, no other
#: lanes or tasks beside it): a computer kept for the rounds marked
#: ``exclusive``; it lapses after its ``until``.
RESERVED = "reserved.json"
#: v1.0.292: an answer nobody took for this long goes aside.
ANSWER_LEFT_S = 3 * 86400.0
#: v1.0.292: the answers read before (path -> ((mtime, size), answer)).
_ANSWERS: dict = {}
_ANSWERS_LOCK = threading.Lock()
#: v1.0.290 (the owner, 16 December: a trial on the processor "zonder
#: andere banen"): a computer that takes nothing but the rounds marked
#: ``exclusive``, on none of its lanes, till its ``until``.
ALONE = "alone.json"
#: v1.0.317 (the owner, 24 December: with a song of priority every other
#: task pauses until it is done): while this file says so, every lane
#: takes only urgent rounds.
PRIORITY = "voorrang.json"
#: v1.0.299 (the owner, 18 December: a pause for x minutes, 60 by
#: default - also so that a "go on" that does not arrive cannot leave a
#: helper paused): the pause of
#: the program and every helper, ``{"until", "at", "minutes"}`` - no lane
#: takes a new round until ``until``; nothing is forgotten, and when the
#: time is up everything goes on by itself.
PAUSE_FILE = "pause.json"
PAUSE_DEFAULT_MIN = 60
#: v1.0.301: the hold of a stop for every helper lasts until it is taken
#: back or the program starts again (a month as the outer end).
HOLD_MIN = 30 * 24 * 60
_PAUSED: dict = {"root": "", "read": 0.0, "until": 0.0}
HELPER_COMMANDS = ("stop", "finish", "before")


#: A job that took its worker down this often is answered as failed
#: instead of taking the next one down too.
MAX_TRIES = 3
#: v1.0.110: a round meant for one computer that hung there this often is
#: answered as failed (no other computer may do it).
PINNED_HANGS = 2
#: v1.0.112: a round for one lane that said nothing this long fails.
PINNED_SILENT_S = 86400.0
#: v1.0.155 (the owner: no messages and no block of a helper silent for
#: more than 3 hours): such a helper is gone; a helper away that long lets
#: its round go (:data:`AWAY_S`).
#: v1.0.156 (the owner: after half an hour no block and no message).
SILENT_SHOW_S = 1800.0
AWAY_S = 3 * 3600.0
PINNED_LOOK_S = 600.0


def version_key(version: str) -> tuple:
    """``"1.0.18"`` -> ``(1, 0, 18)``, to tell newer from older."""
    return tuple(int(part) if part.isdigit() else 0
                 for part in str(version).split("."))


def too_new(job: dict, version: str) -> bool:
    """v1.0.59 (B778): a round of a test begun by a newer program than
    this worker's: it is left until the worker has updated. A worker
    without a version (a test) or a round without one takes it.
    v1.0.155: the round asks for the helper it needs (``helper``), not
    the program's version - the round brings its own code."""
    theirs = str(job.get("helper") or "")
    if not theirs or not version or \
            version_key(version) < version_key(FIRST_OWN_HELPER):
        return False
    return version_key(theirs) > version_key(version)


#: v1.0.155: the first helper with a version of its own; a worker of an
#: earlier version runs its old rules (and updates by them).
FIRST_OWN_HELPER = "1.0.155"


def host_name() -> str:
    return socket.gethostname() or "pc"


def job_id(key: str) -> str:
    """A job's id from what it measures, so the same round is never in
    the queue twice."""
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def _plain(value):
    """What json cannot write itself: numbers of numpy, sets, paths."""
    if hasattr(value, "item"):
        return value.item()
    if isinstance(value, (set, frozenset, tuple)):
        return list(value)
    return str(value)


def _write_json(path: Path, data) -> None:
    """Write whole or not at all: a reader on another computer never
    sees half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    spare = path.with_name(path.name + f".{os.getpid()}.tmp")
    spare.write_text(json.dumps(data, ensure_ascii=False, default=_plain),
                     encoding="utf-8")
    # v1.0.230 (4 December: order.json refused now and then - a helper
    # was reading it at that moment): a few short tries
    for attempt in range(5):
        try:
            os.replace(spare, path)
            return
        except PermissionError:
            if attempt == 4:
                try:
                    spare.unlink()
                except OSError:
                    pass
                raise
            time.sleep(0.2 * (attempt + 1))


def _text(key: str) -> str:
    """A text of the translation table; the key itself where there is
    none (this module also runs where only the standard library is)."""
    try:
        from .translations import t

        return t(key)
    except Exception:  # noqa: BLE001 - a helper without texts
        return key


def queue_folder(program: Path | str) -> Path:
    """The queue folder of the program folder ``program`` (on the laptop
    or, from a helper, on the share): ``helper\\kt_work`` in it
    (v1.0.23, B650)."""
    return Path(program) / QUEUE_HOME / QUEUE_NAME


def old_queue_folder(root: Path | str) -> Path | None:
    """Where the queue was up to v1.0.22 - next to the program folder -
    seen from the queue folder ``root`` of now; ``None`` for a queue that
    is not in a program's helper folder."""
    root = Path(root)
    if root.parent.name.lower() != QUEUE_HOME:
        return None
    return root.parent.parent.parent / QUEUE_NAME


def queue_for(context) -> "Queue":
    """The work queue of an installation: in the program's helper folder,
    on the share, where the helpers find it (v1.0.18; v1.0.23 there)."""
    return Queue(queue_folder(context.paths.root))


def data_root(queue: "Queue") -> Path:
    """Where the test data sets (JamendoLyrics, MUSDB18) are kept, next
    to the queue and never cleared with it."""
    return queue.root.parent / "kt_data"


def card_task(job: dict) -> bool:
    """A task that wants the card (the language model: a script with
    ``card``)."""
    args = ((job or {}).get("payload") or {}).get("args") or {}
    return isinstance(args, dict) and bool(args.get("card"))


def own_task(job: dict) -> bool:
    """v1.0.320: a small task for one computer (the storage's kind, not the
    language model): done while a song has priority too. v1.0.332: a script
    of E.17 without the card (a look at the computer) is one too."""
    return bool(job.get("for")) and job.get("kind") == "storage_task" \
        and not card_task(job) and "LLM" not in str(job.get("label") or "")


def own_tasks_of(queue, host: str) -> int:
    """v1.0.355: the small tasks of ``host`` that wait or are being done."""
    count = 0
    for folder in (queue.jobs, queue.claimed):
        for path in Path(folder).glob("*.json"):
            job = _read_json(path)
            if isinstance(job, dict):
                job = job.get("job", job)
            if isinstance(job, dict) and own_task(job) and \
                    str(job.get("for") or "").lower() == host.lower():
                count += 1
    return count


def _with_murmel(can):
    """``can`` with ``murmel`` once this computer has its access (a flag
    file, cheap to look at); v1.0.317: without it once that is gone."""
    try:
        from . import murmel_trial

        here = murmel_trial.has_access()
    except Exception:  # noqa: BLE001 - as it was
        return can
    if here and "murmel" not in can:
        return sorted(set(can) | {"murmel"})
    if not here and "murmel" in can:
        return sorted(set(can) - {"murmel"})
    return can


def accept_for(capabilities, handlers) -> Callable[[dict], bool]:
    """A worker takes a job whose kind it knows and whose ``needs``
    (``demucs``, ``roformer``, ...) it has."""
    have = set(capabilities)

    def accept(job: dict) -> bool:
        needs = set(job.get("needs") or ())
        # v1.0.281: murmel's login can come while the helper runs (sent
        # from the settings): it may take murmel's rounds from then on
        # v1.0.317: and gone again when murmel said "no access" here
        if "murmel" in needs:
            try:
                from . import murmel_trial

                if murmel_trial.has_access():
                    have.add("murmel")
                else:
                    have.discard("murmel")
            except Exception:  # noqa: BLE001 - without murmel
                pass
        return job.get("kind") in handlers and needs <= have

    return accept


def _version_key(version: str) -> tuple:
    return tuple(int(part) if part.isdigit() else 0
                 for part in str(version).split("."))


def run_version(queue: "Queue", test: str, current: str,
                fresh: bool = False, kinds=None, least: str = "") -> str:
    """The version label a test works with (v1.0.32): that of its run that
    is not finished - it carries on with the code it began with - else the
    current one. ``fresh`` (measure again) gives that run up - v1.0.115:
    and everything it has out (:meth:`Queue.end_run`). ``kinds``: of that
    part of a test with two (C.3 and K.1: reading, last pass)."""
    try:
        # v1.0.128 (10 November: K.1's finishing run of 1.0.123, with 707
        # answers judged by the rules before v1.0.126, waited to be carried
        # on): a run older than ``least`` - the version whose way of
        # working it may not mix with - is given up like "measure again"
        if least and not fresh:
            record = run_code.open_run(queue.root, test, kinds=kinds)
            if record and _version_key(record.get("version", "")) < \
                    _version_key(least):
                logging.getLogger(__name__).info(
                    _text("log_run_too_old"), record.get("seq", "?"), test,
                    record.get("version", ""), least)
                fresh = True
        if fresh:
            for record in run_code.close_runs(queue.root, test, kinds):
                queue.end_run(str(record.get("run") or ""))
            return current
        return run_code.run_version(queue.root, test, current, False, kinds)
    except OSError:
        return current


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


@dataclass
class Queue:
    """The queue folder and what can be done with it."""

    root: Path
    #: B778: the statuses and speeds of one look at the queue
    _reach_cache = None
    #: v1.0.332: ``room(job)`` - is there memory for it on this computer
    #: now (:mod:`modules.round_room`; set by who works on rounds)
    room = None

    def _with_room(self, accept: Callable[[dict], bool]
                   ) -> Callable[[dict], bool]:
        if self.room is None:
            return accept
        return lambda job: accept(job) and self.room(job)

    def look_at_room(self) -> None:
        from . import round_room

        self.room = lambda job: round_room.fits(job, self.peaks())

    @property
    def jobs(self) -> Path:
        return self.root / "jobs"

    @property
    def claimed(self) -> Path:
        return self.root / "claimed"

    @property
    def done(self) -> Path:
        return self.root / "done"

    @property
    def files(self) -> Path:
        return self.root / "files"

    @property
    def workers(self) -> Path:
        return self.root / "workers"

    @property
    def registry(self) -> Path:
        """v1.0.104: where a helper registers itself when it is installed."""
        return self.root / "helpers"

    def register_helper(self, host: str, info: dict) -> None:
        """A helper's registration (name, computer, version, the way it
        works): it is in the lists from the installation on, also before
        it said anything."""
        self.registry.mkdir(parents=True, exist_ok=True)
        _write_json(self.registry / f"{_safe(host)}.json",
                    dict(info, host=host))

    def registered_helpers(self) -> list[dict]:
        found = []
        for path in sorted(self.registry.glob("*.json")):
            data = _read_json(path)
            if isinstance(data, dict) and data.get("host"):
                found.append(data)
        return found

    def ensure(self) -> "Queue":
        for folder in (self.jobs, self.claimed, self.done, self.files,
                       self.workers, self.root / "out"):
            folder.mkdir(parents=True, exist_ok=True)
        return self

    @property
    def speeds_path(self) -> Path:
        return self.root / "speeds.json"

    @property
    def recent_path(self) -> Path:
        return self.root / "speeds_recent.json"

    def read_speeds(self, history: bool = False) -> dict:
        """Per worker per class of job: ``[total seconds, rounds]``.

        v1.0.75 (the owner: "Tijd voor iedere ronde opnieuw berekenen,
        history alleen gebruiken voor initiele weergave"): once a class has
        rounds of the newest version, only those count - per worker its
        last :data:`RECENT_ROUNDS` of that version; a worker without one
        is estimated from the others. The rounds of all time
        (``history``) only count while the newest version has none yet:
        on 21 October 1.5.22 was estimated from 65 rounds of older,
        faster versions (29 min) while its rounds took 42-67."""
        data = _read_json(self.speeds_path)
        data = data if isinstance(data, dict) else {}
        if history:
            return data
        return recent_view(data, _read_json(self.recent_path))

    @property
    def peaks_path(self) -> Path:
        return self.root / "memory.json"

    def note_peak(self, cls: str, peak_mb) -> None:
        """v1.0.60 (B789): the most memory a round of ``cls`` held."""
        try:
            peak = float(peak_mb)
        except (TypeError, ValueError):
            return
        if peak <= 0:
            return
        data = _read_json(self.peaks_path)
        data = data if isinstance(data, dict) else {}
        if peak > float(data.get(cls) or 0):
            data[cls] = round(peak)
            try:
                _write_json(self.peaks_path, data)
            except OSError:
                pass
        # v1.0.140: the last peaks too (see :meth:`peaks`)
        recent = _read_json(self.recent_peaks_path)
        recent = recent if isinstance(recent, dict) else {}
        recent[cls] = (list(recent.get(cls) or []) + [round(peak)])[
            -PEAKS_KEPT:]
        try:
            _write_json(self.recent_peaks_path, recent)
        except OSError:
            pass

    @property
    def recent_peaks_path(self) -> Path:
        return self.root / "memory_recent.json"

    def peaks(self) -> dict:
        """v1.0.140 (14 November: one round of E.7 that held 7.3 GB made
        every round of it ask 10 GB, and the 8 GB computers stood idle):
        per class the :data:`PEAK_SHARE` share of its last peaks when there
        are :data:`PEAKS_LEAST`, else the most it ever held."""
        data = _read_json(self.peaks_path)
        data = dict(data) if isinstance(data, dict) else {}
        recent = _read_json(self.recent_peaks_path)
        for cls, values in (recent.items() if isinstance(recent, dict)
                            else ()):
            values = sorted(float(v) for v in values or () if v)
            if len(values) >= PEAKS_LEAST:
                data[cls] = values[int(PEAK_SHARE * (len(values) - 1))]
        return data

    def ram_need(self, cls: str, peaks: dict | None = None) -> str:
        """B789: the memory capability a round of ``cls`` asks for.
        v1.0.61 (B793): a class not measured yet takes the most any song
        round held (they all make a whole song)."""
        from . import proc

        if peaks is None:
            peaks = self.peaks()
        return proc.ram_need(class_peak(peaks, cls))

    def mark_more_ram(self, job: dict, total_gb: float | None = None
                      ) -> None:
        """v1.0.122: a round whose process died on this computer asks for
        more memory than this computer has (kept in its claim, so it
        stays when it goes back in the line)."""
        from . import proc

        total = proc.total_ram_gb() if total_gb is None else total_gb
        # only a small computer: a big one that crashed did not for lack
        # of memory, and nothing bigger may be there to take it
        if not total or total >= MORE_RAM_BELOW_GB:
            return
        path = self.claimed / f"{job['id']}.json"
        stored = _read_json(path)
        if not isinstance(stored, dict):
            return
        stored["ram_over"] = max(float(stored.get("ram_over") or 0),
                                 float(total))
        try:
            _write_json(path, stored)
        except OSError:
            pass

    def with_ram_need(self, job: dict, peaks: dict | None) -> dict:
        """B793: ``job`` with its memory need as measured NOW (a round
        made before anything was measured asked ``ram12``; once its class
        is measured smaller computers may take it)."""
        from . import proc

        needs = list(job.get("needs") or ())
        over = float(job.get("ram_over") or 0)
        if over:
            # v1.0.122: crashed on a computer of this size: a bigger one
            bigger = next((n for n in proc.RAM_STEPS if n > over + 0.5),
                          proc.RAM_STEPS[-1])
            old = [int(n[3:]) for n in needs if _is_ram(n)]
            need = max(old + [bigger])
            return dict(job, needs=[n for n in needs if not _is_ram(n)]
                        + [f"ram{need}"])
        if not peaks or not any(_is_ram(n) for n in needs):
            return job
        if class_peak(peaks, job_class(job)) is None:
            return job
        need = self.ram_need(job_class(job), peaks)
        return dict(job, needs=[n for n in needs if not _is_ram(n)]
                    + [need])

    def _memory_aware(self, accept: Callable[[dict], bool]
                      ) -> Callable[[dict], bool]:
        peaks = self.peaks() or None
        return lambda job: accept(self.with_ram_need(job, peaks))

    @property
    def noted_path(self) -> Path:
        return self.root / "speeds_noted.json"

    def _noted(self) -> list:
        found = _read_json(self.noted_path)
        return found if isinstance(found, list) else []

    def note_speed(self, worker: str, cls: str, seconds,
                   version: str = "", job_id: str = "") -> None:
        """How long a round of this class took this worker (the program
        writes this, alone, from the answers it takes over); v1.0.75: also
        among the recent rounds, with the version it was made in.
        v1.0.132: ``job_id`` - each round counts once, whether its test
        took the answer or :meth:`note_done_speeds` saw it first."""
        try:
            seconds = float(seconds)
        except (TypeError, ValueError):
            return
        if not worker or seconds <= 0:
            return
        if job_id:
            noted = self._noted()
            if job_id in noted:
                return
            noted.append(job_id)
            try:
                _write_json(self.noted_path, noted[-NOTED_KEPT:])
            except OSError:
                pass
        data = self.read_speeds(history=True)
        total, count = data.setdefault(worker, {}).get(cls, [0.0, 0])
        data[worker][cls] = [total + seconds, count + 1]
        try:
            _write_json(self.speeds_path, data)
        except OSError:
            pass
        recent = _read_json(self.recent_path)
        recent = recent if isinstance(recent, dict) else {}
        rounds = recent.setdefault(worker, {}).setdefault(cls, [])
        rounds.append([round(seconds, 1), _base_version(version)])
        del rounds[:-RECENT_KEPT]
        try:
            _write_json(self.recent_path, recent)
        except OSError:
            pass

    def note_done_speeds(self) -> int:
        """v1.0.132 (the owner: after Pav did its first round of C.8 the
        second had no time yet): the time of every answer in ``done``, also
        of a test that is not running now (its answers wait there until it
        runs; until v1.0.132 only that test counted them). Returns how many
        were new."""
        noted = set(self._noted())
        new = 0
        try:
            files = sorted(self.done.glob("*.json"),
                           key=lambda path: path.stat().st_mtime)
        except OSError:
            return 0
        for path in files[-NOTED_KEPT:]:
            if path.stem in noted:
                continue
            found = _read_json(path)
            if not isinstance(found, dict):
                continue
            job = found.get("job") or {}
            result = found.get("result") or {}
            if not isinstance(job, dict) or not isinstance(result, dict) \
                    or "failed" in result or result.get("cancelled") \
                    or job.get("for"):
                continue
            self.note_speed(str(found.get("worker") or ""), job_class(job),
                            result.get("seconds"),
                            version=str(job.get("version") or ""),
                            job_id=path.stem)
            noted.add(path.stem)
            new += 1
        return new

    def write_where(self) -> None:
        """Who holds this queue: the name and addresses of the computer,
        so a helper can find it again when its address changes."""
        host = host_name()
        addresses = []
        try:
            addresses = sorted(set(socket.gethostbyname_ex(host)[2]))
        except OSError:
            pass
        try:
            from .translations import current_language
            language = current_language()
        except Exception:  # noqa: BLE001 - a helper without texts
            language = ""
        try:
            # v1.0.28 (B659): and the language the program speaks, which
            # the helpers follow.
            # v1.0.95: and the shares through which the helpers reach
            # the program folder (a helper of the web site learns them)
            _write_json(self.root / "laptop.json",
                        {"host": host, "addresses": addresses,
                         "language": language,
                         "shares": own_shares(self.root.parent.parent,
                                              host)})
        except OSError:
            pass

    def ask_helpers_to_stop(self) -> None:
        """v1.0.28 (B666): the helpers may stop once there is nothing
        left for them - the owner's choice in the test panel, written when
        all rounds of the tests are in."""
        try:
            _write_json(self.root / STOP_HELPERS, {"at": time.time()})
        except OSError:
            pass

    def tell_helpers(self, command: str, moment: float | None = None
                     ) -> None:
        """v1.0.67: the owner's stop for every helper (``""`` takes it
        back)."""
        try:
            _write_json(self.root / HELPERS_COMMAND,
                        {"command": command, "moment": moment,
                         "at": time.time()})
        except OSError:
            pass
        # v1.0.301 (the owner, 20 December: everything was meant to be
        # off for reboots and the new storage disk, yet a web helper that
        # was started got work): a stop or a stop after the round is also
        # a hold in the middle (the pause file, without an end) that a
        # helper started later sees first; taken back, or the program
        # started again, it goes
        try:
            if command in ("stop", "finish"):
                self.pause_all(HOLD_MIN, why=command)
            elif command == "" and self.hold_why() in ("stop", "finish"):
                self.resume_all()
        except OSError:
            pass

    def hold_why(self) -> str:
        """Why everything pauses: ``"pause"``, ``"stop"``, ``"finish"``,
        or ``""`` (no pause)."""
        try:
            found = json.loads((self.root / PAUSE_FILE).read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        if not isinstance(found, dict) or \
                float(found.get("until") or 0) <= time.time():
            return ""
        return str(found.get("why") or "pause")

    def reserve(self, host: str, code: str, hours: float) -> None:
        """v1.0.230: ``host`` only for the rounds marked ``exclusive``
        (``""``: free again)."""
        if not host:
            try:
                (self.root / RESERVED).unlink()
            except OSError:
                pass
            return
        _write_json(self.root / RESERVED, {
            "host": host, "code": code, "until": time.time() + hours * 3600})

    def reserved(self) -> dict | None:
        try:
            found = json.loads((self.root / RESERVED).read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(found, dict) or not found.get("host") or \
                float(found.get("until") or 0) < time.time():
            return None
        return found

    def alone(self, host: str, hours: float = 0.0) -> None:
        """v1.0.290: ``host`` does only the rounds marked ``exclusive``,
        also on its extra lanes (``""``: free again)."""
        if not host:
            try:
                (self.root / ALONE).unlink()
            except OSError:
                pass
            return
        _write_json(self.root / ALONE, {"host": host,
                                        "until": time.time() + hours * 3600})

    def kept_host(self, host: str) -> bool:
        """v1.0.332: is this computer kept for one test?"""
        kept = str((self.reserved() or {}).get("host") or "").lower()
        return bool(host) and host.lower() in (
            kept, self.alone_host().lower())

    def priority(self, hours: float = 0.0) -> None:
        """v1.0.317: only urgent rounds for ``hours`` (0: over)."""
        if hours <= 0:
            try:
                (self.root / PRIORITY).unlink()
            except OSError:
                pass
            return
        _write_json(self.root / PRIORITY,
                    {"until": time.time() + hours * 3600})

    def priority_on(self) -> bool:
        try:
            found = json.loads((self.root / PRIORITY).read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            return False
        return isinstance(found, dict) and \
            float(found.get("until") or 0) > time.time()

    def alone_host(self) -> str:
        try:
            found = json.loads((self.root / ALONE).read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            return ""
        if not isinstance(found, dict) or \
                float(found.get("until") or 0) < time.time():
            return ""
        return str(found.get("host") or "")

    def pause_all(self, minutes: float = PAUSE_DEFAULT_MIN,
                  why: str = "pause") -> float:
        """v1.0.299: everything pauses for ``minutes``; the moment it
        ends. v1.0.301: ``why`` - a pause, or the hold of a stop."""
        until = time.time() + max(1.0, float(minutes)) * 60.0
        _write_json(self.root / PAUSE_FILE, {
            "until": until, "at": time.time(), "minutes": float(minutes),
            "why": why})
        _PAUSED.update(root="", read=0.0)
        return until

    def resume_all(self) -> None:
        """v1.0.299: the pause ends now."""
        _write_json(self.root / PAUSE_FILE, {"until": 0, "at": time.time()})
        _PAUSED.update(root="", read=0.0)

    def paused_until(self) -> float:
        """The moment the pause ends, or 0 when there is none (or it is
        over, or the file cannot be read: then work goes on)."""
        try:
            found = json.loads((self.root / PAUSE_FILE).read_text(
                encoding="utf-8"))
            until = float(found.get("until") or 0)
        except (OSError, ValueError, AttributeError, TypeError):
            return 0.0
        return until if until > time.time() else 0.0

    def helpers_command(self, since: float) -> dict | None:
        """The command for the helpers, when it was written after
        ``since`` (on the share's clock, as :meth:`helpers_asked_to_stop`);
        else ``None``. Command ``""``: taken back."""
        path = self.root / HELPERS_COMMAND
        try:
            if path.stat().st_mtime <= since:
                return None
            found = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not isinstance(found, dict) or \
                found.get("command") not in HELPER_COMMANDS + ("",):
            return None
        return found

    def clear_stop_helpers(self) -> None:
        try:
            (self.root / STOP_HELPERS).unlink()
        except OSError:
            pass

    def helpers_asked_to_stop(self, since: float) -> bool:
        """Was the stop written after ``since`` (this worker's start, on
        the clock of the computer that wrote it - compared on the share's
        file time, so clocks need not agree)?"""
        try:
            return (self.root / STOP_HELPERS).stat().st_mtime > since
        except OSError:
            return False

    def out_dir(self, job: str) -> Path:
        """Where a worker leaves the files a job makes besides its
        answer (listening copies)."""
        return self.root / "out" / job

    # -- the program's side -----------------------------------------------

    def known(self, job: str) -> bool:
        """Is this job waiting, being worked on or answered?"""
        return any((folder / f"{job}.json").exists()
                   for folder in (self.jobs, self.claimed, self.done))

    def publish(self, job: dict) -> bool:
        """Put a job in the queue, unless it is already there. A job of
        the same round still waiting from another version or run is
        replaced: left alone, no worker of today would take it and the
        test would wait for it for ever."""
        waiting = self.jobs / f"{job['id']}.json"
        old = _read_json(waiting) if waiting.exists() else None
        if isinstance(old, dict) and (old.get("version") != job["version"]
                                      or old.get("run") != job.get("run")):
            _write_json(waiting, job)
            return True
        if self.known(job["id"]):
            return False
        _write_json(waiting, job)
        return True

    def withdraw_other_versions(self, kind: str, version: str) -> int:
        """Take out the waiting jobs of this kind made by another version
        of the program (a test that was closed without being stopped)."""
        count = 0
        for path in sorted(self.jobs.glob("*.json")):
            job = _read_json(path)
            if isinstance(job, dict) and job.get("kind") == kind and \
                    job.get("version") != version:
                try:
                    path.unlink()
                    count += 1
                except OSError:
                    pass
        return count

    def referenced(self) -> set[str]:
        """The files the waiting and claimed jobs still need."""
        out = set()
        for folder in (self.jobs, self.claimed):
            for path in folder.glob("*.json"):
                job = _read_json(path)
                if isinstance(job, dict):
                    payload = job.get("payload") or {}
                    mix = payload.get("mix")
                    if mix:
                        out.add(Path(mix).parent.as_posix())
                    # v1.0.139 (13 November: E.7 stopped after 12 rounds on
                    # "WinError 3" - C.8 had cleared the "alone" folders it
                    # shares with E.7, whose rounds name a "folder", not a
                    # "mix"): a round's folder counts too
                    folder = payload.get("folder")
                    if folder:
                        out.add(_from_files(str(folder)))
        return out

    def withdraw(self, run: str, keep=()) -> int:
        """Take back the jobs of a run nobody has taken yet (the test was
        stopped). Jobs being worked on finish; their answers are kept for
        the next run. v1.0.108: ``keep`` - jobs that stay."""
        count = 0
        keep = set(keep)
        for path in sorted(self.jobs.glob("*.json")):
            if path.stem in keep:
                continue
            job = _read_json(path)
            if job and job.get("run") == run and job.get("id") not in keep:
                try:
                    path.unlink()
                    count += 1
                except OSError:
                    pass
        return count

    def end_run(self, run: str) -> tuple[int, int]:
        """v1.0.115 (4 November: C.3 gave its run up after the update while
        helpers still worked on its rounds - their answers were thrown
        away and the new run ran beside them): a run given up takes back
        its waiting rounds, and its rounds being worked on are marked
        answered, so their workers stop at once. ``(taken back,
        stopped)``."""
        if not run:
            return 0, 0
        taken = self.withdraw(run)
        stopped = 0
        for path in sorted(self.claimed.glob("*.json")):
            job = _read_json(path)
            if isinstance(job, dict) and str(job.get("run")) == run:
                try:
                    (self.claimed / f"{path.stem}.answered").touch()
                    stopped += 1
                except OSError:
                    pass
        if taken or stopped:
            logging.getLogger(__name__).info(_text("log_run_ended"), run,
                                             taken, stopped)
        return taken, stopped

    def _run_over(self, run) -> bool:
        """v1.0.115: is this run done or given up (looked at once a
        minute)? v1.0.120 (8 November: the check of 1.5.18 for Lenovo came
        back into the line after 1.5.18 had ended, and waited there for
        16 hours): a run without a record that this program began and
        that has ended is over too (a run of an earlier start of the
        program is left alone: its test may still be carried on)."""
        if not run:
            return False
        # v1.0.124 (9 November: K.1's finishing run was closed by K.3 that
        # shared it, and K.1's rounds were taken out of the line over and
        # over while K.1 still handed them out): a run going on in this
        # program is never over, whatever its record says
        if run in ACTIVE_RUNS:
            return False
        if run in ENDED_RUNS:
            try:
                state = run_code.run_state(self.root, run)
            except OSError:
                state = "open"
            if state == "":
                return True
        cache = getattr(self, "_run_states", None)
        if cache is None or time.monotonic() - cache[0] > 60:
            cache = (time.monotonic(), {})
            self._run_states = cache
        if run not in cache[1]:
            try:
                cache[1][run] = run_code.run_state(self.root, run)
            except OSError:
                cache[1][run] = ""
        return cache[1][run] in ("done", "closed")

    def _held_by_working(self, label: str) -> bool:
        """v1.0.115 ("terug in de rij (had: ?)" after a restart): a worker
        that says it works on this round still has it."""
        if not label:
            return False
        try:
            return any(status.get("state") == "working" and
                       status.get("job") == label
                       for status in self.active_workers())
        except Exception:  # noqa: BLE001 - not known: not held
            return False

    def answers(self) -> list[dict]:
        """Every answer lying in ``done``. v1.0.292 (16 December: eight
        loops each read all 218 answers - 31 MB - at every look, and the
        window stood still): an answer read before is taken from memory
        while its file is the same."""
        out = []
        seen = set()
        for path in sorted(self.done.glob("*.json")):
            try:
                facts = path.stat()
            except OSError:
                continue
            key = str(path)
            seen.add(key)
            stamp = (facts.st_mtime, facts.st_size)
            with _ANSWERS_LOCK:
                kept = _ANSWERS.get(key)
            if kept is not None and kept[0] == stamp:
                answer = kept[1]
            else:
                answer = _read_json(path)
                # v1.0.338 (26 December: E.32 waited for hours for a round
                # that was answered, K.1 for eight): read while the helper
                # or the network still held it, an answer was nothing, and
                # that was remembered for as long as the program ran
                if isinstance(answer, dict):
                    with _ANSWERS_LOCK:
                        _ANSWERS[key] = (stamp, answer)
            if isinstance(answer, dict) and "job" in answer:
                out.append(dict(answer))
        with _ANSWERS_LOCK:
            for key in [key for key in _ANSWERS
                        if key.startswith(str(self.done)) and
                        key not in seen]:
                _ANSWERS.pop(key, None)
        return out

    @property
    def feeding_dir(self) -> Path:
        return self.root / "feeding"

    def busy_by_run(self) -> dict:
        """v1.0.195: the rounds claimed now, per run."""
        out: dict = {}
        try:
            paths = list(self.claimed.glob("*.json"))
        except OSError:
            return out
        for path in paths:
            job = _read_json(path)
            if isinstance(job, dict):
                job = job.get("job", job)
                run = str(job.get("run") or "")
                out[run] = out.get(run, 0) + 1
        return out

    def mark_feeding(self, run: str, on: bool) -> None:
        """v1.0.81: a run still puts out rounds (a mark refreshed while it
        does; gone - or old - when it is done)."""
        path = self.feeding_dir / f"{run}.mark"
        try:
            if on:
                if not path.exists() or time.time() - path.stat().st_mtime \
                        > FEEDING_FRESH_S / 4:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(str(time.time()), encoding="utf-8")
            elif path.exists():
                path.unlink()
        except OSError:
            pass

    def still_feeding(self) -> bool:
        """v1.0.81: does a run still put out rounds? Then a round being
        worked on is not twinned: there is just a moment without work,
        not the end of a test (the owner: "Alleen op het einde testen
        door anderen laten overpakken")."""
        try:
            now = time.time()
            return any(now - path.stat().st_mtime < FEEDING_FRESH_S
                       for path in self.feeding_dir.glob("*.mark"))
        except OSError:
            return False

    def take_answer(self, job: str) -> None:
        """An answer taken over by the program leaves the queue."""
        for path in (self.done / f"{job}.json",):
            try:
                path.unlink()
            except OSError:
                pass

    def requeue_stale(self, seen: dict, now: float | None = None) -> list[str]:
        """Put back what a worker stopped answering for. ``seen`` is the
        program's memory between calls: per claimed job the last count
        and when (on this clock) it last moved."""
        now = time.monotonic() if now is None else now
        # The program itself was away (the laptop slept, a long round of
        # its own): every count gets a fresh start instead of all jobs
        # looking silent at once.
        last_look = seen.get("__look__")
        if last_look is not None and now - last_look > _LOOK_GAP_S:
            for job in list(seen):
                if job != "__look__":
                    seen[job] = (seen[job][0], now)
        seen["__look__"] = now
        back = []
        present = set()
        for path in sorted(self.claimed.glob("*.json")):
            job = path.stem
            present.add(job)
            beat = _read_json(self.claimed / f"{job}.alive") or {}
            count = beat.get("beat")
            last = seen.get(job)
            # v1.0.112 (4 November: 92 rounds of K.1 stayed claimed for 4-8
            # hours while every helper waited - the look came less often
            # than _LOOK_GAP_S, so every count started afresh each time):
            # a claim whose files did not change for STALE_S on the wall
            # clock is silent, whatever this memory says
            if last is not None and self._silent_on_disk(job, path) and \
                    not (self.claimed / f"{job}.answered").exists() and \
                    not (self.done / f"{job}.json").exists():
                last = (count, now - STALE_S)
            elif last is None or last[0] != count:
                seen[job] = (count, now)
                continue
            # v1.0.100 (31 October: after a restart of the network six
            # rounds of K.1 stayed claimed for half an hour by lanes that
            # were already doing something else): silent for a few
            # minutes while its worker says it is on another round or
            # waits - put back now
            if (now - last[1] >= ORPHAN_S or
                    now - last[1] >= STALE_S) and \
                    (self.done / f"{job}.json").exists():
                # v1.0.114: answered - the claim is what is left of it
                self._clear_claim(job)
                seen.pop(job, None)
                continue
            if now - last[1] >= ORPHAN_S and \
                    not (self.claimed / f"{job}.answered").exists() and \
                    self._holder_moved_on(beat, path):
                stored = _read_json(path)
                if isinstance(stored, dict) and \
                        self._run_over(stored.get("run")):
                    self._clear_claim(job)
                    seen.pop(job, None)
                    continue
                try:
                    os.replace(path, self.jobs / path.name)
                    self._to_back(path.name)
                    back.append(job)
                except OSError:
                    continue
                self._say_back(path.stem, beat, "moved_on")
                self._forget_beat(job)
                self._unmark_twins(job)
                seen.pop(job, None)
                continue
            if now - last[1] >= STALE_S and \
                    (self.claimed / f"{job}.answered").exists():
                # A twin gave the answer and the first worker is gone:
                # nothing to put back. While it still beats, the marker
                # stays so that it sees it and stops.
                self._clear_claim(job)
                seen.pop(job, None)
                continue
            gone = STALE_S > now - last[1] >= GONE_S and \
                not (self.claimed / f"{job}.answered").exists() and \
                self._holder_gone(beat)
            if now - last[1] >= STALE_S or gone:
                stored = _read_json(path)
                stored = stored if isinstance(stored, dict) else {}
                if self._run_over(stored.get("run")):
                    # v1.0.115: a round of a run that is over never
                    # comes back
                    self._clear_claim(job)
                    seen.pop(job, None)
                    continue
                if not beat.get("worker") and \
                        self._held_by_working(stored.get("label", "")):
                    seen[job] = (count, now)
                    continue
                try:
                    os.replace(path, self.jobs / path.name)
                    self._to_back(path.name)
                    back.append(job)
                except OSError:
                    continue
                self._say_back(job, beat, "gone" if gone else "silent")
                self._forget_beat(job)
                self._unmark_twins(job)
                seen.pop(job, None)
        for job in list(seen):
            if job not in present and job != "__look__":
                seen.pop(job, None)
        self.fail_orphaned_pinned()
        return back

    def _to_back(self, name: str) -> None:
        """v1.0.117 (the owner: a round put back goes to the end of its
        test's list, so it is not taken again at once beside the one still
        on it): the oldest wait first, so it gets the time of now."""
        try:
            os.utime(self.jobs / name, None)
        except OSError:
            pass

    def _say_back(self, job: str, beat: dict, why: str) -> None:
        """v1.0.114: every round put back is written down, with why."""
        stored = _read_json(self.jobs / f"{job}.json")
        label = stored.get("label", job) if isinstance(stored, dict) \
            else job
        logging.getLogger(__name__).info(
            _text("log_round_back"), label, beat.get("worker") or "?",
            _text({"moved_on": "round_back_moved_on",
                   "silent": "round_back_silent",
                   "gone": "round_back_gone"}[why]))

    def fail_orphaned_pinned(self, silent_s: float = PINNED_SILENT_S
                             ) -> list[str]:
        """v1.0.112 (4 November: 1.5.23 waited for rounds of Pav-extra1
        and Pav-extra2, lanes that no longer run): a waiting round meant
        for one lane whose status did not change for ``silent_s`` is
        answered as failed, so its test can end."""
        gone: list[str] = []
        if time.monotonic() - getattr(self, "_orphans_looked", -1e9) < \
                PINNED_LOOK_S:
            return gone
        self._orphans_looked = time.monotonic()
        for path in sorted(self.jobs.glob("*.json")):
            job = _read_json(path)
            if not isinstance(job, dict):
                continue
            # v1.0.120: a waiting round of a run that is over goes
            if self._run_over(job.get("run")):
                try:
                    path.unlink()
                    gone.append(job.get("id", path.stem))
                    logging.getLogger(__name__).info(
                        _text("log_round_of_ended_run"),
                        job.get("label", path.stem))
                except OSError:
                    pass
                continue
            target = str(job.get("for") or "").strip()
            if not target or "," in target or "-" not in target:
                continue                # a computer, or more than one
            # v1.0.297 (17 December: EDE-1PY1TM4 never got the murmel key
            # - its name has a dash, so it was taken for a lane whose
            # status file did not exist): a computer is not a lane
            if not is_lane_name(target) and \
                    not (self.workers / f"{target}.json").exists():
                continue
            status = self.workers / f"{target}.json"
            try:
                silent = time.time() - status.stat().st_mtime
            except OSError:
                silent = silent_s
            # v1.0.113: an extra lane takes light rounds only - a heavier
            # round meant for one never gets done
            from . import extra_lanes

            extra = extra_lanes.is_extra(target.rsplit("-", 1)[-1]) and \
                job_class(job) not in extra_lanes.LIGHT_DEFAULT
            if silent < silent_s and not extra:
                continue
            try:
                os.replace(path, self.claimed / path.name)
            except OSError:
                continue
            why = _text("queue_pinned_extra").format(worker=target) \
                if extra else _text("queue_pinned_gone").format(
                    worker=target, hours=round(silent_s / 3600))
            self.finish(job, {"failed": why}, "program", "cpu")
            gone.append(job["id"])
        return gone

    def _silent_on_disk(self, job: str, path: Path) -> bool:
        """Neither the claim nor its beat changed for :data:`STALE_S`."""
        try:
            moments = [path.stat().st_mtime]
            for mark in (".alive", OWNER_MARK):
                side = self.claimed / f"{job}{mark}"
                if side.exists():
                    moments.append(side.stat().st_mtime)
        except OSError:
            return False
        return time.time() - max(moments) >= STALE_S

    def _holder_gone(self, beat: dict) -> bool:
        """v1.0.221: is the computer of the worker that holds this claim
        silent - none of its lanes said anything lately (asleep, off)?"""
        holder = str(beat.get("worker") or "")
        if not holder or holder.endswith(OWN_LANE):
            return False
        host = host_of(holder)
        try:
            statuses = self._holders
        except AttributeError:
            statuses = None
        if statuses is None or time.monotonic() - statuses[0] > 30:
            statuses = (time.monotonic(), {
                str(status.get("worker", "")): status
                for status in self.active_workers()})
            self._holders = statuses
        return not any(host_of(worker) == host for worker in statuses[1])

    def _holder_moved_on(self, beat: dict, path: Path) -> bool:
        """Is the worker that holds this claim alive and on something
        else (waiting, or another round)?"""
        holder = str(beat.get("worker") or "")
        # the program's own lane does more than its status line says
        if not holder or holder.endswith(OWN_LANE):
            return False
        # v1.0.317 (24 December: 152 of 177 rounds put back as "on
        # something else" were the Ninkears' - a helper by the web site
        # holds the next rounds while it works on one, and never beats):
        # the relay's own claims go back by the relay, not here
        if beat.get("token") == "relay":
            return False
        try:
            statuses = self._holders
        except AttributeError:
            statuses = None
        if statuses is None or time.monotonic() - statuses[0] > 30:
            statuses = (time.monotonic(), {
                str(status.get("worker", "")): status
                for status in self.active_workers()})
            self._holders = statuses
        status = statuses[1].get(holder)
        if not status:
            return False
        if status.get("state") in ("waiting", "stopped"):
            return True
        job = _read_json(path) or {}
        label = str(job.get("label") or "")
        current = str(status.get("job") or "")
        return status.get("state") == "working" and bool(label) and \
            bool(current) and not label.endswith(current) and \
            not current.endswith(label)

    def active_workers(self, fresh_s: float = WORKER_FRESH_S) -> list[dict]:
        """The workers that said something lately, by their own count:
        a worker writes its status every few seconds, and one whose file
        has not changed on the share for ``fresh_s`` is gone. The file
        time is the share's, so clocks need not agree."""
        self._tidy_leftovers()
        out = []
        found = []
        for path in sorted(self.workers.glob("*.json")):
            try:
                found.append((path, path.stat().st_mtime))
            except OSError:
                continue
        # On the share's clock: a computer whose own clock runs behind
        # would otherwise take workers that are gone for alive.
        now = max([time.time()] + [moment for _path, moment in found])
        for path, moment in found:
            age = now - moment
            # v1.0.89: a status nobody wrote for a week is a computer that
            # left (Pav-gpu still "worked" on a round of 23 September)
            # v1.0.293: an extra lane silent for a day is gone too (they
            # stood "working" on rounds of runs long over)
            if age > STALE_WORKER_S or (age > STALE_EXTRA_S and
                                        "-extra" in path.stem):
                try:
                    path.unlink()
                except OSError:
                    pass
                continue
            status = _read_json(path)
            if not isinstance(status, dict):
                continue
            limit = max(fresh_s, RELAY_FRESH_S) if status.get("via_relay") \
                else fresh_s
            if age <= limit:
                out.append(status)
        return out

    def silent_holders(self, fresh_s: float = WORKER_FRESH_S,
                       within_s: float = SILENT_SHOW_S) -> list[dict]:
        """v1.0.117 (the owner: "Zorg dat duidelijk is wat waar bezig is"
        - LAPTOP's lanes fell silent at 20:34 on a round each, and only the
        rounds put back half an hour later said so): workers silent for
        more than ``fresh_s`` whose last word was that they work on a
        round, with the round and since when."""
        out = []
        now = time.time()
        for path in sorted(self.workers.glob("*.json")):
            try:
                moment = path.stat().st_mtime
            except OSError:
                continue
            if not fresh_s < now - moment <= within_s:
                continue
            status = _read_json(path)
            if isinstance(status, dict) and \
                    status.get("state") == "working" and status.get("job"):
                out.append({"worker": str(status.get("worker", path.stem)),
                            "job": str(status["job"]), "since": moment})
        return out

    #: v1.0.144 (the owner, 15 November: a laptop that lies in pieces was
    #: reported for days): a helper not heard of for this long is lost - its
    #: registration, statuses and times go; a helper of the web site after
    #: :data:`LOST_WEB_S` (the site revokes its key then). One that comes
    #: back is there again with its first status.
    LOST_S = 7 * 24 * 3600.0
    LOST_WEB_S = 21 * 24 * 3600.0

    def _last_heard(self) -> dict:
        """Per computer (lower case): when it was last heard of and whether
        through the web site - its newest status, else its registration."""
        heard: dict = {}
        for path in self.workers.glob("*.json"):
            try:
                moment = path.stat().st_mtime
            except OSError:
                continue
            status = _read_json(path)
            web = isinstance(status, dict) and bool(status.get("via_relay"))
            host = path.stem.rsplit("-", 1)[0].lower()
            old = heard.get(host, (0.0, False))
            heard[host] = (max(old[0], moment), old[1] or web)
        for path in self.registry.glob("*.json"):
            entry = _read_json(path)
            if not isinstance(entry, dict) or not entry.get("host"):
                continue
            host = str(entry["host"]).lower()
            try:
                moment = time.mktime(time.strptime(str(entry.get("at", "")),
                                                   "%Y-%m-%d %H:%M"))
            except (ValueError, OverflowError):
                try:            # no time of its own: when it was written
                    moment = path.stat().st_mtime
                except OSError:
                    continue
            web = str(entry.get("via", "")) == "web"
            old = heard.get(host, (0.0, False))
            heard[host] = (max(old[0], moment), old[1] or web)
        return heard

    def lost_helpers(self, now: float | None = None) -> list[str]:
        """The computers not heard of for :data:`LOST_S` (the web site's:
        :data:`LOST_WEB_S`); never the program's own."""
        now = time.time() if now is None else now
        own = host_name().lower()
        return sorted(host for host, (moment, web) in
                      self._last_heard().items() if host != own and
                      now - moment > (self.LOST_WEB_S if web else
                                      self.LOST_S))

    def forget_lost(self, now: float | None = None) -> list[str]:
        """The lost helpers gone (:meth:`forget`), logged once; which."""
        lost = self.lost_helpers(now)
        if lost:
            self.forget(lost)
            logging.getLogger(__name__).info(_text("log_helpers_lost"),
                                             ", ".join(lost))
        return lost

    def say_removed(self, host: str) -> None:
        """v1.0.145 (the owner: removing a helper is reported back): the
        helper taken off its computer says so - its registration goes and
        a status "removed" tells the program."""
        try:
            (self.registry / f"{_safe(host)}.json").unlink()
        except OSError:
            pass
        try:
            _write_json(self.workers / f"{_safe(host)}-removed.json",
                        {"worker": f"{host}-removed", "state": "removed",
                         "why": "removed", "at": time.time()})
        except OSError:
            pass

    def forget_removed(self) -> list[str]:
        """v1.0.145: the helpers that said they were removed, forgotten at
        once (logged once each); which."""
        removed = sorted({path.stem.rsplit("-", 1)[0].lower()
                          for path in self.workers.glob("*-removed.json")})
        if removed:
            self.forget(removed)
            new = [host for host in removed if host not in _REMOVED_SAID]
            _REMOVED_SAID.update(new)
            if new:
                logging.getLogger(__name__).info(
                    _text("log_helpers_removed"), ", ".join(new))
        return removed

    def forget(self, hosts) -> None:
        """Registration, statuses and times of these computers gone."""
        gone = {str(host).lower() for host in hosts}

        def theirs(name: str) -> bool:
            return name.rsplit("-", 1)[0].lower() in gone

        for path in list(self.registry.glob("*.json")):
            data = _read_json(path)
            if isinstance(data, dict) and \
                    str(data.get("host", "")).lower() in gone:
                try:
                    path.unlink()
                except OSError:
                    pass
        for path in list(self.workers.glob("*.json")):
            if theirs(path.stem):
                try:
                    path.unlink()
                except OSError:
                    pass
        for path in (self.speeds_path, self.recent_path):
            data = _read_json(path)
            if isinstance(data, dict) and any(theirs(k) for k in data):
                try:
                    _write_json(path, {k: v for k, v in data.items()
                                       if not theirs(k)})
                except OSError:
                    pass

    def silent_workers(self, fresh_s: float = WORKER_FRESH_S,
                       within_s: float = SILENT_SHOW_S
                       ) -> list[tuple[str, int]]:
        """v1.0.104 (the owner: not every helper shows): the workers that
        wrote a status within ``within_s`` but not within the time that
        counts, with the minutes since, not those that stopped nicely and
        not the extra lanes. This says who is missing from the window and
        for how long."""
        found = []
        heard = set()
        self.forget_removed()
        if time.time() - _FORGOTTEN.get(str(self.root), 0.0) >= 3600.0:
            _FORGOTTEN[str(self.root)] = time.time()
            self.forget_lost()
        for path in sorted(self.workers.glob("*.json")):
            heard.add(path.stem.rsplit("-", 1)[0].lower())
        # v1.0.104: registered at the installation, never heard since
        for entry in self.registered_helpers():
            host = str(entry["host"])
            # v1.0.155: registered longer ago than within_s: not shown
            try:
                fresh = time.time() - (self.registry / f"{_safe(host)}.json"
                                       ).stat().st_mtime <= within_s
            except OSError:
                fresh = False
            if host.lower() not in heard and fresh:
                found.append((f"{host} ({entry.get('via', '?')})", -1))
        for path in sorted(self.workers.glob("*.json")):
            try:
                age = time.time() - path.stat().st_mtime
            except OSError:
                continue
            status = _read_json(path)
            if not isinstance(status, dict) or age > within_s:
                continue
            limit = max(fresh_s, RELAY_FRESH_S) if status.get("via_relay") \
                else fresh_s
            lane = str(status.get("worker", path.stem)).rsplit("-", 1)[-1]
            from . import extra_lanes

            if age > limit and status.get("state") != "stopped" and \
                    not extra_lanes.is_extra(lane):
                found.append((str(status.get("worker", path.stem)),
                              int(age // 60)))
        return found

    #: v1.0.95: leftovers older than this go (a status file half written,
    #: the beat of a round that is long gone).
    LEFTOVER_S = 24 * 3600.0
    #: v1.0.149: a beat without its round is gone after an hour.
    BEAT_LEFTOVER_S = 3600.0

    def _tidy_leftovers(self) -> None:
        """At most once an hour: ``.tmp`` files of statuses that were never
        put in place (a reader held the file on Windows) and ``.alive``
        beats without their round, older than an hour (v1.0.149; was a
        day)."""
        now = time.time()
        # v1.0.130: per folder, not per object - ``queue_for`` makes a new
        # object every time, so this ran at nearly every look at the helpers
        if now - _TIDIED.get(str(self.root), 0.0) < 3600.0:
            return
        _TIDIED[str(self.root)] = now
        try:
            leftovers = list(self.workers.glob("*.tmp")) + [
                beat for beat in self.claimed.glob("*.alive")
                if not beat.with_suffix(".json").exists()] + [
                mark for mark in self.claimed.glob(f"*{OWNER_MARK}")
                if not mark.with_suffix(".json").exists()]
            # v1.0.100 (31 October: 430 of them since 1 October): the
            # half-written files of the claims, the queue and the speeds
            # are gone after an hour
            temporary = [path for folder in (self.root, self.claimed,
                                             self.jobs, self.done)
                         for path in folder.glob("*.tmp")]
        except OSError:
            return
        for path, limit in [(p, self.BEAT_LEFTOVER_S if p.suffix == ".alive"
                             else self.LEFTOVER_S) for p in leftovers] + \
                [(p, TMP_LEFTOVER_S) for p in temporary]:
            try:
                if now - path.stat().st_mtime > limit:
                    path.unlink()
            except OSError:
                pass
        # v1.0.292 (16 December: 200 answers of C.11's run of 6 December
        # were read at every look): an answer nobody took for
        # :data:`ANSWER_LEFT_S` goes aside, with its files
        aside = self.root / "_to_delete" / \
            f"answers_{time.strftime('%Y%m%d')}"
        try:
            old = [path for path in self.done.glob("*.json")
                   if now - path.stat().st_mtime > ANSWER_LEFT_S]
        except OSError:
            old = []
        for path in old:
            try:
                aside.mkdir(parents=True, exist_ok=True)
                shutil.move(str(path), str(aside / path.name))
                out = self.out_dir(path.stem)
                if out.is_dir():
                    shutil.move(str(out), str(aside / f"out_{path.stem}"))
            except OSError:
                continue

    # -- v1.0.105: helpers shut out of a kind of round for one test ----------

    #: how long what is shut out is trusted before the folder is read again
    EXCLUDE_LOOK_S = 10.0
    #: v1.0.113 (4 November: Pav stayed shut out of E.10's murmel rounds
    #: after the cause - no access to the model - was put right): a
    #: computer is shut out of a kind of round for this long, then it may
    #: try again (a second fault shuts it out again)
    #: v1.0.129 (10 November, the owner: "Zorg dat helpers minder snel
    #: worden uitgesloten" - BarWin10 waited for work): an hour (was
    #: three), and only after SHUT_OUT_AFTER faults of the kind in the test
    EXCLUDE_KEEP_S = 3600.0
    SHUT_OUT_AFTER = 3

    @property
    def excluded_dir(self) -> Path:
        return self.root / "excluded"

    def exclude(self, run: str, worker: str, cls: str, why: str = "") -> None:
        """v1.0.105 (the owner: a helper on which a round hung does no more
        rounds of that kind in the same test): one file per test, computer
        and kind. All lanes of the computer count - it is the computer that
        is too slow or too small."""
        if not run or not cls:
            return
        host = host_of(worker)
        path = self.excluded_dir / \
            f"{_safe(run)}__{_safe(host)}__{_safe(cls)}.json"
        before = _read_json(path) if path.exists() else None
        count = 1
        if isinstance(before, dict) and time.time() - float(
                before.get("at") or 0) <= self.EXCLUDE_KEEP_S:
            count = int(before.get("count") or 1) + 1
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            _write_json(path, {"run": run, "host": host, "class": cls,
                               "why": why, "at": time.time(),
                               "count": count})
        except OSError:
            return
        self._excluded_seen = None

    def excluded(self, run: str) -> set[tuple[str, str]]:
        """``{(host, class)}`` shut out of ``run``."""
        now = time.monotonic()
        seen = getattr(self, "_excluded_seen", None)
        if seen is not None and now - seen[0] < self.EXCLUDE_LOOK_S:
            table = seen[1]
        else:
            table = {}
            try:
                files = list(self.excluded_dir.glob("*.json"))
            except OSError:
                files = []
            for path in files:
                record = _read_json(path)
                if not isinstance(record, dict):
                    continue
                if time.time() - float(record.get("at") or 0) > \
                        self.LEFTOVER_S:
                    try:
                        path.unlink()
                    except OSError:
                        pass
                    continue
                if time.time() - float(record.get("at") or 0) > \
                        self.EXCLUDE_KEEP_S or int(
                            record.get("count") or 1) < self.SHUT_OUT_AFTER:
                    continue
                table.setdefault(str(record.get("run")), set()).add(
                    (str(record.get("host", "")).lower(),
                     str(record.get("class", ""))))
            self._excluded_seen = (now, table)
        return set(table.get(str(run), ()))

    def is_excluded(self, worker: str, job: dict) -> bool:
        run = str(job.get("run") or "")
        if not run:
            return False
        return (host_of(worker).lower(), job_class(job)) in \
            self.excluded(run)

    def forgive(self, worker: str) -> int:
        """v1.0.129: a helper that starts (anew - after a change of its
        settings, say) is shut out of nothing; how many it was."""
        host = _safe(host_of(worker))
        gone = 0
        try:
            for path in self.excluded_dir.glob(f"*__{host}__*.json"):
                try:
                    path.unlink()
                    gone += 1
                except OSError:
                    pass
        except OSError:
            pass
        self._excluded_seen = None
        return gone

    def clear_excluded(self, run: str) -> None:
        """The test is over: what was shut out in it is free again."""
        try:
            for path in self.excluded_dir.glob(f"{_safe(run)}__*.json"):
                try:
                    path.unlink()
                except OSError:
                    pass
        except OSError:
            pass
        self._excluded_seen = None

    def stopped_workers(self, keep_s: float = 12 * 3600.0) -> list[dict]:
        """v1.0.90: the helpers that stopped neatly lately, with why and
        when - so a helper that stopped is told apart from one that
        went missing."""
        out = []
        now = time.time()
        for path in sorted(self.workers.glob("*.json")):
            status = _read_json(path)
            if not isinstance(status, dict) or \
                    status.get("state") != "stopped" or \
                    str(status.get("worker", "")).endswith(OWN_LANE):
                continue
            # v1.0.100 (the owner): an extra lane that stopped is not
            # reported
            if str(status.get("worker", "")).rsplit("-", 1)[-1] \
                    .startswith("extra"):
                continue
            moment = status.get("stopped_at")
            if not isinstance(moment, (int, float)):
                try:
                    moment = path.stat().st_mtime
                except OSError:
                    continue
            if now - float(moment) <= keep_s:
                out.append(dict(status, stopped_at=float(moment)))
        return out

    def stopped_after_update(self, min_s: float = 300.0,
                             keep_s: float = SILENT_SHOW_S) -> list[dict]:
        """v1.0.105 (BarWin10 stayed stopped after an update that could not
        run): the computers that stopped for an update ``min_s`` or more
        ago and have not said anything since - ``[{"worker", "minutes"}]``,
        one per computer."""
        now = time.time()
        alive = set()
        for status in self.active_workers():
            if status.get("state") != "stopped":
                alive.add(host_of(str(status.get("worker", ""))).lower())
        found: dict[str, dict] = {}
        for status in self.stopped_workers(keep_s):
            if status.get("why") != "update":
                continue
            worker = str(status.get("worker", ""))
            host = host_of(worker).lower()
            age = now - float(status["stopped_at"])
            if host in alive or age < min_s:
                continue
            if host not in found or age < found[host]["age"]:
                found[host] = {"worker": worker, "age": age,
                               "minutes": int(age // 60)}
        return sorted(found.values(), key=lambda item: item["worker"])

    # -- the worker's side ----------------------------------------------------

    def claim(self, worker: str, version: str,
              accept: Callable[[dict], bool] = lambda job: True,
              stretch: bool = False, top: bool = False
              ) -> tuple[dict | None, bool]:
        """Take a job this worker can do, of any version (v1.0.32:
        the round brings its own code). Returns ``(job, newer)``; ``newer``
        is kept for the callers and is always False now. The job comes
        back with a ``token``: this claim, so that a worker whose job was
        given to another meanwhile does not undo the other's claim.

        v1.0.151 (the owner: "zware taken eerst ... alleen op machines die
        het aan kunnen. Die staan bovenaan. Kleine machines aan kleinere
        taken ... die werken van onder naar boven", "Geen rondes op prio
        meer, alleen gewicht"): the waiting rounds in order of their
        weight (:func:`weight_order`); a computer at the ``top`` takes
        from the heaviest down, the others from the lightest up."""
        newer = False
        found = []
        if stretch:
            # v1.0.140 (the owner: a computer that is not approved for the
            # memory of a round may do it when it has nothing else; when it
            # fails, an approved one does it): the memory need left out
            plain = accept
            accept = lambda job: plain(_without_ram(job))  # noqa: E731
        else:
            accept = self._memory_aware(accept)      # v1.0.61 (B793)
        accept = self._with_room(accept)
        # v1.0.71: one look at the folder (on Windows the times come with
        # it - no extra question per file over the share), every job read
        # once per change
        for path, moment in self.waiting_files():
            job = self._waiting_job(path, moment)
            if isinstance(job, dict):
                found.append((0.0, moment, path.name, path, job))
        # v1.0.54 (B761): a round meant for the computer that made that
        # song last time is left to it while it is there - the same song
        # on another computer scores 2.4 points apart (median) on the
        # same code; only when nothing else is left and it waited
        # PREFER_WAIT_S does another take it.
        alive = None
        try:
            weights = class_weights(self.read_speeds())
        except OSError:
            weights = {}
        # v1.0.197 (the owner: the helper a framework that does not change
        # with every idea): the order the program put down
        # (:mod:`modules.round_order`); only without it the helper's own
        ordered = program_order(self.root, found, top)
        if ordered is None:
            ordered = weight_order(found, weights, top,
                                   self.busy_by_run()
                                   if _shared_place(found) else None)
        # v1.0.216 (the owner, 3 December: "Rondes die op de kaart kunnen
        # krijgen voorrang die pc"): the lane with the card takes the
        # rounds for the card first
        if os.environ.get("KT_CARD_LANE") == "1":
            ocr_card = os.environ.get("KT_OCR_ON_CARD") == "1"
            ordered = [item for item in ordered
                       if card_job(item[4], ocr_card)] + \
                [item for item in ordered
                 if not card_job(item[4], ocr_card)]
        # v1.0.267: an extra lane takes the rounds that wait for the
        # sites first (one a computer; the others there do the reading)
        from . import extra_lanes

        if extra_lanes.is_extra(str(worker).rsplit("-", 1)[-1]):
            # v1.0.283 (15 December: Pav's extra lane took C.16's task of
            # the card): a task for the card is never an extra lane's
            ordered = [item for item in ordered if not card_task(item[4])]
            ordered = [item for item in ordered if job_class(item[4]) in
                       extra_lanes.ONE_AT_A_TIME] + \
                [item for item in ordered if job_class(item[4]) not in
                 extra_lanes.ONE_AT_A_TIME]
        # v1.0.230: a computer kept for one test takes only its rounds
        # (v1.0.290: or kept alone for a trial); v1.0.332 (the owner, 25
        # December: Pav begins extra lanes beside the language model, that
        # is not meant to be; the one exception is work on the storage):
        # its extra lanes take its own small tasks only
        if self.kept_host(host_of(worker)):
            extra = extra_lanes.is_extra(str(worker).rsplit("-", 1)[-1])
            ordered = [item for item in ordered if (
                own_task(item[4]) if extra else item[4].get("exclusive"))]
        # v1.0.317: a song of priority - urgent rounds only, everything
        # else waits (an urgent round waiting is enough too)
        # v1.0.320 (24 December, looked over again: the language model's
        # task of the song itself was not urgent, so no lane took it and
        # everything stood still): only the file pauses the rest - an
        # urgent round alone goes first -, and a computer's own small
        # tasks (a key, a check) go on
        if self.priority_on():
            ordered = [item for item in ordered if item[4].get("urgent")
                       or own_task(item[4])]
        else:
            ordered.sort(key=lambda item: not item[4].get("urgent"))
        ordered = network_order(self.root, ordered, host_of(worker))
        # a check of this very computer (``for``) is no round of a test:
        # it is done when it comes, not after the work it would check
        ordered = [item for item in ordered if item[4].get("for")
                   and addressed_to(item[4], worker)] + \
            [item for item in ordered if not (item[4].get("for") and
                                              addressed_to(item[4], worker))]
        # v1.0.59 (B778): rounds of a newer program wait for the update
        newer = any(too_new(item[4], version) for item in ordered
                    if addressed_to(item[4], worker))
        ordered = [item for item in ordered if not too_new(item[4], version)]
        self._reach_cache = None
        for patient in (True, False):
            claimed = self._claim_from(ordered, worker, accept, patient,
                                       alive)
            if claimed is not None:
                if stretch:
                    claimed["stretch"] = True
                    try:
                        _write_json(self.claimed / f"{claimed['id']}.json",
                                    {key: value for key, value in
                                     claimed.items() if key != "token"})
                    except OSError:
                        pass
                return claimed, newer
            alive = alive if alive is not None else set()
        return None, newer

    def prefer_wait_s(self, prefer: str, name: str, ordered) -> float:
        """B778: about how long until computer ``prefer`` could begin
        the waiting round ``name``: what it still has of its own round,
        plus a round for every round meant for it that waits before this
        one. Unknown speeds count as :data:`PREFER_GUESS_S` a round."""
        if self._reach_cache is None:
            self._reach_cache = ({str(st.get("worker", "")).lower(): st
                                  for st in self.active_workers()},
                                 self.read_speeds())
        statuses, speeds = self._reach_cache
        status = statuses.get(prefer) or {}
        wait = 0.0
        if status.get("state") == "working":
            left = status.get("left_s")
            wait = float(left) if isinstance(left, (int, float)) \
                and left > 0 else PREFER_GUESS_S / 2.0
        worker = str(status.get("worker") or prefer)
        for _order, _moment, other, _path, job in ordered:
            if other == name:
                break
            if str(job.get("prefer") or "").lower() != prefer:
                continue
            took = estimate(speeds, worker, job_class(job))
            wait += took if took else PREFER_GUESS_S
        return wait

    def _alive_names(self) -> set[str]:
        return {str(status.get("worker", "")).lower()
                for status in self.active_workers()}

    def _claim_from(self, ordered, worker: str, accept, patient: bool,
                    alive):
        now = time.time()
        for _order, moment, _name, path, job in ordered:
            if not addressed_to(job, worker) or not accept(job):
                continue
            prefer = str(job.get("prefer") or "").lower()
            if prefer and prefer != worker.lower():
                if patient:
                    if alive is None:
                        alive = self._alive_names()
                    # v1.0.59 (B778): left to it only when it gets to it
                    # soon; a computer with hours of its own rounds ahead
                    # does not hold this one up
                    if prefer in alive and \
                            self.prefer_wait_s(prefer, path.name, ordered) \
                            <= PREFER_REACH_S:
                        continue
                elif now - moment < PREFER_WAIT_S:
                    continue
            if self.waits_for_others(job):
                continue
            # v1.0.353: the lyrics sites by one at a time per location
            if job_class(job) in site_pace.SEAT_CLASSES and \
                    not site_pace.seat_free(self.root):
                continue
            target = self.claimed / path.name
            try:
                os.rename(path, target)
            except OSError:
                continue            # someone else was first
            # v1.0.117 (4 November: 22 rounds put back the moment a helper
            # took them - the claim kept the time of the waiting round,
            # which waited over half an hour): the claim is new now
            try:
                os.utime(target, None)
            except OSError:
                pass
            # v1.0.100: two lanes of one computer both "won" the same
            # rename over the share (31 October); the mark is made once
            if not self._own(job.get("id") or path.stem, worker):
                continue
            job = _whole_job(target, job)
            _WAITING.pop(str(path), None)
            if job is None:             # not to be read now: back in line
                try:
                    (self.claimed / f"{path.stem}{OWNER_MARK}").unlink()
                    os.replace(target, path)
                except OSError:
                    pass
                continue
            # Marks of an earlier claim of the same round (a re-run of it)
            # are not about this claim.
            for suffix in (".answered",) + TWIN_MARKS:
                try:
                    (self.claimed / f"{job['id']}{suffix}").unlink()
                except OSError:
                    pass
            job["tries"] = int(job.get("tries", 0)) + 1
            job.pop("stretch", None)        # v1.0.140: this claim's own
            job["token"] = f"{worker}-{os.getpid()}-{time.time_ns()}"
            try:
                _write_json(target, {key: value for key, value in
                                     job.items() if key != "token"})
            except OSError:
                pass
            self.heartbeat(job["id"], worker, 0, job["token"])
            return job
        return None

    def _own(self, jid: str, worker: str) -> bool:
        """Make the owner mark of a claim, only if no other claim made it
        just now."""
        mark = self.claimed / f"{jid}{OWNER_MARK}"
        for _attempt in range(2):
            try:
                handle = os.open(mark, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                try:
                    if time.time() - mark.stat().st_mtime < OWNER_FRESH_S:
                        return False
                    mark.unlink()
                except OSError:
                    return False
                continue
            except OSError:
                return True             # no marks here: as before
            try:
                os.write(handle, str(worker).encode("utf-8", "replace"))
            finally:
                os.close(handle)
            return True
        return False

    def waits_for_others(self, job: dict) -> bool:
        """v1.0.23: a round that needs the answers of others first (a
        blend, the rounds of its parts - ``after``) waits while one of
        them is still waiting or being worked on."""
        for other in job.get("after") or ():
            name = f"{other}.json"
            try:
                if (self.jobs / name).exists() or \
                        (self.claimed / name).exists():
                    return True
            except OSError:
                return True
        return False

    def waiting_files(self) -> list[tuple[Path, float]]:
        """v1.0.71: the waiting jobs as ``(path, modification time)``, in
        one look at the folder; what the cache knows of jobs that are gone
        is forgotten."""
        out = []
        try:
            with os.scandir(self.jobs) as entries:
                for entry in entries:
                    if not entry.name.endswith(".json"):
                        continue
                    try:
                        moment = entry.stat().st_mtime
                    except OSError:
                        continue
                    out.append((self.jobs / entry.name, moment))
        except OSError:
            return []
        prefix = str(self.jobs)
        if FROM_LINE["on"]:
            self._fill_from_line(out)
        names = {str(path) for path, _moment in out}
        for key in [key for key in _WAITING
                    if key.startswith(prefix) and key not in names]:
            _WAITING.pop(key, None)
        return out

    def _fill_from_line(self, files: list) -> None:
        """v1.0.352: the rounds not known yet from the program's one file
        (:data:`LINE`), when there are many."""
        new = {path.name: (path, moment) for path, moment in files
               if (_WAITING.get(str(path)) or (None,))[0] != moment}
        if len(new) < LINE_LEAST:
            return
        found = _read_json(self.root / LINE)
        if not isinstance(found, dict):
            return
        for name, row in found.items():
            path, moment = new.get(name) or (None, None)
            if path is None or not isinstance(row, list) or len(row) != 2 \
                    or not isinstance(row[1], dict) or \
                    abs(float(row[0]) - moment) > 0.01:
                continue
            _WAITING[str(path)] = (moment, row[1])

    def _waiting_job(self, path: Path, moment: float | None = None):
        """A waiting job, read once per change: a lane looks at every
        waiting job after each round, and on the share that is a read
        per job. v1.0.71: the cache was emptied whenever it held 5000 -
        with 5610 rounds of C.3 waiting every job was read again at every
        look, over the share by every helper."""
        moment = _mtime(path) if moment is None else moment
        known = _WAITING.get(str(path))
        if known is not None and known[0] == moment:
            return known[1]
        job = _read_json(path)
        if isinstance(job, dict):
            if len(_WAITING) > WAITING_CACHE:
                _WAITING.clear()
            _WAITING[str(path)] = (moment, job)
        return job

    def owns(self, job: dict) -> bool:
        """Is this claim still the worker's own? (Not when the job was
        given to another meanwhile.)"""
        beat = _read_json(self.claimed / f"{job['id']}.alive") or {}
        return beat.get("token") == job.get("token")

    def heartbeat(self, job: str, worker: str, count: int,
                  token: str = "") -> None:
        try:
            _write_json(self.claimed / f"{job}.alive",
                        {"worker": worker, "beat": count, "token": token})
        except OSError:
            pass                    # the share is away for a moment

    def finish(self, job: dict, answer: dict, worker: str,
               device: str) -> None:
        """The answer, and the job out of ``claimed``. A twin (see
        :meth:`claim_twin`) that answered first wins: then this answer
        is dropped."""
        if job.get("twin"):
            self._finish_twin(job, answer, worker, device)
            return
        owned = self.owns(job) if job.get("token") else True
        if owned and not self._win(job["id"], worker):
            self._clear_claim(job["id"])    # a twin answered first
            return
        if not owned and self.answered(job["id"]):
            return
        record = {key: value for key, value in job.items()
                  if key not in ("token", "twin")}
        _write_json(self.done / f"{job['id']}.json",
                    {"job": record, "result": answer, "worker": worker,
                     "device": device})
        # v1.0.117: put back meanwhile - the answer is here, so it leaves
        # the waiting list
        try:
            (self.jobs / f"{job['id']}.json").unlink()
        except OSError:
            pass
        if not owned:
            return                  # another took it over; leave theirs
        self._clear_claim(job["id"])

    def answered(self, job: str) -> bool:
        try:
            return (self.claimed / f"{job}.answered").exists()
        except OSError:
            return False            # the share is away for a moment

    def withdrawn(self, job: str) -> bool:
        """v1.0.149 (17 November: MiniPC3-extra2 worked on a round of C.9
        two hours after C.9 had ended): the round is gone - no claim, not
        waiting, no answer (its run ended and took it out). Not when the
        share is away."""
        try:
            if not self.claimed.is_dir():
                return False
            return not (self.claimed / f"{job}.json").exists() and \
                not (self.jobs / f"{job}.json").exists() and \
                not self._answered_already(job)
        except OSError:
            return False

    def _win(self, job: str, worker: str) -> bool:
        """The one answer of a round that a twin works on too: whoever
        makes the mark first. Made before the answer is written, so two
        answers can never both count."""
        try:
            handle = os.open(self.claimed / f"{job}.answered",
                             os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        except OSError:
            return True             # cannot mark: answer as before
        try:
            os.write(handle, json.dumps({"by": worker}).encode("utf-8"))
        finally:
            os.close(handle)
        return True

    def _finish_twin(self, job: dict, answer: dict, worker: str,
                     device: str) -> None:
        jid = job["id"]
        self._unmark_twin(job)
        if "failed" in answer or answer.get("cancelled") or \
                not (self.claimed / f"{jid}.json").exists() or \
                not self._win(jid, worker):
            return                  # the first worker is done or did it
        if not (self.claimed / f"{jid}.json").exists():
            # The first worker finished (and cleared) in between.
            try:
                (self.claimed / f"{jid}.answered").unlink()
            except OSError:
                pass
            return
        record = {key: value for key, value in job.items()
                  if key not in ("token", "twin")}
        _write_json(self.done / f"{jid}.json",
                    {"job": record, "result": answer, "worker": worker,
                     "device": device})

    def claim_twin(self, worker: str, version: str,
                   accept: Callable[[dict], bool],
                   faster: Callable[[dict, dict], bool]) -> dict | None:
        """At the end of a test: do a job another worker is on too, when
        that is worth it (``faster(job, beat)``). v1.0.55 (B765): up to
        two twins per job (:data:`TWIN_MARKS`), the longest-running job
        first; the first good answer counts and the others stop."""
        # v1.0.320: no second go at other rounds while a song has priority
        if self.priority_on():
            return None
        found = []
        accept = self._with_room(self._memory_aware(accept))
        for path in self.claimed.glob("*.json"):
            jid = path.stem
            if self.answered(jid):
                continue
            beat = _read_json(self.claimed / f"{jid}.alive") or {}
            # v1.0.140 (the owner: the approved computers share out the
            # rounds of the small ones first, one each; a second twin only
            # when every such round has one, again spread): the rounds a
            # computer took beyond its memory first, the fewest twins
            # first, then the longest running
            stored = _read_json(path) or {}
            twins = sum(1 for mark in TWIN_MARKS
                        if (self.claimed / f"{jid}{mark}").exists())
            found.append((twins, 0 if stored.get("stretch") else 1,
                          -float(beat.get("beat") or 0), jid, path, beat))
        for *_order, jid, path, beat in sorted(found):
            marks = [self.claimed / f"{jid}{mark}" for mark in TWIN_MARKS]
            taken = [mark for mark in marks if mark.exists()]
            if len(taken) >= len(marks) or any(
                    _mark_owner(mark) == worker for mark in taken):
                continue
            job = _read_json(path)
            if not isinstance(job, dict) or too_new(job, version) \
                    or beat.get("worker") == worker or not accept(job) \
                    or not addressed_to(job, worker) \
                    or job_class(job) in site_pace.SEAT_CLASSES \
                    or not faster(job, beat):
                continue
            for mark in marks:
                if mark.exists():
                    continue
                try:
                    handle = os.open(mark, os.O_CREAT | os.O_EXCL |
                                     os.O_WRONLY)
                    os.write(handle, worker.encode("utf-8"))
                    os.close(handle)
                except OSError:
                    continue
                job["twin"] = True
                job["twin_mark"] = mark.name[len(jid):]
                job["token"] = f"twin-{worker}-{os.getpid()}"
                return job
        return None

    def _unmark_twin(self, job: dict) -> None:
        mark = job.get("twin_mark") or ".twin"
        try:
            (self.claimed / f"{job['id']}{mark}").unlink()
        except OSError:
            pass

    def _unmark_twins(self, jid: str) -> None:
        for mark in TWIN_MARKS:
            try:
                (self.claimed / f"{jid}{mark}").unlink()
            except OSError:
                pass

    def _clear_claim(self, job: str) -> None:
        # v1.0.114 (4 November: 26 rounds done twice in a day): a claim
        # that cannot go at once (a reader holds it on the share) is tried
        # again; when it stays, its mark "answered" stays too, so that it
        # is never put back as a silent round
        claim = self.claimed / f"{job}.json"
        for attempt in range(5):
            try:
                claim.unlink()
                break
            except FileNotFoundError:
                break
            except OSError:
                time.sleep(0.2 * (attempt + 1))
        kept = claim.exists()
        if kept:
            logging.getLogger(__name__).info(_text("log_claim_kept"), job)
            try:
                (self.claimed / f"{job}.answered").touch()
            except OSError:
                pass
        for suffix in (".alive", OWNER_MARK) + TWIN_MARKS + \
                (() if kept else (".answered",)):
            try:
                (self.claimed / f"{job}{suffix}").unlink()
            except OSError:
                pass

    def drop_beat(self, job: str) -> None:
        """v1.0.149: the beat and mark of a round that is gone."""
        for suffix in (".alive", OWNER_MARK):
            try:
                (self.claimed / f"{job}{suffix}").unlink()
            except OSError:
                pass

    def _answered_already(self, job: str) -> bool:
        """v1.0.114: is there an answer to this claim (waiting in
        ``done``, or marked)?"""
        try:
            return (self.done / f"{job}.json").exists() or \
                (self.claimed / f"{job}.answered").exists()
        except OSError:
            return True

    def note_hang(self, job: dict) -> int:
        """v1.0.110: one more time this claimed round hung; how often."""
        path = self.claimed / f"{job['id']}.json"
        try:
            stored = _read_json(path)
            if not isinstance(stored, dict):
                return int(job.get("hangs", 0)) + 1
            stored["hangs"] = int(stored.get("hangs", 0)) + 1
            _write_json(path, stored)
            return stored["hangs"]
        except (OSError, ValueError, TypeError):
            return int(job.get("hangs", 0)) + 1

    def release(self, job: dict, count_try: bool = True) -> None:
        """Back into the queue: the worker was stopped. ``count_try``
        False (v1.0.23): it was not the round's fault (the heat), so the
        claim is not counted against it."""
        if job.get("twin"):
            self._unmark_twin(job)
            return
        if self.answered(job["id"]):
            self._clear_claim(job["id"])
            return
        if job.get("token") and not self.owns(job):
            return
        if not count_try:
            try:
                path = self.claimed / f"{job['id']}.json"
                stored = _read_json(path)
                if isinstance(stored, dict):
                    stored["tries"] = max(0, int(stored.get("tries", 1)) - 1)
                    _write_json(path, stored)
            except (OSError, ValueError, TypeError):
                pass
        try:
            os.replace(self.claimed / f"{job['id']}.json",
                       self.jobs / f"{job['id']}.json")
            self._to_back(f"{job['id']}.json")
        except OSError:
            pass
        self._forget_beat(job["id"])

    def status(self, worker: str, state: str, device: str,
               job: dict | None = None, done: int = 0,
               left_s: float | None = None, can=(),
               lanes: int = 1, version: str = "",
               offered: str = "", leaving: bool = False,
               why: str = "") -> None:
        # v1.0.95: kept, so that it can be said again (refresh_status)
        self._said = ((worker, state, device, job, done, left_s, can, lanes,
                       version, offered, leaving, why), time.monotonic())
        # v1.0.98: what kind of round the load of this computer belongs to
        try:
            from . import load_watch

            load_watch.busy(job_class(job) if state == "working" and job
                            else "")
        except Exception:  # noqa: BLE001 - a measure
            pass
        try:
            _write_json(self.workers / f"{_safe(worker)}.json",
                        {"worker": worker, "host": host_name(),
                         "state": state, "device": device, "done": done,
                         "job": (job or {}).get("label", ""),
                         # v1.0.249: a task the computer is kept for
                         "exclusive": bool((job or {}).get("exclusive")),
                         "class": job_class(job) if job else "",
                         # v1.0.317: what the round uses (murmel, Whisper,
                         # Demucs, ...), for the helper's window
                         "uses": uses_of(job) if job else [],
                         # v1.0.57 (B774): when the round began
                         "since": (job or {}).get("began_at"),
                         # B777: when it should be done
                         "until": (job or {}).get("until"),
                         "left_s": left_s, "can": sorted(can),
                         "lanes": max(1, int(lanes)),
                         "version": version,
                         # v1.0.59 (B778): the version it waits for
                         "offered": offered,
                         # v1.0.55 (B764): the room it has left
                         "free_gb": _free_gb(),
                         # v1.0.60 (B792): whether it reaches the store
                         "store": _store_reached(),
                         # v1.0.192: where it looked for it
                         "store_at": _store_at(),
                         # v1.0.98: how hard the computer works
                         "load": _load_now(),
                         # v1.0.75: it waits because the rounds there are
                         # are too big for it - the next test may begin
                         "leaving": bool(leaving),
                         # v1.0.90: what the program does besides its
                         # own round (preparing, handing out, finishing)
                         "doing": doing_now() if str(worker).endswith(
                             OWN_LANE) else "",
                         # v1.0.90: a neat stop and why (stop, finish,
                         # before, update, switch, ended)
                         "why": why,
                         "stopped_at": time.time() if state == "stopped"
                         else None,
                         # v1.0.296: the open half of the computer's key
                         # pair - what is sealed with it only it can open
                         "seal_key": _seal_key()})
        except OSError:
            pass                    # the share is away for a moment

    def refresh_status(self, older_s: float) -> bool:
        """v1.0.95 (the owner: not every active helper was shown): the
        last status said again when it is older than ``older_s`` - while a
        worker looks through a long line of rounds or works on a long one
        it said nothing for minutes, and the window took it for gone."""
        said = getattr(self, "_said", None)
        if said is None or time.monotonic() - said[1] < older_s:
            return False
        self.status(*said[0])
        return True

    def _forget_beat(self, job: str) -> None:
        for suffix in (".alive", OWNER_MARK):
            try:
                (self.claimed / f"{job}{suffix}").unlink()
            except OSError:
                pass


#: v1.0.61 (B793): the classes of rounds that make a whole song (Demucs,
#: Whisper, both aligners): one measured stands for the others.
SONG_ROUNDS = ("jam:", "own:", "alone:")


def _is_ram(need: str) -> bool:
    return str(need).startswith("ram") and str(need)[3:].isdigit()


def _without_ram(job: dict) -> dict:
    """v1.0.140: ``job`` without its memory need."""
    return dict(job, needs=[n for n in job.get("needs") or ()
                            if not _is_ram(n)])


def class_peak(peaks, cls: str) -> float | None:
    """B793: the most memory rounds of ``cls`` held; for a song round
    not measured yet the most of any song round; else ``None``."""
    if not isinstance(peaks, dict):
        return None
    if peaks.get(cls):
        return float(peaks[cls])
    if str(cls).startswith(SONG_ROUNDS):
        found = [float(v) for k, v in peaks.items()
                 if str(k).startswith(SONG_ROUNDS) and v]
        return max(found) if found else None
    return None


def _store_reached() -> bool | None:
    from . import result_store

    if result_store.root() is None:
        return None
    return result_store.reachable()


def _store_at() -> str:
    from . import result_store

    found = result_store.root()
    return "" if found is None else str(found)


def _free_gb() -> float | None:
    from . import disk

    free = disk.home_free_gb()
    return None if free is None else round(free, 1)


#: Waiting jobs as last read: path -> (modification time, job).
_WAITING: dict[str, tuple[float, dict]] = {}
#: v1.0.352: on a helper (:data:`LINE`); so many rounds new to a lane.
FROM_LINE = {"on": False}
LINE_LEAST = 10
#: v1.0.71: how many it holds at most (was 5000, below what C.3 put out).
WAITING_CACHE = 50000


#: v1.0.100 (K.1 of 31 October: one round of its finishing done four
#: times at once - a helper saw the waiting folder empty for a moment and
#: the class had no known speed): rounds of these kinds are never twinned;
#: they are short, and a round left behind comes back after STALE_S.
NO_TWIN_CLASSES = frozenset({"vid:finish", "cdg:finish"})
#: v1.0.100: a claim is a job's own as long as its owner mark says so; a
#: mark older than this is of an earlier claim of the same round.
OWNER_MARK = ".owner"
OWNER_FRESH_S = 120.0
#: v1.0.140: the memory a class of rounds asks for: this share of its
#: last :data:`PEAKS_KEPT` peaks, once there are :data:`PEAKS_LEAST`.
PEAK_SHARE = 0.9
PEAKS_KEPT = 30
PEAKS_LEAST = 5
#: v1.0.140: a worker with nothing it is approved for takes a round
#: beyond its memory.
STRETCH = True
#: v1.0.55 (B765): the marks of the twins of a job - at most this many
#: other workers do a round at the end of a test.
TWIN_MARKS = (".twin", ".twin2")


def _mark_owner(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


#: v1.0.352: a lane that looks through the line longer than this waits.
LOOKING_S = 20.0
#: B761: how long a round waits for the computer it is meant for.
PREFER_WAIT_S = 20 * 60
#: v1.0.59 (B778): a round meant for a busy computer is left to it only
#: when that computer would begin it within this long.
PREFER_REACH_S = 20 * 60
#: B778: a round of a class nobody measured counts as this long.
PREFER_GUESS_S = 30 * 60


def addressed_to(job: dict, worker: str, here: bool = True) -> bool:
    """A round for one computer (``for``, v1.0.21: a check) is taken only
    by a lane of that computer."""
    target = str(job.get("for") or "").strip().lower()
    if not target:
        return True
    # v1.0.96: more than one computer, "MainPC,Pav" (the aligner trial)
    mine = (worker.lower(), worker.lower().rsplit("-", 1)[0]) + (
        (host_name().lower(),) if here else ())
    return any(name.strip() in mine for name in target.split(","))


def job_class(job: dict | None) -> str:
    """What a job's time is compared by: rounds of one class take about
    as long on one computer."""
    if not job:
        return ""
    if not job.get("class") and job.get("kind") == "separation_round":
        # v1.0.21: a round of 1.5.14 made by v1.0.18 has no class of its
        # own; its way is the class, as v1.0.19 gives it.
        way = (job.get("payload") or {}).get("way")
        if way:
            return f"sep:{way}"
    return str(job.get("class") or job.get("kind") or "")


def expected_of(job: dict, smart) -> float | None:
    """How long a round should take: v1.0.260 (the owner: the language
    model's task showed "verwacht klaar ?") what the task says of itself
    (``expect_s``, a task unlike others of its kind), else what this
    computer took for its kind."""
    try:
        own = float(job.get("expect_s") or 0)
    except (TypeError, ValueError):
        own = 0.0
    if own > 0:
        return own
    return smart.mine(job_class(job))


def end_at(began_at: float | None, expected: float | None) -> str:
    """v1.0.58 (B777): the expected end of a round as ``HH:MM``, from
    when it began and how long this computer takes; "?" when unknown."""
    if began_at is None or expected is None:
        return "?"
    return time.strftime("%H:%M", time.localtime(float(began_at)
                                                 + float(expected)))


#: v1.0.75: the rounds of the newest version an estimate is made of, per
#: worker and class, and how many are kept.
RECENT_ROUNDS = 3
RECENT_KEPT = 10


def _base_version(version) -> str:
    """``1.0.75`` of a run version such as ``1.0.75`` or ``1.0.75.r2``."""
    found = re.match(r"\d+(?:\.\d+){1,2}", str(version or ""))
    return found.group(0) if found else ""


def recent_view(history: dict, recent) -> dict:
    """:meth:`Queue.read_speeds` as it counts now: per class the newest
    version with rounds decides; see there."""
    if not isinstance(recent, dict):
        return history
    newest: dict[str, tuple] = {}
    for table in recent.values():
        if not isinstance(table, dict):
            continue
        for cls, rounds in table.items():
            for _seconds, version in _rounds(rounds):
                if version:
                    key = tuple(int(n) for n in version.split("."))
                    if key > newest.get(cls, ()):
                        newest[cls] = key
    out = {worker: dict(table) for worker, table in history.items()
           if isinstance(table, dict)}
    for cls, key in newest.items():
        version = ".".join(str(n) for n in key)
        for worker in set(out) | set(recent):
            table = recent.get(worker)
            mine = [seconds for seconds, made in _rounds(
                table.get(cls) if isinstance(table, dict) else None)
                if made == version][-RECENT_ROUNDS:]
            row = out.setdefault(worker, {})
            if mine:
                row[cls] = [float(sum(mine)), len(mine)]
            else:
                row.pop(cls, None)
    return {worker: table for worker, table in out.items() if table}


def _rounds(rounds) -> list[tuple[float, str]]:
    out = []
    for item in rounds if isinstance(rounds, list) else []:
        try:
            out.append((float(item[0]), str(item[1] or "")))
        except (TypeError, ValueError, IndexError):
            continue
    return out


def estimate(speeds: dict, worker: str, cls: str) -> float | None:
    """How long a round of ``cls`` takes ``worker``, from what it and the
    others did: its own mean when it did one, otherwise the class's mean
    over the others scaled by how fast this worker is on the classes they
    share. ``None`` when nothing is known."""
    def mean(entry):
        total, count = entry
        return total / count if count else None

    own = speeds.get(worker, {})
    if cls in own and mean(own[cls]):
        return mean(own[cls])
    if not own:
        # v1.0.132 (the owner: there are examples enough to say something
        # for a first round too): a computer nothing is known of takes
        # what the others took, as it is
        others = sorted(mean(table[cls]) for table in speeds.values()
                        if cls in table and mean(table[cls]))
        if others:
            return others[len(others) // 2]
        return _family(speeds, cls, lambda name: 1.0)
    # v1.0.69 (the owner's "meter"): what the others took, each brought
    # back to this computer by how the two compare - the first that
    # finishes a new kind of round sets the time for everyone, and every
    # next one makes it better.
    others = []
    for name, table in speeds.items():
        if name == worker or cls not in table or not mean(table[cls]):
            continue
        others.append(mean(table[cls]) * relative_speed(speeds, worker,
                                                        name))
    if not others:
        # v1.0.132: a kind of round nobody did yet: the rounds of the same
        # family ("alone:cdg" -> "alone:*"), brought back to this computer
        return _family(speeds, cls, lambda name: relative_speed(
            speeds, worker, name), own)
    others.sort()
    return others[len(others) // 2]


def _family(speeds: dict, cls: str, scale, own: dict | None = None
            ) -> float | None:
    """v1.0.132: the middle time of the rounds of ``cls``'s family (the
    part before ":"), this computer's own first, else the others' scaled
    by ``scale(name)``; ``None`` when that family is not known either."""
    family = str(cls).split(":", 1)[0] + ":"
    if family == ":" or ":" not in str(cls):
        return None

    def means(table: dict) -> list:
        return [total / count for name, (total, count) in table.items()
                if str(name).startswith(family) and count]

    mine = means(own or {})
    if mine:
        mine.sort()
        return mine[len(mine) // 2]
    found = []
    for name, table in speeds.items():
        values = means(table)
        if values:                      # v1.0.362: looked up once a worker
            by = scale(name)
            found += [value * by for value in values]
    if not found:
        return None
    found.sort()
    return found[len(found) // 2]


def relative_speed(speeds: dict, worker: str, other: str) -> float:
    """v1.0.69: how long ``worker`` takes against ``other`` (2.0 = twice
    as long): over the classes both did, else through what each did
    against everyone (:func:`speed_index`), else as long."""
    def mean(entry):
        total, count = entry
        return total / count if count else None

    mine, theirs = speeds.get(worker, {}), speeds.get(other, {})
    ratios = sorted(mean(mine[c]) / mean(theirs[c]) for c in mine
                    if c in theirs and mean(mine[c]) and mean(theirs[c]))
    if ratios:
        return ratios[len(ratios) // 2]
    a, b = speed_index(speeds, worker), speed_index(speeds, other)
    if a and b:
        return a / b
    return 1.0


def expected_left(status: dict, speeds: dict,
                  now: float | None = None) -> float | None:
    """v1.0.69: how long a worker still needs for its round: what it said
    itself, else what its class takes it (:func:`estimate`) minus how
    long it is on it - so a round that began before anything of its kind
    was known gets a time as soon as one is known."""
    if status.get("state") != "working":
        return None
    left = status.get("left_s")
    if isinstance(left, (int, float)) and left > 0:
        return float(left)
    took = estimate(speeds, str(status.get("worker", "")),
                    str(status.get("class") or ""))
    since = status.get("since")
    if took is None or not isinstance(since, (int, float)):
        return None
    now = time.time() if now is None else now
    return max(0.0, took - (now - float(since)))


def speed_index(speeds: dict, worker: str) -> float | None:
    """v1.0.31: how slow this worker is against the others, as one
    number (1.0 = as the others, 2.0 = twice as long): the median, over
    the classes of round both did, of its mean against theirs - so a
    class it never did can be told from what it did do. ``None`` when it
    shares no class with anyone."""
    def mean(entry):
        total, count = entry
        return total / count if count else None

    ratios = []
    for shared, entry in speeds.get(worker, {}).items():
        mine = mean(entry)
        theirs = [mean(table[shared]) for name, table in speeds.items()
                  if name != worker and shared in table
                  and mean(table[shared])]
        if mine and theirs:
            ratios.append(mine / (sum(theirs) / len(theirs)))
    if not ratios:
        return None
    ratios.sort()
    return ratios[len(ratios) // 2]


#: v1.0.44 (B723): a round may take this many times as long as rounds of
#: its class usually take the slowest worker, and at least this long,
#: before its own worker stops it and hands it on; with no time known yet,
#: this long.
LIMIT_FACTOR = 4.0
LIMIT_MIN_S = 1800.0
#: v1.0.50: the slowest worker may take this times its own usual time.
SLOWEST_FACTOR = 1.5
LIMIT_UNKNOWN_S = 3 * 3600.0
#: ... and at the end of a test an idle worker does a round with it once
#: it has taken this many times as long (and at least this long).
OVERDUE_FACTOR = 2.0
OVERDUE_MIN_S = 1200.0


def _class_means(speeds: dict, job: dict) -> list[float]:
    cls = job_class(job)
    return [entry[0] / entry[1] for per in speeds.values()
            if isinstance(per, dict)
            for name, entry in per.items()
            if name == cls and isinstance(entry, list) and len(entry) == 2
            and entry[1]]


def round_limit(speeds: dict, job: dict) -> float:
    """How long a round may run before it counts as hanging (B723)."""
    means = _class_means(speeds, job)
    if not means:
        return LIMIT_UNKNOWN_S
    # v1.0.50: four times what a usual worker takes, and the slowest one
    # its own time and a half - four times the slowest let a round of the
    # Probook (39 min usually) hang for eight hours because BarWin10 takes
    # two on the same class
    return max(LIMIT_MIN_S, LIMIT_FACTOR * statistics.median(means),
               SLOWEST_FACTOR * max(means))


def overdue(speeds: dict, job: dict, elapsed: float) -> bool:
    """Has a round taken far longer than rounds of its class do (B723)?"""
    means = _class_means(speeds, job)
    if not means:
        return elapsed >= LIMIT_UNKNOWN_S / 2
    # v1.0.50: against a usual worker, not the slowest (a twin costs only
    # an idle worker's time)
    return elapsed >= max(OVERDUE_MIN_S,
                          OVERDUE_FACTOR * statistics.median(means))


#: A worker leaves a round to another when that one is expected to be
#: done with it this much sooner (and at the end, twins when this much).
_FASTER_SHARE = 0.8
#: v1.0.57 (B772): a worker that left waiting rounds to others this long
#: takes them itself.
IDLE_TAKE_S = 10 * 60.0
#: v1.0.55 (B765): a worker of unknown speed twins a round with more than
#: this left.
TWIN_UNKNOWN_LEFT_S = 20 * 60.0
#: How long what the helpers said is trusted before it is read again.
_LOOK_S = 20.0
#: v1.0.38: a worker does not take a round it would finish more than this
#: after the others are done with everything that waits (the owner: a
#: slow computer may not be the last one busy, or only a few minutes).
_LATE_SLACK_S = 300.0
#: v1.0.75 (the owner: "priority first, big rounds not for the slow
#: computers, small ones right away for them"): a round is big when even
#: the fastest computer that can do it takes this long ...
BIG_S = 20 * 60.0
#: ... and a computer is slow for it when it takes this many times as
#: long as that one. Such a computer leaves the round to the faster ones
#: always (1.5.16 on v1.0.74: MiniPC3 and BarWin10 took 7 to 9 hours a
#: song where Pav took 72 minutes, and the test waited for them), and
#: says so in its status - then the next test may begin already, so it
#: has small rounds to do (``leaving``, :func:`spare_waiting`).
SLOW_FACTOR = 2.5


class Smart:
    """Who takes what at the end of a test (v1.0.19).

    The owner's wish: a slow computer should not get the last round and
    keep the test waiting. Each worker knows from the answers how long
    each class of round takes every worker (:meth:`Queue.note_speed`).
    While there is plenty to do, everybody takes work. When no more
    rounds wait than there are workers that would finish one sooner -
    counting the time they still need for the round they are on - a slow
    worker leaves them to those. And when nothing waits at all, a worker
    that is idle does a round another is still on too, if it would be
    done with it well before; the first good answer counts.
    """

    def __init__(self, queue: Queue, worker: str,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.queue = queue
        self.worker = worker
        self.clock = clock
        self._seen_at = -1e9
        self._speeds: dict = {}
        self._workers: list[dict] = []
        self._plan: float | None = None
        self._plan_at = None
        #: B772: since when this worker left waiting rounds to others
        self._idle_since: float | None = None
        #: v1.0.75: it left a big round at its last look (too slow for it)
        self.left_big = False

    def _look(self) -> None:
        if self.clock() - self._seen_at < _LOOK_S:
            return
        self._seen_at = self.clock()
        self._speeds = self.queue.read_speeds()
        self._workers = [status for status in self.queue.active_workers()
                         if status.get("worker") != self.worker]

    def on_top(self) -> bool:
        """v1.0.151: is this one of the big computers (they take the
        heaviest rounds first)?"""
        self._look()
        return on_top(self._speeds, self.worker,
                      [str(status.get("worker", "")) for status in
                       self._workers
                       if status.get("state") in ("waiting", "working")])

    def mine(self, cls: str) -> float | None:
        self._look()
        return estimate(self._speeds, self.worker, cls)

    def others_done(self) -> float | None:
        """v1.0.38: when the other workers would be done with everything
        that waits - every round to whoever of them would finish it
        first, counting what they are on now. ``None`` when a round waits
        that none of them can do (then it is not left to them)."""
        if self._plan_at == self._seen_at:
            return self._plan
        self._plan_at = self._seen_at
        slots = []
        for status in self._workers:
            if status.get("state") == "working":
                # v1.0.57 (B772): a worker past its own estimate (time left
                # 0) or without one is not about to be free - nobody knows
                # when it is; it is no slot to leave rounds to
                left = status.get("left_s")
                if left is None or float(left) <= 0:
                    continue
                busy = float(left)
            elif status.get("state") == "waiting":
                busy = 0.0
            else:
                continue
            for lane in range(max(1, int(status.get("lanes", 1) or 1))):
                slots.append([busy if lane == 0 else 0.0, status])
        if not slots:
            self._plan = None
            return None
        for path, moment in sorted(self.queue.waiting_files()):
            job = self.queue._waiting_job(path, moment)
            if not isinstance(job, dict):
                continue
            cls = job_class(job)
            best = None
            for slot in slots:
                theirs = self._theirs(slot[1], job, cls)
                if theirs is not None and (best is None or
                                           slot[0] + theirs < best[0]):
                    best = (slot[0] + theirs, slot)
            if best is None:
                self._plan = None
                return None
            best[1][0] = best[0]
        self._plan = max(slot[0] for slot in slots)
        return self._plan

    def too_big(self, job: dict) -> bool:
        """v1.0.75: a big round (:data:`BIG_S`) this worker is slow for
        (:data:`SLOW_FACTOR`) while another that can do it is not."""
        if job.get("for"):
            return False
        self._look()
        cls = job_class(job)
        mine = estimate(self._speeds, self.worker, cls)
        if mine is None:
            return False
        others = [theirs for status in self._workers
                  if status.get("state") in ("waiting", "working")
                  for theirs in [self._theirs(status, job, cls)]
                  if theirs is not None]
        if not others:
            return False
        best = min(others)
        return min(best, mine) >= BIG_S and mine > SLOW_FACTOR * best

    def leave(self, job: dict) -> bool:
        """Leave this waiting round to a faster worker?"""
        self._look()
        cls = job_class(job)
        mine = estimate(self._speeds, self.worker, cls)
        if mine is None or job.get("for"):
            # A round for this computer (a check) is nobody else's; and
            # a worker whose speed is not known yet does its first round,
            # or its speed would never be known.
            return False
        # v1.0.75: a big round is never for a computer much slower than
        # one that can do it - also not when it was meant for it, also
        # not after waiting: it takes small rounds instead
        if self.too_big(job):
            self.left_big = True
            return True
        # v1.0.57 (B772): a round meant for this worker (B761) is never
        # left to another; and a worker that has left rounds for
        # IDLE_TAKE_S while they wait takes them after all - on 14 October
        # three computers stood idle for an hour beside three waiting
        # rounds, two of them meant for one of the three.
        if str(job.get("prefer") or "").lower() == self.worker.lower():
            return False
        if self._idle_since is not None and \
                self.clock() - self._idle_since > IDLE_TAKE_S:
            return False
        # v1.0.38: done more than a few minutes after the others would be
        # done with everything: leave it to them.
        done = self.others_done()
        if done is not None and mine > done + _LATE_SLACK_S:
            return True
        faster = 0
        for status in self._workers:
            theirs = self._theirs(status, job, cls)
            if theirs is None:
                continue
            if status.get("state") == "waiting":
                busy = 0.0
            elif status.get("state") == "working" and \
                    status.get("left_s") is not None and \
                    float(status["left_s"]) > 0:
                busy = float(status["left_s"])
            else:
                continue        # B772: past its estimate is not "nearly free"
            if busy + theirs < _FASTER_SHARE * mine:
                faster += 1
        if not faster:
            return False
        waiting = len(self.queue.waiting_files())
        return waiting <= faster

    def _theirs(self, status: dict, job: dict, cls: str) -> float | None:
        """How long another worker would take for this round - only for
        one that can do it: a worker that did this class itself, or one
        that says it has what the round needs (v1.0.20: helpers write
        what they can in their status). Leaving a round to one that
        cannot do it would leave it to nobody."""
        worker = status.get("worker", "")
        entry = self._speeds.get(worker, {}).get(cls)
        if entry and entry[1]:
            return entry[0] / entry[1]
        can = status.get("can")
        if can is None or not set(job.get("needs") or ()) <= set(can):
            return None
        return estimate(self._speeds, worker, cls)

    def twin_worth_it(self, job: dict, beat: dict) -> bool:
        """Is it worth this worker doing a round another is on?

        v1.0.55 (B765): also when the one on it is past its own estimate
        (its time left says 0: nobody knows when it ends - exactly the
        round to do again), and also by a worker whose speed for this
        class is not known yet (else it never would be)."""
        if job.get("for"):
            return False                  # a check: one at a time
        self._look()
        elapsed = float(beat.get("beat") or 0) * HEARTBEAT_S
        if overdue(self._speeds, job, elapsed):
            return True
        holder = next((status for status in self._workers
                       if status.get("worker") == beat.get("worker")), None)
        if holder is None:
            return False
        left = holder.get("left_s")
        if left is None:
            # the one on it does not know its own speed yet
            return elapsed > TWIN_UNKNOWN_LEFT_S
        if float(left) <= 0:
            return True
        mine = estimate(self._speeds, self.worker, job_class(job))
        if mine is None:
            return float(left) > TWIN_UNKNOWN_LEFT_S
        return mine < _FASTER_SHARE * float(left)

    def claim(self, version: str, accept: Callable[[dict], bool]):
        """A job to do, or a twin of one at the end, or ``None``; and
        whether a newer version waits."""
        left_one = [False]
        self.left_big = False

        def take(candidate: dict) -> bool:
            if not accept(candidate):
                return False
            if self.leave(candidate):
                left_one[0] = True
                return False
            return True

        top = self.on_top()
        job, newer = self.queue.claim(self.worker, version, take, top=top)
        if job is not None:
            self.left_big = False
        # B772: how long this worker has been leaving rounds to others
        if job is not None or not left_one[0]:
            self._idle_since = None
        elif self._idle_since is None:
            self._idle_since = self.clock()
        if job is None and not newer and STRETCH and \
                any(self.queue.jobs.glob("*.json")):
            # v1.0.140: nothing it is approved for: a round beyond its
            # memory (it goes back to an approved one when it fails)
            job, _newer = self.queue.claim(self.worker, version, take,
                                           stretch=True, top=top)
            if job is not None:
                self._idle_since = None
        if job is None and not newer and \
                not any(self.queue.jobs.glob("*.json")) and \
                not self.queue.still_feeding():           # v1.0.81
            job = self.queue.claim_twin(
                self.worker, version, accept,
                lambda j, beat: job_class(j) not in NO_TWIN_CLASSES
                and (j.get("stretch") or (not self.too_big(j)
                                          and self.twin_worth_it(j, beat))))
        return job, newer


def _mtime(path: Path) -> float:
    try:
        return path.stat().st_mtime
    except OSError:
        return 0.0


def _safe(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name)


#: v1.0.216: what makes a round one for the card: a separation, and (on a
#: computer whose text readers run on the card) the rounds of PARSeq.
CARD_NEEDS = frozenset({"demucs", "roformer"})
OCR_CARD_NEEDS = frozenset({"parseq"})


def ocr_on_card() -> bool:
    """Has this computer the readers' onnxruntime of the card?"""
    from importlib import metadata

    try:
        metadata.version("onnxruntime-gpu")
        return True
    except metadata.PackageNotFoundError:
        return False


def card_job(job: dict, ocr_card: bool = False) -> bool:
    """B646 / v1.0.216: does this round go faster on the card? A
    separation does; the text readers do on a card computer that has
    their onnxruntime (Pav's GTX 1650: 2.25x); a render and the rest are
    processor work."""
    needs = set(job.get("needs") or ())
    if "processor" in needs:
        return False
    return bool(needs & CARD_NEEDS) or \
        (ocr_card and bool(needs & OCR_CARD_NEEDS))


def meant_for(job: dict, worker: str) -> bool:
    """v1.0.207: whether the round is meant for this worker's computer
    (``for``: a computer, not one lane of it)."""
    target = str(job.get("for") or "").strip().lower()
    return bool(target) and "," not in target and \
        target == host_of(worker).lower()


def host_of(worker: str) -> str:
    """``MiniPC3-cpu`` -> ``MiniPC3``: the computer a lane belongs to."""
    return str(worker).rsplit("-", 1)[0]


class Stop:
    """Asked from outside to stop: a flag a worker loop looks at, and the
    job it is on, so a handler for a closing window can put it back."""

    def __init__(self) -> None:
        self.asked = False
        self.current: dict | None = None

    def __call__(self) -> bool:
        return self.asked


#: v1.0.95: a worker's status is said again at least this often.
KEEP_STATUS_S = 45.0


def work(queue: Queue, worker: str, device: str, version: str,
         handlers: dict[str, Callable], stop: Callable[[], bool],
         *args, **kwargs) -> str:
    """See :func:`_work`. v1.0.95: beside it a keeper says the last status
    again every :data:`KEEP_STATUS_S` (also through the web site), so a
    worker looking for a round or busy with a long one stays in sight."""
    ended = threading.Event()

    def keep() -> None:
        while not ended.wait(KEEP_STATUS_S):
            try:
                queue.refresh_status(KEEP_STATUS_S * 0.9)
            except Exception:  # noqa: BLE001 - a status, never the work
                pass

    threading.Thread(target=keep, daemon=True).start()
    try:
        return _work(queue, worker, device, version, handlers, stop, *args,
                     **kwargs)
    finally:
        ended.set()


def _work(queue: Queue, worker: str, device: str, version: str,
         handlers: dict[str, Callable], stop: Callable[[], bool],
         say: Callable[[str, dict], None] = lambda key, values: None,
         idle_s: float = IDLE_S, sleep=time.sleep,
         once: bool = False,
         accept: Callable[[dict], bool] = lambda job: True,
         on_lost: Callable[[], None] = lambda: None,
         can=(), update_check: Callable[[], bool] | None = None,
         clock: Callable[[], float] = time.monotonic,
         finish_check: Callable[[], bool] | None = None,
         parked: Path | None = None,
         coming_check: Callable[[], str] | None = None,
         idle_exit_s: float | None = None,
         hold_check: Callable[[], bool] | None = None) -> str:
    """A worker: take a job, do it, give the answer, take the next; wait
    when there is none. Returns ``"stopped"`` or ``"update"``.

    v1.0.23: ``finish_check()`` says the owner asked to stop after the
    current job (the helper's window): asked before every claim, so the
    job that runs is finished and then the worker ends. (v1.0.34: no
    rules about heat any more - the computer slows itself down; the
    owner's choice.)

    ``can`` is what this worker has (see :func:`accept_for`), written in
    its status so the others know which rounds it can take over.
    ``update_check()`` says a newer version of the helper waits (v1.0.20):
    asked after every job and every :data:`UPDATE_LOOK_S` while waiting,
    and then the worker ends with ``"update"``. Without it (no share
    known) a waiting job of a newer version is the sign to update; with
    it only a newer installer is - a newer job alone (another copy of the
    program on the same share, say) would otherwise restart the helper
    over and over.

    v1.0.59 (B778): ``coming_check()`` gives the version a newer
    installer on the share offers (also while it is still being copied
    there), else ``""``: then no round is begun - the worker waits for
    the update instead of doing one more round on the old version. A
    round of a test begun by a newer program is never taken either
    (:func:`too_new`).

    ``handlers`` has per kind of job ``handler(job, queue, stop) ->
    answer``. A handler that raises gives an answer with ``failed``, so
    the test reports it the way it reports a failure on the laptop.
    ``say(key, values)`` tells the person watching what happens, by
    translation key.

    v1.0.28 (B665): an answer that cannot reach the share is kept in
    ``parked`` (a folder of the helper's own) and delivered when the
    share is back - also after a stop or a restart. (B666) When the
    program asks the helpers to stop and there is nothing left, the
    worker ends.
    """

    done = 0
    started = _share_now(queue)
    # v1.0.129: a helper that (re)starts gets a fresh chance
    try:
        queue.forgive(worker)
    except OSError:
        pass
    _deliver_parked(queue, parked, say)
    waiting_said = False
    idle_since: list = [None]
    away_said = False
    smart = Smart(queue, worker)
    looked = [clock()]

    def newer_helper(now_too: bool = False) -> bool:
        if update_check is None:
            return False
        if not now_too and clock() - looked[0] < UPDATE_LOOK_S:
            return False
        looked[0] = clock()
        try:
            return bool(update_check())
        except Exception:  # noqa: BLE001 - a look, never a reason to fall
            return False

    #: B723: rounds this worker stopped because they hung: left to others
    hung: set = set()
    #: v1.0.105: (test, kind) this worker crashed or failed on: no more of
    #: them in that test
    bad: dict = {}              # (run, class) -> (faults, last fault)

    def take(job: dict) -> bool:
        if job.get("id") in hung:
            return False
        run = str(job.get("run") or "")
        found = bad.get((run, job_class(job)))
        if found is not None and time.time() - found[1] > \
                Queue.EXCLUDE_KEEP_S:
            bad.pop((run, job_class(job)), None)
            found = None
        shut = found is not None and found[0] >= Queue.SHUT_OUT_AFTER
        if run and (shut or queue.is_excluded(worker, job)):
            return False
        return accept(job)

    def shut_out(job: dict, why: str) -> None:
        run = str(job.get("run") or "")
        if not run:
            return
        # v1.0.129: counted - shut out only after SHUT_OUT_AFTER faults
        count = (bad.get((run, job_class(job))) or (0, 0.0))[0] + 1
        bad[(run, job_class(job))] = (count, time.time())
        try:
            queue.exclude(run, worker, job_class(job), why)
        except OSError:
            pass
        if count >= Queue.SHUT_OUT_AFTER:
            say("helper_excluded", {"kind": job_class(job)})

    os.environ[QUEUE_ENV] = str(queue.root)
    from . import round_room

    coming_said = ""
    too_new_said = [False]
    paused_said = [0.0]          # v1.0.299: the pause said (its end)
    while not stop():
        if finish_check is not None and _asked(finish_check):
            say("helper_finish_asked", {})
            break
        # B778: a newer version on its way: no new round on the old one
        coming = ""
        if coming_check is not None:
            try:
                coming = str(coming_check() or "")
            except Exception:  # noqa: BLE001 - a look, never a reason
                coming = ""
        if coming:
            if newer_helper(now_too=True):
                say("helper_update", {})
                queue.status(worker, "stopped", device, done=done, can=can)
                return "update"
            queue.status(worker, "updating", device, done=done, can=can,
                         version=version, offered=coming)
            if coming_said != coming:
                say("helper_update_coming", {"have": version,
                                             "coming": coming})
                coming_said = coming
            for _step in range(max(1, int(idle_s))):
                if stop():
                    break
                sleep(1.0)
            continue
        # v1.0.147 (the owner: once a new version is seen, no lane takes a
        # round until it is installed): another lane of this computer saw
        # it - asked before every claim, not once a minute
        if hold_check is not None and _asked(hold_check):
            say("helper_update", {})
            queue.status(worker, "stopped", device, done=done, can=can)
            return "update"
        # v1.0.301 (EDE-1 got the murmel key at 03:32 and said murmel only
        # after a restart): what the lane can do, looked at again
        can = _with_murmel(can)
        # v1.0.299: everything pauses - the lane waits, stays open, and
        # goes on by itself when the time is up
        try:
            pause_end = all_paused(queue)
        except Exception:  # noqa: BLE001 - not known: no pause
            pause_end = 0.0
        if pause_end:
            queue.status(worker, "paused", device, done=done, can=can,
                         version=version)
            if paused_said[0] != pause_end:
                say("helper_paused", {"until": time.strftime(
                    "%H:%M", time.localtime(pause_end))})
                paused_said[0] = pause_end
            for _step in range(max(1, int(idle_s))):
                if stop():
                    break
                sleep(1.0)
            continue
        if paused_said[0]:
            say("helper_pause_over", {})
            paused_said[0] = 0.0
        try:
            queue.ensure()
            # v1.0.352 (29 December: a lane that looked through the line
            # for twenty minutes stood at the round it had done)
            looking = threading.Timer(LOOKING_S, queue.status, (
                worker, "waiting", device), {
                    "done": done, "can": can, "version": version})
            looking.daemon = True
            looking.start()
            try:
                job, newer = smart.claim(version, take)
            finally:
                looking.cancel()
            if job is not None and getattr(queue, "room", None) and \
                    not round_room.enter(job, queue.peaks()):
                # another lane took the room meanwhile
                queue.release(job, count_try=False)
                job = None
        except OSError:
            # The laptop sleeps or the network is gone: wait, do not fall
            # over - the helper is meant to stay open.
            if not away_said:
                say("helper_share_away", {"queue": queue.root})
                away_said = True
            for _step in range(max(1, int(idle_s))):
                if stop():
                    break
                sleep(1.0)
            continue
        away_said = False
        if parked is not None:
            _deliver_parked(queue, parked, say)
        if job is None:
            if queue.helpers_asked_to_stop(started):
                say("helper_central_stop", {})
                break
            if (newer and update_check is None) or newer_helper(
                    now_too=newer):
                say("helper_update", {})
                queue.status(worker, "stopped", device, done=done, can=can)
                return "update"
            queue.status(worker, "waiting", device, done=done, can=can,
                         version=version, leaving=smart.left_big)
            # B778: rounds of a newer program wait; this worker cannot
            # update (no newer installer on the share): say so once
            if newer and not too_new_said[0]:
                say("helper_round_too_new", {"have": version})
                too_new_said[0] = True
            if not waiting_said:
                say("helper_waiting", {})
                waiting_said = True
            if once:
                return "stopped"
            # v1.0.102 (the owner: no python processes doing nothing): a
            # worker that may end when idle ends after idle_exit_s
            if idle_exit_s is not None:
                if idle_since[0] is None:
                    idle_since[0] = clock()
                elif clock() - idle_since[0] >= idle_exit_s:
                    queue.status(worker, "stopped", device, why="idle")
                    return "idle"
            for _step in range(max(1, int(idle_s))):
                if stop():
                    break
                sleep(1.0)
            continue
        idle_since[0] = None
        waiting_said = False
        if int(job.get("tries", 1)) > MAX_TRIES:
            # It took its worker down before, every time: say so rather
            # than go down with it.
            queue.finish(job, {"failed": f"crashed {MAX_TRIES} times"},
                         worker, device)
            continue
        if hasattr(stop, "current"):
            stop.current = job
        expected = expected_of(job, smart)
        began = time.monotonic()

        def left() -> float | None:
            if expected is None:
                return None
            return max(0.0, expected - (time.monotonic() - began))

        # v1.0.57 (B774): when the round began, in the log and the status
        job["began_at"] = time.time()
        # v1.0.58 (B777): and when it should end
        job["until"] = (job["began_at"] + expected
                        if expected is not None else None)
        queue.status(worker, "working", device, job, done, left(),
                     can=can, version=version)
        say("helper_twin" if job.get("twin") else "helper_job",
            {"job": job.get("label", job["id"]),
             "at": time.strftime("%H:%M", time.localtime(job["began_at"])),
             "end": end_at(job["began_at"], expected)})
        beating = threading.Event()

        def beat(job_id=job["id"], token=job.get("token", ""),
                 twin=bool(job.get("twin"))) -> None:
            count = 0
            missed = 0
            last = time.monotonic()
            wall = time.time()
            while not beating.wait(STATUS_S):
                # v1.0.155 (the owner: helpers away longer than 3 hours let
                # their round go): the computer slept that long
                if time.time() - wall > AWAY_S and not beating.is_set():
                    away[0] = True
                    on_lost()
                    return
                wall = time.time()
                if time.monotonic() - last >= HEARTBEAT_S:
                    last = time.monotonic()
                    count += 1
                    if not twin:
                        queue.heartbeat(job_id, worker, count, token)
                queue.status(worker, "working", device, job, done, left(),
                             can=can, version=version)
                if twin:
                    try:
                        lost = not (queue.claimed / f"{job_id}.json").exists()
                    except OSError:
                        lost = False
                else:
                    lost = queue.answered(job_id)
                    # v1.0.149: or its run took it out (seen twice)
                    missed = missed + 1 if not lost and \
                        queue.withdrawn(job_id) else 0
                    lost = lost or missed >= 2
                if lost and not beating.is_set():
                    # The other worker did it meanwhile: stop what runs.
                    on_lost()
                    return

        away = [False]
        beater = threading.Thread(target=beat, daemon=True)
        beater.start()
        try:
            handler = handlers.get(job.get("kind"))
            if handler is None:
                answer = {"failed": f"unknown kind {job.get('kind')}"}
            else:
                answer = handler(job, queue, stop)
        except KeyboardInterrupt:
            beating.set()
            queue.release(job)
            raise
        except Exception as exc:  # noqa: BLE001 - one job, not the helper
            answer = {"failed": f"{type(exc).__name__}: {exc}"[:300]}
        finally:
            beating.set()
            beater.join(timeout=STATUS_S + 5.0)
            round_room.done()
            if hasattr(stop, "current"):
                stop.current = None
        if away[0]:
            # v1.0.155: away for hours - the round goes back, no answer
            queue.release(job, count_try=False)
            say("helper_job_away", {"job": job.get("label", job["id"])})
            continue
        if job.get("twin"):
            try:
                gone = not (queue.claimed / f"{job['id']}.json").exists()
            except OSError:
                gone = False
        else:
            gone = queue.answered(job["id"])
            if not gone and queue.withdrawn(job["id"]):
                # v1.0.149: its run is over - no answer, only its beat goes
                queue.drop_beat(job["id"])
                say("helper_job_lost", {"job": job.get("label", job["id"])})
                continue
        if gone:
            queue.finish(job, answer, worker, device)     # clears only
            say("helper_job_lost", {"job": job.get("label", job["id"])})
            continue
        # v1.0.134 (1.5.14 of 11 November: 20 rounds failed on
        # "mkl_malloc: failed to allocate memory", 4 on the network of an
        # ISP outage): such a round is tried again - out of memory like a
        # crash, the network without holding it against this worker
        fault = str(answer.get("failed") or "")
        # v1.0.332: no room for it here (memory, or the disk for its
        # model): another computer does it, this one leaves the kind alone
        if answer.get("no_room"):
            round_room.leave(job_class(job), fault, queue, host_of(worker))
            queue.release(job, count_try=False)
            hung.add(job["id"])
            say("helper_round_no_room", {
                "job": job.get("label", job["id"]), "why": fault})
            continue
        if fault and not stop() and passing_fault(fault):
            queue.release(job, count_try=True)
            say("helper_round_passing", {"job": job.get("label", job["id"])})
            for _wait in range(int(PASSING_WAIT_S)):
                if stop():
                    break
                time.sleep(1.0)
            continue
        if fault and memory_fault(fault):
            answer = dict(answer, crashed=True)
        # v1.0.59 (B781): a round whose process died here (the 8 GB
        # computers crashed at the end of song rounds) goes to another
        # worker instead of counting as failed; MAX_TRIES ends it
        if answer.get("crashed") and not stop():
            # v1.0.122 (1.5.14: the karaoke trio crashed three times on
            # the same five songs, on the 8 GB computers): the next try
            # goes to a computer with more memory than this one
            queue.mark_more_ram(job)
            queue.release(job, count_try=True)
            hung.add(job["id"])
            shut_out(job, "crashed")
            say("helper_round_crashed", {"job": job.get("label", job["id"])})
            continue
        # v1.0.110 (3 November: 1.5.23's round for MiniPC3 hung there again
        # and again - only that computer may do it, so the test never
        # ended): a round meant for one computer that hung there
        # PINNED_HANGS times is answered as failed
        if answer.get("too_long") and job.get("for") and not stop() and \
                queue.note_hang(job) >= PINNED_HANGS:
            say("helper_round_too_long",
                {"job": job.get("label", job["id"])})
            queue.finish(job, {"failed": _text("queue_pinned_hung").format(
                worker=worker, times=PINNED_HANGS)}, worker, device)
            continue
        if stop() or answer.get("cancelled") or answer.get("release"):
            # Stopped halfway, or a job this worker turned out unable to
            # do: back for another. v1.0.33: a round that failed on this
            # computer's environment is not the round's fault - not
            # counted as a try - and the repair it asked for comes first.
            queue.release(job, count_try=not answer.get("env_fault"))
            # v1.0.112: a round meant for this computer is taken again
            # (only it may do it) - the second hang ends it as failed
            if answer.get("too_long") and not job.get("for"):
                hung.add(job["id"])
                say("helper_round_too_long",
                    {"job": job.get("label", job["id"])})
            if stop() or answer.get("cancelled"):
                break
            if answer.get("env_fault") and newer_helper(now_too=True):
                say("helper_update", {})
                queue.status(worker, "stopped", device, done=done, can=can)
                return "update"
            continue
        # v1.0.105 (the owner: only when the round crashed or failed, not
        # when it is slow): no more of this kind in this test
        if answer.get("failed"):
            shut_out(job, "failed")
        answer.setdefault("seconds", round(time.monotonic() - began, 1))
        # v1.0.299 (the owner: in a pause the round is finished, but its
        # result is sent only when the pause is over): the answer waits on
        # this computer and goes when the pause ends
        held = False
        try:
            held = bool(parked is not None and all_paused(queue))
        except Exception:  # noqa: BLE001 - not known: sent
            held = False
        if held:
            _park(parked, job, dict(answer, held_in_pause=True), worker,
                  device)
            say("helper_answer_held", {"job": job.get("label", job["id"])})
        while not held:
            try:
                queue.finish(job, answer, worker, device)
                break
            except OSError:
                # Keep the answer until the share is back: it cost work.
                # v1.0.28 (B665): on this computer's disk, so a stop or a
                # restart does not lose it either.
                if parked is not None:
                    _park(parked, job, answer, worker, device)
                    say("helper_answer_parked",
                        {"job": job.get("label", job["id"])})
                    break
                if stop():
                    return "stopped"
                say("helper_share_away", {"queue": queue.root})
                sleep(max(1.0, idle_s))
        done += 1
        say("helper_job_done", {
            "job": job.get("label", job["id"]),
            "seconds": answer["seconds"],
            "at": time.strftime("%H:%M", time.localtime(
                job.get("began_at") or time.time())),
            "minutes": round(float(answer["seconds"]) / 60.0)})
        if finish_check is not None and _asked(finish_check):
            # The owner's "stop after this round" goes before an update:
            # the update is found at the next start all the same.
            continue
        if newer_helper(now_too=True):
            say("helper_update", {})
            queue.status(worker, "stopped", device, done=done, can=can)
            return "update"
        if once:
            return "stopped"
    queue.status(worker, "stopped", device, done=done)
    return "stopped"


def _share_now(queue: "Queue") -> float:
    """The share's clock now: the time of a file just written there (the
    computers' clocks need not agree)."""
    probe = queue.root / "workers" / f".now_{os.getpid()}"
    try:
        probe.parent.mkdir(parents=True, exist_ok=True)
        probe.write_text("", encoding="utf-8")
        moment = probe.stat().st_mtime
        probe.unlink()
        return moment
    except OSError:
        return time.time()


def _park(folder: Path, job: dict, answer: dict, worker: str,
          device: str) -> None:
    """v1.0.28 (B665): an answer kept on this computer until the share is
    back."""
    try:
        Path(folder).mkdir(parents=True, exist_ok=True)
        _write_json(Path(folder) / f"{job['id']}.json",
                    {"job": job, "answer": answer, "worker": worker,
                     "device": device})
    except OSError:
        pass


def _held_in_pause(path: Path) -> bool:
    kept = _read_json(path)
    return isinstance(kept, dict) and bool(
        (kept.get("answer") or {}).get("held_in_pause"))


def _deliver_parked(queue: "Queue", folder: Path | None, say) -> int:
    """The kept answers to the share, when it is there. Returns how many
    went."""
    if folder is None:
        return 0
    count = 0
    for path in sorted(Path(folder).glob("*.json")):
        try:
            old = time.time() - path.stat().st_mtime > AWAY_S
        except OSError:
            continue
        if old and _held_in_pause(path):
            old = False             # v1.0.299: kept for the pause
        if old:
            # v1.0.155: kept longer than 3 hours - done elsewhere long ago
            try:
                path.unlink()
            except OSError:
                pass
            continue
        kept = _read_json(path)
        if not isinstance(kept, dict) or "job" not in kept:
            continue
        try:
            (kept.get("answer") or {}).pop("held_in_pause", None)
            queue.finish(kept["job"], kept["answer"], kept.get("worker", ""),
                         kept.get("device", "cpu"))
        except OSError:
            return count
        try:
            path.unlink()
        except OSError:
            pass
        count += 1
        say("helper_answer_delivered",
            {"job": kept["job"].get("label", kept["job"].get("id", ""))})
    return count


def _either(first: Callable[[], bool], second: Callable[[], bool]):
    """A stop that is asked when either is."""
    return lambda: bool(first()) or bool(second())


def _asked(check: Callable[[], bool]) -> bool:
    try:
        return bool(check())
    except Exception:  # noqa: BLE001 - a look, never a reason to fall
        return False


#: The program's own lane in the queue.
OWN_LANE = "program"
#: How often the program puts its rounds out again (see run_jobs).
_REPUBLISH_S = 60.0
#: How often a waiting worker asks whether a newer helper waits.
UPDATE_LOOK_S = 60.0


def own_worker() -> str:
    return f"{host_name()}-{OWN_LANE}"


def round_progress(status: dict | None, now: float | None = None,
                   speeds: dict | None = None) -> dict | None:
    """v1.0.66: how far a worker is with its round, from its status:
    ``{"job", "elapsed_s", "share", "left_s", "over_s"}`` - ``share``
    (0-100) and ``left_s`` only when it is known how long such a round
    takes there, ``over_s`` when it runs past that. ``None`` when it is
    not working on a round."""
    if not status or status.get("state") != "working":
        return None
    since = status.get("since")
    if not isinstance(since, (int, float)):
        return None
    now = time.time() if now is None else now
    elapsed = max(0.0, now - float(since))
    out = {"job": str(status.get("job") or ""), "elapsed_s": elapsed,
           "share": None, "left_s": None, "over_s": None}
    until = status.get("until")
    if not isinstance(until, (int, float)) and speeds:
        # v1.0.69: not known when it began - known now, perhaps
        took = estimate(speeds, str(status.get("worker", "")),
                        str(status.get("class") or ""))
        until = float(since) + took if took else None
    if isinstance(until, (int, float)) and until > since:
        expected = float(until) - float(since)
        if elapsed <= expected:
            out["share"] = min(99, int(100 * elapsed / expected))
            out["left_s"] = expected - elapsed
        else:
            out["over_s"] = elapsed - expected
    return out


def own_round_busy() -> bool:
    """v1.0.69: is this program working on a round of its own now?"""
    return _LOCAL_ROUND.locked()


def own_shares(folder: Path, host: str) -> list[str]:
    """v1.0.95: ``\\\\host\\share\\...`` for every Windows share of this
    computer that holds ``folder`` (from ``net share``); empty elsewhere."""
    if not sys.platform.startswith("win"):
        return []
    from . import proc

    try:
        result = proc.run(["net", "share"], timeout=20, check=False)
    except Exception:  # noqa: BLE001 - only a help for the helpers
        return []
    return shares_from(result.stdout or "", folder, host)


def shares_from(listing: str, folder: Path, host: str) -> list[str]:
    """The UNC paths of ``folder`` by the shares ``net share`` lists."""
    target = str(folder).rstrip("\\/").lower()
    out = []
    for line in listing.splitlines():
        found = re.match(r"^(\S+)\s+([A-Za-z]:\\\S.*?)\s{2,}", line + "  ")
        if not found or found.group(1).endswith("$"):
            continue
        name, path = found.group(1), found.group(2).rstrip("\\/")
        if target == path.lower() or target.startswith(path.lower() + "\\"):
            rest = str(folder)[len(path):].strip("\\/")
            out.append("\\\\" + host + "\\" + name +
                       ("\\" + rest if rest else ""))
    return out


def helpers_idle(queue: Queue) -> bool:
    """Are there helpers, and do they all wait?"""
    helpers = [status for status in queue.active_workers()
               if not str(status.get("worker", "")).endswith(OWN_LANE)
               and status.get("state") != "stopped"]   # v1.0.90
    # v1.0.23: a helper that cools down takes no round either.
    return bool(helpers) and all(status.get("state") in ("waiting",
                                                         "cooling")
                                 for status in helpers)


def helper_could_take(queue: Queue, fresh_s: float = 60.0) -> bool:
    """v1.0.81: does a helper wait (said so lately) that has what one of
    the waiting rounds needs?"""
    # v1.0.344: who waits first (seldom anybody), and a waiting round is
    # read once, not every one at every look
    try:
        now = time.time()
        free = []
        for path in queue.workers.glob("*.json"):
            status = _read_json(path)
            if isinstance(status, dict) and \
                    status.get("state") == "waiting" and \
                    not str(status.get("worker", "")).endswith(OWN_LANE) \
                    and now - _mtime(path) <= fresh_s:
                free.append((str(status.get("worker", path.stem)).lower(),
                             status))
        if not free:
            return False
        waiting = [job for job in map(queue._waiting_job,
                                      queue.jobs.glob("*.json"))
                   if isinstance(job, dict)]
        for name, status in free:
            if any(_can_take(status, job) and
                   addressed_to(job, name, here=False) for job in waiting):
                return True
    except OSError:
        return False
    return False


def helpers_alive(queue: Queue, fresh_s: float | None = None) -> bool:
    """v1.0.84: is any helper there (said something lately), busy or
    not?"""
    fresh_s = WORKER_FRESH_S if fresh_s is None else fresh_s
    now = time.time()
    try:
        for path in queue.workers.glob("*.json"):
            status = _read_json(path)
            if isinstance(status, dict) and \
                    not str(status.get("worker", "")).endswith(OWN_LANE) \
                    and status.get("state") != "stopped" \
                    and now - _mtime(path) <= fresh_s:
                return True
    except OSError:
        return False
    return False


def may_work_here(queue: Queue) -> bool:
    """The program works on the queue itself unless a helper runs on
    this same computer - then that one does, with its own lanes."""
    here = host_name()
    # v1.0.23: a helper here that cools down is there too - the program
    # taking its rounds would heat the very computer that cools.
    return not any(status.get("host") == here
                   and not str(status.get("worker", "")).endswith(OWN_LANE)
                   and status.get("state") in ("waiting", "working",
                                               "cooling")
                   for status in queue.active_workers())


def _never() -> bool:
    return False


def _child_round(kind: str, job: dict, root: str) -> dict:
    """One round in a process of its own on the program's computer."""
    from . import queue_jobs

    handler = queue_jobs.handlers()[kind]
    started = time.monotonic()
    answer = handler(job, Queue(Path(root)), _never)
    answer.setdefault("seconds", round(time.monotonic() - started, 1))
    return answer


def helper_can(queue: "Queue", capability: str) -> bool:
    """Does a helper (not this program) that is alive have ``capability``?"""
    try:
        return any(capability in (status.get("can") or ())
                   for status in queue.active_workers()
                   if not str(status.get("worker", "")).endswith(OWN_LANE))
    except OSError:
        return False


#: v1.0.26 (B674): what the program leaves to a helper that has it. The
#: WhisperX aligner (wav2vec2) took the whole program down twice, without
#: a word in the log - a native crash or memory running out. v1.0.31: the
#: owner wants this computer in every test (what it leaves undone could
#: change what the tests measure), so nothing is left to the helpers; the
#: aligner's rounds run in a process of their own instead (:func:`_isolate`).
LEAVE_TO_HELPERS: tuple = ()
#: What makes a round run in a process of its own on this computer, also
#: when it is the only one at a time.
ISOLATED_NEEDS = ("whisperx",)


def _isolate(job: dict) -> bool:
    """Does this round need a process of its own (it can fall over)?"""
    return any(need in ISOLATED_NEEDS for need in (job.get("needs") or ()))


def program_capabilities(queue: "Queue", local) -> set:
    """What the program itself takes on: ``local`` without what a helper
    that has it does better away from the program (B674)."""
    have = set(local)
    for capability in LEAVE_TO_HELPERS:
        if capability in have and helper_can(queue, capability):
            have.discard(capability)
    return have


def _isolated_round(job: dict, queue: "Queue") -> dict:
    """v1.0.26 (B674): a round meant for a process of its own, after the
    pool fell over - still in a process of its own, a fresh one, so a
    crash costs the round and not the program."""
    pool = _pool(1)
    if pool is None:
        return _child_round(job["kind"], job, str(queue.root))
    try:
        return pool.submit(_child_round, job["kind"], job,
                           str(queue.root)).result()
    except BrokenProcessPool:
        return {"failed": "the round's process stopped abruptly",
                "crashed": True}
    finally:
        pool.shutdown(wait=False, cancel_futures=True)


def _helper_for(queue: "Queue", job: dict) -> bool:
    """v1.0.27: is a helper alive (not this program) that has what the
    round needs?"""
    needs = set(job.get("needs") or ())
    try:
        return any(needs <= set(status.get("can") or ())
                   for status in queue.active_workers()
                   if not str(status.get("worker", "")).endswith(OWN_LANE))
    except OSError:
        return False


#: v1.0.27: kept open in a child process for faulthandler.
_CHILD_CRASH_FILE = None


def _below_normal() -> None:
    """v1.0.250: a round of the program's own runs below the window (the
    owner: the window and the stop button first)."""
    if os.name != "nt":
        return
    try:
        import ctypes

        kernel = ctypes.windll.kernel32
        kernel.SetPriorityClass(kernel.GetCurrentProcess(), 0x4000)
    except Exception:  # noqa: BLE001 - then at normal priority
        pass


def _child_start() -> None:
    """v1.0.27: a process of the pool writes its stacks into the
    program's crash log when it dies natively (``KT_CRASH_LOG``, set by
    the program) - on 5 October every process of the laptop's pool died
    within seconds, without a word."""
    global _CHILD_CRASH_FILE
    _own_numba_cache()
    _below_normal()
    path = os.environ.get("KT_CRASH_LOG")
    if not path:
        return
    try:
        import faulthandler

        # v1.0.136: no line per started process any more (the crash log
        # of 12 November held 22174 of them and 7 real crashes)
        _CHILD_CRASH_FILE = open(path, "a", encoding="utf-8")
        faulthandler.enable(file=_CHILD_CRASH_FILE, all_threads=True)
    except (OSError, RuntimeError, ValueError):
        pass


#: v1.0.136: a numba cache of a process of the pool goes after this long.
NUMBA_CACHE_KEEP_S = 2 * 86400.0


def _own_numba_cache() -> None:
    """v1.0.136 (7 processes of the pool died on 11/12 November with an
    access violation in numba, under librosa's onset detection, while
    others started beside them): every process of the pool compiles into
    a cache of its own, not into the one they all share."""
    import shutil
    import tempfile

    base = Path(tempfile.gettempdir())
    try:
        for old in base.glob("kt_numba_*"):
            if time.time() - old.stat().st_mtime > NUMBA_CACHE_KEEP_S:
                shutil.rmtree(old, ignore_errors=True)
        own = base / f"kt_numba_{os.getpid()}"
        own.mkdir(exist_ok=True)
        os.environ["NUMBA_CACHE_DIR"] = str(own)
    except OSError:
        pass


def _pool(lanes: int):
    try:
        from concurrent.futures import ProcessPoolExecutor

        return ProcessPoolExecutor(max_workers=lanes,
                                   initializer=_child_start)
    except Exception:  # noqa: BLE001 - then one at a time
        return None


def _bring_out(source: Queue, target: Queue, job: str) -> None:
    """The files an answer of the old folder made, to where the program
    looks for them."""
    made = source.out_dir(job)
    if not made.is_dir():
        return
    goal = target.out_dir(job)
    goal.mkdir(parents=True, exist_ok=True)
    for path in sorted(made.iterdir()):
        try:
            shutil.move(str(path), str(goal / path.name))
        except OSError:
            pass
    shutil.rmtree(made, ignore_errors=True)


class _Legacy:
    """The queue folder of v1.0.20 to v1.0.22, next to the program folder,
    while helpers of that time still work in it (v1.0.23, B650; up to
    then this was ``kt_werk`` of v1.0.18/v1.0.19). Their answers are
    taken over, a round one of them holds is not put out twice, and a
    marker job of the new version tells them to update: a worker of an
    older version that sees a newer job waiting stops and fetches the
    new program, and its installer brings it over to the new place. When
    nobody works in it any more, the folder goes."""

    def __init__(self, queue: Queue) -> None:
        folder = old_queue_folder(queue.root)
        self.queue = Queue(folder) if folder is not None and \
            folder != queue.root and folder.is_dir() else None
        self.seen: dict = {}

    def holds(self, job: str) -> bool:
        if self.queue is None:
            return False
        return any((folder / f"{job}.json").exists()
                   for folder in (self.queue.claimed, self.queue.done))

    def beacon(self, version: str) -> None:
        if self.queue is None:
            return
        try:
            _write_json(self.queue.jobs / "update.json",
                        {"id": "update", "kind": "update",
                         "version": version, "label": "update"})
        except OSError:
            pass

    def answers(self) -> list[tuple[Queue, dict]]:
        if self.queue is None:
            return []
        try:
            return [(self.queue, answer) for answer in self.queue.answers()]
        except OSError:
            return []

    def tend(self) -> None:
        """A helper of that time that fell silent: its round is not put
        back there (nobody of this version looks there), so it can be
        put out anew here."""
        if self.queue is None:
            return
        try:
            for job in self.queue.requeue_stale(self.seen):
                try:
                    (self.queue.jobs / f"{job}.json").unlink()
                except OSError:
                    pass
        except OSError:
            pass

    def tidy(self) -> None:
        if self.queue is None:
            return
        try:
            busy = any(self.queue.claimed.glob("*.json")) or \
                any(self.queue.done.glob("*.json")) or \
                any(status.get("state") in ("waiting", "working")
                    for status in self.queue.active_workers())
        except OSError:
            return
        if not busy:
            shutil.rmtree(self.queue.root, ignore_errors=True)
            self.queue = None


def _own_idle(queue: Queue) -> str:
    """What the program's lane says when it has nothing: ``waiting`` only
    when it would take work - with a helper on this computer it does not,
    and then nobody should leave a round to it."""
    return "waiting" if may_work_here(queue) else "standby"


def announce(queue: Queue, version: str) -> None:
    """At the program's start: tell the helpers of an older version in the
    old work folder that a newer version is there, also when no test
    runs (v1.0.20; v1.0.23: the helpers of v1.0.20 to v1.0.22)."""
    _Legacy(queue).beacon(version)


#: v1.0.99: what a round still counts for that runs past its expected end.
OVERDUE_S = 300.0
OVERDUE_SHARE = 0.25


def forecast(queue: Queue, version: str) -> dict:
    """How long the rounds waiting in the queue will still take (v1.0.32:
    of every version - a round brings its own code),
    over the workers there are (v1.0.20): every waiting round goes, in
    turn, to the worker that would be done with it first - counting the
    time each still needs for the round it is on - by what the answers
    say about each worker's speed. ``{"seconds": s or None, "lanes": n}``;
    ``seconds`` is ``None`` when a round waits that no worker is known
    for, ``lanes`` how many rounds can run at once.

    v1.0.28 (B661): a round no worker has a speed for yet, but that one
    of them can take, is counted at the mean of its class over every
    computer (or of everything measured) - ``"rough": True`` then, and
    the top bar says "about"."""
    try:
        speeds = queue.read_speeds()
        workers = [status for status in queue.active_workers()
                   if status.get("state") in ("waiting", "working")]
        waiting = []
        # v1.0.71: through the cache - every 5 seconds every job was read
        # anew
        for path, moment in sorted(queue.waiting_files(),
                                   key=lambda item: (item[1], item[0].name)):
            job = queue._waiting_job(path, moment)
            if isinstance(job, dict):
                waiting.append(job)
        held_ids = {path.stem for path in queue.claimed.glob("*.json")}
        held = len(held_ids)
    except OSError:
        return {"seconds": None, "lanes": 1}
    slots = []
    for status in workers:
        busy = (expected_left(status, speeds) or 0.0) \
            if status.get("state") == "working" else 0.0
        # v1.0.99 (the owner: at the end of K.1 rounds were still open
        # and the forecast went to one minute): a round that runs past
        # its expected end is not done in a moment - it counts for a
        # share of what such a round takes, at least OVERDUE_S (a round
        # with time left keeps that time)
        if status.get("state") == "working" and busy <= 1.0:
            took = estimate(speeds, str(status.get("worker", "")),
                            str(status.get("class") or ""))
            busy = max(busy, OVERDUE_S, OVERDUE_SHARE * (took or 0.0))
        for lane in range(max(1, int(status.get("lanes", 1) or 1))):
            slots.append([busy if lane == 0 else 0.0, status])
    lanes = max(1, len(slots))
    if not slots or not (waiting or held):
        return {"seconds": None, "lanes": lanes}
    rough = False
    # v1.0.31: a round that comes "after" others cannot start before they
    # are done: it waits for the end of those still in the queue, and a
    # round that is held now is done when the first slot is free.
    ids = {job.get("id") for job in waiting}
    done_at: dict = {}
    held_done = min(slot[0] for slot in slots)
    pending = list(waiting)
    stalled = 0
    # v1.0.362 (29 December: 616 rounds of a kind nobody did yet kept E.25
    # reckoning for a minute at a time): one answer per worker and kind
    known: dict = {}

    def once(kind: str, name: str, cls: str, make):
        key = (kind, name, cls)
        if key not in known:
            known[key] = make()
        return known[key]

    while pending:
        job = pending.pop(0)
        blockers = [x for x in (job.get("after") or ()) if x in ids]
        if any(x not in done_at for x in blockers):
            pending.append(job)
            stalled += 1
            if stalled > len(pending):      # a cycle: count them as they are
                done_at.update({x: 0.0 for x in blockers})
            continue
        stalled = 0
        ready = max([done_at[x] for x in blockers] + [0.0]) if blockers \
            else 0.0
        if any(x in held_ids for x in (job.get("after") or ())):
            ready = max(ready, held_done)
        cls = job_class(job)
        best = None
        for slot in slots:
            status = slot[1]
            entry = speeds.get(status.get("worker", ""), {}).get(cls)
            if entry and entry[1]:
                takes = entry[0] / entry[1]
            elif status.get("can") is not None and \
                    set(job.get("needs") or ()) <= set(status["can"]):
                name = status.get("worker", "")
                takes = once("own", name, cls,
                             lambda: estimate(speeds, name, cls))
            else:
                takes = None
            if takes is None and _can_take(status, job):
                takes = once("rough", "", cls,
                             lambda: _rough_takes(speeds, cls))
                if takes is not None:
                    rough = True
            if takes is not None and (best is None or max(
                    slot[0], ready) + takes < best[0]):
                best = (max(slot[0], ready) + takes, slot)
        if best is None:
            return {"seconds": None, "lanes": lanes}
        best[1][0] = best[0]
        done_at[job.get("id")] = best[0]
    return {"seconds": max(slot[0] for slot in slots), "lanes": lanes,
            "rough": rough, "rounds": len(waiting) + held}


def _can_take(status: dict, job: dict) -> bool:
    can = status.get("can")
    # v1.0.97: a helper of an older version leaves a round of a newer
    # test (B778) - it does not count as one that could take it
    if too_new(job, str(status.get("version") or "")):
        return False
    return can is None or set(job.get("needs") or ()) <= set(can)


def is_small_lane(worker: str) -> bool:
    """v1.0.151: an extra lane counts as a small computer."""
    from . import extra_lanes

    return extra_lanes.is_extra(str(worker).rsplit("-", 1)[-1])


def on_top(speeds: dict, worker: str, others) -> bool:
    """v1.0.151: ``worker`` is in the faster half of the computers there
    are (its extra lanes never; one alone always)."""
    if is_small_lane(worker):
        return False
    mains = [other for other in others
             if other != worker and not is_small_lane(other)]
    if not mains:
        return True
    faster = sum(1 for other in mains
                 if relative_speed(speeds, worker, other) <= 1.0)
    return 2 * faster >= len(mains)


def size_order(speeds: dict, workers) -> list[str]:
    """v1.0.151: the computers big to small: main lanes by speed (the
    fastest first; unknown as the others), extra lanes last."""
    return sorted(workers, key=lambda worker: (
        is_small_lane(worker), speed_index(speeds, worker) or 1.0,
        str(worker)))


def class_weights(speeds: dict) -> dict[str, float]:
    """v1.0.151: how long a round of every class takes, the mean over the
    computers that did it."""
    sums: dict[str, list] = {}
    for table in speeds.values():
        for cls, (total, count) in table.items():
            if count:
                sums.setdefault(cls, []).append(total / count)
    return {cls: sum(found) / len(found) for cls, found in sums.items()}


def _ram_of(job: dict) -> int:
    sizes = [int(need[3:]) for need in job.get("needs") or ()
             if str(need).startswith("ram") and str(need)[3:].isdigit()]
    return max(sizes, default=0)


#: v1.0.197: the order of the waiting rounds as the program decided it
#: (written by :mod:`modules.round_order`): ``{"at", "light": [ids],
#: "heavy": [ids]}`` - the computers at the top take ``heavy``.
ORDER = "order.json"
#: v1.0.352: the waiting rounds without their payload, by file name.
LINE = "line.json"
#: An order older than this is not followed (the program is away).
ORDER_FRESH_S = 180.0


def program_order(root: Path, found: list, top: bool) -> list | None:
    """``found`` in the program's order (rounds it did not know yet at the
    end, as they came); ``None`` when there is no fresh order."""
    data = _read_json(Path(root) / ORDER)
    if not isinstance(data, dict):
        return None
    try:
        if time.time() - float(data.get("at") or 0) > ORDER_FRESH_S:
            return None
    except (TypeError, ValueError):
        return None
    ids = data.get("heavy" if top else "light")
    if not isinstance(ids, list):
        return None
    rank = {str(name): number for number, name in enumerate(ids)}
    last = len(rank)
    return sorted(found, key=lambda item: (
        rank.get(str(item[4].get("id")), last), item[1], item[2]))


#: v1.0.352: a round with much network traffic waits this long for each
#: step (:mod:`modules.round_order`) before the next one may take it.
NET_WAIT_S = 600.0


def network_order(root: Path, ordered: list, host: str,
                  now: float | None = None) -> list:
    """The rounds with much network traffic first for the computers whose
    turn it is, and left alone by the others while they can wait."""
    data = _read_json(Path(root) / ORDER)
    net = data.get("net") if isinstance(data, dict) else None
    if not isinstance(net, dict) or not net.get("ids"):
        return ordered
    now = time.time() if now is None else now
    if now - float(data.get("at") or 0) > ORDER_FRESH_S:
        return ordered
    rank = int((net.get("ranks") or {}).get(host.lower(),
                                            net.get("other") or 0))
    mine, rest = [], []
    for item in ordered:
        first = net["ids"].get(str(item[4].get("id")))
        if first is None:
            rest.append(item)
        elif rank <= int(first):
            mine.append(item)
        elif now - item[1] >= (rank - int(first)) * NET_WAIT_S:
            rest.append(item)
    return mine + rest


def brief(job: dict) -> dict:
    """A round without what it brings along (:data:`LINE`)."""
    out = {key: value for key, value in job.items() if key != "payload"}
    payload = job.get("payload")
    payload = payload if isinstance(payload, dict) else {}
    small = {key: payload[key] for key in ("way",) if key in payload}
    if card_task(job):
        small["args"] = {"card": True}
    return dict(out, payload=small, brief=True)


def _whole_job(path: Path, known: dict) -> dict | None:
    """The round as its file has it; ``known`` when that cannot be read
    and is whole itself, else ``None``."""
    for attempt in range(3):
        found = _read_json(path)
        if isinstance(found, dict):
            return found
        if not known.get("brief"):
            return known
        time.sleep(0.5 * (attempt + 1))
    return None


def _shared_place(found: list) -> bool:
    """v1.0.195: whether rounds of two runs share a place in the line."""
    runs: dict = {}
    for item in found:
        job = item[4]
        place = job.get("seq")
        run = str(job.get("run") or "")
        if runs.setdefault(place, run) != run:
            return True
    return False


#: v1.0.317: the needs of a round that are parts it uses (not memory,
#: not the card), in the words of the helper's window.
USES_NAMES = {"ffmpeg": "ffmpeg", "demucs": "Demucs", "roformer": "Roformer",
              "whisper": "Whisper", "murmel": "murmel", "murmel7": "murmel v7",
              "ocr": "OCR",
              "llama": "llama", "yt": "yt-dlp", "aligner": "aligner",
              "buzz": "BuzzASR", "mixednl": "mixed-nl",
              "parakeet": "Parakeet", "canary": "Canary",
              "qwen3": "Qwen3-ASR", "qwen3s": "Qwen3-ASR"}


def _uses_name(value) -> str:
    """The name of a listener, reader or model; never a path (the owner,
    29 December: "../kt_data/word_set/own_parseq.onnx" on the button)."""
    value = re.split(r"[\\/]", str(value))[-1]
    if value.startswith("own_parseq"):
        return _text("uses_own_reader")
    value = re.sub(r"\.(onnx|gguf|bin|pt|ckpt|zip)$", "", value)
    return USES_NAMES.get(value, value)


def uses_of(job: dict) -> list[str]:
    """v1.0.317 (the owner, 24 December: the helper's block shows what a
    round uses - murmel, Whisper, Demucs, ...): from its needs, and the
    listener or model it names."""
    out: list[str] = []
    payload = (job or {}).get("payload") or {}
    # v1.0.352: a round that says itself what it uses
    if isinstance(payload.get("uses"), list):
        return [_uses_name(value) for value in payload["uses"]]
    for need in (job or {}).get("needs") or ():
        name = USES_NAMES.get(str(need))
        if name and name not in out:
            out.append(name)
    for key in ("system", "model"):
        value = payload.get(key)
        if isinstance(value, str) and value:
            name = _uses_name(value)
            if name not in out:
                out.append(name)
    if payload.get("murmel_only"):
        out = [name for name in out if name != "Whisper"]
    return out


def weight_order(found: list, weights: dict, top: bool,
                 busy: dict | None = None) -> list:
    """v1.0.151: the waiting rounds ``(_, moment, name, path, job)``
    heaviest first for a computer at the top, lightest first for the
    others; the weight is how long its class takes (a class not timed
    yet is the heaviest - a big computer times it), then the memory it
    needs; the same weight the oldest first."""
    import math

    def key(item):
        job = item[4]
        took = weights.get(job_class(job), math.inf)
        ram = _ram_of(job)
        # v1.0.156 (the owner: the test that began first is finished
        # first): the rounds of the run that began first come first;
        # within a run the weight decides
        try:
            seq = int(job.get("seq"))
        except (TypeError, ValueError):
            seq = 1 << 30
        # v1.0.313 (K.16, the owner: "Dit heeft voorrang op alles"): an
        # urgent round before every run
        if job.get("urgent"):
            seq = -1
        if top:
            return (seq, -took, -ram, item[1], item[2])
        return (seq, took, ram, item[1], item[2])
    ordered = sorted(found, key=key)
    # v1.0.191 (the owner, 1 December: the interim pass of C.11 and the
    # reading "om en om"): runs sharing a place in the line (SEQ_AS) take
    # turns - the first of each, then the second of each, ...
    # v1.0.195 (the owner: half of the helpers each - a round of the
    # interim pass takes 15 minutes, one of reading 1 or 2, and 20 lanes
    # did the first, 6 the other): the turns counted from the lanes each
    # run has busy now (``busy``: run -> rounds claimed)
    turn: dict = {}
    ranked = []
    for index, item in enumerate(ordered):
        run = str(item[4].get("run") or "")
        group = (key(item)[0], run)
        if group not in turn:
            turn[group] = int((busy or {}).get(run, 0))
        ranked.append((key(item)[0], turn[group], index, item))
        turn[group] += 1
    ranked.sort(key=lambda entry: entry[:3])
    return [entry[3] for entry in ranked]


def _rough_takes(speeds: dict, cls: str) -> float | None:
    """B661: the mean time of ``cls`` over every computer, otherwise of
    every round measured - a guess, but better than no end time."""
    same = [total / count for table in speeds.values()
            for name, (total, count) in table.items()
            if name == cls and count]
    if same:
        return sum(same) / len(same)
    every = [total / count for table in speeds.values()
             for total, count in table.values() if count]
    return sum(every) / len(every) if every else None


#: v1.0.105: how often a test looks whether a kind of round has lost every
#: computer that could do it.
STRAND_LOOK_S = 60.0
#: v1.0.122: how long a kind of round may have no computer left before the
#: test stops: until the shut-outs have lapsed, and a little more.
STRAND_WAIT_S = 3 * 3600.0 + 600.0


def stranded(queue: Queue, run: str, own_ok: bool = True,
             fresh_s: float | None = None) -> list[str]:
    """v1.0.105 (the owner: when no helper is left open because all got
    stuck, stop the test): the kinds of round of ``run`` that wait and
    that no computer can still do, because the computers that could were
    shut out of that kind in this test (or went away since). Only where a
    shut-out exists: helpers that are simply not there yet are not this."""
    shut = queue.excluded(run)
    if not shut:
        return []
    fresh_s = WORKER_FRESH_S if fresh_s is None else fresh_s
    now = time.time()
    statuses = []
    try:
        for path in queue.workers.glob("*.json"):
            status = _read_json(path)
            if not isinstance(status, dict) or \
                    status.get("state") == "stopped":
                continue
            limit = max(fresh_s, RELAY_FRESH_S) if status.get("via_relay") \
                else fresh_s
            if now - _mtime(path) > limit:
                continue
            if str(status.get("worker", "")).endswith(OWN_LANE) and \
                    not own_ok:
                continue
            statuses.append(status)
        waiting = []
        for path in queue.jobs.glob("*.json"):
            job = _read_json(path)
            if isinstance(job, dict) and str(job.get("run")) == str(run):
                waiting.append(job)
    except OSError:
        return []
    out = []
    for cls in sorted({job_class(job) for job in waiting}):
        if not any(kind == cls for _host, kind in shut):
            continue
        jobs = [job for job in waiting if job_class(job) == cls]
        free = [status for status in statuses
                if (host_of(str(status.get("worker", ""))).lower(), cls)
                not in shut and any(_can_take(status, job) for job in jobs)]
        if not free:
            out.append(cls)
    return out


def forecaster(queue: Queue, version: str, every_s: float = 5.0):
    """:func:`forecast` for the top bar, read at most every ``every_s``."""
    memory = {"at": -1e9, "value": {"seconds": None, "lanes": 1}}

    def ask() -> dict:
        if time.monotonic() - memory["at"] >= every_s:
            memory["at"] = time.monotonic()
            memory["value"] = forecast(queue, version)
        return memory["value"]

    return ask


#: v1.0.28 (B662): what wants to hear every look at the queue - the top
#: bar of a test, so its count and end time keep moving while this
#: computer works on a round of its own. Weak, so a finished bar goes.
_WATCHERS: list = []


def watch(callback) -> None:
    """Call ``callback`` (a bound method) at every look at the queue."""
    import weakref

    try:
        _WATCHERS.append(weakref.WeakMethod(callback))
    except TypeError:
        _WATCHERS.append(lambda: callback)


_WATCHERS_LOCK = threading.Lock()


def _load_now() -> dict:
    try:
        from . import load_watch

        return load_watch.latest()
    except Exception:  # noqa: BLE001 - a measure
        return {}


def _tell_watchers() -> None:
    for ref in list(_WATCHERS):
        callback = ref()
        if callback is None:
            # v1.0.98 (29 October: E.8, 1.5.22 and E.9 fell over at once):
            # tests in threads of their own saw the same dead bar
            with _WATCHERS_LOCK:
                if ref in _WATCHERS:
                    _WATCHERS.remove(ref)
            continue
        try:
            callback()
        except Exception:  # noqa: BLE001 - a bar never stops a test
            pass


#: v1.0.28 (B665): the owner's "stop after the current round" in the
#: program: no new rounds are taken here or by a helper (the rounds
#: nobody took yet are taken back), the rounds being worked on finish and
#: are counted, and the test ends with what it has.
_FINISH = threading.Event()


def request_finish() -> None:
    _FINISH.set()


def clear_finish() -> None:
    _FINISH.clear()


def finishing() -> bool:
    return _FINISH.is_set()


#: v1.0.97 (the owner: "stop after the current" of the program is for the
#: program alone - a reboot of MainPC while the helpers wait for work):
#: the program finishes its own round and takes no new one; the rounds
#: stay in the queue for the helpers, the tests stay "running" and go on
#: at the next start.
_PAUSE = threading.Event()


def request_pause() -> None:
    _PAUSE.set()


def clear_pause() -> None:
    _PAUSE.clear()


def pausing() -> bool:
    return _PAUSE.is_set()


#: v1.0.113 (4 November: after a stop from afar the tests that waited
#: began one after another anyway - "het is nu een puinhoop"): stop every
#: test, running and waiting, and forget them; nothing goes on at the
#: next start.
_STOP_ALL = threading.Event()


def request_stop_all() -> None:
    _STOP_ALL.set()


def clear_stop_all() -> None:
    _STOP_ALL.clear()


def stopping_all() -> bool:
    return _STOP_ALL.is_set()


#: v1.0.113: a file in the commands folder that says: begin with no test
#: at the next start (written before an update that should not resume).
NO_RESUME = "no_resume.json"


class Paused(BaseException):
    """The program paused its tests (:func:`request_pause`). A
    BaseException, so no ``except Exception`` of a test takes it for a
    failed round: the test thread ends and the test goes on at the next
    start."""


#: How many :func:`run_jobs` run in this process right now.
_RUNNING = 0


#: v1.0.122: a round that crashed on a computer with less memory than
#: this (GB) goes to a bigger one.
MORE_RAM_BELOW_GB = 16.0

#: v1.0.120: the runs of rounds going on in this process now.
ACTIVE_RUNS: set = set()
#: ... and those that went on in this process and have ended.
ENDED_RUNS: set = set()
_THIS_RUN = threading.local()


def running() -> bool:
    """Is a run of rounds going on in this process? Then work inside one
    of its rounds is not shared out again (v1.0.20)."""
    return _RUNNING > 0


#: v1.0.40 (B712): a test whose first rounds give nothing usable stops
#: then, not hours later; and so does one in which this many rounds in a
#: row gave nothing usable.
EARLY_LOOK = 5
USELESS_IN_A_ROW = 12


class StoppedEarly(Exception):
    """A test stopped because its rounds gave nothing usable (B712)."""


def usable(answer: dict) -> bool:
    """A round's answer that holds something: not failed, not empty."""
    result = answer.get("result") or {}
    if not isinstance(result, dict) or result.get("failed"):
        return False
    return any(key not in ("seconds", "worker", "kept") for key in result)


def analysis_file(queue: "Queue", test: str, seq) -> Path:
    """Where every answer of a run of a test is kept for analysis
    (v1.0.40, B712): ``kt_data/analysis/<test>/run_<seq>.jsonl``."""
    name = re.sub(r"[^\w.-]+", "_", test or "other")
    return data_root(queue) / "analysis" / name / f"run_{seq}.jsonl"


def keep_for_analysis(path: Path, answer: dict,
                      files: bool | None = None) -> None:
    """One answer, as it came, with its round, on a line of its own.
    v1.0.105: ``files`` says whether the round handed files besides its
    answer (``out/<id>``): an answer without files can be taken over again
    after a restart (:func:`kept_answers`)."""
    job = answer.get("job") or {}
    line = {"at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "id": job.get("id"), "kind": job.get("kind"),
            "label": job.get("label"), "version": job.get("version"),
            "worker": answer.get("worker"), "payload": job.get("payload"),
            "result": answer.get("result")}
    if files is not None:
        line["files"] = bool(files)
    if job.get("kind") in SLIM_KINDS:
        # v1.0.197 (2 December: C.11's file was 2.8 GB): what such a
        # round gave is kept by its test; here only that it came
        result = answer.get("result") or {}
        line["payload"] = None
        line["result"] = {key: result.get(key) for key in (
            "seconds", "peak_mb", "failed") if key in result} | {
            "ok": bool(result) and not result.get("failed")}
        line["slim"] = True
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(line, ensure_ascii=False, default=str)
                         + "\n")
    except OSError as exc:
        logging.getLogger(__name__).warning(_text("log_analysis_not_kept"),
                                            exc)


#: v1.0.197: kinds of rounds whose answers the test keeps itself (the
#: readings in cdg_text, the lyrics in their cache): the analysis file
#: says only that they came, and they are not taken over again.
SLIM_KINDS = frozenset({"cdg_read", "lyrics_fetch", "storage_task"})

#: v1.0.105: kinds of rounds that never hand files besides their answer;
#: their answers kept before v1.0.105 (without the ``files`` mark) are
#: taken over after a restart too.
REPLAY_UNMARKED = frozenset({"video_read"})


def _has_files(folder: Path) -> bool:
    try:
        return folder.is_dir() and any(folder.iterdir())
    except OSError:
        return False


class KeptAnswers:
    """v1.0.197 (2 December: C.11 held 23 GB - every answer of its run,
    2.8 GB of file, read in at every restart and kept for the whole
    run): the answers to take over, as places in the file; one is read
    when it is asked for (:meth:`pop`)."""

    def __init__(self, path: Path | None) -> None:
        self.path = Path(path) if path else None
        self.places: dict[str, int] = {}
        if self.path is None:
            return
        try:
            handle = self.path.open("rb")
        except OSError:
            return
        with handle:
            while True:
                place = handle.tell()
                raw = handle.readline()
                if not raw:
                    break
                line = _replayable(raw)
                if line is None:
                    continue
                key, ok = line
                if ok:
                    self.places[key] = place
                else:
                    self.places.pop(key, None)

    def __len__(self) -> int:
        return len(self.places)

    def pop(self, key: str, default=None):
        place = self.places.pop(str(key), None)
        if place is None or self.path is None:
            return default
        try:
            with self.path.open("rb") as handle:
                handle.seek(place)
                return json.loads(handle.readline().decode("utf-8"))
        except (OSError, ValueError):
            return default


def _replayable(raw: bytes):
    """``(id, may be taken over)`` of a line of the file; ``None`` when it
    is no answer."""
    try:
        line = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(line, dict) or not line.get("id"):
        return None
    result = line.get("result")
    if not isinstance(result, dict) or result.get("cancelled"):
        return None
    ok = not line.get("slim") and (line.get("files") is False or (
        "files" not in line and line.get("kind") in REPLAY_UNMARKED))
    return str(line["id"]), ok


def kept_answers(path: Path) -> dict[str, dict]:
    """v1.0.105 (the owner: a test must be stoppable between rounds
    without beginning again; an update must not wait for the tests): the
    answers a run was given before a restart, from its analysis file, by
    round. Only answers without files of their own (those are gone once
    the test used them): such a round is done again."""
    found: dict[str, dict] = {}
    try:
        handle = Path(path).open(encoding="utf-8")
    except OSError:
        return found
    with handle:
        for text in handle:
            try:
                line = json.loads(text)
            except ValueError:
                continue
            if not isinstance(line, dict) or not line.get("id"):
                continue
            result = line.get("result")
            if not isinstance(result, dict) or result.get("cancelled"):
                continue
            if not line.get("slim") and (line.get("files") is False or (
                    "files" not in line and
                    line.get("kind") in REPLAY_UNMARKED)):
                found[str(line["id"])] = line
            else:
                found.pop(str(line["id"]), None)
    return found


#: v1.0.55 (B766): set when the newest test has no rounds waiting any
#: more, only rounds being worked on - the panel may start the next.
#: v1.0.81: a run's mark that it still puts out rounds counts this long.
FEEDING_FRESH_S = 300.0

def spare_waiting(queue: "Queue", fresh_s: float = 120.0) -> list[str]:
    """v1.0.75: the workers that wait because every round there is is too
    big for them (:meth:`Smart.too_big`) - for them the next test may
    begin already, so its small rounds come. v1.0.76: also those that
    cannot do any round that waits (not enough memory: on 21 October
    BarWin10 and MiniPC3, 8 GB, stood idle beside 17 rounds of 1.5.25
    that ask for 12)."""
    waiting = []
    for path in sorted(queue.jobs.glob("*.json")):
        job = _read_json(path)
        if isinstance(job, dict):
            waiting.append(job)
    out = []
    now = time.time()
    for path in sorted(queue.workers.glob("*.json")):
        status = _read_json(path)
        if not isinstance(status, dict) or status.get("state") != "waiting":
            continue
        if now - _mtime(path) > fresh_s:
            continue
        name = str(status.get("worker", path.stem))
        mine = [job for job in waiting
                if addressed_to(job, name, here=False)]
        if status.get("leaving") or not any(_can_take(status, job)
                                            for job in mine):
            out.append(name)
    return out + [name for name in room_left(queue, waiting, fresh_s, now)
                  if name not in out]


def room_left(queue: "Queue", waiting: list, fresh_s: float = 120.0,
              now: float | None = None) -> list[str]:
    """v1.0.256 (the owner, 9 December: one lyrics round per helper - the
    sites time out - "maar c.11 zou dan wel moeten starten om de rest op te
    vullen"): the main lanes that work on a round that is not heavy while
    their computer has room for an extra lane (processor and memory, as
    :func:`modules.extra_lanes.decide` asks) and no light round waits for
    it. For them the next test may begin, so its light rounds fill the
    extra lanes."""
    from . import extra_lanes

    now = time.time() if now is None else now
    try:
        kept = (queue.reserved() or {}).get("host") or ""
    except Exception:  # noqa: BLE001 - without a reservation
        kept = ""
    out = []
    for path in sorted(queue.workers.glob("*.json")):
        status = _read_json(path)
        if not isinstance(status, dict) or status.get("state") != "working":
            continue
        name = str(status.get("worker", path.stem))
        lane = name.rsplit("-", 1)[-1]
        host = str(status.get("host") or host_of(name))
        if extra_lanes.is_extra(lane) or status.get("exclusive") or \
                now - _mtime(path) > fresh_s or \
                (kept and host.lower() == str(kept).lower()):
            continue
        cls = str(status.get("class") or "")
        if not cls or cls.startswith(extra_lanes.HEAVY_PREFIXES):
            continue
        load = status.get("load") or {}
        try:
            cpu = float(load["cpu"])
            free = float(load["ram_total_mb"]) - float(load["ram_mb"])
            fresh = now - float(load.get("at") or now) <= fresh_s
        except (KeyError, TypeError, ValueError):
            continue
        if not fresh or cpu >= extra_lanes.LOW_CPU or \
                free <= extra_lanes.MIN_FREE_MB or \
                int(status.get("lanes") or 1) > extra_lanes.MAX_EXTRA:
            continue
        lane1 = f"{host}-{extra_lanes.name(1)}"
        if any(job_class(job) in extra_lanes.LIGHT_DEFAULT and
               (addressed_to(job, lane1, here=False) or
                addressed_to(job, host, here=False)) and
               _can_take(status, job) for job in waiting):
            continue
        out.append(name)
    return out


def rounds_by_test(queue: "Queue") -> dict[str, list[int]]:
    """v1.0.260 (the owner: C.3 stood at 47/47 (100 %) for a long time
    while it went on): per test code (as the rounds' labels say: "#353
    C.3 ...") ``[waiting, worked on]``."""
    out: dict[str, list[int]] = {}
    for place, folder in ((0, queue.jobs), (1, queue.claimed)):
        try:
            paths = list(Path(folder).glob("*.json"))
        except OSError:
            continue
        for path in paths:
            job = _read_json(path)
            if not isinstance(job, dict):
                continue
            parts = str(job.get("label") or "").split(" ", 2)
            if len(parts) >= 2 and parts[0].startswith("#"):
                code = parts[1]
            elif parts and re.match(r"^[A-Z]\.\d", parts[0]):
                code = parts[0]
            else:
                continue
            out.setdefault(code, [0, 0])[place] += 1
    return out


def tests_with_rounds(queue: "Queue", codes) -> list[str]:
    """v1.0.76: of the tests ``codes``, those with rounds still waiting
    or worked on - a test that only finishes here (its pictures, its
    report) does not count among the tests at once."""
    from . import run_code

    runs = {}
    wanted = set(codes)
    try:
        # v1.0.115: every open run of a test (C.3 and K.1 have a run per
        # part)
        for path in run_code._run_files(queue.root):
            record = _read_json(path)
            if isinstance(record, dict) and record.get("test") in wanted \
                    and record.get("state") == "open" and record.get("run"):
                runs[str(record["run"])] = record["test"]
    except OSError:
        pass
    out = set()
    for folder in (queue.jobs, queue.claimed):
        for path in folder.glob("*.json"):
            job = _read_json(path)
            if isinstance(job, dict) and str(job.get("run")) in runs:
                out.add(runs[str(job["run"])])
    return [code for code in codes if code in out]


#: v1.0.75: at most this many tests at once (one going on with its big
#: rounds, the next giving the slow computers small ones). v1.0.76: only
#: tests with rounds out count, and three: the next in line may be big as
#: well (1.5.22 after 1.5.25), then the one after it comes.
MAX_TESTS_AT_ONCE = 3
#: v1.0.76: after a test begun for idle computers, this long before the
#: next: its rounds must be out and taken first.
SPARE_PAUSE_S = 300.0


TAIL = threading.Event()
#: v1.0.55 (B766): the newest thing the panel started (a run's id, or an
#: action that does not go through the queue): only it may say TAIL.
NEWEST: list = [None]
#: v1.0.55 (B766): this computer does one round at a time, also when two
#: tests run at once.
class OwnRoundLock:
    """v1.0.157: the lock of "one round of its own at a time" - also
    across the processes of the program (its tests run in processes of
    their own, :mod:`modules.test_child`) once :func:`use_own_round_lock`
    named a file for it: a lock on that file, which the system lets go
    when a process ends."""

    def __init__(self) -> None:
        self._here = threading.Lock()
        self._path: Path | None = None
        self._handle = None

    def use(self, path: Path | None) -> None:
        self._path = Path(path) if path else None

    def _file_lock(self) -> bool:
        if self._path is None:
            return True
        try:
            handle = open(self._path, "a+b")
        except OSError:
            return True
        try:
            if sys.platform.startswith("win"):
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self._handle = handle
        return True

    def _file_unlock(self) -> None:
        handle, self._handle = self._handle, None
        if handle is None:
            return
        try:
            if sys.platform.startswith("win"):
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        except OSError:
            pass
        handle.close()

    def acquire(self, blocking: bool = True, timeout: float = -1) -> bool:
        end = None if timeout is None or timeout < 0 else \
            time.monotonic() + timeout
        while True:
            if self._here.acquire(blocking=False):
                if self._file_lock():
                    return True
                self._here.release()
            if not blocking or (end is not None and time.monotonic() > end):
                return False
            time.sleep(0.2)

    def release(self) -> None:
        self._file_unlock()
        self._here.release()

    def locked(self) -> bool:
        if self._here.locked():
            return True
        if self._path is None:
            return False
        if self._here.acquire(blocking=False):
            try:
                if self._file_lock():
                    self._file_unlock()
                    return False
                return True
            finally:
                self._here.release()
        return True

    def __enter__(self):
        self.acquire()
        return self

    def __exit__(self, *_exc) -> None:
        self.release()


_LOCAL_ROUND = OwnRoundLock()


def use_own_round_lock(queue_root: Path) -> None:
    """v1.0.157: the program and its test processes share the lock of
    their own round (a file in %TEMP%, one per work folder)."""
    import hashlib
    import tempfile

    key = hashlib.sha1(str(queue_root).lower().encode("utf-8")).hexdigest()
    _LOCAL_ROUND.use(Path(tempfile.gettempdir()) /
                     f"KaraokeTool_own_round_{key[:12]}.lock")


def local_free() -> bool:
    """v1.0.55 (B766): this computer runs no round of a test now."""
    if _LOCAL_ROUND.acquire(blocking=False):
        _LOCAL_ROUND.release()
        return True
    return False


#: v1.0.63 (B798): this computer does no rounds of the tests itself (the
#: owner chose so for tests begun away from home); the helpers do them.
LOCAL_OFF = False
#: v1.0.69: set while the program itself holds more memory than it should
#: (:mod:`modules.memory_watch`): it takes no new rounds of its own.
MEMORY_HIGH = False
#: v1.0.69: an installation waits (:mod:`modules.self_update`): no new
#: rounds of its own; once its round is done the program updates.
INSTALL_WAITING = False
#: v1.0.65 (B799): this computer takes only rounds that end before this
#: moment (seconds since the epoch), the owner's "stop before".
STOP_BEFORE: float | None = None


#: v1.0.82: the threads of tests whose rounds are done and that finish
#: their work here (C.3's final pass, K.1's pictures).
_RESTING: set = set()
_RESTING_LOCK = threading.Lock()


#: v1.0.299: the work queue a round belongs to, for what runs in it (the
#: store asks whether everything pauses - in a process of its own too).
QUEUE_ENV = "KT_QUEUE_ROOT"


def paused_here() -> float:
    """The end of the pause of the queue this process works for (0:
    none, or no queue known)."""
    root = os.environ.get(QUEUE_ENV, "").strip()
    if not root:
        return 0.0
    return all_paused(Queue(Path(root)))


def all_paused(queue) -> float:
    """v1.0.299: the end of the pause of everything (0: none), read at
    most every 10 s."""
    root = str(getattr(queue, "root", ""))
    now = time.monotonic()
    if _PAUSED["root"] != root or now - _PAUSED["read"] >= 10.0:
        try:
            until = queue.paused_until()
        except Exception:  # noqa: BLE001 - not known: no pause
            until = 0.0
        _PAUSED.update(root=root, read=now, until=until)
    return _PAUSED["until"] if _PAUSED["until"] > time.time() else 0.0


def resting(own: bool = False, skip: str | None = None) -> bool:
    """v1.0.82 (the owner: "Maak iets dat het hoofdprogramma uitsluit van
    taken als nog rest dingen ... gedaan moeten worden"): does a test
    finish its own work here after its rounds (:func:`finishing_here`)?
    Then this program takes no round of any test - the helpers do them."""
    with _RESTING_LOCK:
        for thread in [t for t in _RESTING if not t.is_alive()]:
            _RESTING.discard(thread)
        # v1.0.83: a test that puts out rounds of its finishing (C.3's
        # final pass on the helpers) may take one itself, when no helper
        # waits that could
        if _RESTING - {threading.current_thread()}:
            return True
        # v1.0.157: and the test processes (``skip``: not the one asking)
        return not own and any(key != skip for key in _OTHER_RESTING)


#: v1.0.90 (the owner: MainPC shows what it is busy with, also when it
#: only hands out rounds): what this program does besides an own round -
#: preparing a test, handing out, finishing - per thread, for the window
#: and the program's status in the work folder.
_DOING: dict = {}
_DOING_LOCK = threading.Lock()


def set_doing(text: str, key=None) -> None:
    """What this thread (or ``key``) does now; ``""`` forgets it."""
    key = threading.get_ident() if key is None else key
    with _DOING_LOCK:
        if text:
            _DOING[key] = str(text)
        else:
            _DOING.pop(key, None)


#: v1.0.157: what the test processes of the program do (their code: what).
_OTHER_DOING: dict = {}
#: v1.0.157: which of them finish their work here (and "program": the
#: program, as a test process hears it).
_OTHER_RESTING: dict = {}


def note_other_doing(key: str, text: str) -> None:
    with _DOING_LOCK:
        if text:
            _OTHER_DOING[str(key)] = str(text)
        else:
            _OTHER_DOING.pop(str(key), None)


def note_other_resting(key: str, yes: bool) -> None:
    with _RESTING_LOCK:
        if yes:
            _OTHER_RESTING[str(key)] = True
        else:
            _OTHER_RESTING.pop(str(key), None)


def doing_now(own: bool = False) -> str:
    """Everything this program does besides its own round, in one line
    (``own``: only this process, not its test processes)."""
    with _DOING_LOCK:
        alive = {thread.ident for thread in threading.enumerate()}
        for key in [k for k in _DOING if isinstance(k, int)
                    and k not in alive]:
            _DOING.pop(key, None)
        found = [_DOING[key] for key in sorted(_DOING, key=str)]
        if not own:
            found += [_OTHER_DOING[key] for key in sorted(_OTHER_DOING)]
        return "; ".join(found)


#: v1.0.132: the rounds whose time was counted, remembered (the newest).
NOTED_KEPT = 5000

#: v1.0.131: how often the line of a test that hands out is made anew.
DOING_LOOK_S = 5.0


def handing_out_text(queue: "Queue", test: str, done: int, total: int,
                     wanted: dict, feeding: bool, own: dict | None) -> str:
    """v1.0.131: what a test that hands out rounds waits for, in one line:
    its rounds done, waiting for a computer, with a helper (by name), being
    done by this program - or that it waits for the test to put new ones
    out."""
    helpers: dict = {}
    waiting = here = 0
    own_id = (own or {}).get("id")
    for job_id in wanted:
        if job_id == own_id:
            here += 1
            continue
        beat = _read_json(queue.claimed / f"{job_id}.alive") \
            if (queue.claimed / f"{job_id}.json").exists() else None
        if beat is None:
            waiting += 1
            continue
        worker = str((beat or {}).get("worker") or "?")
        if worker.endswith(OWN_LANE):
            here += 1
        else:
            name = host_of(worker)
            helpers[name] = helpers.get(name, 0) + 1
    if not wanted:
        return doing_text("doing_waits_for_test", test=test, done=done,
                          total=total) if feeding else \
            doing_text("doing_rounds_done", test=test, done=done,
                       total=total)
    parts = []
    if waiting:
        parts.append(doing_text("doing_part_waiting", count=waiting))
    if helpers:
        parts.append(doing_text("doing_part_helpers", count=sum(
            helpers.values()), names=", ".join(
                f"{name} {count}" for name, count in sorted(helpers.items()))))
    if here:
        parts.append(doing_text("doing_part_here", count=here))
    return doing_text("doing_handing_out", test=test, done=done,
                      total=total, parts="; ".join(parts)) + (
        doing_text("doing_still_feeding") if feeding else "")


def doing_text(key: str, **values) -> str:
    """A text of the table for :func:`set_doing`, filled in."""
    try:
        return _text(key).format(**values)
    except (KeyError, IndexError, ValueError):
        return _text(key)


class finishing_here:
    """``with finishing_here():`` around the work a test does here after
    its rounds. v1.0.90: ``test`` names it in what the program shows."""

    def __init__(self, test: str = "") -> None:
        self._test = test

    def __enter__(self):
        with _RESTING_LOCK:
            _RESTING.add(threading.current_thread())
        if self._test:
            set_doing(doing_text("doing_finishing", test=self._test))
        return self

    def __exit__(self, *exc) -> bool:
        with _RESTING_LOCK:
            _RESTING.discard(threading.current_thread())
        if self._test:
            set_doing("")
        return False


class handing_out:
    """v1.0.89: ``with handing_out():`` inside :class:`finishing_here`
    around a part where the test only hands out rounds (C.3's last pass
    on the helpers): meanwhile it does not count as finishing here, so
    this program takes rounds of the other tests. On 26 October the
    program stood idle for hours beside 1816 waiting rounds of K.1,
    because C.3's last pass counted as its own work."""

    def __enter__(self):
        with _RESTING_LOCK:
            self._was = threading.current_thread() in _RESTING
            _RESTING.discard(threading.current_thread())
        return self

    def __exit__(self, *exc) -> bool:
        if self._was:
            with _RESTING_LOCK:
                _RESTING.add(threading.current_thread())
        return False


#: v1.0.102 (the owner: the tasks on the computer of the program in a
#: process of their own): every round this program does runs in a process
#: that ends with it - its memory and its work never in the window's.
#: Switched on by the window (:func:`modules.gui.run_gui`).
ISOLATE_OWN_ROUNDS = False
#: v1.0.102: kinds of rounds the program leaves to the helpers when
#: enough of them are there (a whole song, the aligners, the recognisers).
HEAVY_HERE_PREFIXES = ("jam:", "own:", "alone:", "e9:", "e10:", "sep:",
                       "stem:")
HEAVY_HELPERS = 2
_HELPERS_SEEN = {"at": 0.0, "count": 0}


#: v1.0.250: the rounds the program's computer takes itself beside the
#: helpers (light, little processor: lyrics, reading and finishing a disc,
#: finishing a video).
LIGHT_HERE = frozenset({"lyrics", "names", "cdg:read", "cdg:finish",
                        "vid:finish"})


def light_round(job: dict) -> bool:
    return job_class(job) in LIGHT_HERE


def _helpers_there(queue: "Queue") -> int:
    """How many other computers' lanes said something lately (looked at
    once a minute)."""
    now = time.monotonic()
    if now - _HELPERS_SEEN["at"] > 60.0:
        try:
            own = own_worker()
            _HELPERS_SEEN["count"] = sum(
                1 for status in queue.active_workers()
                if str(status.get("worker", "")) != own
                and status.get("state") in ("working", "waiting"))
        except Exception:  # noqa: BLE001 - unknown: as if none
            _HELPERS_SEEN["count"] = 0
        _HELPERS_SEEN["at"] = now
    return int(_HELPERS_SEEN["count"])


#: v1.0.112 (the owner, 3 November: a new test first on two songs to get
#: the faults out, the rest put ready but skipped when faults come): the
#: songs a new test tries first.
TRIAL_SONGS = 2

#: v1.0.297: the endings of a lane's name (``<computer>-cpu``,
#: ``-extra2``, ``-mixed``, ``-program``, ``-gpu``, ``-card``).
_LANE = re.compile(r"-(cpu|gpu|card|cuda|mixed|program|extra\d+)$", re.I)


def is_lane_name(name: str) -> bool:
    """Is ``name`` a lane (``Pav-extra1``), not a computer (``EDE-1PY1TM4``)?"""
    return bool(_LANE.search(str(name)))


def song_of(job: dict) -> str:
    """What a round is about, for the trial: its song, video or project
    (the round itself when its payload names none)."""
    payload = job.get("payload") or {}
    for key in ("song", "project", "name", "video", "file", "folder"):
        if payload.get(key):
            return str(payload[key])
    return str(job.get("id", ""))


def is_new_test(test: str) -> bool:
    """A test that never finished a run (no duration in the history)."""
    if not test:
        return False
    try:
        from . import test_history

        return not test_history.durations(test)
    except Exception:  # noqa: BLE001 - without history: not new
        return False


class Trial:
    """v1.0.112: the rounds of :data:`TRIAL_SONGS` songs first; the rest
    is handed over (as a feed) once those all came back without a fault,
    and not at all when one failed."""

    def __init__(self, jobs: list[dict], songs: int = TRIAL_SONGS) -> None:
        chosen: list[str] = []
        for job in jobs:
            song = song_of(job)
            if song not in chosen:
                chosen.append(song)
            if len(chosen) >= songs:
                break
        picked = set(chosen)
        self.first = [job for job in jobs if song_of(job) in picked]
        self.rest = [job for job in jobs if song_of(job) not in picked]
        self.waiting = {job["id"] for job in self.first}
        self.faults: list[str] = []
        self.given = False

    def wrap(self, on_answer: Callable[[dict], None]
             ) -> Callable[[dict], None]:
        def answer(found: dict) -> None:
            job = found.get("job") or {}
            if job.get("id") in self.waiting:
                self.waiting.discard(job["id"])
                result = found.get("result") or {}
                if not isinstance(result, dict) or result.get("failed") \
                        or result.get("crashed"):
                    fault = result.get("failed") if isinstance(
                        result, dict) else result
                    # v1.0.121 (6 November: E.11 stopped on "WinError 59,
                    # an unexpected network error"): a fault of the
                    # network says nothing about the test
                    if not passing_fault(str(fault)):
                        self.faults.append(
                            f"{job.get('label', job['id'])}: "
                            f"{fault}"[:200])
            on_answer(found)
        return answer

    def feed(self) -> list | None:
        if self.given or self.faults:
            return None
        if self.waiting:
            return []
        self.given = True
        return list(self.rest)


#: v1.0.121: faults of the network or the share (Windows' numbers).
_PASSING = re.compile(r"WinError (?:53|59|64|67|121|1231|1232)\b|"
                      r"\[Errno (?:110|111|113)\]|ConnectionResetError|"
                      r"TimeoutError|Failed to download .* from any source|"
                      r"getaddrinfo failed|Temporary failure in name "
                      r"resolution")


def _from_files(path: str) -> str:
    """``files/...`` of a path a round names (``../kt_work/files/x`` or
    ``files/x``)."""
    parts = Path(path.replace("\\", "/")).parts
    if "files" in parts:
        return Path(*parts[parts.index("files"):]).as_posix()
    return Path(path).as_posix()


def passing_fault(text: str) -> bool:
    """A fault of the network on the way, not of the test itself."""
    return bool(_PASSING.search(str(text)))


#: v1.0.134: a round that ran out of memory (the processor's maths
#: library, Python, Windows).
_MEMORY = re.compile(r"(?i)mkl_malloc|failed to allocate memory|"
                     r"MemoryError|out of memory|bad allocation|"
                     r"not enough memory|paging file is too small")


#: v1.0.134: after a fault of the network a helper waits this long before
#: it takes a round again (an outage is seldom over at once).
PASSING_WAIT_S = 60.0


def memory_fault(text: str) -> bool:
    """The round ran out of memory - another computer, or a quieter
    moment, may have enough."""
    return bool(_MEMORY.search(str(text)))


def run_jobs(*args, **kwargs) -> dict:
    """See :func:`_run_jobs`; counts itself in :func:`running`. v1.0.112:
    a new test tries :data:`TRIAL_SONGS` songs first (:class:`Trial`)."""
    global _RUNNING
    import inspect

    bound = inspect.signature(_run_jobs).bind(*args, **kwargs)
    bound.apply_defaults()
    found = bound.arguments
    trial = None
    # v1.0.193: not for a pass beside a test (C.11T) - its rounds are
    # those of a test that runs, and after every restart it was "new"
    # again: two rounds out, the others taken back
    # v1.0.297 (17 December: the murmel key to three computers stopped
    # after the first two, as if a test went wrong): tasks each for one
    # computer are no songs to try first
    each_for_one = bool(found["jobs"]) and all(
        str(job.get("for") or "") and "," not in str(job.get("for"))
        for job in found["jobs"])
    if found["feed"] is None and SEQ_AS is None and not each_for_one and \
            found["try_first"] and is_new_test(found["test"]):
        trial = Trial(list(found["jobs"]))
        if trial.rest:
            found["jobs"] = trial.first
            found["feed"] = trial.feed
            found["feed_kinds"] = sorted({job["kind"] for job in trial.rest})
            found["on_answer"] = trial.wrap(found["on_answer"])
            logging.getLogger(__name__).info(
                _text("log_trial_first"), found["test"], len(trial.first),
                len(trial.rest))
        else:
            trial = None
    _RUNNING += 1
    before = _DOING.get(threading.get_ident(), "")
    _THIS_RUN.run = None
    paused = False
    try:
        result = _run_jobs(*bound.args, **bound.kwargs)
    except Paused:
        paused = True
        raise
    finally:
        _RUNNING -= 1
        # v1.0.120: the run this call began is no longer going on (a
        # paused one is carried on later: its rounds stay)
        ended = getattr(_THIS_RUN, "run", None)
        if ended:
            ACTIVE_RUNS.discard(ended)
            if not paused:
                ENDED_RUNS.add(ended)
        set_doing(before)           # v1.0.90: what it did before the run
    if trial is not None and trial.faults:
        raise StoppedEarly(_text("trial_failed").format(
            songs=TRIAL_SONGS, rest=len(trial.rest),
            faults="; ".join(trial.faults[:3])))
    return result


#: v1.0.190: the place in the line the rounds of this process take
#: (:func:`modules.cd_collection.interim`: that of the test it serves).
SEQ_AS: int | None = None


def _run_jobs(queue: Queue, jobs: list[dict], version: str,
              handlers: dict[str, Callable],
              on_answer: Callable[[dict], None],
              cancelled: Callable[[], bool],
              on_local: Callable[[dict], None] = lambda job: None,
              local_accept: Callable[[dict], bool] = lambda job: True,
              poll_s: float = 5.0, sleep=time.sleep,
              stuck_s: float = 60.0, local_lanes: int = 1,
              can=(), test: str = "",
              useful: Callable[[dict], bool] | None = None,
              feed: Callable[[], list | None] | None = None,
              feed_kinds=(), helpers_only: bool = False,
              try_first: bool = True) -> dict:
    """Every job of a test through the queue (v1.0.19, for all tests).
    v1.0.298: ``try_first`` False - no trial of two songs first (a
    comparison of ways, where one way may fail without the others
    stopping).

    Puts the jobs out, lets any worker take them - this computer too,
    unless a helper runs on it - and hands every answer to
    ``on_answer`` as it comes, also an answer a helper finished for the
    same round after an earlier run was stopped. When helpers all wait
    while work waits (a way they cannot do), this computer takes it after
    ``stuck_s``. Returns ``{"answered", "local", "run"}``; on a stop the
    rounds nobody took are taken back.

    ``local_lanes`` above one runs that many rounds at once on this
    computer, each in a process of its own - for light rounds of pure
    Python (1.5.15), which used a process pool before they went through
    the queue. Heavy rounds (a separation takes the cores itself) stay
    one at a time.

    ``can`` is what this computer has; with it the program says in the
    queue what it is doing, like a helper does (v1.0.20), so that helpers
    can leave a round to it and the forecast counts it.

    v1.0.32: the rounds carry a copy of the program's code
    (:mod:`modules.run_code`) and, for a ``test`` (its panel code, such as
    ``"1.5.14"``), the number of its run. A test started again while its
    run is not finished carries on with that run: same copy, same version
    label (so ``version`` is replaced by the run's), the rounds that are
    in the queue or answered are picked up, and this computer does its own
    rounds with the same copy, not with its newer code. The run is done
    when every round is answered.

    v1.0.40 (B712): every answer is kept for analysis
    (:func:`analysis_file`), and a test whose rounds give nothing usable
    (``useful``, else :func:`usable`) - its first ones, or many in a row -
    is stopped and says so (:class:`StoppedEarly`), so nobody waits hours
    for nothing.

    v1.0.42 (B717): ``feed`` hands over more rounds while the test runs -
    a list (maybe empty) each time it is asked, ``None`` once there are no
    more - so the helpers start on the first ones while this computer still
    prepares the rest; ``feed_kinds`` are the kinds it will hand over.

    v1.0.84: ``helpers_only`` - this computer takes no round of these
    while any helper is there (:func:`helpers_alive`), also when they are
    all busy with other tests; only when none is there, or they all wait
    and cannot take the rounds. C.3's last pass (22-24 October) did 161 of
    its rounds of twenty discs here, three to four minutes each, while the
    helpers did other tests.
    """
    asked_to_stop = cancelled
    early = {"why": "", "seen": 0, "good": 0, "row": 0}
    strand_look = [time.monotonic()]
    strand_since: list = [None]
    if LOCAL_OFF:
        # v1.0.63 (B798): the owner chose that this computer does none
        def local_accept(job: dict) -> bool:    # noqa: F811
            return False
    else:
        # v1.0.65 (B799): only rounds that end before the owner's moment
        owner_accept = local_accept

        def local_accept(job: dict) -> bool:    # noqa: F811
            # v1.0.69: the program holds too much memory: no new rounds
            # here until it is less (modules.memory_watch)
            if MEMORY_HIGH or INSTALL_WAITING:
                return False

            if STOP_BEFORE is None:
                return owner_accept(job)
            from . import stop_before

            expected = estimate(queue.read_speeds(), own_worker(),
                                job_class(job))
            return stop_before.fits(STOP_BEFORE, expected) and \
                owner_accept(job)

    def cancelled() -> bool:            # noqa: F811 - the test's own stop too
        return bool(early["why"]) or asked_to_stop()

    judge_answer = useful or usable
    queue.ensure()
    queue.write_where()
    # B666: a new test, so the helpers are wanted again.
    queue.clear_stop_helpers()
    if finishing():
        return {"answered": 0, "local": 0, "run": ""}
    if pausing():
        raise Paused()
    legacy = _Legacy(queue)
    legacy.beacon(version)
    run = f"{int(time.time())}-{os.getpid()}"
    kinds = {job["kind"] for job in jobs} | set(feed_kinds)
    code, record, resumed = "", None, False
    try:
        record = run_code.open_run(queue.root, test, kinds=kinds) \
            if test and (jobs or feed) else None
        if record is not None:
            resumed = True
            code, version = str(record["code"]), str(record["version"])
            run = str(record.get("run") or run)
            # v1.0.123 (the owner: no old code left with the tests): a run
            # carried on keeps its version - what it measured counts - but
            # its rounds from now on run the newest code
            newest = run_code.publish_code(queue.root)
            if newest != code:
                logging.getLogger(__name__).info(
                    _text("log_run_newest_code"), record["seq"], test,
                    code, newest)
                record["code"] = code = newest
                run_code.touch_run(queue.root, record)
        else:
            code = run_code.publish_code(queue.root)
            if test and (jobs or feed):
                record = run_code.start_run(queue.root, test, version, code,
                                            kinds, run)
        if record is not None:
            if test:
                from . import test_board

                test_board.run_number(test, record["seq"])
            logging.getLogger(__name__).info(
                _text("log_run_number"), record["seq"], test, version,
                code, _text("log_run_carried_on") if resumed else "")
    except OSError as exc:
        logging.getLogger(__name__).warning(_text("log_run_code_failed"), exc)
        code, record, resumed = "", None, False
    NEWEST[0] = run
    ACTIVE_RUNS.add(run)
    _THIS_RUN.run = run
    TAIL.clear()

    def dress(job: dict) -> dict:
        job = dict(job, run=run, version=version)
        if code:
            from . import HELPER_VERSION

            job["code"] = code
            # v1.0.155: a round that brings its code asks only for the
            # helper it needs
            job.setdefault("helper", HELPER_VERSION)
        if record is not None:
            # v1.0.190: a pass beside a test (the interim pass of C.11)
            # draws from the line as that test does
            job["seq"] = SEQ_AS if SEQ_AS is not None else record["seq"]
            label = str(job.get("label", ""))
            # v1.0.117 (the owner: make clear what runs where): the
            # test's code in every round's name
            if test and not label.startswith(test):
                label = f"{test} {label}"
            job["label"] = f"#{record['seq']} {label}".strip()
        return job

    wanted = {}
    for job in jobs:
        job = dress(job)
        wanted[job["id"]] = job
    total = [len(wanted)]
    feeding = [feed is not None]
    if resumed and feed is not None:
        # v1.0.116 (4 November: 7600 rounds of K.1 waited, and every lane
        # that started read them all over the share before its first
        # round - 8 to 30 minutes): a run carried on that feeds its rounds
        # takes the waiting ones back; they come again with the feed,
        # a portion at a time. Those being worked on go on.
        try:
            back = queue.withdraw(run)
        except OSError:
            back = 0
        if back:
            logging.getLogger(__name__).info(_text("log_feed_taken_back"),
                                             back, test or "-")

    def take_feed() -> None:
        if not feeding[0]:
            queue.mark_feeding(run, False)
            return
        # v1.0.81: while rounds still come, nobody twins a round
        queue.mark_feeding(run, True)
        if finishing():
            feeding[0] = False          # the owner's stop after the current
            queue.mark_feeding(run, False)
            return
        try:
            more = feed()
        except Exception:  # noqa: BLE001 - what was fed so far still runs
            logging.getLogger(__name__).exception(_text("log_feed_failed"))
            more = None
        if more is None:
            feeding[0] = False
            queue.mark_feeding(run, False)
            say_replayed()
            drop_unwanted()
            return
        for job in more:
            job = dress(job)
            if job["id"] in wanted or job["id"] in taken:
                continue
            total[0] += 1
            if replayed(job):
                continue
            wanted[job["id"]] = job
            try:
                queue.publish(job)
            except OSError:
                pass
    kept_at = analysis_file(queue, test or "-".join(sorted(kinds)),
                            record["seq"] if record is not None else run)
    #: v1.0.105: a run carried on takes over the answers it already had
    #: (they left the queue when they came) instead of doing those rounds
    #: again - a stop or an update costs only the rounds being worked on
    replay = KeptAnswers(kept_at if resumed else None)
    replay_count = [0]

    def replayed(job: dict) -> bool:
        line = replay.pop(job["id"], None)
        if line is None:
            return False
        on_answer({"job": job, "result": dict(line.get("result") or {}),
                   "worker": line.get("worker") or "", "replayed": True})
        if test:                    # v1.0.321: no measure of the pace
            from . import test_board

            test_board.taken_over(test)
        counts["answered"] += 1
        replay_count[0] += 1
        return True

    def drop_unwanted() -> None:
        """v1.0.108 (3 November: 1.5.21 carried on after it left the
        KaraFun videos to K.1, and some 2200 of its rounds of them still
        waited): a run carried on takes back its waiting rounds that its
        test no longer asks for, once it has asked for all it wants."""
        if not resumed:
            return
        try:
            dropped = queue.withdraw(run, keep=set(wanted))
        except OSError:
            return
        if dropped:
            logging.getLogger(__name__).info(
                _text("log_queue_not_wanted"), dropped, test)

    def say_replayed() -> None:
        if replay_count[0] and not replay_said[0]:
            replay_said[0] = True
            logging.getLogger(__name__).info(
                _text("log_run_replayed"), replay_count[0],
                record["seq"] if record is not None else run, test)
    replay_said = [False]

    def look_at(answer: dict) -> None:
        try:
            good = bool(judge_answer(answer))
        except Exception:  # noqa: BLE001 - a look, never a fall
            good = usable(answer)
        early["seen"] += 1
        early["good"] += int(good)
        early["row"] = 0 if good else early["row"] + 1
        if early["why"]:
            return
        failed = str((answer.get("result") or {}).get("failed") or "")[:200]
        if early["seen"] >= EARLY_LOOK and early["good"] == 0:
            early["why"] = _text("queue_stopped_first").format(
                count=early["seen"], example=failed or "-")
        elif early["row"] >= USELESS_IN_A_ROW:
            early["why"] = _text("queue_stopped_row").format(
                count=early["row"], example=failed or "-")
        if early["why"]:
            logging.getLogger(__name__).warning(_text("log_queue_stopped"),
                                                test, early["why"])

    use_snapshot = bool(resumed and code)
    code_home = queue.root.parent / "kt_code"
    counts = {"answered": 0, "local": 0, "run": run}
    published = [time.monotonic()]

    def republish() -> None:
        # A round an older version still held can come back into the
        # queue as ITS job (its helper was closed or fell silent), and no
        # worker of this version would ever take it: put it out again as
        # ours. publish() leaves rounds being worked on or answered alone.
        if time.monotonic() - published[0] < _REPUBLISH_S:
            return
        published[0] = time.monotonic()
        for job in list(wanted.values()):
            if legacy.holds(job["id"]) or job["id"] in taken:
                continue
            try:
                if queue.publish(job):
                    # v1.0.114: a round put out again is written down
                    logging.getLogger(__name__).info(
                        _text("log_round_republished"),
                        job.get("label", job["id"]))
            except OSError:
                pass

    seen_runs: dict = {"at": -1e9, "open": set()}

    def open_runs() -> set:
        """The runs that are open (looked at once a minute)."""
        if time.monotonic() - seen_runs["at"] > 60:
            from . import run_code

            found = set()
            try:
                for path in run_code._run_files(queue.root):
                    record = _read_json(path)
                    if isinstance(record, dict) and \
                            record.get("state") == "open":
                        found.add(str(record.get("run")))
            except OSError:
                pass
            found.discard(run)
            seen_runs.update(at=time.monotonic(), open=found)
        return seen_runs["open"]

    taken: set = set()

    def gather() -> None:
        legacy.tend()
        for number, (where, answer) in enumerate(
                [(queue, answer) for answer in queue.answers()] +
                legacy.answers()):
            # v1.0.340: between two answers a stop is heard; the rest stays
            # for next time
            if number and cancelled():
                break
            job = answer.get("job") or {}
            if job.get("kind") not in kinds:
                continue
            # v1.0.81: an answer of another run is not this run's - left
            # to that run while it is open (C.3 and C.6 read discs at the
            # same time), set aside when its run is over or of other code
            # (on 22 October C.3 took five failed answers of the run
            # before as its own first rounds and stopped)
            if job["id"] not in wanted and (
                    str(job.get("run") or run) != run or
                    str(job.get("version") or version) != str(version)):
                if str(job.get("run") or "") in open_runs():
                    continue
                where.take_answer(job["id"])
                shutil.rmtree(where.out_dir(job["id"]), ignore_errors=True)
                logging.getLogger(__name__).info(
                    _text("log_stale_answer"), job.get("label", job["id"]))
                continue
            if job["id"] in taken:
                # v1.0.114: a round answered twice - the first counted
                where.take_answer(job["id"])
                shutil.rmtree(where.out_dir(job["id"]), ignore_errors=True)
                logging.getLogger(__name__).info(
                    _text("log_double_answer"), job.get("label", job["id"]),
                    answer.get("worker", "?"))
                continue
            if where is not queue:
                _bring_out(where, queue, job["id"])
            where.take_answer(job["id"])
            taken.add(job["id"])
            # v1.0.117 (the owner): a round put back whose answer came
            # after all leaves the waiting list
            try:
                (queue.jobs / f"{job['id']}.json").unlink()
            except OSError:
                pass
            if (queue.claimed / f"{job['id']}.json").exists():
                # another worker is on it too: it stops
                try:
                    (queue.claimed / f"{job['id']}.answered").touch()
                except OSError:
                    pass
            result = answer.get("result") or {}
            if result.get("cancelled"):
                continue
            if "failed" not in result and not job.get("for"):
                queue.note_speed(answer.get("worker", ""), job_class(job),
                                 result.get("seconds"),
                                 version=str(job.get("version") or ""),
                                 job_id=str(job.get("id") or ""))
                queue.note_peak(job_class(job), result.get("peak_mb"))
            keep_for_analysis(kept_at, answer,
                              files=_has_files(queue.out_dir(job["id"])))
            look_at(answer)
            on_answer(answer)
            if wanted.pop(job["id"], None) is not None:
                counts["answered"] += 1
        _tell_watchers()
        # v1.0.55 (B766): nothing of this test waits any more - only
        # rounds being worked on: the next test may begin
        if out_there[0] and NEWEST[0] == run and not feeding[0] and not any(
                (queue.jobs / f"{job_id}.json").exists()
                for job_id in wanted):
            TAIL.set()

    out_there = [False]
    gather()
    for job in list(wanted.values()):
        if replayed(job):
            wanted.pop(job["id"], None)
    if feed is None:
        say_replayed()
        drop_unwanted()
    for job in wanted.values():
        if not legacy.holds(job["id"]):
            queue.publish(job)
    out_there[0] = True
    me = own_worker()

    def say_own(state: str, job: dict | None = None,
                began: float | None = None) -> None:
        left = None
        if job is not None and began is not None:
            mine = smart.mine(job_class(job))
            if mine is not None:
                left = max(0.0, mine - (time.monotonic() - began))
        queue.status(me, state, "cpu", job, counts["local"], left,
                     can=can, lanes=local_lanes)

    smart = Smart(queue, me)
    from . import proc

    if proc.is_windows():
        queue.look_at_room()
    finished = [False]

    def pause_now() -> None:
        # v1.0.97: no round of this program runs; the rest stays out
        gather()
        say_own("stopped")
        if feeding[0]:
            queue.mark_feeding(run, False)
        if record is not None:
            try:
                run_code.touch_run(queue.root, record)
            except OSError:
                pass
        logging.getLogger(__name__).info(_text("log_paused_test"),
                                         test or "-", len(wanted))
        raise Paused()

    def finish_if_asked() -> None:
        # B665: once, the first time the owner's stop-after-current is
        # seen: what nobody took goes, what is being worked on stays.
        # Every look after that: a round that came back (its helper fell
        # silent) is taken back too, or the test would wait for ever.
        if not finishing():
            return
        if finished[0]:
            back = [job_id for job_id in wanted
                    if not (queue.claimed / f"{job_id}.json").exists()]
            if back:
                queue.withdraw(run)
                for job_id in back:
                    wanted.pop(job_id, None)
            return
        finished[0] = True
        queue.withdraw(run)
        for job_id in list(wanted):
            if not (queue.claimed / f"{job_id}.json").exists():
                wanted.pop(job_id, None)
        logging.getLogger(__name__).info(_text("log_queue_finishing"),
                                         len(wanted))

    seen: dict = {}
    idle_since = None
    clock = time.monotonic
    doing_look = [-1e9]
    own_job: list = [None]
    pool = _pool(local_lanes) if local_lanes > 1 and not use_snapshot \
        else None
    running: dict = {}                  # future -> (job, count)

    def collect(wait: bool = False) -> None:
        for future in list(running):
            if not (wait or future.done()):
                job, count = running[future]
                count += 1
                running[future] = (job, count)
                if not job.get("twin"):     # the holder's beat is its own
                    queue.heartbeat(job["id"], me, count,
                                    job.get("token", ""))
                continue
            job, _count = running.pop(future)
            try:
                answer = future.result()
            except BrokenProcessPool:
                # v1.0.25 (B672): the pool fell over, not the round - it
                # goes back for another (or for this computer, serially).
                queue.release(job, count_try=False)
                broken[0] = True
                continue
            except Exception as exc:  # noqa: BLE001 - one job
                answer = {"failed": f"{type(exc).__name__}: {exc}"[:300]}
            queue.finish(job, answer, me, "cpu")
            counts["local"] += 1

    broken = [False]
    #: v1.0.31: rounds that fell over on this computer. A helper does those;
    #: this computer goes on taking the others.
    crashed_here: set = set()

    def accept_here(job: dict) -> bool:
        # v1.0.102 (the owner: the window of the program hangs while the
        # work goes on - let it do fewer rounds itself): a heavy round is
        # left to the helpers while at least HEAVY_HELPERS of them are there.
        # v1.0.156 (the owner: first the window and the stop button, then
        # handing out rounds, own rounds last): every round is, then -
        # v1.0.250 (the owner, 8 December: the program's computer only
        # hands out, it could do light rounds too): except a light one
        if _helpers_there(queue) >= HEAVY_HELPERS and not light_round(job):
            return False
        # v1.0.274 (14 December: C.19's run took C.18's lyrics rounds,
        # which share its place in the line, and answered "unknown kind" 27
        # times - C.18 stopped): only rounds this run has a handler for
        if job.get("kind") not in handlers:
            return False
        return job.get("id") not in crashed_here and local_accept(job)

    while pool is not None and feeding[0] and not cancelled():
        take_feed()                     # a pool of lanes takes them all first
        # v1.0.112: rounds that fell silent go back meanwhile too
        queue.requeue_stale(seen)
        if feeding[0]:
            sleep(1.0)
    while pool is not None and wanted and not cancelled():
        try:
            gather()
            collect()
            queue.requeue_stale(seen)
            republish()
            finish_if_asked()
            if not wanted:
                break
            say_own("working" if running else _own_idle(queue))
            if pausing() and not running:
                pool.shutdown(wait=False, cancel_futures=True)
                pause_now()
            while not broken[0] and not finishing() and \
                    not pausing() and not all_paused(queue) and \
                    len(running) < local_lanes and \
                    not resting():                        # v1.0.81/82
                # v1.0.250: with the helpers at work, light rounds only
                free = (may_work_here(queue) or helpers_idle(queue)) and \
                    not helper_could_take(queue)
                job, _newer = smart.claim(
                    version, local_accept if free else
                    (lambda found: local_accept(found) and
                     light_round(found)))
                if job is None:
                    break
                on_local(job)
                try:
                    running[pool.submit(_child_round, job["kind"], job,
                                        str(queue.root))] = (job, 0)
                except BrokenProcessPool:
                    queue.release(job, count_try=False)
                    broken[0] = True
        except BrokenProcessPool:
            broken[0] = True
        if broken[0]:
            # B672: 1.5.15 stopped on this (a child process died, the whole
            # test fell over). Now what the pool held goes back into the
            # queue and this computer goes on without the pool, one round
            # at a time.
            for job, _count in running.values():
                queue.release(job, count_try=False)
            running.clear()
            pool.shutdown(wait=False, cancel_futures=True)
            pool = None
            logging.getLogger(__name__).warning(_text("log_pool_broken"))
            break
        for _tick in range(max(1, int(poll_s))):
            if cancelled():
                break
            sleep(1.0)
    if pool is not None:
        if cancelled():
            for future in running:
                future.cancel()
            for job, _count in running.values():
                queue.release(job)
            running.clear()
        else:
            collect(wait=True)
            gather()
        pool.shutdown(wait=not cancelled(), cancel_futures=True)
    while pool is None and (wanted or feeding[0]) and not cancelled():
        take_feed()
        gather()
        # v1.0.90: what this program does while the rounds are out;
        # v1.0.131 (the owner: whether K.1 waited for something or worked
        # in the program was not clear): how many wait for a computer, how
        # many a helper has, how many this program does
        if clock() - doing_look[0] >= DOING_LOOK_S:
            doing_look[0] = clock()
            set_doing(handing_out_text(
                queue, test or "-".join(sorted(kinds)), counts["answered"],
                total[0], wanted, feeding[0], own_job[0]))
        queue.requeue_stale(seen)
        republish()
        # v1.0.105: a kind of round every computer got stuck on: stop
        if not early["why"] and clock() - strand_look[0] >= STRAND_LOOK_S:
            strand_look[0] = clock()
            gone = stranded(queue, run, own_ok=not LOCAL_OFF)
            # v1.0.122 (the owner: E.10 "stopte na een tijdje"; its murmel
            # rounds had shut out their three computers for a while): a
            # shut-out lapses (Queue.EXCLUDE_KEEP_S) - the test stops only
            # when no computer is left for longer than that
            if not gone:
                strand_since[0] = None
            elif strand_since[0] is None:
                strand_since[0] = clock()
                logging.getLogger(__name__).info(
                    _text("log_queue_stranded_waits"), test,
                    ", ".join(gone))
            if gone and clock() - strand_since[0] < STRAND_WAIT_S:
                gone = []
            if gone:
                early["why"] = _text("queue_stopped_no_helper").format(
                    kind=", ".join(gone))
                logging.getLogger(__name__).warning(
                    _text("log_queue_stopped"), test, early["why"])
                break
        if not wanted:
            if feeding[0]:
                sleep(1.0)
                continue
            break
        if helpers_idle(queue) and any(queue.jobs.glob("*.json")):
            idle_since = idle_since if idle_since is not None else clock()
        else:
            idle_since = None
        finish_if_asked()
        if not wanted:
            break
        if pausing():
            pause_now()
        stuck = idle_since is not None and clock() - idle_since > stuck_s
        if finishing():
            stuck = False
        # v1.0.55 (B766): two tests at once (the next began while this
        # one waits for its last rounds) do one round at a time here
        # v1.0.81 (the owner: hand out more, do less here): no round here
        # while a helper waits that could do one - this program's round
        # holds up the answers and the next rounds of the test meanwhile
        if not resting() and not all_paused(queue) and (stuck or (
                not finishing() and may_work_here(queue)
                and not helper_could_take(queue)
                and not (helpers_only and helpers_alive(queue)))) and \
                _LOCAL_ROUND.acquire(blocking=False):
            try:
                if stuck:
                    job, _newer = queue.claim(
                        me, version, lambda found: found.get("kind") in
                        handlers and local_accept(found))
                else:
                    job, _newer = smart.claim(version, accept_here)
            except BaseException:
                _LOCAL_ROUND.release()
                raise
            if job is None:
                _LOCAL_ROUND.release()
            if job is not None:
                on_local(job)
                own_job[0] = job
                doing_look[0] = -1e9
                handler = handlers.get(job.get("kind"))
                began = clock()
                job["began_at"] = time.time()           # B774
                expected = expected_of(job, smart)      # B777
                job["until"] = (job["began_at"] + expected
                                if expected is not None else None)
                logging.getLogger(__name__).info(
                            _text("log_own_round"), job.get("label", job["id"]),
                            time.strftime("%H:%M",
                                          time.localtime(job["began_at"])),
                            end_at(job["began_at"], expected))
                beating = threading.Event()

                def beat(job=job, began=began) -> None:
                    # The program's own round beats like a helper's, so it
                    # is not put back while it runs, and says how long it
                    # still takes.
                    count = 0
                    last = time.monotonic()
                    say_own("working", job, began)
                    while not beating.wait(STATUS_S):
                        if time.monotonic() - last >= HEARTBEAT_S:
                            last = time.monotonic()
                            count += 1
                            if not job.get("twin"):
                                queue.heartbeat(job["id"], me, count,
                                                job.get("token", ""))
                        say_own("working", job, began)

                beater = threading.Thread(target=beat, daemon=True)
                beater.start()
                box: dict = {}

                def work_round(job=job, handler=handler) -> None:
                    try:
                        if handler is None:
                            box["answer"] = {
                                "failed": f"unknown kind {job['kind']}"}
                        elif use_snapshot:
                            # v1.0.32: a run carried on from before: this
                            # computer does its rounds with the code the
                            # run began with, like a helper.
                            box["answer"] = run_code.run_round(
                                job, queue.root, cancelled, code_home)
                        elif local_lanes > 1 or _isolate(job) or \
                                ISOLATE_OWN_ROUNDS:
                            # B674: rounds meant for a process of their
                            # own never run inside the program, also not
                            # after the pool fell over. v1.0.31: the
                            # rounds that need the aligner too, so this
                            # computer can take them: a crash costs the
                            # round and not the program.
                            box["answer"] = _isolated_round(job, queue)
                        else:
                            box["answer"] = handler(job, queue, cancelled)
                    except Exception as exc:  # noqa: BLE001 - one job
                        box["answer"] = {
                            "failed": f"{type(exc).__name__}: {exc}"[:300]}

                # v1.0.28 (B662): the round runs beside the look at the
                # queue, so the answers of the helpers keep coming in and
                # the count and the end time keep moving meanwhile.
                worker = threading.Thread(target=work_round, daemon=True)
                worker.start()
                hung = False
                try:
                    while worker.is_alive():
                        worker.join(timeout=float(poll_s))
                        if worker.is_alive():
                            gather()
                            queue.requeue_stale(seen)
                            republish()
                            # v1.0.128 (10 November: K.1's own round of
                            # one video stood still for an hour, and K.1
                            # with it): far over its time it goes back
                            if clock() - began > own_hang_s(expected):
                                hung = True
                                break
                finally:
                    beating.set()
                    beater.join(timeout=STATUS_S + 5.0)
                    _LOCAL_ROUND.release()
                    own_job[0] = None
                    doing_look[0] = -1e9
                if hung:
                    say_where(worker, job)
                    crashed_here.add(job["id"])
                    queue.release(job, count_try=False)
                    continue
                answer = box.get("answer") or {"failed": "no answer"}
                if answer.get("cancelled") or cancelled():
                    queue.release(job)
                    break
                if answer.get("crashed") and not stuck and \
                        _helper_for(queue, job):
                    # v1.0.27: the round's process died on this computer
                    # - a helper does it. v1.0.31: this computer goes on
                    # with the other rounds; it takes part in every test.
                    queue.release(job, count_try=False)
                    if job["id"] not in crashed_here:
                        logging.getLogger(__name__).warning(
                            _text("log_round_crashed_here"))
                    crashed_here.add(job["id"])
                    continue
                answer.setdefault("seconds", round(clock() - began, 1))
                queue.finish(job, answer, me, "cpu")
                counts["local"] += 1
                continue
        say_own(_own_idle(queue))
        for _tick in range(max(1, int(poll_s))):
            if cancelled():
                break
            sleep(1.0)
    gather()
    say_own("stopped")
    legacy.tidy()
    if record is not None:
        # Done when every round is answered; otherwise the run stays open
        # and the next start of the test carries on with it.
        if counts["answered"] >= total[0] and not feeding[0] and \
                not cancelled():
            run_code.finish_run(queue.root, record, "done")
        elif early["why"]:
            # B712: a run that gave nothing is not carried on with the
            # same code next time.
            run_code.finish_run(queue.root, record, "closed")
        else:
            run_code.touch_run(queue.root, record)
    queue.clear_excluded(run)           # v1.0.105: free again
    try:
        run_code.tidy_code(queue.root)
    except OSError:
        pass
    if cancelled():
        taken_back = queue.withdraw(run)
        try:
            from .translations import t

            logging.getLogger(__name__).info(t("log_queue_withdrawn"),
                                             taken_back)
        except Exception:  # noqa: BLE001 - a helper without texts
            pass
    if early["why"] and not asked_to_stop():
        raise StoppedEarly(early["why"] + "\n" + _text(
            "queue_stopped_where").format(path=kept_at))
    counts["analysis"] = str(kept_at)
    return counts


_SEAL_KEY: list = []


def _seal_key() -> str:
    """v1.0.296: this computer's open half (:mod:`modules.secret_box`),
    made once."""
    if not _SEAL_KEY:
        try:
            from . import secret_box

            _SEAL_KEY.append(secret_box.own_public())
        except Exception:  # noqa: BLE001 - then nothing to seal with
            _SEAL_KEY.append("")
    return _SEAL_KEY[0]
