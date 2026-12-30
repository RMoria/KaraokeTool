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

import csv
import json
import logging
import os
import random
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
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
ASK_IP_S = 1200.0
#: ... and the others once one of them did.
ASK_MORE_S = 60.0
IP_URLS = ("https://api.ipify.org", "https://ifconfig.me/ip",
           "https://icanhazip.com")
YOUTUBE = "youtube"
NO_TOOL = "no yt-dlp"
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
    path = Path(path)
    spare = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        spare.write_text(json.dumps(data, indent=1), encoding="utf-8")
        for more in (True, True, True, False):
            try:
                spare.replace(path)
                return
            except PermissionError:         # one that looks has it open
                if not more:
                    raise
                time.sleep(0.1)
    except OSError as exc:
        logger.warning(t("log_report_write_failed"), exc)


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
#: What is kept of the day for each kind of download, in the owner's order;
#: the rest ("other") takes what is left. v1.0.357 (the owner, 29 December:
#: "K.7 may take more than 230 when the other downloads do nothing or stay
#: under their limit. That goes for all parts. So fill up to 450"): a share
#: is kept only while its owner can still come for it (:func:`_kept`).
SHARES = {"karafun": 100, "usdb": 60, "carnaval": 60}
#: One that took nothing for so long does nothing any more.
SILENT_S = 3600.0
#: They begin at :data:`DOWNLOAD_HOUR`; who has not come by now has nothing.
SHARES_TILL_HOUR = 4
#: One that waits for another's share looks again after this long.
SHARE_LOOK_S = 60.0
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


def next_chance(now: float | None = None) -> float:
    """v1.0.358: what did not fit goes on at 14:00 through the helpers
    elsewhere, or at 02:00 here - whichever comes first."""
    return min(next_at(DOWNLOAD_HOUR, now), next_at(ELSEWHERE_HOUR, now))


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


@contextmanager
def _held(path: Path, wait_s: float = 10.0):
    """``path`` for one at a time (v1.0.357: K.7, K.14 and K.15 count beside
    each other at night, each in a process of its own; two that read the
    same number wrote one download for both)."""
    lock = Path(path).with_suffix(".lock")
    until, mine = time.monotonic() + wait_s, False
    while not mine and time.monotonic() < until:
        try:
            os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
            mine = True
        except (FileExistsError, PermissionError):
            try:
                if time.time() - lock.stat().st_mtime > 3 * wait_s:
                    lock.unlink()               # left by one that died
            except OSError:
                pass
            time.sleep(0.05)
        except OSError:
            break
    try:
        yield
    finally:
        if mine:
            try:
                lock.unlink()
            except OSError:
                pass


def used_today(config_dir: Path, ip: str, now: float | None = None) -> int:
    used = _day(config_dir, now)["used"]
    # v1.0.357: the own address not known just now is one of those, not a
    # new one with a day of its own
    return max(map(int, used.values()), default=0) if ip == "here" else \
        int(used.get(ip) or 0)


def youtube_room(config_dir: Path, ip: str, who: str = "other",
                 now: float | None = None) -> int:
    """How many YouTube downloads ``who`` may still do today from
    ``ip`` (what the ones before it keep aside left out); v1.0.357: none
    while YouTube refuses that address."""
    if ip in blocked(config_dir, YOUTUBE, now):
        return 0
    left = YOUTUBE_A_DAY - used_today(config_dir, ip, now)
    return max(0, left - _kept(config_dir, ip, who, now))


def _kept(config_dir: Path, ip: str, who: str, now: float | None) -> int:
    """What the kinds before ``who`` may still come for today."""
    now = time.time() if now is None else now
    kinds = _day(config_dir, now).get("kinds") or {}
    early = time.localtime(now).tm_hour < SHARES_TILL_HOUR
    kept = 0
    for kind, share in SHARES.items():
        if kind == who:
            break
        row = kinds.get(kind) or {}
        comes = now - float(row["at"]) < SILENT_S if row.get("at") else \
            early and not row.get("done")
        if comes:
            kept += max(0, share - int((row.get("used") or {}).get(ip) or 0))
    return kept


