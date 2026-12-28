"""v1.0.230: E.18 - a small language model on Pav's card, measured.

The owner, 4 December: "Kan er op pav een kleine llm (qwen27 ofzo) draaien
op de kaart voor lyrics check of wordt dat veel te langzaam?" and "Llm test
exclusief laten draaien op pav, dus geen andere banen/taken bij die test".

A 27B model does not fit the GTX 1650 (4 GB); a 3B model at 4 bits does.
E.18 keeps Pav for itself (:meth:`modules.work_queue.Queue.reserve`: its
lanes take no other round), waits until Pav's rounds are done, and sends
``tools\\llm_host.py`` with :data:`PAIRS` pairs from the register:
a text read of a disc at 100 % with its own lyrics (the same song) or
with the lyrics of another (not). Pav fetches llama.cpp and the model,
asks, measures and clears it all away again. What came back:
``nakijken\\llm\\e18.json`` and the log; Pav is free again at the end,
also after a stop or a failure.
"""
from __future__ import annotations

import json
import re
import logging
import random
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.18"
#: v1.0.236 (the owner: "Ja probeer 7B"): the model measured.
MODEL = "auto"
#: v1.0.253 (the owner, 8 December: the language model is not Pav's, but
#: of every computer with a card that can carry it): the computer chosen
#: for the task now - the helper with the most memory on its card.
chosen = {"host": ""}
PAIRS = 200
#: v1.0.240 (7 December: the reservation stayed after E.18 and Pav did
#: nothing for an hour): Pav is kept for this long at a time, renewed
#: while E.18 runs, so a reservation left behind lapses soon.
KEEP_H = 0.5
RENEW_S = 600.0
#: How long to wait for Pav's rounds to end.
FREE_WAIT_S = 2 * 3600.0
TIMEOUT_S = 4 * 3600.0
SCRIPT = Path("tools") / "llm_host.py"


def pairs(db, count: int = PAIRS, seed: int = 18) -> list[dict]:
    """Half the same song, half another one's lyrics."""
    from . import song_language

    rows = db.execute(
        "SELECT r.data, f.song_key, s.language, s.language_from FROM "
        "reading r JOIN file f ON f.name = r.name COLLATE NOCASE JOIN song "
        "s ON s.key = f.song_key WHERE r.place = 'karaokecd_read' AND "
        "r.data IS NOT NULL AND f.status = 'present' AND EXISTS (SELECT 1 "
        "FROM lyrics l WHERE l.song_key = f.song_key AND l.data IS NOT "
        "NULL) LIMIT ?", (count * 4,)).fetchall()
    found = []
    seen = set()
    for blob, key, language, source in rows:
        if key in seen:
            continue
        read = song_language.text_of(blob)
        # the reference the program chose (its lines), else a site's text
        lyric = next((text for text in (song_language.text_of(row[0])
                                        for row in db.execute(
            "SELECT data FROM lyrics WHERE song_key=? AND data IS NOT NULL "
            "ORDER BY source = 'reference.json' DESC, chosen DESC",
            (key,))) if len(text.split()) >= 30), "")
        if len(read.split()) < 30 or len(lyric.split()) < 30:
            continue
        seen.add(key)
        found.append({"key": key, "read": read, "lyric": lyric,
                      "same": True,
                      "language": language if source == "disc" else ""})
        if len(found) == count:
            break
    rng = random.Random(seed)
    rng.shuffle(found)
    half = len(found) // 2
    others = [item["lyric"] for item in found[half:]]
    for number, item in enumerate(found[:half]):
        # another song's lyrics (never its own: those are in the other half)
        item["lyric"] = others[(number + 1) % len(others)] if others else ""
        item["same"] = False
        item["language"] = ""
    return found


#: v1.0.233: how many problem words and line splits are measured.
WORDS = 150
SPLITS = 100
#: Letters a reader takes for one another (as the CD readers do).
_SWAPS = (("l", "I"), ("I", "l"), ("i", "l"), ("rn", "m"), ("m", "rn"),
          ("cl", "d"), ("o", "0"), ("e", "c"), ("h", "b"), ("u", "v"),
          ("n", "h"), ("t", "f"))


def _blur(word: str, rng) -> str:
    """A word as a reader might have it wrong: a swap of look-alike
    letters, else a letter unknown (``?``)."""
    for _ in range(4):
        old, new = rng.choice(_SWAPS)
        at = word.find(old)
        if at >= 0:
            return word[:at] + new + word[at + len(old):]
    at = rng.randrange(1, max(2, len(word) - 1))
    return word[:at] + "?" + word[at + 1:]


