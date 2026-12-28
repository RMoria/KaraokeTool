"""v1.0.209: downloads past a day limit, through another internet address.

The owner, 3 December: "Bij downloaden zitten af en toe dag limieten.
Deze zijn op basis van extern internet ip adres. Web helpers hebben een
ander adres en zouden dus verder kunnen gaan. Meerdere webhelpers kunnen
op hetzelfde externe netwerk zitten (bijvoorbeeld ninkear-freek en
ninkear-nel), 1 daarvan zou dus maar de taak moeten krijgen (checken op
basis van extern internet ip adres)".

* **Limits**: a service that refused an internet address for the day
  (YouTube: googlevideo refused it twice) is written down with that
  address until :data:`LIMIT_S` later (``config\\download_limits.json``,
  :func:`hit`, :func:`blocked`).
* **Addresses of the helpers**: every round of this module says the
  address it went out from (:func:`external_ip`); the program keeps them
  (``config\\helper_ips.json``). A computer whose address is not known (or
  old) is asked first, with a small round for it alone (task ``net_ip``).
* **Elsewhere** (:func:`elsewhere`): what is left goes to the helpers, one
  computer per internet address that is not blocked - never two helpers
  behind the same address - one video at a time each. A helper that is
  refused blocks its address; its video goes to the next.

The rounds are tasks of the storage's kind (:mod:`modules.storage_host`)
for one computer: their code travels with them, the helpers need no new
version. On the board as :data:`CODE`.
"""
from __future__ import annotations

import json
import logging
import random
import re
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.4"
LIMITS = "download_limits.json"
IPS = "helper_ips.json"
#: A day limit lasts this long from the refusal.
LIMIT_S = 20 * 3600.0
#: The address of a computer is asked again after this long.
IP_FRESH_S = 24 * 3600.0
#: How long the computers get to say their address.
ASK_IP_S = 600.0
IP_URLS = ("https://api.ipify.org", "https://ifconfig.me/ip",
           "https://icanhazip.com")
YOUTUBE = "youtube"
#: Pause before a video on a helper (as on the laptop).
PAUSE_S = (8.0, 20.0)
GOOGLEVIDEO = re.compile(r"HTTPSConnectionPool\(host=[^)]*googlevideo\.com"
                         r"|HTTP Error 429|Sign in to confirm", re.I)
_IP = re.compile(r"^[0-9a-fA-F:.]{3,45}$")


def external_ip(get=None) -> str:
    """The address this computer reaches the internet with (``""``: not
    known)."""
    get = get or (lambda url: urllib.request.urlopen(url, timeout=10)
                  .read().decode("ascii", "replace"))
    for url in IP_URLS:
        try:
            found = str(get(url)).strip()
        except Exception:  # noqa: BLE001 - the next, or not known
            continue
        if _IP.match(found):
            return found
    return ""


def _load(path: Path) -> dict:
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _save(path: Path, data: dict) -> None:
    try:
        Path(path).write_text(json.dumps(data, indent=1), encoding="utf-8")
    except OSError:
        pass


def hit(config_dir: Path, service: str, ip: str,
        now: float | None = None) -> None:
    """``service`` refused ``ip`` for the day."""
    if not ip:
        return
    now = time.time() if now is None else now
    path = Path(config_dir) / LIMITS
    data = _load(path)
    data.setdefault(service, {})[ip] = now + LIMIT_S
    _save(path, data)
    logger.info(t("log_m4_limit"), service, ip, time.strftime(
        "%d-%m %H:%M", time.localtime(now + LIMIT_S)))


def blocked(config_dir: Path, service: str,
            now: float | None = None) -> set[str]:
    now = time.time() if now is None else now
    return {ip for ip, until in (_load(Path(config_dir) / LIMITS)
                                 .get(service) or {}).items()
            if float(until) > now}


# ---------------------------------------------------------------------------
# v1.0.309: the day's YouTube downloads per location
# ---------------------------------------------------------------------------

#: The owner, 22 December: "youtube maximum is in totaal 450 per dag, per
#: locatie" - every download from YouTube counts, by the internet address
#: it went out from (the helpers' too).
YOUTUBE_A_DAY = 450
DAY_FILE = "youtube_day.json"
#: What each kind of download leaves for the ones before it (the owner's
#: order: KaraFun, USDB (K.15), carnival (K.14), the rest).
RESERVE = {"karafun": 0, "usdb": 100, "carnaval": 160, "other": 220}
_OWN_IP = {"ip": "", "at": 0.0}
OWN_IP_FRESH_S = 3600.0