def youtube_done(config_dir: Path, who: str, now: float | None = None
                 ) -> None:
    """``who`` has nothing more to download: its share is the others'."""
    path = Path(config_dir) / DAY_FILE
    with _held(path):
        data = _day(path.parent, now)
        data.setdefault("kinds", {}).setdefault(who, {}).update(
            at=0, done=True)
        _save(path, data)


def youtube_used(config_dir: Path, ip: str, count: int = 1,
                 now: float | None = None, who: str = "other") -> int:
    """``count`` downloads from ``ip`` noted; an address at the day's
    maximum is one of :func:`full_ips` till midnight."""
    path = Path(config_dir) / DAY_FILE
    with _held(path):
        return _note(path, ip, count, now, who)


def _note(path: Path, ip: str, count: int, now: float | None,
          who: str = "") -> int:
    data = _day(path.parent, now)
    if who:
        row = data.setdefault("kinds", {}).setdefault(who, {})
        row["at"] = time.time() if now is None else now
        used = row.setdefault("used", {})
        used[ip] = int(used.get(ip) or 0) + int(count)
    data["used"][ip] = int(data["used"].get(ip) or 0) + int(count)
    _save(path, data)
    _sheet(path.parent, data, now)
    return data["used"][ip]


#: v1.0.358 (the owner, 29 December: "keep per location how far they are in
#: the day limit"): a line a day a location, the newest day first.
SHEET = "youtube_per_locatie.csv"
SHEET_FIELDS = ("day", "location", "used", "of", *SHARES, "other")
SHEET_LINES = 400


def places(config_dir: Path, now: float | None = None) -> list[dict]:
    """How far every location is in today's downloads: its computers (or
    its address when nobody is known there), and what each kind took."""
    return _places(config_dir, _day(config_dir, now), now)


def _places(config_dir: Path, data: dict, now: float | None) -> list[dict]:
    names: dict[str, list] = {}
    for host, ip in sorted(known_ips(config_dir, now).items()):
        names.setdefault(ip, []).append(host)
    kinds = data.get("kinds") or {}
    out = []
    for ip in sorted(set(data["used"]) | set(names)):
        row = {"day": data["day"], "of": YOUTUBE_A_DAY,
               "location": " + ".join(names.get(ip) or [ip]),
               "used": int(data["used"].get(ip) or 0)}
        for kind in (*SHARES, "other"):
            row[kind] = int(((kinds.get(kind) or {}).get("used") or {})
                            .get(ip) or 0)
        out.append(row)
    return out


def _sheet(config_dir: Path, data: dict, now: float | None) -> None:
    path = Path(config_dir) / SHEET
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            before = [row for row in csv.DictReader(handle, delimiter=";")
                      if row.get("day") != data["day"]]
    except (OSError, csv.Error):
        before = []
    try:
        with path.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, SHEET_FIELDS, delimiter=";",
                                    extrasaction="ignore")
            writer.writeheader()
            writer.writerows([row for row in _places(config_dir, data, now)
                              if row["used"]] + before[:SHEET_LINES])
    except (OSError, ValueError):       # open in a spreadsheet: next time
        pass


def said_places(config_dir: Path, now: float | None = None) -> str:
    return ", ".join(f"{row['location']} {row['used']}/{row['of']}"
                     for row in places(config_dir, now)) or "-"


def youtube_take(config_dir: Path, who: str, ip: str | None = None,
                 now: float | None = None, cancelled=None,
                 sleep=time.sleep) -> bool:
    """One YouTube download here for ``who``: noted and ``True``, or
    ``False`` when today's room is used. With ``cancelled``: when only the
    share of another is left, waits till that one took it or is done."""
    if not ip:
        ip = own_ip(now=now)
        if ip != "here" and ip not in known_ips(config_dir, now).values():
            from . import work_queue

            learn(config_dir, work_queue.host_name(), ip, now)
    path = Path(config_dir) / DAY_FILE
    while True:
        with _held(path):
            if youtube_room(config_dir, ip, who, now) > 0:
                _note(path, ip, 1, now, who)
                return True
        if cancelled is None or ip in blocked(config_dir, YOUTUBE, now) or \
                used_today(config_dir, ip, now) >= YOUTUBE_A_DAY:
            return False
        for _part in range(12):
            if cancelled():
                return False
            sleep(SHARE_LOOK_S / 12)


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


