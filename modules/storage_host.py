"""v1.0.185: work done by the computer the storage hangs on.

The owner, 29 November: "Kan er een taak voor de helper op pav worden
gemaakt om via de share onderdelen van het hoofdprogramma uit te voeren.
Dit omdat de bestanden die gecheckt moeten worden toch daar staan. Pav=
10.0.0.242". The start of C.11 read some 90,000 discs over the network
while the helpers waited.

``config/storage_host.json``: ``{"host": "Pav", "share":
"\\\\\\\\10.0.0.242\\\\g", "local": "G:\\\\"}``. A task (:data:`TASKS`) goes
out as a round for that computer alone (``for``); it works there on its
own disk - every path under ``share`` becomes one under ``local``
(:func:`to_local`) - and gives back what the program needs, with the
paths as the program knows them. When the computer does not take the
round within :data:`WAIT_TAKEN_S` while it is away (v1.0.198: busy with
a round, within :data:`BUSY_WAIT_S`), the program does the task itself,
as before (:func:`ask` gives ``None``).

v1.0.187 (the owner, 30 November: "er is weer geen voortgang te zien"):
the host writes how far it is (:data:`PROGRESS`, every
:data:`PROGRESS_S`) and the program shows it on the board.
"""
from __future__ import annotations

import json
import logging
import threading
import time
from pathlib import Path, PureWindowsPath

from .translations import t

logger = logging.getLogger(__name__)

CONFIG = "storage_host.json"
JOB_KIND = "storage_task"
#: The host has this long to take the round; then the program does it.
WAIT_TAKEN_S = 600.0
#: v1.0.198: ... and while it is there (busy with a round), this long.
BUSY_WAIT_S = 3600.0
#: Where the host says how far it is (in the queue, one file a round).
PROGRESS = "storage_progress"
PROGRESS_S = 15.0


def settings(config_dir: Path) -> dict:
    try:
        found = json.loads((Path(config_dir) / CONFIG).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(found, dict) or not found.get("host") or \
            not found.get("share") or not found.get("local"):
        return {}
    return found


def _swap(path: str, old: str, new: str) -> str:
    text, old = str(path), str(old).rstrip("\\/")
    if not text.lower().startswith(old.lower()):
        return text
    rest = text[len(old):].lstrip("\\/")
    return str(PureWindowsPath(new, *[part for part in
                                     rest.replace("/", "\\").split("\\")
                                     if part])) \
        if "\\" in new or ":" in new else str(Path(new, rest))


def to_local(path: str, share: str, local: str) -> str:
    """``\\\\10.0.0.242\\g\\x`` as the host has it: ``G:\\x``."""
    return _swap(path, share, local)


def to_share(path: str, share: str, local: str) -> str:
    """The way back."""
    return _swap(path, local, share)


def _paths(value, change):
    if isinstance(value, str):
        return change(value)
    if isinstance(value, list):
        return [_paths(item, change) for item in value]
    if isinstance(value, dict):
        return {key: _paths(item, change) for key, item in value.items()}
    return value


def _tasks() -> dict:
    from . import cd_collection, cdg_yardstick, karafun_check

    # v1.0.198: the listing of the collection, and what is new in it
    # looked at (the register, modules.song_db)
    return {"c11_listing": cd_collection.listing,
            "c11_check": cd_collection.check,
            # v1.0.196: the choice of the fixed yardstick of CDs
            "c13_choose": cdg_yardstick.candidates,
            # v1.0.199: the CD lines of the KaraFun songs (K.1)
            "k1_cd_lines": karafun_check.cd_lines,
            # v1.0.201: the listing of the videos (K.1 and the other K)
            "k_listing": karafun_check.listing}


TASKS = ("c11_listing", "c11_check", "c13_choose", "k1_cd_lines",
         "k_listing")


def run_round(job: dict, queue, stop) -> dict:
    """On the host: the task on its own disk."""
    payload = job["payload"]
    share, local = payload["share"], payload["local"]
    task = _tasks().get(payload["task"])
    if task is None:
        return {"failed": f"unknown task {payload['task']}"}
    began = time.monotonic()
    ended = threading.Event()
    telling = queue is not None and bool(job.get("id"))
    if telling:
        teller = threading.Thread(target=_tell_progress,
                                  args=(queue, job["id"], ended), daemon=True)
        teller.start()
    try:
        found = task(**_paths(payload["args"],
                              lambda path: to_local(path, share, local)))
    finally:
        ended.set()
        if telling:
            teller.join(timeout=5)
            try:
                (Path(queue.root) / PROGRESS / f"{job['id']}.json").unlink()
            except OSError:
                pass
    return {"result": _paths(found, lambda path: to_share(path, share,
                                                          local)),
            "seconds": round(time.monotonic() - began, 1)}


def _tell_progress(queue, job_id: str, ended) -> None:
    """On the host: what its board says, in the queue for the program."""
    from . import test_board

    path = Path(queue.root) / PROGRESS / f"{job_id}.json"
    while not ended.wait(PROGRESS_S):
        entries = [entry for entry in test_board.snapshot()
                   if entry.get("state") == test_board.RUNNING]
        if not entries:
            continue
        entry = max(entries, key=lambda entry: entry.get("at") or 0)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(
                {"phase": entry.get("phase") or "",
                 "done": entry.get("done"), "total": entry.get("total"),
                 "at": time.time()}), encoding="utf-8")
        except OSError:
            continue