#: v1.0.311 (the owner, 22 December: "Laat de download taken om 2 uur
#: snachts lopen. Externe helpers om 14 uur"): when downloads start.
DOWNLOAD_HOUR = 2
ELSEWHERE_HOUR = 14


def next_at(hour: int, now: float | None = None,
            after_s: float = 60.0) -> float:
    """The first ``hour``:00 (local) at least ``after_s`` after ``now``."""
    now = time.time() if now is None else now
    moment = time.localtime(now + after_s)
    candidate = time.mktime((moment.tm_year, moment.tm_mon, moment.tm_mday,
                             hour, 0, 0, 0, 0, -1))
    if candidate < now + after_s:
        tomorrow = time.localtime(candidate + 26 * 3600)
        candidate = time.mktime((tomorrow.tm_year, tomorrow.tm_mon,
                                 tomorrow.tm_mday, hour, 0, 0, 0, 0, -1))
    return candidate


def elsewhere_time(now: float | None = None) -> bool:
    """The helpers with another internet address download from
    :data:`ELSEWHERE_HOUR` on (till the next night)."""
    hour = time.localtime(time.time() if now is None else now).tm_hour
    return hour >= ELSEWHERE_HOUR


def own_ip(get=None, now: float | None = None) -> str:
    """This computer's address, asked at most once an hour."""
    now = time.time() if now is None else now
    if not _OWN_IP["ip"] or now - _OWN_IP["at"] > OWN_IP_FRESH_S:
        found = external_ip(get)
        _OWN_IP.update(ip=found or _OWN_IP["ip"], at=now)
    return _OWN_IP["ip"] or "here"


def _day(config_dir: Path, now: float | None = None) -> dict:
    today = time.strftime("%Y-%m-%d", time.localtime(
        time.time() if now is None else now))
    data = _load(Path(config_dir) / DAY_FILE)
    if data.get("day") != today:
        data = {"day": today, "used": {}}
    data.setdefault("used", {})
    return data


def used_today(config_dir: Path, ip: str, now: float | None = None) -> int:
    return int(_day(config_dir, now)["used"].get(ip) or 0)


def youtube_room(config_dir: Path, ip: str, who: str = "other",
                 now: float | None = None) -> int:
    """How many YouTube downloads ``who`` may still do today from
    ``ip`` (what the ones before it keep aside left out)."""
    left = YOUTUBE_A_DAY - used_today(config_dir, ip, now)
    return max(0, left - RESERVE.get(who, RESERVE["other"]))


def youtube_used(config_dir: Path, ip: str, count: int = 1,
                 now: float | None = None) -> int:
    """``count`` downloads from ``ip`` noted; at the day's maximum the
    address counts as refused (the helpers elsewhere go on)."""
    data = _day(config_dir, now)
    data["used"][ip] = int(data["used"].get(ip) or 0) + int(count)
    _save(Path(config_dir) / DAY_FILE, data)
    if data["used"][ip] >= YOUTUBE_A_DAY and ip != "here":
        hit(config_dir, YOUTUBE, ip, now)
    return data["used"][ip]


def youtube_take(config_dir: Path, who: str, ip: str | None = None,
                 now: float | None = None) -> bool:
    """One YouTube download here for ``who``: noted and ``True``, or
    ``False`` when today's room is used."""
    ip = ip or own_ip(now=now)
    if youtube_room(config_dir, ip, who, now) <= 0:
        return False
    youtube_used(config_dir, ip, 1, now)
    return True


def full_ips(config_dir: Path, now: float | None = None) -> set[str]:
    """The addresses that used today's YouTube downloads."""
    return {ip for ip, count in _day(config_dir, now)["used"].items()
            if int(count or 0) >= YOUTUBE_A_DAY}


def learn(config_dir: Path, host: str, ip: str,
          now: float | None = None) -> None:
    if not host or not ip:
        return
    path = Path(config_dir) / IPS
    data = _load(path)
    data[str(host)] = {"ip": ip, "at": time.time() if now is None else now}
    _save(path, data)


def known_ips(config_dir: Path, now: float | None = None) -> dict[str, str]:
    now = time.time() if now is None else now
    return {host: str(row.get("ip")) for host, row in
            _load(Path(config_dir) / IPS).items()
            if isinstance(row, dict) and row.get("ip")
            and now - float(row.get("at") or 0) <= IP_FRESH_S}