def _lines_of(blob) -> list[list[str]]:
    """The read lines of a reading at 100 %, as words."""
    from . import song_store

    found = song_store.unpack(blob) or {}
    song = found.get("song") if isinstance(found, dict) else None
    out = []
    for line in (song or found or {}).get("lines") or []:
        words = [str(w.get("text") or "") for w in line.get("words") or []
                 if w.get("kind") != "instruction"]
        if words:
            out.append(words)
    return out


def problems(db, words: int = WORDS, splits: int = SPLITS,
             seed: int = 233) -> dict:
    """v1.0.233 (the owner, 4 December: "Zet in de llm test ook een
    onderdeel met hele zinnen"; the problem words): from the discs at
    100 % - the truth - ``words``: a line with one word made as a reader
    gets it wrong (two readings), the lyrics around it; ``lines``: two
    lines run together or one cut in the wrong place, with the lyrics."""
    from . import song_language

    rng = random.Random(seed)
    rows = db.execute(
        "SELECT r.data, f.song_key, s.language, r.name FROM reading r JOIN "
        "file f ON f.name = r.name COLLATE NOCASE JOIN song s ON s.key = "
        "f.song_key WHERE r.place = 'karaokecd_read' AND r.data IS NOT NULL "
        "LIMIT ?", ((words + splits) * 3,)).fetchall()
    out = {"words": [], "lines": []}
    for blob, key, language, name in rows:
        lines = [line for line in _lines_of(blob) if len(line) >= 3]
        if len(lines) < 6:
            continue
        lyric = next((text for text in (song_language.text_of(row[0])
                                        for row in db.execute(
            "SELECT data FROM lyrics WHERE song_key=? AND data IS NOT NULL "
            "ORDER BY source = 'reference.json' DESC, chosen DESC",
            (key,))) if len(text.split()) >= 30), "")
        at = rng.randrange(1, len(lines) - 2)
        context = [" ".join(line) for line in lines[max(0, at - 3):at]]
        if len(out["words"]) < words:
            line = lines[at]
            choice = [n for n, w in enumerate(line)
                      if len(song_language._WORD.findall(w)) == 1
                      and len(w) >= 4]
            if choice:
                n = rng.choice(choice)
                first, second = _blur(line[n], rng), _blur(line[n], rng)
                out["words"].append({
                    "key": key, "language": language or "",
                    "lyric": lyric, "before": context,
                    "line": [w if i != n else "[?]" for i, w in
                             enumerate(line)],
                    "readings": [first, second], "truth": line[n],
                    # v1.0.248 (E.21): where it is in the disc's lines
                    "name": name, "at": at, "n": n,
                    "song": [" ".join(words) for words in lines]})
                continue
        if len(out["lines"]) < splits:
            a, b = lines[at], lines[at + 1]
            if rng.random() < 0.5:
                given = [" ".join(a + b)]                 # run together
            else:
                cut = rng.randrange(1, len(a))            # cut wrong
                given = [" ".join(a[:cut]), " ".join(a[cut:] + b)]
            out["lines"].append({"key": key, "lyric": lyric,
                                 "before": context, "given": given,
                                 "truth": [" ".join(a), " ".join(b)]})
        if len(out["words"]) >= words and len(out["lines"]) >= splits:
            break
    return out


def open_job(queue, code: str = CODE) -> dict | None:
    """v1.0.238: a task of E.18 (or ``code``) waiting or being done (left
    by a run of before a restart), or ``None``."""
    for folder in (queue.claimed, queue.jobs):
        for path in sorted(Path(folder).glob("*.json")):
            try:
                job = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            # v1.0.271: a claimed task lies in its claim ({"job": ...});
            # missed, C.16 waited for Pav beside its own task of before
            if isinstance(job, dict):
                job = job.get("job", job)
            # v1.0.276: the label carries its run in front ("#356 C.16
            # LLM"); missed, C.16 waited two hours for its own task
            label = re.sub(r"^#\d+\s+", "", str((job or {}).get("label")
                                                or "")) \
                if isinstance(job, dict) else ""
            # v1.0.325 (24 December: K.16 took a listener's round of its
            # song for its question to the model, and waited for that):
            # only the model's own task
            if isinstance(job, dict) and (label + " ").startswith(
                    f"{code} LLM "):
                job.pop("token", None)
                return job
    return None