#: v1.0.358: a helper has no yt-dlp of its own; it gets one in a folder
#: apart (nothing of the helper's own Python changes), renewed after this
#: many days. ``deno``: what yt-dlp runs YouTube's own code with.
TOOL_FOLDER = "KaraokeToolYtDlp"
TOOL_PARTS = ("yt-dlp[default]", "deno")
TOOL_DAYS = 7


def _tool_folder() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / TOOL_FOLDER


def _own_tool(run=None, now: float | None = None) -> list[str] | None:
    """yt-dlp of the helper's own folder, fetched or renewed when needed."""
    from . import proc

    folder = _tool_folder()
    mark = folder / "fetched.txt"
    now = time.time() if now is None else now
    try:
        fresh = now - mark.stat().st_mtime < TOOL_DAYS * 86400
    except OSError:
        fresh = False
    if not fresh:
        run = run or (lambda cmd: proc.run(cmd, timeout=1800, check=False))
        try:
            folder.mkdir(parents=True, exist_ok=True)
            done = run([sys.executable, "-m", "pip", "install", "--quiet",
                        "--upgrade", "--target", str(folder / "pkg"),
                        *TOOL_PARTS])
            if done.returncode == 0:
                mark.write_text("ok", encoding="utf-8")
        except (OSError, subprocess.SubprocessError):
            pass
    if not (folder / "pkg" / "yt_dlp").is_dir():
        return None
    order = [sys.executable, "-c",
             "import sys; sys.path.insert(0, sys.argv.pop(1)); "
             "import yt_dlp; yt_dlp.main()", str(folder / "pkg")]
    for name in ("deno.exe", "deno"):
        found = folder / "pkg" / "bin" / name
        if found.is_file():
            return [*order, "--js-runtimes", f"deno:{found}"]
    return order


def _ytdlp() -> list[str] | None:
    from . import tool_updates

    here = shutil.which("yt-dlp") or tool_updates._winget_link("yt-dlp")
    return [here] if here else _own_tool()


def _ffmpeg_args() -> list[str]:
    from . import ffmpeg

    found = ffmpeg.find_executable("ffmpeg")
    return ["--ffmpeg-location", found] if found else []


#: v1.0.358: yt-dlp says the bitrate of the sound it took.
SAYS_KBPS = ("--no-quiet", "--print", "after_move:KT_KBPS %(abr)s")
_KBPS = re.compile(r"KT_KBPS (\d+)")


def kbps_of(said: str) -> int:
    """The bitrate of the sound as it came from YouTube (0: not said)."""
    found = _KBPS.search(said or "")
    return int(found.group(1)) if found else 0


def dl_youtube(video_id: str, format: str, out: str, bad: list,
               order=None, run=None, sleep=time.sleep) -> dict:
    """Task: one video of YouTube into ``out`` (the round's folder of
    files) - unless this computer's address is blocked. v1.0.358:
    ``order``: other arguments for yt-dlp than a video of ``format`` (the
    sound as mp3)."""
    ip = external_ip()
    if ip and ip in set(bad or ()):
        return {"ip": ip, "blocked": True}
    ytdlp = _ytdlp()
    if not ytdlp:
        return {"ip": ip, "said": NO_TOOL}
    sleep(random.uniform(*PAUSE_S))
    folder = Path(out)
    folder.mkdir(parents=True, exist_ok=True)
    from . import proc

    run = run or (lambda cmd: proc.run(cmd, timeout=3600, check=False))
    try:
        said = run([*ytdlp, "--ignore-errors", "--no-overwrites",
                    "--no-playlist", "--no-keep-video",
                    "--windows-filenames", *SAYS_KBPS, *_ffmpeg_args(),
                    *(order or ("-f", format, "--merge-output-format",
                                "mp4")), "-P", str(folder),
                    "-o", "%(id)s.%(ext)s",
                    f"https://www.youtube.com/watch?v={video_id}"])
        text = f"{said.stdout or ''}\n{said.stderr or ''}"
    except (OSError, subprocess.SubprocessError) as exc:
        text = str(exc)
    made = next((path for path in (folder / f"{video_id}.mp4",
                                   folder / f"{video_id}.mp3")
                 if path.is_file()), None)
    return {"ip": ip, "file": made.name if made else "",
            "refused": bool(GOOGLEVIDEO.search(text)), "said": text[-300:],
            "kbps": kbps_of(text)}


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
    """The computers of the web helpers that work now (v1.0.358: not those
    of the network here - they go out by the address of here)."""
    from . import work_queue

    queue = work_queue.queue_for(context).ensure()
    mine = work_queue.host_name().lower()
    hosts = {work_queue.host_of(str(status.get("worker") or ""))
             for status in queue.active_workers()
             if status.get("state") != "stopped" and
             status.get("via_relay")}
    return sorted(host for host in hosts if host and host.lower() != mine)


