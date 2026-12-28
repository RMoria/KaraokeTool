"""v1.0.173: yt-dlp kept up to date, and the tools' versions in the log -
on the laptop and on the helpers.

The owner, 26 November: "yt-dlp een update gegeven. Graag in script
inbouwen om de laatste versie te controleren via winget en up-to-date te
houden ook voor karafun".

v1.0.311 (the owner, 22 December: "Update check is 1 maal per maand. Voor
modellen, hulp programma's en onderdelen" - a monthly task of Claude, not
of the program - and "Yt-dlp bij iedere programma/helper opstarten en als
er foutmeldingen van het downloaden komen. Die moet up-to-date blijven"):

* :func:`log_versions`: at every start of the program and of a helper,
  ``winget upgrade`` of yt-dlp, and the versions of yt-dlp and ffmpeg in
  the log (ffmpeg is only said).
* :func:`after_error`: a download that failed updates yt-dlp at once (at
  most every :data:`AFTER_ERROR_S`), and the download is tried once more.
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
#: The winget packages per tool (the first that is installed counts);
#: ``config/tool_updates.json`` "ids" may name others.
IDS = {"yt-dlp": ("yt-dlp.yt-dlp",)}
#: After a failed download yt-dlp is updated at most this often.
AFTER_ERROR_S = 600.0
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


def update(config_dir: Path, tools=("yt-dlp",), every_s: float = 0.0,
           run=None, now: float | None = None) -> dict:
    """``winget upgrade`` of the tools not looked at in ``every_s``;
    returns ``{tool: version}`` after it."""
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
        if tool in looked and now - float(looked[tool]) < every_s:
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


def log_versions(config_dir: Path) -> dict:
    """At a start: yt-dlp updated, the versions of yt-dlp and ffmpeg in
    the log."""
    versions = update(config_dir, ("yt-dlp",))
    versions["ffmpeg"] = version_of("ffmpeg")
    logger.info(t("log_tool_versions"), ", ".join(
        f"{tool} {version or '-'}" for tool, version in versions.items()))
    return versions


#: What a newer yt-dlp does not change: the video itself is gone, private,
#: of the wrong length or may not be played elsewhere.
LASTING = ("Video unavailable", "Private video", "does not pass filter",
           "Playback on other websites", "This video has been removed")


def worth_updating(said: str) -> bool:
    """A failed download that a newer yt-dlp might mend."""
    return not any(mark in str(said) for mark in LASTING)


def after_error(config_dir: Path, run=None, now: float | None = None
                ) -> bool:
    """A download failed: yt-dlp updated now (at most every
    :data:`AFTER_ERROR_S`); ``True`` when it was looked at (then the
    download is tried once more)."""
    state = _load(config_dir)
    now = time.time() if now is None else now
    last = float((state.get("looked") or {}).get("yt-dlp") or 0)
    if now - last < AFTER_ERROR_S:
        return False
    try:
        update(config_dir, ("yt-dlp",), run=run, now=now)
    except Exception:  # noqa: BLE001 - the download goes on without it
        logger.exception(t("log_tool_update_failed"), "yt-dlp", "-")
        return False
    logger.info(t("log_ytdlp_after_error"))
    return True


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
    """Before the program downloads from YouTube: the PO-token server
    running (yt-dlp is updated at the start and after an error)."""
    try:
        ensure_pot_server()
    except Exception:  # noqa: BLE001 - a download goes on without it
        logger.exception(t("log_tool_update_failed"), "pot", "-")