def choose_host(queue) -> str:
    """The helper that can carry the model (``llm``) with the most memory
    on its card (``vram<GB>``); ``""`` when there is none."""
    best, most = "", -1
    for status in queue.active_workers():
        can = [str(c) for c in status.get("can") or []]
        if "llm" not in can:
            continue
        gb = max([int(c[4:]) for c in can if c.startswith("vram") and
                  c[4:].isdigit()] or [0])
        if gb > most:
            best, most = queue_host(status), gb
            best = str(status.get("host") or best)
    return best


def _pav_busy(queue, host: str) -> int:
    """The lanes of ``host`` at work - v1.0.278: not its extra lanes (they
    take other rounds beside the model since v1.0.268; 14 December C.16
    waited for Pav's extra lane fetching lyrics, its card lane free)."""
    from . import extra_lanes

    return sum(1 for status in queue.active_workers()
               if queue_host(status) == host.lower()
               and status.get("state") == "working"
               and not extra_lanes.is_extra(str(status.get("worker") or "")
                                            .rsplit("-", 1)[-1]))


def queue_host(status: dict) -> str:
    from . import work_queue

    return work_queue.host_of(str(status.get("worker") or "")).lower()


def _hold(queue, hours: float, code: str = CODE, host: str = "") -> None:
    """v1.0.241 (7 December 14:17: renewing failed once - access denied
    replacing ``reserved.json`` while a helper read it - and the
    thread renewing it stopped): the reservation written, else written over
    in place; a failure never ends the renewing. ``hours`` 0: taken away
    (an end in the past where the file cannot go)."""
    from . import work_queue

    path = Path(queue.root) / work_queue.RESERVED
    if not hours:
        # v1.0.262 (9 December: C.16 stopped while E.18 had Pav - its end
        # took E.18's reservation away and Pav opened its extra lanes
        # beside E.18): only its own reservation is taken away
        try:
            kept = queue.reserved()
        except (AttributeError, OSError):
            kept = None
        if kept and str(kept.get("code") or "") != code:
            return
    for _ in range(10):
        try:
            queue.reserve(host if hours else "", code, hours)
            if hours or not path.exists():
                return
        except OSError:
            pass
        try:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump({"host": host, "code": code,
                           "until": time.time() + hours * 3600 if hours
                           else 0}, handle)
            return
        except OSError:
            time.sleep(1.0)


def _count_down(code: str, phase: str, expect_s: float, ended) -> None:
    """v1.0.257 (the owner, 9 December: "ik verwacht nu (eigenlijk al
    eerder) een tijdsindicatie van wanneer de taak klaar is"): the time
    left of the task on the board, from how long the last ones took,
    every minute until it is in."""
    import threading

    from . import test_board

    began = time.monotonic()

    def tick() -> None:
        while True:
            left = expect_s - (time.monotonic() - began)
            test_board.running(code, left_s=max(60.0, left), rough=True,
                               phase=phase if left > 0 else
                               phase + " - " + t("llm_longer"))
            if ended.wait(60.0):
                return

    threading.Thread(target=tick, daemon=True,
                     name=f"{code}_count_down").start()


#: The language models by their short name.
SHORT = {"q35-9b": "9B", "q35-35b": "35B", "7b": "7B"}


def model_name(data: dict) -> str:
    """v1.0.332 (the owner, 25 December: C.16 on Pav does not show which
    model is used): in the name of the round."""
    model = str((data or {}).get("model") or "")
    return SHORT.get(model, model)


def withdraw_task(queue, job_id: str) -> bool:
    """The run of the task ``job_id`` ended (its waiting task taken back,
    one being worked on told to stop). True when it was found."""
    for folder in (queue.jobs, queue.claimed):
        for path in Path(folder).glob("*.json"):
            try:
                job = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(job, dict) and str(job.get("id")) == job_id:
                queue.end_run(str(job.get("run") or ""))
                return True
    return False


#: v1.0.255: how long a round waits for a helper with a card, and how
#: often it looks.
HOST_WAIT_S = 1800.0
HOST_LOOK_S = 30.0


