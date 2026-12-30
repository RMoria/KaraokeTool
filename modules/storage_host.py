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
#: v1.0.204 (the owner, 3 December: "maak de time-out ook langer"):
#: 30 minutes (was 10) ...
#: v1.0.279: tasks that only read (asked again after a restart).
NO_HOLD = frozenset({"lib_listing", "k_listing", "k1_cd_lines",
                     "set_hf_token", "parts_check", "settle_scan",
                     # v1.0.364 (30 December: an update waited for a task
                     # behind two hours of the language model)
                     "voice_loud", "qwen_voices", "intros_find",
                     "sing_along"})
WAIT_TAKEN_S = 1800.0
#: v1.0.198: ... and while it is there (busy with a round), this long
#: (v1.0.204: 3 hours, was 1).
BUSY_WAIT_S = 3 * 3600.0
#: v1.0.204: while the task waits the host takes nothing else (its
#: rounds of every other kind shut out for it, renewed this often).
RESERVE_S = 30.0
RESERVE_WHY = "storage_task"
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
    from . import (aside_home, case_rules, cd_collection, db_import,
                   download_route, helper_cards, helper_script,
                   helper_parts, hf_login, intros, open_words, storage_login,
                   video_check, library, qwen_listen, sing_along, song_rename,
                   stems_done, voice_sound)

    # v1.0.198: the listing of the collection, and what is new in it
    # looked at (the register, modules.song_db)
    return {"c11_listing": cd_collection.listing,
            "c11_check": cd_collection.check,
            # v1.0.199: the CD lines of the KaraFun songs (K.1)
            "k1_cd_lines": video_check.cd_lines,
            # v1.0.201: the listing of the videos (K.1 and the other K)
            "k_listing": video_check.listing,
            # v1.0.206: the capitals of the songs at 100 % (C.14)
            "c14_scan": case_rules.scan, "c14_fix": case_rules.fix,
            "c14_restore": case_rules.restore,
            # v1.0.215: a script on one helper (E.17), the cards (M.2)
            "script": helper_script.script,
            "card_facts": helper_cards.card_facts,
            # v1.0.215: the files of the library (M.5)
            "lib_listing": library.lib_listing,
            # v1.0.218: the readings packed for the register (M.6)
            "pack_readings": db_import.pack_readings,
            # v1.0.219: the files of before put aside (M.6)
            "set_aside": db_import.set_aside,
            # v1.0.224: the login of the shares, sealed (M.7)
            "set_login": storage_login.set_login,
            # v1.0.281: the Hugging Face token for murmel, sealed (M.16)
            "set_hf_token": hf_login.set_hf_token,
            # v1.0.317: the parts of the helper, tried a little (M.17)
            "parts_check": helper_parts.check,
            # v1.0.319: the answers waiting, looked up where they lie
            "settle_scan": open_words.scan,
            # v1.0.321: the stems of the songs at 100 % (M.19)
            "stems_done": stems_done.clear,
            # v1.0.361: when the voices of the loose songs sound (E.33)
            "voice_loud": voice_sound.for_songs,
            # v1.0.364: Qwen hears the loose songs (C.23)
            "qwen_voices": qwen_listen.for_songs,
            # v1.0.365: the files of a song under its real name (C.24)
            "rename_songs": song_rename.on_disk,
            # v1.0.366: the intros of producers (C.25)
            "intros_find": intros.find_on_disk,
            "intros_cut": intros.cut_on_disk,
            # v1.0.367: the versions to sing along with (C.26)
            "sing_along": sing_along.on_disk,
            # v1.0.335: what was put aside, to the root of the storage (M.20)
            "aside_home": aside_home.gather,
            # v1.0.209: downloads past a day limit (M.4), on any helper
            "net_ip": download_route.net_ip,
            "dl_youtube": download_route.dl_youtube}


TASKS = ("c11_listing", "c11_check", "k1_cd_lines",
         "k_listing", "c14_scan", "c14_fix", "net_ip", "dl_youtube",
         "c14_restore", "script", "card_facts",
         "lib_listing", "pack_readings", "set_aside", "set_login",
         "set_hf_token", "parts_check", "settle_scan", "stems_done",
         "aside_home", "voice_loud", "qwen_voices", "rename_songs",
         "intros_find", "intros_cut", "sing_along")
