"""v1.0.173: the tools of the program kept up to date, and their versions
in the log - on the laptop and on the helpers.

The owner, 26 November: "yt-dlp een update gegeven. Graag in script
inbouwen om de laatste versie te controleren via winget en up-to-date te
houden ook voor karafun" and "Houdt bij het hoofdprogramma en bij de
helpers, de software afhankelijkheden up-to-date en check de versies via
logs. Als een helper niet up-to-date is moet die na de huidige taak
opnieuw starten om het op te lossen."

* :func:`update`: ``winget upgrade`` of a tool, at most once a day
  (``config/tool_updates.json``), the version before and after in the log.
  yt-dlp before every download (KaraFun, K.7, K.12), yt-dlp and ffmpeg when
  the program and a helper start.
* :func:`publish`: the versions of the laptop for the helpers
  (``kt_work/tool_versions.json``).
* :func:`behind`: what a helper has older than the laptop - after its
  round it starts anew (``--needs-update`` and the update at its start),
  at most once a day for the same versions.
The Python packages keep the versions of ``requirements.txt`` (they are
installed with the program and the helpers); the program logs what pip
offers newer (:mod:`modules.versions`).
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import proc
from .translations import t

logger = logging.getLogger(__name__)

STATE = "tool_updates.json"
PUBLISHED = "tool_versions.json"
#: The winget packages per tool (the first that is installed counts);
#: ``config/tool_updates.json`` "ids" may name others.
IDS = {"yt-dlp": ("yt-dlp.yt-dlp",),
       "ffmpeg": ("Gyan.FFmpeg", "Gyan.FFmpeg.Essentials", "BtbN.FFmpeg.GPL",
                  "FFmpeg.FFmpeg")}
EVERY_S = 86400.0
WINGET_TIMEOUT_S = 900


def version_of(tool: str, run=None) -> str:
    """The version a tool says it has (``""``: not there)."""
    from . import ffmpeg

    path = ffmpeg.find_executable(tool) if tool == "ffmpeg" else (
        shutil.which(tool) or _winget_link(tool))
    if not path:
        return ""
    run = run or (lambda args: subprocess.run(
        args, capture_output=True, text=True, errors="replace", timeout=60,
        **proc.no_window_kwargs()))
    try:
        said = run([path, "-version" if tool == "ffmpeg" else "--version"])
    except (OSError, subprocess.SubprocessError):
        return ""
    first = (said.stdout or "").strip().splitlines()[:1]
    if not first:
        return ""
    found = re.search(r"version\s+(\S+)", first[0]) if tool == "ffmpeg" \
        else re.match(r"\S+", first[0])
    return found.group(1) if found and tool == "ffmpeg" else (
        found.group(0) if found else first[0][:40])


def _winget_link(tool: str) -> str | None:
    import os

    link = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / \
        "WinGet" / "Links" / f"{tool}.exe"
    return str(link) if link.is_file() else None


def _load(config_dir: Path) -> dict:
    try:
        found = json.loads((Path(config_dir) / STATE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _save(config_dir: Path, state: dict) -> None:
    try:
        (Path(config_dir) / STATE).write_text(json.dumps(state, indent=1),
                                              encoding="utf-8")
    except OSError:
        pass


def update(config_dir: Path, tools=("yt-dlp",), force: bool = False,
           run=None, now: float | None = None) -> dict:
    """``winget upgrade`` of the tools not looked at today; returns
    ``{tool: version}`` after it."""
    now = time.time() if now is None else now
    state = _load(config_dir)
    looked = dict(state.get("looked") or {})
    ids = dict(IDS, **{key: tuple(value) for key, value in
                       (state.get("ids") or {}).items()})
    out = {}
    for tool in tools:
        before = version_of(tool)
        out[tool] = before
        if not sys.platform.startswith("win") or not shutil.which("winget"):
            continue
        if not force and tool in looked and \
                now - float(looked[tool]) < EVERY_S:
            continue
        looked[tool] = now
        for package in ids.get(tool, ()):
            try:
                said = (run or _winget)(package)
            except (OSError, subprocess.SubprocessError) as exc:
                logger.warning(t("log_tool_update_failed"), tool, exc)
                break
            if said == "not installed":
                continue
            after = version_of(tool)
            out[tool] = after
            if after and after != before:
                logger.info(t("log_tool_updated"), tool, before or "-",
                            after)
            else:
                logger.info(t("log_tool_current"), tool, after or "-")
            break
    state["looked"] = looked
    state["versions"] = {**dict(state.get("versions") or {}),
                         **{key: value for key, value in out.items()
                            if value}}
    _save(config_dir, state)
    return out


def _winget(package: str) -> str:
    result = subprocess.run(
        ["winget", "upgrade", "--id", package, "--exact", "--silent",
         "--accept-source-agreements", "--accept-package-agreements",
         "--disable-interactivity"], capture_output=True, text=True,
        errors="replace", timeout=WINGET_TIMEOUT_S, **proc.no_window_kwargs())
    said = f"{result.stdout or ''}\n{result.stderr or ''}".lower()
    if "no installed package" in said or "geen geïnstalleerd pakket" in \
            said:
        return "not installed"
    return "ok"


def publish(queue_root: Path, versions: dict) -> None:
    try:
        (Path(queue_root) / PUBLISHED).write_text(json.dumps(
            {"versions": versions,
             "at": time.strftime("%Y-%m-%d %H:%M:%S")}), encoding="utf-8")
    except OSError:
        pass


def _key(version: str) -> tuple:
    return tuple(int(part) for part in re.findall(r"\d+", str(version))[:4])


def behind(queue_root: Path, mine: dict) -> list[str]:
    """The tools this computer has older than the laptop."""
    try:
        theirs = json.loads((Path(queue_root) / PUBLISHED).read_text(
            encoding="utf-8")).get("versions") or {}
    except (OSError, ValueError, AttributeError):
        return []
    return [tool for tool, version in theirs.items()
            if version and mine.get(tool) and
            _key(mine[tool]) < _key(version)]


def restart_due(home: Path, late: list[str], now: float | None = None
                ) -> bool:
    """A helper with older tools starts anew after its round - once a
    day for the same versions, so a tool that cannot be updated there
    does not make it start anew after every round."""
    if not late:
        return False
    now = time.time() if now is None else now
    flag = Path(home) / "tools_restart.json"
    key = ",".join(sorted(late))
    try:
        found = json.loads(flag.read_text(encoding="utf-8"))
        if found.get("key") == key and now - float(found.get("at") or 0) < \
                EVERY_S:
            return False
    except (OSError, ValueError, AttributeError):
        pass
    try:
        flag.write_text(json.dumps({"key": key, "at": now}),
                        encoding="utf-8")
    except OSError:
        return False
    logger.info(t("log_tool_behind"), key)
    return True


def restarted_for_tools(home: Path, now: float | None = None) -> bool:
    """This start follows a start anew for older tools (the last hour):
    then they are updated now, whatever was looked at today."""
    now = time.time() if now is None else now
    try:
        found = json.loads((Path(home) / "tools_restart.json").read_text(
            encoding="utf-8"))
        return now - float(found.get("at") or 0) < 3600
    except (OSError, ValueError, AttributeError):
        return False


def due(config_dir: Path, tools=("yt-dlp", "ffmpeg"),
        now: float | None = None) -> bool:
    """v1.0.197: whether a tool is to be looked at now (else M.2 does not
    show on the board: it only says the versions)."""
    if not sys.platform.startswith("win") or not shutil.which("winget"):
        return False
    now = time.time() if now is None else now
    looked = dict(_load(config_dir).get("looked") or {})
    return any(tool not in looked or now - float(looked[tool]) >= EVERY_S
               for tool in tools)


def log_versions(config_dir: Path, queue_root: Path | None = None,
                 update_first: bool = True, force: bool = False) -> dict:
    """At a start: the tools updated (once a day, ``force``: now), their
    versions in the log, and - on the laptop - published for the
    helpers."""
    versions = update(config_dir, ("yt-dlp", "ffmpeg"), force=force) \
        if update_first \
        else {tool: version_of(tool) for tool in ("yt-dlp", "ffmpeg")}
    logger.info(t("log_tool_versions"), ", ".join(
        f"{tool} {version or '-'}" for tool, version in versions.items()))
    if queue_root is not None:
        publish(queue_root, versions)
    return versions


#: v1.0.173 (K.12 of 26 November: every download failed, yt-dlp found no
#: PO-token server on port 4416 and its script took longer than 15 s):
#: the server of the bgutil plug-in, started when it is there and not
#: running, before the program downloads from YouTube.
POT_PORT = 4416


def _listening(port: int) -> bool:
    import socket

    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1.0):
            return True
    except OSError:
        return False


def ensure_pot_server(home: Path | None = None, start=None) -> str:
    """``"running"``, ``"started"`` or ``"absent"``."""
    if _listening(POT_PORT):
        return "running"
    home = Path.home() if home is None else Path(home)
    main = home / "bgutil-ytdlp-pot-provider" / "server" / "build" / \
        "main.js"
    node = shutil.which("node")
    if not main.is_file() or not node:
        return "absent"
    try:
        (start or (lambda args: subprocess.Popen(
            args, cwd=str(main.parent.parent), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            **proc.no_window_kwargs())))([node, str(main)])
    except OSError as exc:
        logger.warning(t("log_pot_failed"), exc)
        return "absent"
    for _wait in range(20):
        if _listening(POT_PORT):
            break
        time.sleep(0.5)
    logger.info(t("log_pot_started"), POT_PORT)
    return "started"


def before_download(config_dir: Path) -> None:
    """Before the program downloads from YouTube: yt-dlp up to date
    (once a day) and the PO-token server running."""
    try:
        update(config_dir, ("yt-dlp",))
        ensure_pot_server()
    except Exception:  # noqa: BLE001 - a download goes on without it
        logger.exception(t("log_tool_update_failed"), "yt-dlp", "-")