def send(context, cancelled, code: str, data: dict, phase: str,
         expect_s: float | None = None, urgent: bool = False):
    """v1.0.242: the script with ``data`` on Pav, Pav kept for it alone
    (E.18, E.20): the answer of the task, or a text when it did not go
    (not free, stopped)."""
    import threading

    from . import download_route, test_board, work_queue

    root = Path(context.paths.root)
    queue = work_queue.queue_for(context).ensure()
    # v1.0.301 (the owner: C.16 must go on, and wait in a pause instead of
    # ending - on 18 December it ended in the pause): while everything
    # pauses it waits
    while not cancelled() and work_queue.all_paused(queue):
        test_board.running(code, phase=t("llm_paused"))
        time.sleep(30)
    waiting = open_job(queue, code)
    host = str((waiting or {}).get("for") or "") or choose_host(queue)
    # v1.0.255 (8 December: after an install the helpers had not yet come
    # back with the new version, C.16 found no card and ended in 15 s): a
    # while is waited for a helper with a card before giving up
    began = time.monotonic()
    while not host and not cancelled() and \
            time.monotonic() - began < HOST_WAIT_S:
        test_board.running(code, phase=t("llm_host_waiting"))
        time.sleep(HOST_LOOK_S)
        host = choose_host(queue)
    chosen["host"] = host
    if not host:
        test_board.done(code)
        return t("llm_no_host")
    _hold(queue, KEEP_H, code, host)
    running = threading.Event()

    def renew() -> None:
        while not running.wait(RENEW_S):
            try:
                _hold(queue, KEEP_H, code, host)
            except Exception:  # noqa: BLE001 - tried again in 10 minutes
                logger.debug(t("log_e18_not_renewed"), exc_info=True)

    threading.Thread(target=renew, daemon=True,
                     name="e18_reservation").start()
    answer: dict = {}
    # v1.0.238 (7 December: the program restarted for an update while E.18
    # ran on Pav; E.18 carried on and sent a second task, the two met in
    # one folder and both failed): a task still out is waited for
    try:
        began = time.monotonic()
        while not waiting and _pav_busy(queue, host) and not cancelled():
            if time.monotonic() - began > FREE_WAIT_S:
                return t("e18_not_free").format(host=host)
            test_board.running(code, phase=t("e18_waiting").format(
                host=host, lanes=_pav_busy(queue, host)))
            time.sleep(30)
        if cancelled():
            return t("e18_stopped")
        test_board.running(code, phase=phase)
        if expect_s:
            _count_down(code, phase, expect_s, running)
        job = waiting or download_route._job(
            "script", {"source": (root / SCRIPT).read_text(
                encoding="utf-8"), "card": True, "data": data},
            host, f"LLM {model_name(data)}".strip(), code)
        job["exclusive"] = True
        if urgent:                      # v1.0.320: K.16's own question
            job["urgent"] = True
        if expect_s:
            # v1.0.260: the helper shows when it is ready
            job["expect_s"] = round(float(expect_s))
        # v1.0.260 (the owner: C.16 goes on after a restart - no need to
        # wait for its pause): an update no longer waits for the task
        download_route._run(context, [job], cancelled, answer.update,
                            TIMEOUT_S, code=code)
        # v1.0.261 (the owner, 9 December: C.16 was stopped, Pav's helper
        # restarted and began the task again): stopped - not paused for a
        # restart - its task leaves the queue
        if cancelled() and not answer and not work_queue.pausing():
            withdraw_task(queue, str(job.get("id") or ""))
    finally:
        running.set()
        _hold(queue, 0, code, host)
        test_board.done(code)
    return answer


def run(context, report, cancelled) -> str:
    from . import download_route, library, song_db

    root = Path(context.paths.root)
    db = library.connect(song_db.path_of(context.paths.config_dir))
    try:
        given = pairs(db)
    finally:
        db.close()
    if not given:
        return t("e18_no_pairs")
    answer = send(context, cancelled, CODE, {"pairs": given, "model": MODEL},
                  t("e18_running").format(host=t("llm_a_card"),
                                          pairs=len(given)))
    if isinstance(answer, str):
        return answer
    found = (download_route._result(answer) if answer else {}) or {}
    result = found.get("result") or {}
    place = root / "nakijken" / "llm"
    place.mkdir(parents=True, exist_ok=True)
    (place / "e18.json").write_text(json.dumps(
        {"host": chosen["host"], "pairs": len(given), **found}, indent=1),
        encoding="utf-8")
    if not answer:
        return t("e17_not_taken").format(host=chosen["host"])
    if result.get("error") or not result.get("asked"):
        return t("e18_failed").format(why=result.get("error") or
                                      str(found.get("said") or "")[-300:])
    text = t("e18_done").format(
        asked=result["asked"], llm=result["llm_right"],
        overlap=result["overlap_right"], lang=result["language_right"],
        lang_asked=result["language_asked"],
        seconds=result["s_per_question"], fetch=result.get("fetch_s"),
        gpu=result.get("gpu_loaded") or "-")
    logger.info(t("log_e18_done"), text)
    return text
