"""v1.0.99: extra lanes on a helper while its computer has room.

The owner (29-30 October): "they can work harder - take up to 100 % when
it can be done nicely". The first measurement (``load_by_class.json``)
showed it: during the last pass of C.3 (``cdg:finish``) the helpers'
processors were at 2-15 percent - those rounds wait for the disc and the
network. So a helper starts an extra lane, one at a time, while

* its processor stayed under :data:`LOW_CPU` for the last minutes,
* :data:`MIN_FREE_MB` of memory is free, and
* more light rounds wait than it has extra lanes;

and lets the newest go (after its round) when the processor is above
:data:`HIGH_CPU` or memory runs short, or (v1.0.113) when no light round
waits that this computer may take. An extra lane takes light rounds
only - the kinds measured light on this computer, and those known light
(:data:`LIGHT_DEFAULT`) - and runs below normal priority, so the computer
stays usable.
"""
from __future__ import annotations

import json
import statistics
from pathlib import Path
from typing import Sequence

PREFIX = "extra"
MAX_EXTRA = 4
#: How often the helper looks whether to start or stop one.
LOOK_S = 60.0
#: How many of the last samples (a minute apart) count.
WINDOW = 5
LOW_CPU = 60.0
HIGH_CPU = 92.0
#: v1.0.268 (the owner, 11 December: C.16 kept Pav's card at 20 % and its
#: processor at 25 %): on a computer with a card an extra lane comes while
#: processor and card together stay under this (mean of the window), and
#: the newest goes above it - so never both at full (this replaced the
#: rule of v1.0.216, HOT_CPU beside a busy card). The card's own work is
#: never stopped; only extra lanes, below normal priority.
CARD_SUM = 133.0
#: A card working this much counts as busy (no lane for the sites beside).
CARD_BUSY = 40.0
MIN_FREE_MB = 2500.0
LOW_FREE_MB = 1200.0
#: Kinds of rounds known to leave the processor waiting.
LIGHT_DEFAULT = frozenset({"cdg:finish", "cdg:read", "vid:finish",
                           # v1.0.292 (16 December: Pav's main lane was kept
                           # for C.16, the listing of the storage waited
                           # and the program listed it itself - the window
                           # stood still): the storage's reading tasks
                           "storage:lib_listing", "storage:k_listing",
                           "storage:k1_cd_lines", "storage:c11_listing"})
#: v1.0.256 (the owner, 9 December: keep it at one, the sites time out):
#: kinds that stay one at a time on a computer, however light
#: they measure - the lyrics sites time out when asked more at once.
ONE_AT_A_TIME = frozenset({"lyrics"})
#: A kind measured on this computer with a processor mean under this, in
#: at least :data:`LIGHT_SAMPLES` samples, is light too.
LIGHT_CPU = 30.0
LIGHT_SAMPLES = 30
STOP_FLAG = "extra_stop_{lane}.flag"


def is_extra(lane: str) -> bool:
    return str(lane).startswith(PREFIX)


def name(number: int) -> str:
    return f"{PREFIX}{number}"


#: v1.0.100: kinds of rounds that take gigabytes (a whole song, the
#: aligners of E.9, the recognisers of E.10); v1.0.133: the music
#: separations ("mus:") too.
HEAVY_PREFIXES = ("jam:", "own:", "alone:", "e9:", "e10:", "sep:", "stem:",
                  "mus:")


def light_classes(tables: Sequence[dict] = ()) -> set[str]:
    """The kinds of rounds an extra lane takes. v1.0.133 (the owner, 11
    November: extra lanes took heavy rounds, so K.1's rounds were not taken
    and it ran late): never a heavy kind (:data:`HEAVY_PREFIXES`), however
    low the processor stays - a separation on the graphics card left Pav's
    processor at 19 % and counted as light."""
    found = set(LIGHT_DEFAULT)
    for table in tables:
        for cls, row in (table or {}).items():
            if cls != "-" and row.get("samples", 0) >= LIGHT_SAMPLES and \
                    row.get("cpu", 100.0) < LIGHT_CPU and \
                    not str(cls).startswith(HEAVY_PREFIXES) and \
                    cls not in ONE_AT_A_TIME:
                found.add(cls)
    return found


def light_from_logs(logs: Path) -> set[str]:
    """:func:`light_classes` of every lane's ``load_by_class.json``."""
    tables = []
    for path in Path(logs).glob("helper_*/load_by_class.json"):
        try:
            tables.append(json.loads(path.read_text(
                encoding="utf-8")).get("by_class") or {})
        except (OSError, ValueError, AttributeError):
            pass
    return light_classes(tables)


def decide(samples: Sequence[dict], extras: int, light_waiting: int,
           cpus: int) -> int:
    """+1 start one, -1 let the newest go, 0 leave it."""
    recent = [s for s in samples if "cpu" in s][-WINDOW:]
    if len(recent) < 3:
        return 0
    cpu = statistics.mean(s["cpu"] for s in recent)
    last = recent[-1]
    free = None
    if last.get("ram_total_mb") and last.get("ram_mb") is not None:
        free = float(last["ram_total_mb"]) - float(last["ram_mb"])
    if extras > 0 and (cpu > HIGH_CPU or (free is not None
                                          and free < LOW_FREE_MB)):
        return -1
    cards = [float(s["gpu"]) for s in recent if s.get("gpu") is not None]
    load = cpu + (statistics.mean(cards) if cards else 0.0)
    if cards and extras > 0 and load > CARD_SUM:
        return -1                       # v1.0.268: together too much
    # v1.0.113 (the owner: no extra lanes when there is nothing to do):
    # no light round for this computer - the newest goes
    if extras > 0 and light_waiting <= 0:
        return -1
    room = min(MAX_EXTRA, max(0, int(cpus) - 1))
    if light_waiting > extras and extras < room and cpu < LOW_CPU and \
            load < CARD_SUM and (free is None or free > MIN_FREE_MB):
        return 1
    return 0


