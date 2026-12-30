"""v1.0.332: a computer never runs full.

The owner, 25 December, after Pav had stood still for half an hour (the
language model and two listeners of 11 GB at once on 16 GB): a computer
that hangs is a very big mistake, prevent it at all times.

Until then a round asked for a computer of a size (``ram16``); how much was
free at that moment was looked at by nobody. Now every lane writes down the
round it is on in a folder of this computer (:func:`folder`), with the
memory such a round takes and holds, and

* a lane takes a round only when it fits in what is free now, less what the
  rounds beside it still have to grow (:func:`fits`, :func:`enter`);
* while a round runs its memory is watched (:class:`Watch`); when the
  computer runs short the newest round that holds much goes back in the
  line - never the language model, never a small task of the storage.

A round that went back here for its memory, or because a model would not
fit on the disk, is of a kind this computer leaves alone for
:data:`LEAVE_S` (:func:`leave`); why is in the helper's window and, through
the queue, in the log of the program (:func:`tell`).
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
from pathlib import Path

from . import proc

#: What stays free beside a new round when others are at work (MB).
MARGIN_MB = 1024.0
#: A kind never measured: a round of a song, and any other.
SONG_MB = 3500.0
SMALL_MB = 500.0
#: The language model: 9B and 7B, and 35B (it reads itself from the disk).
MODEL_MB = 7000.0
BIG_MODEL_MB = 8000.0
#: Free memory under which the newest round goes back: after so many
#: seconds, and nearly none left: at once.
LOW_MB, LOW_S = 700.0, 20.0
OUT_MB, OUT_S = 300.0, 4.0
#: v1.0.336 (the Probook, 24 and 25 December: two listeners asked 58 GB on
#: 16 GB; Windows put it on the disk, so a little memory stayed free, until
#: nothing was left and the computer fell over, three times): all programs
#: together asked this many times the memory there is - as low, as out.
ASKED_LOW, ASKED_OUT = 2.0, 2.5
#: A round that holds less gives nothing back.
HOLDS_MB = 300.0
#: v1.0.364: C.23, a task of the storage that holds a model.
QWEN_CLASS, QWEN_MB = "storage:qwen_voices", 6000.0
LOOK_S = 4.0
#: A lane that wrote nothing for so long is gone.
GONE_S = 15 * 60.0
LEAVE_S = 6 * 3600.0
#: The biggest rounds, alone on a computer nobody measured them on, may
#: ask this much more than is free: the watch is there.
ALONE_SHARE = 1.2
REFUSED = "refused"
_MINE = {"path": None}


def folder() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    home = Path(base) / "KaraokeToolHelper" if base else \
        Path(tempfile.gettempdir())
    return home / "rounds_now"


def _read(path: Path) -> dict:
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _write(path: Path, data: dict) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        spare.write_text(json.dumps(data), encoding="utf-8")
        os.replace(spare, path)
    except OSError:
        pass


def is_model(job: dict) -> bool:
    return bool(re.search(r"\bLLM\b", str((job or {}).get("label") or "")))


def small_task(job: dict) -> bool:
    from .work_queue import job_class, own_task

    return own_task(job) and job_class(job) != QWEN_CLASS


def need_mb(job: dict, peaks: dict | None) -> float:
    """The memory a round takes, as its kind was measured."""
    from .work_queue import class_peak, job_class

    if is_model(job):
        return BIG_MODEL_MB if "35B" in str(job.get("label")) else MODEL_MB
    if job_class(job) == QWEN_CLASS:
        return QWEN_MB
    known = class_peak(peaks or {}, job_class(job))
    if known:
        return float(known)
    return SONG_MB if any(str(n).startswith("ram")
                          for n in job.get("needs") or ()) else SMALL_MB


def others(now: float | None = None) -> list[dict]:
    """The rounds the other lanes of this computer are on."""
    now = time.time() if now is None else now
    out = []
    try:
        paths = list(folder().glob("lane_*.json"))
    except OSError:
        return out
    for path in paths:
        if path == _MINE["path"]:
            continue
        found = _read(path)
        if found and now - float(found.get("at") or 0) <= GONE_S:
            out.append(found)
    return out


def fits(job: dict, peaks: dict | None = None, free=None, asked=None
         ) -> bool:
    """Is there room for this round on this computer now?"""
    from .work_queue import job_class

    if small_task(job):
        return True
    if left_alone(job_class(job)):
        return False
    if ((asked or proc.asked_ram)() or 0.0) >= ASKED_LOW:
        return False
    room = (free or proc.free_ram_mb)()
    if room is None:
        return True
    need = need_mb(job, peaks)
    beside = others()
    if not beside:
        return need <= room * ALONE_SHARE
    growing = sum(max(0.0, float(o.get("need") or 0) -
                      float(o.get("held") or 0)) for o in beside)
    return need + MARGIN_MB <= room - growing


def enter(job: dict, peaks: dict | None = None, free=None) -> bool:
    """This lane takes the round: written down, one lane at a time, and
    looked at once more - two lanes may have seen the same room."""
    lock = folder() / "lock"
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return True
    mine = folder() / f"lane_{os.getpid()}.json"
    for _ in range(100):
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > 30:
                    lock.unlink()
            except OSError:
                pass
            time.sleep(0.1)
        except OSError:
            break
    try:
        _MINE["path"] = mine
        if not fits(job, peaks, free):
            _MINE["path"] = None
            return False
        _write(mine, {"need": need_mb(job, peaks), "held": 0.0,
                      "began": time.time(), "at": time.time(),
                      "model": is_model(job), "small": small_task(job),
                      "label": str(job.get("label") or "")})
        return True
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


def done() -> None:
    path, _MINE["path"] = _MINE["path"], None
    if path is not None:
        try:
            Path(path).unlink()
        except OSError:
            pass


class Watch:
    """The memory of the computer while this lane's round runs."""

    def __init__(self, job: dict, free=None, clock=time.monotonic,
                 asked=None) -> None:
        self.free = free or proc.free_ram_mb
        self.asked = asked or proc.asked_ram
        self.clock = clock
        self.last = -1e9
        self.low = self.out = None
        self.never = is_model(job) or small_task(job)

    def look(self, held) -> bool:
        """Must this round go? ``held()``: the MB it holds."""
        now = self.clock()
        if now - self.last < LOOK_S:
            return False
        self.last = now
        mine = _read(_MINE["path"]) if _MINE["path"] else {}
        room = self.free()
        asked = self.asked() or 0.0
        if asked >= ASKED_LOW:
            room = min(LOW_MB - 1 if room is None else room,
                       LOW_MB - 1 if asked < ASKED_OUT else OUT_MB - 1)
        if mine:
            mine.update(held=float(held() or 0.0), at=time.time())
            _write(Path(_MINE["path"]), mine)
        if room is None or room >= LOW_MB:
            self.low = self.out = None
            return False
        self.low = now if self.low is None else self.low
        self.out = None if room >= OUT_MB else \
            now if self.out is None else self.out
        if self.never or not mine or mine["held"] < HOLDS_MB:
            return False
        if now - self.low < LOW_S and (self.out is None or
                                       now - self.out < OUT_S):
            return False
        return not any(float(o.get("began") or 0) > mine["began"] and
                       float(o.get("held") or 0) >= HOLDS_MB and
                       not o.get("model") and not o.get("small")
                       for o in others())