#: v1.0.209: tasks that leave files in the round's folder (``out``).
OUT_TASKS = ("dl_youtube",)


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
    # v1.0.209: a task for any computer (M.4) has no share to translate
    args = _paths(payload["args"], lambda path: to_local(
        path, share, local)) if share else dict(payload["args"])
    if payload["task"] in OUT_TASKS and queue is not None:
        args["out"] = str(queue.out_dir(job["id"]))
    try:
        found = task(**args)
    finally:
        ended.set()
        if telling:
            teller.join(timeout=5)
            try:
                (Path(queue.root) / PROGRESS / f"{job['id']}.json").unlink()
            except OSError:
                pass
    return {"result": _paths(found, lambda path: to_share(path, share,
                                                          local))
            if share else found,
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


def reserve(queue, host: str, job_id: str) -> int:
    """v1.0.204 (the owner, 3 December: when a task is made for one
    computer, it takes nothing else until that task began): every other
    kind of waiting round shut out for ``host`` (as a round that failed
    there would be - the helpers know that already); how many kinds."""
    from . import work_queue

    pairs = set()
    for path, moment in queue.waiting_files():
        job = queue._waiting_job(path, moment)
        # v1.0.207 (3 December: K.6 and C.14 each had a task waiting for
        # Pav and each shut the other out - Pav took neither): never a
        # task of the storage
        if not isinstance(job, dict) or job.get("id") == job_id or \
                job.get("kind") == JOB_KIND:
            continue
        run = str(job.get("run") or "")
        if run:
            pairs.add((run, work_queue.job_class(job)))
    for run, cls in pairs:
        for _time in range(work_queue.Queue.SHUT_OUT_AFTER):
            queue.exclude(run, f"{host}-lane", cls, RESERVE_WHY)
    return len(pairs)


def release(queue, host: str) -> None:
    """What :func:`reserve` shut out for ``host``, free again."""
    import json

    from . import work_queue

    try:
        paths = list(queue.excluded_dir.glob(
            f"*__{work_queue._safe(host)}__*.json"))
    except OSError:
        return
    for path in paths:
        try:
            if json.loads(path.read_text(encoding="utf-8")).get("why") \
                    == RESERVE_WHY:
                path.unlink()
        except (OSError, ValueError, AttributeError):
            continue
    queue._excluded_seen = None


def ask(context, task: str, args: dict, cancelled, code: str,
        wait_taken_s: float = WAIT_TAKEN_S, now=time.monotonic,
        busy_wait_s: float = BUSY_WAIT_S, keep_free: bool = True):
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
           # v1.0.244 (the owner, 8 December: beside the language model
           # Pav takes only its own tasks, as the storage's): taken also
           # while Pav is kept for one test
           "exclusive": True,
           # v1.0.340: it brings its own code, so the helper of before does
           # it too (27 December: Pav had two hours of the language model
           # left before it could renew itself, and all the work on the
           # storage waited for that)
           "helper": work_queue.FIRST_OWN_HELPER,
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

    reserved = [0.0]

    def stop() -> bool:
        if cancelled():
            return True
        # v1.0.204: the host keeps free for the task until it took it
        # (v1.0.320: ``keep_free`` False - a small look holds nothing up)
        if keep_free and not taken() and \
                now() - reserved[0] >= RESERVE_S:
            reserved[0] = now()
            try:
                reserve(queue, found["host"], job["id"])
            except OSError:
                pass
        elif taken() and reserved[0]:
            reserved[0] = 0.0
            release(queue, found["host"])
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
        return not host_alive() or now() - began > busy_wait_s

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
    import contextlib

    from . import update_hold

    # v1.0.279 (14 December: updates waited hours for M.5's listing and
    # V.1's lists while Pav did the language model): a task that only
    # reads and is asked again after a restart holds no update
    holding = contextlib.nullcontext() if task in NO_HOLD else \
        update_hold.hold(queue.root / "commands", code,
                         t("storage_task_hold").format(task=task))
    with holding:
        try:
            work_queue.run_jobs(queue, [job], version,
                                {JOB_KIND: run_round},
                                lambda got: answer.update(got), stop,
                                local_accept=lambda job: False, test=code)
        finally:
            release(queue, found["host"])
    result = (answer.get("result") or {}).get("result")
    if result is None:
        logger.info(t("log_storage_task_self"), task, found["host"])
        return None
    logger.info(t("log_storage_task_done"), task, found["host"],
                (answer.get("result") or {}).get("seconds", 0))
    return result