def light_waiting(jobs_folder: Path, light: set[str],
                  most: int = 400, accept=None) -> int:
    """How many light rounds wait in the queue (at most ``most`` read);
    v1.0.113: only those ``accept(job)`` lets this computer take (4
    November: Pav kept three extra lanes waiting for rounds meant for
    other computers)."""
    count = 0
    try:
        for number, path in enumerate(Path(jobs_folder).glob("*.json")):
            if number >= most:
                break
            try:
                job = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            job = job.get("job", job) if isinstance(job, dict) else {}
            if str(job.get("class") or job.get("kind") or "") in light \
                    and (accept is None or accept(job)):
                count += 1
    except OSError:
        return 0
    return count


def taker(workers: Path, host: str):
    """v1.0.113: ``accept(job)`` - a round an extra lane of ``host`` may
    take: meant for it (or for nobody) and needing what its main lane
    has."""
    from . import work_queue

    can: set[str] = set()
    for path in Path(workers).glob(f"{host}-*.json"):
        if is_extra(path.stem.split("-")[-1]):
            continue
        try:
            can |= set(json.loads(path.read_text(encoding="utf-8"))
                       .get("can") or ())
        except (OSError, ValueError, AttributeError):
            continue
    lane = f"{host}-{name(1)}"

    def accept(job: dict) -> bool:
        if not work_queue.addressed_to(job, lane, here=False) and not \
                work_queue.addressed_to(job, host, here=False):
            return False
        return not can or set(job.get("needs") or ()) <= can

    return accept




def heavy_busy(workers: Path, host: str) -> bool:
    """Does a lane of ``host`` (not an extra one) work on a heavy round?"""
    try:
        paths = list(Path(workers).glob(f"{host}-*.json"))
    except OSError:
        return False
    for path in paths:
        if is_extra(path.stem.rsplit("-", 1)[-1]):
            continue
        try:
            status = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(status, dict) and status.get("state") == "working" \
                and str(status.get("class") or "").startswith(
                    HEAVY_PREFIXES):
            return True
    return False


# v1.0.267 (10 December: 566 rounds of lyrics waited while every lane did
# reading, at 81-86 % of the processor, and no extra lane could start):
# a round of :data:`ONE_AT_A_TIME` mostly waits for the sites, so one
# extra lane a computer may take it whatever the processor does, while
# no other lane of that computer has one.

def busy_with(workers: Path, host: str, classes=ONE_AT_A_TIME,
              but: str = "", extra_only: bool = False) -> bool:
    """Does a lane of ``host`` (not ``but``; only an extra one with
    ``extra_only``) work on a round of ``classes``? Without the lanes'
    statuses here (a helper through the website) it counts as busy."""
    try:
        # v1.0.296: a share away for a moment raises here (EDE-1, 17
        # December) - then busy, as without the statuses
        if not Path(workers).is_dir():
            return True
        paths = list(Path(workers).glob(f"{host}-*.json"))
    except OSError:
        return True
    for path in paths:
        if but and path.stem.lower() == but.lower():
            continue
        if extra_only and not is_extra(path.stem.rsplit("-", 1)[-1]):
            continue
        try:
            status = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(status, dict) and status.get("state") == "working" \
                and str(status.get("class") or "") in classes:
            return True
    return False


def net_lane(samples: Sequence[dict], extras: int, waiting: int,
             busy: bool) -> bool:
    """One extra lane for a round of :data:`ONE_AT_A_TIME`: such a round
    waits, no lane here has one, a lane is left and memory is free and
    the card not busy (never processor and card both at full)."""
    if waiting <= 0 or busy or extras >= MAX_EXTRA:
        return False
    recent = [s for s in samples if "cpu" in s][-WINDOW:]
    if not recent:
        return False
    last = recent[-1]
    if last.get("ram_total_mb") and last.get("ram_mb") is not None and \
            float(last["ram_total_mb"]) - float(last["ram_mb"]) < MIN_FREE_MB:
        return False
    cards = [float(s["gpu"]) for s in recent if s.get("gpu") is not None]
    return not (cards and statistics.mean(cards) >= CARD_BUSY)


def claimed_by(claimed: Path, host: str, classes=ONE_AT_A_TIME,
               but: str = "") -> bool:
    """v1.0.278 (14 December: Pav did two lyrics rounds at once - both
    extra lanes claimed before either said so in its status): a round of
    ``classes`` claimed by a lane of ``host`` (not ``but``), by the
    claims themselves."""
    try:
        owners = list(Path(claimed).glob("*.owner"))
    except OSError:
        return False
    for path in owners:
        try:
            owner = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        lane = owner.split()[0] if owner else ""
        if not lane.lower().startswith(host.lower() + "-") or \
                (but and lane.lower() == but.lower()):
            continue
        try:
            job = json.loads(path.with_suffix(".json").read_text(
                encoding="utf-8"))
        except (OSError, ValueError):
            continue
        job = job.get("job", job) if isinstance(job, dict) else {}
        if str(job.get("class") or job.get("kind") or "") in classes:
            return True
    return False
