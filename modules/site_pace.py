"""v1.0.328: how fast the lyrics sites may be asked, learned per location.

The owner, 25 December: "zorg ook dat de download timing voor de sites
duidelijk wordt, zodat het programma, met iets ruimte, na de juiste tijd
(per locatie) kan downloaden".

A site counts the questions of an internet address, not of a computer: all
computers of a location share one pace. It is kept in the queue's folder
(:func:`use`; a helper elsewhere has a queue of its own), a file per site:

* ``pause``: the seconds between two questions of the whole location;
* a refusal (429, 403, 5xx, no answer; :data:`REFUSED_LEAST` in a row, or
  at once when the site names a time) gives the site rest: the time the
  site names, else what was long enough before, with :data:`ROOM` to
  spare; the first time :data:`FIRST_REST_S`. Then one question; refused
  again, twice as long;
* ``per_hour``: how many questions an hour went well before it refused,
  less :data:`ROOM`; from then on the location stays under it;
* going well for long, the pause gets shorter and the limit a little wider.

Nobody waits for a site at rest: the song goes on without it and asks it
when it is open again (:func:`modules.lyrics_fetch.fetch_one`).
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

FOLDER = "site_pace"
#: The seconds between two questions of a location, at least and at most.
LEAST_S = {"qqmusic": 3.0, "lrclib": 0.5}
LEAST_OTHER_S = 1.0
MOST_S = 60.0
REFUSED = (403, 429, 500, 502, 503, 504)
REFUSED_LEAST = 3
FIRST_REST_S = 15 * 60.0
MOST_REST_S = 24 * 3600.0
#: The room kept beside what was learned.
ROOM = 1.25
#: Fewer questions in the hour before a refusal say nothing of a limit.
HOUR_LEAST = 20
#: After this many answers in a row it may go a little faster.
WELL = 200
#: Longer than this in line: the site is left out for this song.
LINE_MOST_S = 60.0
_LOCK_S = 5.0
_STATE: dict = {"root": None}


def use(root: Path | None) -> None:
    """The queue's folder of this location."""
    if root is not None:
        _STATE["root"] = Path(root)


def folder() -> Path:
    if _STATE["root"] is not None:
        return _STATE["root"] / FOLDER
    # the program: its own queue, that the computers here share
    own = Path(__file__).resolve().parents[1] / "helper" / "kt_work"
    if own.is_dir():
        return own / FOLDER
    from . import lyrics_fetch

    return Path(lyrics_fetch.CACHE_DIR) / FOLDER


def _path(site: str) -> Path:
    return folder() / f"{site}.json"