def helpers_ready(context) -> bool:
    """v1.0.358: from 14:00 on, with a web helper at work: what is to be
    downloaded goes there."""
    try:
        return elsewhere_time() and bool(helpers(context))
    except OSError:
        return False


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

        began = time.monotonic()

        def enough() -> bool:
            """v1.0.359 (29 December: one Ninkear had gone, and the other
            waited twenty minutes for its address): with one address known
            the others get :data:`ASK_MORE_S`."""
            return cancelled() or (
                time.monotonic() - began > ASK_MORE_S and
                any(host in known_ips(config_dir) for host in hosts))

        _run(context, [_job("net_ip", {}, host, f"ip {host}")
                       for host in unknown], enough, on_answer, ASK_IP_S)
    return known_ips(config_dir)


#: Downloads that wait at one helper at most. v1.0.359: 20 (was 4: done in
#: two minutes, and before the next came through the web site the helper had
#: begun a round of eight minutes); taken back when it goes away.
AHEAD = 20
#: Which helpers are there is looked at this often; one not seen for
#: :data:`GONE_S` leaves its downloads to another.
LOOK_S = 60.0
POLL_S = 5.0
GONE_S = 600.0


class _Away:
    """v1.0.358: downloads by the helpers elsewhere, a few ahead of each so
    it never waits; one computer per address, another one of that address
    when it goes away; no more from an address than its day has room."""

    def __init__(self, context, items, format, place, service, who, order,
                 failed, cancelled) -> None:
        from . import work_queue

        self.context, self.format, self.place = context, format, place
        self.service, self.who, self.order = service, who, order
        self.failed, self.cancelled = failed, cancelled
        self.config_dir = Path(context.paths.config_dir)
        self.queue = work_queue.queue_for(context).ensure()
        self.items, self.back = iter(items), []
        self.out: dict = {}         # round -> (item, host, since)
        self.left_out: set = set()  # hosts that cannot
        self.seen: dict = {}
        self.lanes: list = []
        self.looked, self.empty, self.over = -1e9, False, False
        self.counts = {"helpers": 0, "fetched": 0, "refused": 0,
                       "failed": 0}
        self.ips: dict = {}

    def look(self, now: float) -> None:
        """Who fetches now."""
        if now - self.looked < LOOK_S:
            return
        self.looked = now
        for host in helpers(self.context):
            self.seen[host] = now
        there = [host for host, at in self.seen.items()
                 if now - at < GONE_S and host not in self.left_out]
        bad = blocked(self.config_dir, self.service) | {own_ip()}
        if self.service == YOUTUBE:
            bad |= full_ips(self.config_dir)
        self.lanes = choose(there, self.ips, bad)
        self.counts["helpers"] = max(self.counts["helpers"],
                                     len(self.lanes))
        for jid, (item, host, since) in list(self.out.items()):
            if host not in there or now - since > 2 * 3600.0:
                self.take_back(jid)

    def take_back(self, jid: str) -> None:
        item, _host, _since = self.out.pop(jid)
        self.back.append(item)
        try:
            (self.queue.jobs / f"{jid}.json").unlink()
        except OSError:
            pass

    def waiting(self, host: str) -> int:
        return sum(1 for _i, other, _s in self.out.values() if other == host)

    def feed(self) -> list | None:
        """The next download for who has the fewest waiting."""
        from . import test_board

        now = time.monotonic()
        self.look(now)
        if self.cancelled() or not self.lanes or \
                (self.empty and not self.back and not self.out):
            self.over = not self.out or not self.lanes
            return None if self.over else []
        test_board.running(CODE, done=self.counts["fetched"], total=0,
                           phase=t("m4_fetching").format(
                               helpers=len(self.lanes)) + ": " +
                           said_places(self.config_dir))
        for host in sorted(self.lanes, key=self.waiting):
            ahead = self.waiting(host)
            if ahead >= AHEAD or self.service == YOUTUBE and youtube_room(
                    self.config_dir, self.ips[host], self.who) <= ahead:
                continue
            item = self.back.pop(0) if self.back else next(self.items, None)
            if item is None:
                self.empty = True
                continue
            job = _job("dl_youtube", {
                "video_id": item["id"], "format": self.format,
                "bad": sorted(blocked(self.config_dir, self.service)),
                "order": item.get("order", self.order)}, host, item["name"])
            self.out[job["id"]] = (item, host, now)
            return [job]
        if not self.out and not self.back:
            self.over = True            # the day of every address is full
            return None
        return []

    def answer(self, answer: dict) -> None:
        job = answer.get("job") or {}
        if job.get("id") not in self.out:
            return
        item, host, _since = self.out.pop(job["id"])
        result = _result(answer)
        ip, said = str(result.get("ip") or ""), str(result.get("said") or "")
        if ip:
            learn(self.config_dir, host, ip)
            self.ips[host] = ip
        if result.get("blocked") or result.get("refused"):
            if ip:
                hit(self.config_dir, self.service, ip)
            else:
                self.left_out.add(host)
            self.counts["refused"] += 1
            self.back.append(item)
            self.looked = -1e9
            return
        if said == NO_TOOL:
            logger.warning(t("log_m4_failed"), item["name"], host, said)
            self.left_out.add(host)
            self.back.append(item)
            self.looked = -1e9
            return
        if ip and self.service == YOUTUBE:
            youtube_used(self.config_dir, ip, who=self.who)
        folder = self.queue.out_dir(job["id"])
        made = folder / str(result.get("file") or "")
        try:
            if not result.get("file") or not made.is_file():
                raise FileNotFoundError(said[-200:] or str(
                    (answer.get("result") or {}).get("failed") or ""))
            item["kbps"] = int(result.get("kbps") or 0)
            # (a better one to look for as well: that one goes next)
            better = self.place(item, made)
            if isinstance(better, dict):
                self.back.append(better)
            self.counts["fetched"] += 1
        except OSError as exc:
            self.counts["failed"] += 1
            logger.info(t("log_m4_failed"), item["name"], host,
                        str(exc)[-200:])
            if self.failed is not None:
                self.failed(item, said)
        finally:
            shutil.rmtree(folder, ignore_errors=True)


