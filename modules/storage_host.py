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
round within :data:`WAIT_TAKEN_S` (off, or busy with a long round), the
program does the task itself, as before (:func:`ask` gives ``None``).
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path, PureWindowsPath

from .translations import t

logger = logging.getLogger(__name__)

CONFIG = "storage_host.json"
JOB_KIND = "storage_task"
#: The host has this long to take the round; then the program does it.
WAIT_TAKEN_S = 600.0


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
    from . import cd_collection

    return {"c11_prepare": cd_collection.prepare}


TASKS = ("c11_prepare",)


def run_round(job: dict, queue, stop) -> dict:
    """On the host: the task on its own disk."""
    payload = job["payload"]
    share, local = payload["share"], payload["local"]
    task = _tasks().get(payload["task"])
    if task is None:
        return {"failed": f"unknown task {payload['task']}"}
    began = time.monotonic()
    found = task(**_paths(payload["args"],
                          lambda path: to_local(path, share, local)))
    return {"result": _paths(found, lambda path: to_share(path, share,
                                                          local)),
            "seconds": round(time.monotonic() - began, 1)}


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

    def stop() -> bool:
        if cancelled():
            return True
        return not taken() and now() - began > wait_taken_s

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