def choose(hosts: list[str], ips: dict[str, str], bad: set[str]
           ) -> list[str]:
    """One computer per address that is not blocked (the first by name)."""
    seen, out = set(), []
    for host in sorted(hosts):
        ip = ips.get(host)
        if not ip or ip in bad or ip in seen:
            continue
        seen.add(ip)
        out.append(host)
    return out


# ---------------------------------------------------------------------------
# The tasks on a helper (modules.storage_host runs them)
# ---------------------------------------------------------------------------

def net_ip() -> dict:
    """Task: the address of this computer."""
    return {"ip": external_ip()}


def _ytdlp() -> str | None:
    from . import tool_updates

    return shutil.which("yt-dlp") or tool_updates._winget_link("yt-dlp")


def dl_youtube(video_id: str, format: str, out: str, bad: list,
               run=None, sleep=time.sleep) -> dict:
    """Task: one video of YouTube into ``out`` (the round's folder of
    files) - unless this computer's address is blocked."""
    ip = external_ip()
    if ip and ip in set(bad or ()):
        return {"ip": ip, "blocked": True}
    ytdlp = _ytdlp()
    if not ytdlp:
        return {"ip": ip, "said": "no yt-dlp"}
    sleep(random.uniform(*PAUSE_S))
    folder = Path(out)
    folder.mkdir(parents=True, exist_ok=True)
    from . import proc

    run = run or (lambda cmd: proc.run(cmd, timeout=3600, check=False))
    try:
        said = run([ytdlp, "--ignore-errors", "--no-overwrites",
                    "--no-keep-video", "--windows-filenames", "-f", format,
                    "--merge-output-format", "mp4", "-P", str(folder),
                    "-o", "%(id)s.%(ext)s",
                    f"https://www.youtube.com/watch?v={video_id}"])
        text = f"{said.stdout or ''}\n{said.stderr or ''}"
    except (OSError, subprocess.SubprocessError) as exc:
        text = str(exc)
    made = folder / f"{video_id}.mp4"
    return {"ip": ip, "file": made.name if made.is_file() else "",
            "refused": bool(GOOGLEVIDEO.search(text)), "said": text[-300:]}


# ---------------------------------------------------------------------------
# The program's side
# ---------------------------------------------------------------------------

def _job(task: str, args: dict, host: str, label: str,
         code: str = CODE) -> dict:
    """A task for one computer (v1.0.215: of any test, ``code``)."""
    from . import storage_host, work_queue

    return {"id": work_queue.job_id(f"{code}|{task}|{host}|{label}|"
                                    f"{time.time()}"),
            "kind": storage_host.JOB_KIND, "class": f"storage:{task}",
            "needs": [], "for": host, "label": f"{code} {label}"[:60],
            "payload": {"task": task, "args": args, "share": "",
                        "local": ""}}


def _run(context, jobs: list[dict], cancelled, on_answer,
         wait_s: float, now=time.monotonic, code: str = CODE) -> None:
    from . import __version__, storage_host, work_queue

    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, code, __version__, False,
                                     kinds={storage_host.JOB_KIND})
    began = now()
    left = {job["id"] for job in jobs}
    asked = set(left)

    def got(answer: dict) -> None:
        # v1.0.324 (24 December: the failure of a late listener of K.16 was
        # taken for the language model's answer): only what was asked here
        job = answer.get("job") or {}
        if job.get("id") and job["id"] not in asked:
            return
        left.discard((answer.get("job") or {}).get("id"))
        on_answer(answer)

    def stop() -> bool:
        return cancelled() or not left or now() - began > wait_s

    work_queue.run_jobs(queue, jobs, version,
                        {storage_host.JOB_KIND: storage_host.run_round},
                        got, stop, local_accept=lambda job: False, test=code)


def _host_of(answer: dict) -> str:
    from . import work_queue

    job = answer.get("job") or {}
    return str(job.get("for") or work_queue.host_of(
        str(answer.get("worker") or "")))


def _result(answer: dict) -> dict:
    found = (answer.get("result") or {}).get("result")
    return found if isinstance(found, dict) else {}