def elsewhere(context, items, format: str, cancelled, place,
              service: str = YOUTUBE, who: str = "karafun", order=None,
              failed=None) -> dict:
    """``items`` (``{"id", "name", ...}``, a list or one by one as they are
    found) fetched by the web helpers, one computer per free address;
    ``place(item, path)`` puts each in place (and may give another to fetch
    next; the bitrate is ``item["kbps"]``), ``failed(item, said)`` hears
    of the others. The counts."""
    from . import __version__, storage_host, test_board, work_queue

    away = _Away(context, items, format, place, service, who, order, failed,
                 cancelled)
    hosts = helpers(context)
    if hosts:
        away.ips = ask_ips(context, hosts, cancelled)
        version = work_queue.run_version(away.queue, CODE, __version__,
                                         False, kinds={storage_host.JOB_KIND})
        work_queue.run_jobs(
            away.queue, [], version,
            {storage_host.JOB_KIND: storage_host.run_round}, away.answer,
            lambda: cancelled() or away.over,
            local_accept=lambda job: False, test=CODE, feed=away.feed,
            feed_kinds=[storage_host.JOB_KIND], poll_s=POLL_S)
    test_board.done(CODE)
    counts = away.counts
    counts["left"] = max(0, len(items) - counts["fetched"] -
                         counts["failed"]) if hasattr(items, "__len__") \
        else len(away.back) + len(away.out)
    logger.info(t("log_m4_done"), counts["fetched"], counts["helpers"],
                counts["refused"], counts["failed"], counts["left"])
    logger.info(t("log_m4_places"), said_places(away.config_dir))
    return counts
