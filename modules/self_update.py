"""An installation made ready, done by the program itself after its own
round (v1.0.69).

The owner: "make something that tells the program an installation is
ready, so that it takes it up after its current task, installs and
restarts". The new zip (and the private one) lies beside the program as
always; :func:`request` writes ``install.json`` in the command folder of
the queue (the owner's button "Update after current...", or written from
elsewhere). The program sees it (:func:`look`): it takes no new rounds of
its own any more (``work_queue.INSTALL_WAITING``) - the helpers go on -
and once its own round is done it starts ``tools/self_update.py`` and
closes. That script waits for it to be gone, checks the zips, puts the
files in place (what it replaces is kept in ``_to_delete``, and put back
when something fails), and starts the program again; the tests that ran
go on, in their order.

Only a newer version than the one running is installed.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import sys
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

COMMAND = "install.json"
_ZIP = re.compile(r"^KaraokeTool_v(\d+(?:\.\d+)*)\.zip$")


def version_key(text: str) -> tuple:
    return tuple(int(part) for part in re.findall(r"\d+", str(text)))


def program_root() -> Path:
    return Path(__file__).resolve().parent.parent


def newest_zip(folder: Path, current: str) -> tuple[Path, str] | None:
    """The newest ``KaraokeTool_v<version>.zip`` in ``folder`` that is
    newer than ``current``: ``(zip, version)``."""
    best = None
    for path in Path(folder).glob("KaraokeTool_v*.zip"):
        found = _ZIP.match(path.name)
        if not found:
            continue
        version = found.group(1)
        if version_key(version) <= version_key(current):
            continue
        if best is None or version_key(version) > version_key(best[1]):
            best = (path, version)
    return best


def private_zip(folder: Path, version: str) -> Path | None:
    for place in (Path(folder) / "private_backups", Path(folder),
                  Path(folder) / "updates" / "private_backups"):
        candidate = place / f"KaraokeTool_private_v{version}.zip"
        if candidate.is_file():
            return candidate
    return None


def part_zips(folder: Path, version: str) -> list[Path]:
    """v1.0.84: the zips of the private parts, one per part
    (``KaraokeTool_private_<part>_v<version>.zip``)."""
    for place in (Path(folder) / "private_backups", Path(folder),
                  Path(folder) / "updates" / "private_backups"):
        found = sorted(place.glob(f"KaraokeTool_private_*_v{version}.zip"))
        if found:
            return found
    return []


def installed_part_zips(folder: Path, version: str) -> list[Path]:
    """The part zips of the parts installed here (a part that is not
    installed is not brought in by an update)."""
    from . import plugins

    have = {path.name for path in plugins.part_folders()}
    prefix = "KaraokeTool_private_"
    suffix = f"_v{version}.zip"
    return [path for path in part_zips(folder, version)
            if path.name[len(prefix):-len(suffix)] in have]


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def request(commands: Path, archive: Path, version: str,
            private: Path | None = None, parts=(),
            when: dict | None = None) -> dict:
    """Make an installation ready: ``install.json`` in ``commands``;
    v1.0.84: ``parts`` - the zips of private parts, each its own;
    v1.0.105: ``when`` - see :func:`when_of`."""
    order = {"zip": str(archive), "version": version,
             "sha256": _sha(archive),
             "private": str(private) if private else "",
             "private_sha256": _sha(private) if private else "",
             "parts": [{"zip": str(path), "sha256": _sha(path)}
                       for path in parts],
             "at": time.strftime("%Y-%m-%d %H:%M:%S")}
    if when:
        order["when"] = when
    Path(commands).mkdir(parents=True, exist_ok=True)
    (Path(commands) / COMMAND).write_text(json.dumps(order, indent=1),
                                          encoding="utf-8")
    return order


def read_request(commands: Path, current: str) -> dict | None:
    """The waiting installation, when it is newer than ``current`` and
    its zip is there; an outdated one is set aside."""
    path = Path(commands) / COMMAND
    try:
        order = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(order, dict) or not order.get("zip"):
        return None
    if version_key(order.get("version", "")) <= version_key(current) \
            or not Path(order["zip"]).is_file():
        from .housekeeping import done_with

        done_with(path)
        logger.warning(t("log_update_refused"), order.get("version", "?"))
        return None
    return order


def take(commands: Path) -> None:
    from .housekeeping import done_with

    done_with(Path(commands) / COMMAND)


def updater_command(order: dict, pid: int, language: str = "nl",
                    root: Path | None = None) -> list[str]:
    """How ``tools/self_update.py`` is started for ``order``."""
    root = root or program_root()
    python = sys.executable
    if python.lower().endswith("pythonw.exe"):
        python = python[:-len("pythonw.exe")] + "python.exe"
    command = [python, str(root / "tools" / "self_update.py"),
               "--root", str(root), "--pid", str(pid),
               "--zip", str(order["zip"]),
               "--version", str(order.get("version", "")),
               "--sha", str(order.get("sha256", "")),
               "--language", language]
    if order.get("private"):
        command += ["--private", str(order["private"]),
                    "--private-sha", str(order.get("private_sha256", ""))]
    for part in order.get("parts") or []:
        if isinstance(part, dict) and part.get("zip"):
            command += ["--private", str(part["zip"]),
                        "--private-sha", str(part.get("sha256", ""))]
    return command


#: v1.0.105: the ways an installation can be planned (in ``when``).
_WHEN_TESTS = ("after_tests",)
_WHEN_FROM = ("from",)
_WHEN_IDLE = ("when_idle",)


def _first(raw: dict, names):
    for name in names:
        if name in raw:
            return raw[name]
    return None


def when_of(order: dict) -> dict:
    """The conditions of an installation: ``{"after_tests": [codes],
    "from": epoch seconds, "when_idle": bool}``, only what is set. Every
    one must hold. ``from`` is written as ``"2026-11-04 06:00"`` (local
    time). Nothing set: the installation waits for the own round only,
    as before."""
    raw = order.get("when") or {}
    if not isinstance(raw, dict):
        return {}
    out: dict = {}
    tests = _first(raw, _WHEN_TESTS)
    if isinstance(tests, str):
        tests = [part for part in re.split(r"[,\s]+", tests) if part]
    if tests:
        out["after_tests"] = [str(code) for code in tests]
    moment = _first(raw, _WHEN_FROM)
    if isinstance(moment, (int, float)):
        out["from"] = float(moment)
    elif isinstance(moment, str) and moment.strip():
        for form in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                out["from"] = time.mktime(time.strptime(moment.strip(),
                                                        form))
                break
            except ValueError:
                continue
    if _first(raw, _WHEN_IDLE):
        out["when_idle"] = True
    return out


def waiting_on(order: dict, running_codes, tests_busy: bool = False,
               now: float | None = None) -> list[str]:
    """What the planned installation still waits for, in words: the
    codes of tests that still run or wait, the moment, "niets loopt". An
    empty list: it may go on. A test counts as done when it is no longer
    in the list of running tests (done, or stopped and not to be
    resumed)."""
    conditions = when_of(order)
    now = time.time() if now is None else now
    running = {str(code) for code in running_codes or ()}
    left = [code for code in conditions.get("after_tests", ())
            if code in running]
    moment = conditions.get("from")
    if moment is not None and now < moment:
        left.append(time.strftime("%d-%m %H:%M", time.localtime(moment)))
    if conditions.get("when_idle") and (running or tests_busy):
        left.append(t("update_when_idle_word"))
    return left


#: v1.0.163 (the owner: install once K.1 is done, and put down the tests
#: still to do): tests to begin once this version runs -
#: ``{"version": "1.0.163", "tests": [...], "scope": "all"}``.
AFTER = "after_update.json"


def start_after_update(commands: Path, current: str) -> bool:
    """At the start of the program: the tests waiting for this version
    become the start command (``start.json``). True when they did."""
    import json

    commands = Path(commands)
    source = commands / AFTER
    try:
        order = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    if not isinstance(order, dict) or version_key(
            str(order.get("version") or "")) > version_key(current):
        return False
    target = commands / "start.json"
    if target.exists():
        return False
    try:
        target.write_text(json.dumps(
            {"tests": list(order.get("tests") or []),
             "scope": order.get("scope") or "all",
             "remeasure": bool(order.get("remeasure"))}),
            encoding="utf-8")
        source.unlink()
    except OSError:
        return False
    logger.info(t("log_update_tests_after"),
                ", ".join(str(c) for c in order.get("tests") or []))
    return True


def cancel(commands: Path) -> bool:
    """Take an installation back (the owner's "annuleren")."""
    try:
        (Path(commands) / COMMAND).unlink()
        return True
    except OSError:
        return False


class Waiter:
    """The program's side: look now and then (:meth:`look`)."""

    def __init__(self, commands: Path, current: str) -> None:
        self.commands = Path(commands)
        self.current = current
        self.order: dict | None = None

    #: v1.0.105: what a planned installation waits for now
    planned_for: list = []
    _met = False
    _told: tuple = ()
    _held_since: float | None = None

    def look(self, busy: bool, running_codes=(), tests_busy: bool = False,
             now: float | None = None) -> str:
        """``""`` nothing waits, ``"planned"`` one waits for what its
        conditions say (v1.0.105; the program goes on as usual meanwhile),
        ``"waiting"`` one waits for the own round, ``"go"`` the program
        may close for it now."""
        from . import work_queue

        if self.order is None:
            self.order = read_request(self.commands, self.current)
            self._met, self._told, self.planned_for = False, (), []
            if self.order is None:
                work_queue.INSTALL_WAITING = False
                return ""
            if not when_of(self.order):
                self._met = True
                work_queue.INSTALL_WAITING = True
                logger.info(t("log_update_waiting"), self.order["version"])
        elif not (self.commands / COMMAND).exists():
            # taken back
            self.order = None
            self._met, self._told, self.planned_for = False, (), []
            work_queue.INSTALL_WAITING = False
            logger.info(t("log_update_taken_back"))
            return ""
        if not self._met:
            left = waiting_on(self.order, running_codes, tests_busy, now)
            if left:
                self.planned_for = left
                work_queue.INSTALL_WAITING = False
                if tuple(left) != self._told:
                    self._told = tuple(left)
                    logger.info(t("log_update_waits_for"),
                                self.order["version"], ", ".join(left))
                return "planned"
            self._met, self.planned_for = True, []
            work_queue.INSTALL_WAITING = True
            logger.info(t("log_update_waiting"), self.order["version"])
        # v1.0.198 (the owner: at an installation nothing may be broken
        # off again): work that says it is not to be broken off is waited
        # for (modules.update_hold), at most update_hold.MAX_S
        from . import update_hold

        held = update_hold.holding(self.commands, now)
        moment = time.time() if now is None else now
        if held:
            if self._held_since is None:
                self._held_since = moment
            if moment - self._held_since < update_hold.MAX_S:
                self.planned_for = held
                if tuple(held) != self._told:
                    self._told = tuple(held)
                    logger.info(t("log_update_waits_for"),
                                self.order["version"], ", ".join(held))
                return "planned"
        else:
            self._held_since = None
        return "waiting" if busy else "go"

    def go(self, pid: int, language: str) -> bool:
        """Start the updater and give way. False when it cannot start."""
        from . import proc

        order = self.order
        if order is None:
            return False
        try:
            proc.launch_detached(updater_command(order, pid, language),
                                 cwd=str(program_root()))
        except OSError as exc:
            logger.warning(t("log_update_start_failed"), exc)
            return False
        take(self.commands)
        logger.info(t("log_update_going"), order["version"])
        return True