def helpers(context) -> list[str]:
    """The computers of the helpers that work now (not this one)."""
    from . import work_queue

    queue = work_queue.queue_for(context).ensure()
    mine = work_queue.host_name().lower()
    hosts = {work_queue.host_of(str(status.get("worker") or ""))
             for status in queue.active_workers()
             if status.get("state") != "stopped"}
    return sorted(host for host in hosts if host and host.lower() != mine)


def ask_ips(context, hosts: list[str], cancelled) -> dict[str, str]:
    """The addresses of ``hosts`` not known yet, asked; all known ones."""
    from . import test_board

    config_dir = Path(context.paths.config_dir)
    known = known_ips(config_dir)
    unknown = [host for host in hosts if host not in known]
    if unknown:
        test_board.running(CODE, phase=t("m4_asking"))

        def on_answer(answer: dict) -> None:
            ip = str(_result(answer).get("ip") or "")
            learn(config_dir, _host_of(answer), ip)

        _run(context, [_job("net_ip", {}, host, f"ip {host}")
                       for host in unknown], cancelled, on_answer,
             ASK_IP_S)
    return known_ips(config_dir)


def elsewhere(context, items: list[dict], format: str, cancelled,
              place, service: str = YOUTUBE) -> dict:
    """``items`` (``{"id", "name", ...}``) fetched by the helpers, one
    computer per free address; ``place(item, path)`` puts each in place.
    The counts."""
    from . import test_board, work_queue

    config_dir = Path(context.paths.config_dir)
    queue = work_queue.queue_for(context).ensure()
    todo = list(items)
    counts = {"helpers": 0, "fetched": 0, "refused": 0, "failed": 0}
    hosts = helpers(context)
    ips = ask_ips(context, hosts, cancelled)
    done = 0
    while todo and not cancelled():
        # v1.0.309: an address that used today's YouTube downloads too
        free = choose(hosts, ips, blocked(config_dir, service) |
                      (full_ips(config_dir) if service == YOUTUBE
                       else set()))
        if not free:
            break
        counts["helpers"] = max(counts["helpers"], len(free))
        test_board.running(CODE, done=done, total=done + len(todo),
                           phase=t("m4_fetching").format(
                               helpers=len(free)))
        batch, jobs = {}, []
        bad = sorted(blocked(config_dir, service))
        for host in free:
            if not todo:
                break
            item = todo.pop(0)
            job = _job("dl_youtube", {"video_id": item["id"],
                                      "format": format, "bad": bad},
                       host, item["name"])
            batch[job["id"]] = item
            jobs.append(job)
        back: list = []

        def on_answer(answer: dict) -> None:
            back.append(answer)

        _run(context, jobs, cancelled, on_answer, 2 * 3600.0)
        answered = set()
        for answer in back:
            job = answer.get("job") or {}
            item = batch.get(job.get("id"))
            if item is None:
                continue
            answered.add(job["id"])
            result = _result(answer)
            host, ip = _host_of(answer), str(result.get("ip") or "")
            learn(config_dir, host, ip)
            if ip:
                ips[host] = ip
                if service == YOUTUBE and not result.get("blocked"):
                    youtube_used(config_dir, ip)
            if result.get("blocked") or result.get("refused"):
                if not ip:
                    # refused, but its address is not known: that
                    # computer is left out
                    hosts = [other for other in hosts if other != host]
                hit(config_dir, service, ip)
                counts["refused"] += 1
                todo.insert(0, item)
                continue
            made = queue.out_dir(job["id"]) / str(result.get("file") or "")
            if not result.get("file") or not made.is_file():
                counts["failed"] += 1
                logger.info(t("log_m4_failed"), item["name"], host,
                            str(result.get("said") or "")[-120:])
                continue
            try:
                place(item, made)
                counts["fetched"] += 1
                done += 1
            except OSError as exc:
                counts["failed"] += 1
                logger.warning(t("log_m4_failed"), item["name"], host, exc)
            finally:
                shutil.rmtree(queue.out_dir(job["id"]), ignore_errors=True)
        late = [job for job in jobs if job["id"] not in answered]
        for job in late:
            # not taken in time: that computer is left out, its video
            # goes to another
            todo.append(batch[job["id"]])
            hosts = [host for host in hosts if host != job["for"]]
    test_board.done(CODE)
    counts["left"] = len(todo)
    logger.info(t("log_m4_done"), counts["fetched"], counts["helpers"],
                counts["refused"], counts["failed"], counts["left"])
    return counts
