"""v1.0.268: C.16 on the processor of computers without a card for it.

The owner, 11 December: "Kijk ook of het mogelijk is om de llm te draaien
op pc's CPU als ze 10 GB geheugen of meer hebben. Alleen als ze geen
geschikte GPU hebben. Dit kan dan naar pc's als er geen andere taken te
doen zijn. Of bij iemand anders die helemaal geen pc met geschikte GPU
heeft" and "batches van ongeveer een uur sturen. Ze hebben vaak ook normale
dingen te doen, en dat wil ervoor zorgen dat de llm vast loopt".

A helper with 10 GB or more and no card for the model says ``llm_cpu``.
Every :data:`LOOK_S` the program looks: while open words are left, C.16 is
not held and no round waits in the queue, every such computer whose lanes
are all free gets one batch (the model on the processor, the open words
from the other end than the card's task takes them, stopped after
:data:`BATCH_S`). The answers go beside the others in ``answers_llm``
(one vote, as the card's), so it needs no card at all.
"""
from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "C.16"
#: Its rounds counted apart from C.16's own (that runs beside it).
RUN_CODE = "C.16C"
LABEL = "LLM-CPU"
CAN = "llm_cpu"
#: v1.0.277 (the owner, 14 December: batches of about 500 words to test,
#: about two hours on average, as on Pav now): a batch is a number of words - 500 the first time, then as many as the
#: computer did in :data:`TARGET_S` the batches before - with a safety
#: stop at :data:`BATCH_S`.
FIRST_WORDS = 500
TARGET_S = 2 * 3600.0
WORDS_LEAST, WORDS_MOST = 100, 8000
BATCH_S = 3 * 3600.0
#: How long a batch may take at most before it is given up.
WAIT_S = 4 * 3600.0
#: ``{"host": "Probook"}`` (v1.0.364: or ``{"hosts": [...]}``): computers
#: that get a batch now, beside the other tests (one at a time each).
FORCED = "llm_cpu.json"
SPEED = "llm_cpu_speed.json"
LOOK_S = 300.0
#: v1.0.291 (the owner, 16 December: C.16 on the processor when no other
#: work is left): while other rounds wait, this file lies in the open
#: words' folder and a batch on a processor stops after its file - its
#: answers are kept file by file.
YIELD = "_give_way.json"
#: v1.0.305 (22 December: 38 batches on Probook, all 0 words - each loaded
#: the model and gave way at once to C.19): a batch gives way only after
#: this long at work.
GIVE_WAY_AFTER_S = 15 * 60.0
#: v1.0.305 (the owner, 22 December: web helpers are switched off at
#: moments he does not choose, so they should send results sooner):
#: a helper over the web gets batches of about half an hour (a safety
#: stop at three quarters) and keeps its list of answered files after
#: every file.
WEB_TARGET_S = 30 * 60.0
WEB_BATCH_S = 45 * 60.0
_BUSY: dict[str, threading.Thread] = {}


def ours(job: dict) -> bool:
    return str(job.get("label") or "").startswith(f"{CODE} {LABEL}")


def free_hosts(statuses: list[dict]) -> list[str]:
    """The computers that say :data:`CAN` with no lane at work."""
    from . import work_queue

    can, working = set(), set()
    for status in statuses:
        host = work_queue.host_of(str(status.get("worker") or ""))
        if CAN in [str(c) for c in status.get("can") or []]:
            can.add(host)
        if status.get("state") == "working":
            working.add(host)
    return sorted(can - working)


def words_left(config_dir: Path) -> bool:
    import json

    try:
        rows = json.loads((Path(config_dir) / "c16_rounds.json").read_text(
            encoding="utf-8"))
        # v1.0.331: per kind of words the last run of it (one with nothing
        # left of its own kind stopped the others)
        last = {tuple(row.get("groups") or ()): int(row.get("left") or 0)
                for row in rows}
        return any(last.values()) if last else True
    except (OSError, ValueError, IndexError, AttributeError, TypeError):
        return True


def cans_of(statuses: list[dict]) -> list[set]:
    """v1.0.301: what each computer of C.16C (:data:`CAN`) can do."""
    out = []
    for status in statuses:
        can = {str(c) for c in status.get("can") or []}
        if CAN in can:
            out.append(can)
    return out


#: v1.0.339: what counts of a round's file, while the file is the same:
#: ``{path: (stamp, (ours, for, needs))}``.
_SEEN: dict = {}