def progress_of(queue_root: Path, job_id: str) -> dict:
    """What the host last said of this round (``{}`` when nothing)."""
    try:
        found = json.loads((Path(queue_root) / PROGRESS /
                            f"{job_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def ask(context, task: str, args: dict, cancelled, code: str,
        wait_taken_s: float = WAIT_TAKEN_S, now=time.monotonic):
    """The task done by the host; ``None`` when there is none or it did
    not take it in time (the program then does it itself)."""
    from . import __version__, test_board, work_queue

    found = settings(context.paths.config_dir)
    if not found:
        return None
    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, f"{code}:{task}", __version__,
                                     False, kinds={JOB_KIND})
    job = {"id": work_queue.job_id(f"storage|{task}|{version}|{now()}"),
           "kind": JOB_KIND, "class": f"storage:{task}", "needs": [],
           "for": found["host"], "label": f"{code} {task}"[:60],
           "payload": {"task": task, "args": args, "share": found["share"],
                       "local": found["local"]}}
    answer: dict = {}
    began = now()
    test_board.running(code, phase=t("storage_task_out").format(
        host=found["host"]))
    logger.info(t("log_storage_task_out"), task, found["host"])

    def taken() -> bool:
        return (queue.claimed / f"{job['id']}.json").exists() or \
            bool(answer)

    shown = [0.0]

    def stop() -> bool:
        if cancelled():
            return True
        if now() - shown[0] >= PROGRESS_S:
            shown[0] = now()
            there = progress_of(queue.root, job["id"])
            if there:
                test_board.running(
                    code, done=there.get("done"), total=there.get("total"),
                    phase=t("storage_task_at").format(
                        host=found["host"], phase=there.get("phase") or "-"))
        if taken() or now() - began <= wait_taken_s:
            return False
        # v1.0.198 (2 December: Pav was busy with a round of the interim
        # pass, 15 minutes, and the laptop listed the collection itself
        # for hours): a host that is there and busy is waited for, up to
        # BUSY_WAIT_S; only one that is away is done without
        return not host_alive() or now() - began > BUSY_WAIT_S

    alive_at = [-1e9, False]

    def host_alive() -> bool:
        if now() - alive_at[0] >= 30.0:
            alive_at[0] = now()
            name = str(found["host"]).lower()
            try:
                alive_at[1] = any(
                    str(status.get("host") or status.get("worker") or "")
                    .lower().startswith(name) and
                    status.get("state") != "stopped"
                    for status in queue.active_workers())
            except Exception:  # noqa: BLE001 - not known: away
                alive_at[1] = False
        return alive_at[1]

    # v1.0.198: an update waits for such a task (modules.update_hold)
    from . import update_hold

    with update_hold.hold(queue.root / "commands", code,
                          t("storage_task_hold").format(task=task)):
        work_queue.run_jobs(queue, [job], version, {JOB_KIND: run_round},
                            lambda got: answer.update(got), stop,
                            local_accept=lambda job: False, test=code)
    result = (answer.get("result") or {}).get("result")
    if result is None:
        logger.info(t("log_storage_task_self"), task, found["host"])
        return None
    logger.info(t("log_storage_task_done"), task, found["host"],
                (answer.get("result") or {}).get("seconds", 0))
    return result