def state(site: str) -> dict:
    try:
        found = json.loads(_path(site).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _change(site: str, work, sleep=time.sleep):
    """``work(state)`` with the site's file held; its answer (None: the
    file could not be held or written - then nobody is stopped by it)."""
    path = _path(site)
    lock = path.with_suffix(".lock")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        until = time.monotonic() + _LOCK_S
        while True:
            try:
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
                break
            except FileExistsError:
                if time.time() - lock.stat().st_mtime > 4 * _LOCK_S or \
                        time.monotonic() > until:
                    break                       # left by one that died
                sleep(0.05)
    except OSError:
        return None
    try:
        data = state(site)
        answer = work(data)
        spare = path.with_name(f"{path.name}.{os.getpid()}.tmp")
        spare.write_text(json.dumps(data), encoding="utf-8")
        spare.replace(path)
        return answer
    except OSError:
        return None
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


def least(site: str) -> float:
    return LEAST_S.get(site, LEAST_OTHER_S)


def _recent(data: dict, now: float) -> list:
    """The minutes of the last hour, ``[minute, questions]``."""
    return [row for row in data.get("minutes") or []
            if row[0] > now / 60 - 60]


def turn(site: str, now: float | None = None) -> float | None:
    """The seconds to wait for this location's next question to ``site``,
    kept for the asker; None: it is at rest, or the line is too long."""
    now = time.time() if now is None else now

    def work(data: dict):
        if now < float(data.get("rest_until") or 0):
            return -1.0
        minutes = _recent(data, now)
        most = int(data.get("per_hour") or 0)
        if most and not data.get("trying") and sum(row[1] for row in minutes) >= most:
            return -1.0
        at = max(now, float(data.get("next") or 0))
        if at - now > LINE_MOST_S:
            return -1.0
        # after a rest one question first
        step = LINE_MOST_S if data.get("trying") else \
            float(data.get("pause") or least(site))
        data["next"] = at + step
        minute = int(now / 60)
        if minutes and minutes[-1][0] == minute:
            minutes[-1][1] += 1
        else:
            minutes.append([minute, 1])
        data["minutes"] = minutes
        return at - now

    wait = _change(site, work)
    if wait is None:
        return least(site)
    return None if wait < 0 else wait


def note(site: str, ok: bool, status: int | None = None,
         after_s: float | None = None, now: float | None = None) -> bool:
    """How a question went; True when the site goes to rest by it."""
    now = time.time() if now is None else now

    def well(data: dict) -> bool:
        data["bad"] = 0
        data["ok"] = int(data.get("ok") or 0) + 1
        data["last_ok"] = now
        if data.pop("trying", None):
            # the rest was long enough
            data["rest_ok"] = now - float(data.get("refused_at") or now)
            data["next"] = now + float(data.get("pause") or least(site))
        data["row"] = int(data.get("row") or 0) + 1
        if data["row"] % WELL == 0:
            data["pause"] = max(least(site), 0.9 * float(
                data.get("pause") or least(site)))
            if data.get("per_hour"):
                data["per_hour"] = int(data["per_hour"] * 1.1) + 1
        return False

    def refused(data: dict) -> bool:
        data["bad"] = int(data.get("bad") or 0) + 1
        data["row"] = 0
        data["status"] = status
        if now < float(data.get("rest_until") or 0):
            return False                 # one asked before the rest began
        if not data.get("trying") and not after_s and \
                data["bad"] < REFUSED_LEAST:
            return False
        if data.get("trying"):
            rest = 2 * float(data.get("rest") or FIRST_REST_S)
        else:
            data["refused_at"] = now
            data["refusals"] = int(data.get("refusals") or 0) + 1
            data["pause"] = min(MOST_S, 1.5 * float(
                data.get("pause") or least(site)))
            asked = sum(row[1] for row in _recent(data, now))
            if asked >= HOUR_LEAST and data.get("last_ok"):
                data["per_hour"] = max(1, int(asked / ROOM))
            rest = ROOM * float(data.get("rest_ok") or 0) or FIRST_REST_S
        if after_s:
            rest = ROOM * float(after_s)
        data["rest"] = min(MOST_REST_S, rest)
        data["rest_until"] = now + data["rest"]
        data["trying"] = True
        return True

    if ok:
        return bool(_change(site, well))
    if status is not None and status not in REFUSED:
        return False                     # not found, a changed page
    return bool(_change(site, refused))


def rest_until(site: str) -> float:
    return float(state(site).get("rest_until") or 0)


def works(site: str, now: float | None = None) -> bool:
    """Open, and answering when last asked (or never asked)."""
    now = time.time() if now is None else now
    data = state(site)
    return now >= float(data.get("rest_until") or 0) and \
        not data.get("trying")


def refusal(exc: BaseException) -> tuple[int | None, float | None]:
    """The status an error of a site carries and the seconds it names
    (``Retry-After``)."""
    status = after = None
    seen = 0
    error: BaseException | None = exc
    while error is not None and seen < 5:
        status = status or getattr(error, "status", None) or \
            getattr(error, "code", None)
        headers = getattr(error, "headers", None)
        if after is None and headers is not None:
            try:
                after = float(headers.get("Retry-After"))
            except (TypeError, ValueError, AttributeError):
                pass
        error, seen = error.__cause__, seen + 1
    return (status if isinstance(status, int) else None), after


# -- what was learned, for the owner -------------------------------------------

def states() -> dict:
    """``{site: state}`` of this location."""
    out = {}
    try:
        names = sorted(path.stem for path in folder().glob("*.json"))
    except OSError:
        return out
    for name in names:
        found = state(name)
        if found:
            found.pop("minutes", None)
            out[name] = found
    return out


def said(site: str, now: float | None = None) -> str:
    """One site's times in a sentence, for the settings."""
    from .translations import t

    now = time.time() if now is None else now
    data = state(site)
    text = t("site_pace_pause").format(
        s=round(float(data.get("pause") or least(site)), 1))
    if data.get("per_hour"):
        text += ", " + t("site_pace_hour").format(n=data["per_hour"])
    until = float(data.get("rest_until") or 0)
    if until > now:
        text += ", " + t("site_pace_rest").format(at=time.strftime(
            "%d-%m %H:%M", time.localtime(until)))
    return text


def sheet(target: Path, places: dict) -> int:
    """``{location: {site: state}}`` in ``target`` (csv); how many rows."""
    import csv

    def at(value) -> str:
        return time.strftime("%Y-%m-%d %H:%M", time.localtime(
            float(value))) if value else ""

    rows = [[place, site, round(float(data.get("pause") or least(site)), 1),
             data.get("per_hour") or "", data.get("ok") or 0,
             data.get("refusals") or 0, data.get("status") or "",
             at(data.get("refused_at")),
             round(float(data["rest_ok"]) / 60) if data.get("rest_ok")
             else "", at(data.get("rest_until"))]
            for place, sites in sorted(places.items())
            for site, data in sorted(sites.items()) if isinstance(data, dict)]
    try:
        Path(target).parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.writer(handle, delimiter=";")
            writer.writerow(["location", "site", "pause_s", "per_hour",
                             "answers", "refusals", "status", "refused_at",
                             "open_again_after_min", "rest_until"])
            writer.writerows(rows)
    except OSError:
        return 0
    return len(rows)


def place_id() -> str:
    """This location's own mark (its computers see the folder by other
    paths)."""
    import uuid

    path = folder() / "places" / "id.txt"
    try:
        return path.read_text(encoding="ascii").strip()
    except OSError:
        pass
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(uuid.uuid4().hex, encoding="ascii")
        return path.read_text(encoding="ascii").strip()
    except OSError:
        return ""


def report() -> dict:
    """What a round tells of this location's times."""
    from . import download_route

    return {"id": place_id(), "location": download_route.own_ip(),
            "sites": states()}


#: The times of the helpers elsewhere, as their rounds brought them.
ELSEWHERE = "elsewhere.json"


def merge(found: dict) -> None:
    """The :func:`report` of a round done at another location."""
    if not isinstance(found, dict) or not found.get("sites") or \
            found.get("id") == place_id():
        return
    path = folder() / "places" / ELSEWHERE
    try:
        known = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    known[str(found.get("location") or "?")] = found["sites"]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(known), encoding="utf-8")
    except OSError:
        pass


def all_places() -> dict:
    try:
        known = json.loads((folder() / "places" / ELSEWHERE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    from .translations import t

    return {**known, t("site_pace_home"): states()}