def rounds_in(folder) -> list[tuple[bool, str, set]]:
    """v1.0.339 (27 December: two loops read all of 2,700 rounds at every
    look, and the window stood still): per round in ``folder`` whether it
    is ours, the computer it is for and what it needs - a file is read
    once."""
    import json
    import os

    out, here = [], set()
    try:
        with os.scandir(folder) as entries:
            found = [(entry.path, entry.stat()) for entry in entries
                     if entry.name.endswith(".json")]
    except OSError:
        return out
    for path, facts in found:
        here.add(path)
        stamp = (facts.st_mtime, facts.st_size)
        kept = _SEEN.get(path)
        if kept is None or kept[0] != stamp:
            try:
                job = json.loads(Path(path).read_text(encoding="utf-8"))
                job = job.get("job", job)
                kept = (stamp, (ours(job), str(job.get("for") or ""),
                                {str(n) for n in job.get("needs") or ()}))
            except (OSError, ValueError, AttributeError):
                continue
            _SEEN[path] = kept
        out.append(kept[1])
    start = os.path.join(str(folder), "")
    for path in [path for path in list(_SEEN)
                 if path.startswith(start) and path not in here]:
        _SEEN.pop(path, None)
    return out


def waiting_jobs(queue, cans: list | None = None) -> tuple[int, set]:
    """``(rounds waiting that are not ours, computers ours wait for or
    work on)``. v1.0.301: with ``cans`` only the rounds one of them could
    take are counted."""
    others, hosts = 0, set()
    for folder in (queue.jobs, queue.claimed):
        for mine, host, needs in rounds_in(folder):
            if mine:
                hosts.add(host.lower())
            elif folder == queue.jobs and not host:
                # v1.0.291: a round for one computer (E.17, a storage
                # task) is no work for the others
                if cans is None or any(needs <= can for can in cans):
                    others += 1
    return others, hosts


def waiting_needs(queue) -> list[set]:
    """v1.0.305: what each waiting round for any computer needs (not
    C.16C's own)."""
    return [needs for mine, host, needs in rounds_in(queue.jobs)
            if not mine and not host]


def over_web(statuses: list[dict], host: str) -> bool:
    """v1.0.305: ``host`` is a helper over the web site."""
    from . import work_queue

    return any(bool(status.get("via_relay")) for status in statuses
               if work_queue.host_of(str(status.get("worker") or "")) == host)


def takeable_for(needs: list[set], statuses: list[dict], host: str) -> int:
    """v1.0.305 (the owner: "Zolang C.19 nog werk heeft voor een pc ...
    geen C.16C-blok"): the rounds waiting that ``host`` itself could
    take; then it gets no batch (it takes that round)."""
    from . import work_queue

    cans = [{str(c) for c in status.get("can") or []}
            for status in statuses
            if work_queue.host_of(str(status.get("worker") or "")) == host]
    return sum(1 for need in needs if any(need <= can for can in cans))


def forced_hosts(config_dir: Path) -> list[str]:
    import json

    try:
        found = json.loads((Path(config_dir) / FORCED).read_text(
            encoding="utf-8"))
        return [str(host) for host in
                found.get("hosts") or [found.get("host")] if host]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def batch_words(config_dir: Path, host: str,
                target_s: float | None = None) -> int:
    """How many words the next batch of ``host`` gets: about
    :data:`TARGET_S` (``target_s``) at its pace so far,
    :data:`FIRST_WORDS` the first time."""
    import json

    try:
        rows = json.loads((Path(config_dir) / SPEED).read_text(
            encoding="utf-8")).get(host) or []
    except (OSError, ValueError, AttributeError):
        rows = []
    words = sum(int(r.get("words") or 0) for r in rows[-5:])
    seconds = sum(float(r.get("s") or 0) for r in rows[-5:])
    target_s = TARGET_S if target_s is None else target_s
    if not words or seconds <= 0:
        return int(FIRST_WORDS * min(1.0, target_s / TARGET_S))
    return int(max(WORDS_LEAST, min(WORDS_MOST,
                                    words / seconds * target_s)))


def keep_speed(config_dir: Path, host: str, words: int,
               seconds: float) -> None:
    import json

    path = Path(config_dir) / SPEED
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    data.setdefault(host, []).append({"at": time.time(), "words": words,
                                      "s": round(seconds)})
    data[host] = data[host][-20:]
    try:
        path.write_text(json.dumps(data, indent=1), encoding="utf-8")
    except OSError:
        pass


#: v1.0.302 (the owner, 18 December: 9B on the processors too, with 12
#: GB or more, 9B : 7B = 2 : 1 in C.16C): on a computer with this much
#: memory two batches of Qwen3.5 9B (the words read as the lyrics have
#: them, and those without lyrics) for one of Qwen2.5 7B (the words that
#: differ); its pace is kept per model, so the first batches measure it.
BIG_GB = 12.0
TURN_BIG = [("q35-9b", ["same", "none"])] * 2 + [("7b", ["differ"])]
TURN_SMALL = [("7b", ["differ"])]
TURN_FILE = "c16c_turn.json"


def ram_gb(statuses: list[dict], host: str) -> float:
    """The memory of ``host`` as its lanes say it (GB; 0 when unknown)."""
    from . import work_queue

    for status in statuses:
        if work_queue.host_of(str(status.get("worker") or "")).lower() == \
                host.lower():
            load = status.get("load") or {}
            if isinstance(load, dict) and load.get("ram_total_mb"):
                return float(load["ram_total_mb"]) / 1024.0
    return 0.0