# ------------------------------------------------ kinds left alone here

def _left() -> Path:
    return folder().with_name("rounds_left_alone.json")


def leave(cls: str, why: str, queue=None, host: str = "") -> None:
    """This kind of round not on this computer for a while, and why."""
    now = time.time()
    found = {key: row for key, row in _read(_left()).items()
             if now - float(row.get("at") or 0) < LEAVE_S}
    found[cls] = {"why": str(why)[:300], "at": now}
    _write(_left(), found)
    if queue is not None and host:
        _write(Path(queue.root) / REFUSED / f"{host}.json", found)


def left_alone(cls: str) -> bool:
    row = _read(_left()).get(cls)
    return bool(row) and time.time() - float(row.get("at") or 0) < LEAVE_S


_TOLD: set = set()


def tell(queue_root: Path) -> list[tuple[str, str, str]]:
    """For the program: what helpers refused, each once."""
    out = []
    for path in sorted((Path(queue_root) / REFUSED).glob("*.json")):
        for cls, row in _read(path).items():
            key = (path.stem, cls, row.get("at"))
            if key not in _TOLD and \
                    time.time() - float(row.get("at") or 0) < LEAVE_S:
                _TOLD.add(key)
                out.append((path.stem, cls, str(row.get("why") or "")))
    return out