def host_model(config_dir: Path, host: str, gb: float) -> tuple:
    """``(model, groups)`` of the next batch of ``host``; the turn moves
    on."""
    import json

    turn = TURN_BIG if gb >= BIG_GB else TURN_SMALL
    path = Path(config_dir) / TURN_FILE
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    if not isinstance(state, dict):
        state = {}
    number = int(state.get(host) or 0)
    state[host] = number + 1
    try:
        path.write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass
    model, groups = turn[number % len(turn)]
    return model, list(groups)


def batch_job(root: Path, task: dict, host: str, words: int = FIRST_WORDS,
              model: str = "7b", groups=None, web: bool = False) -> dict:
    from . import download_route

    from . import llm_rounds

    extra = {"index_every": 1} if web else {}
    # v1.0.308: the model and its words in the helper's window
    extra["label"] = llm_rounds.run_label(model, list(groups or []))
    data = {"model": model, "cpu": True,
            "rounds": {"open_words": dict(task, most=words, **extra,
                                          seconds=WEB_BATCH_S if web
                                          else BATCH_S, reverse=True,
                                          give_way=YIELD,
                                          give_way_after_s=GIVE_WAY_AFTER_S,
                                          groups=list(groups or []))}}
    return download_route._job(
        "script", {"source": (Path(root) / "tools" / "llm_host.py")
                   .read_text(encoding="utf-8"), "card": False,
                   "data": data}, host, LABEL, CODE)


def give_way(task: dict, others: int) -> None:
    """The batches on the processors give way while ``others`` rounds
    wait (:data:`YIELD`), and go on when none do."""
    import json

    place = Path(str(task.get("folder") or "")) / YIELD
    try:
        if others:
            place.write_text(json.dumps({"waiting": others,
                                         "at": time.time()}),
                             encoding="utf-8")
        elif place.exists():
            place.unlink()
    except OSError:
        pass


def feed(context) -> list[str]:
    """One batch for every free computer that can take it; the computers
    it went to."""
    from . import download_route, llm_rounds, test_hold, work_queue

    config_dir = Path(context.paths.config_dir)
    if CODE in test_hold.held(config_dir) or not words_left(config_dir) \
            or work_queue.stopping_all():
        return []
    queue = work_queue.queue_for(context).ensure()
    statuses = queue.active_workers()
    # v1.0.301: only rounds a computer of C.16C could take make the
    # batches give way (E.3's 660 rounds for the readers made them stop at
    # once, while those computers could not take one)
    others, taken = waiting_jobs(queue, cans_of(statuses))
    give_way(llm_rounds.open_task(context), others)
    # v1.0.321: no new batch while a song of priority waits (it would
    # load its model and end at once)
    if llm_rounds.priority_waits(config_dir):
        return []
    # v1.0.301 (the owner, 18 December: helpers stood still while rounds
    # waited that they could not take): a computer with no lane at work
    # gets a batch; v1.0.305: only when no waiting round is one it could
    # take itself - it gives way when that changes (:func:`give_way`)
    needs = waiting_needs(queue)
    hosts = [host for host in free_hosts(statuses)
             if not takeable_for(needs, statuses, host)]
    here = {work_queue.host_of(str(status.get("worker") or ""))
            for status in statuses}
    hosts += [host for host in forced_hosts(config_dir)
              if host in here and host not in hosts]
    sent = []
    for host in hosts:
        if host.lower() in taken or (host in _BUSY and
                                     _BUSY[host].is_alive()):
            continue
        model, groups = host_model(config_dir, host, ram_gb(statuses, host))
        pace = f"{host}~{model}"
        web = over_web(statuses, host)
        words = batch_words(config_dir, pace,
                            WEB_TARGET_S if web else None)
        job = batch_job(Path(context.paths.root), llm_rounds.open_task(
            context), host, words, model=model, groups=groups, web=web)
        logger.info(t("log_llm_cpu_model"), host, model, ", ".join(groups))

        def work(job=job, host=host, pace=pace) -> None:
            from . import cdg_watch, download_route as route

            got: dict = {}
            began = time.monotonic()
            try:
                download_route._run(context, [job], lambda: False,
                                    got.update, WAIT_S, code=RUN_CODE)
                result = (route._result(got) if got else {}) or {}
                result = result.get("result") or {}
                done = int(result.get("open_words") or 0)
                if done:
                    keep_speed(config_dir, pace, done,
                               time.monotonic() - began)
                logger.info(t("log_llm_cpu_back"), host, done,
                            round((time.monotonic() - began) / 60),
                            str(result.get("error") or "")[:200])
                cdg_watch.ask_settle(config_dir, CODE)
            except Exception:  # noqa: BLE001 - tried again later
                logger.debug(t("log_llm_cpu_failed"), host, exc_info=True)

        thread = threading.Thread(target=work, daemon=True,
                                  name=f"llm-cpu-{host}")
        _BUSY[host] = thread
        thread.start()
        sent.append(host)
    if sent:
        logger.info(t("log_llm_cpu_sent"), ", ".join(sent),
                    batch_words(config_dir, sent[0]))
    return sent
