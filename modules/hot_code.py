"""v1.0.172: new code for the tests without starting the program anew.

The owner, 26 November: "Verzin een manier om niet bij iedere nieuwe test
het hoofdprogramma opnieuw te moeten starten". The tests of the queue run
in a process of their own (:mod:`modules.test_child`) that reads its code
when it starts. So a new version can be put beside the program, in
``code_next\\<version>`` (:func:`prepare`): its files out of the zips, and
for the folders of the program that hold data (config, cache, helper,
models ...) a link to the program's own (a junction on Windows), so the
new code finds everything where it was. From then on every test that
starts runs on that code (:func:`child_root`), and a test the window does
not know yet can be started by its code (:func:`extra_actions`). The
window itself keeps its code until the installation proper, which waits
until nothing runs (``install.json``: ``"hot": true`` with
``"when": {"when_idle": true}``).
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

FOLDER = "code_next"
READY = "ready.json"
ACTIONS = "actions.json"
PREFIX = "KaraokeTool/"
#: Never out of a zip (as the updater: data of the program) - and the
#: helper's folder (its work folder is in it) and the documents (the
#: reports go there): those the new code reaches through a link.
SKIP = {"config", "cache", "venv", "venv_separator", "kt_data", "kt_work",
        "logs", "helper", "docs", FOLDER}


def program_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _key(version: str) -> tuple:
    from .self_update import version_key

    return version_key(version)


def _link(source: Path, target: Path) -> None:
    """``target`` shows the folder ``source`` (a junction on Windows,
    which needs no rights; a symbolic link elsewhere)."""
    if sys.platform.startswith("win"):
        import _winapi

        _winapi.CreateJunction(str(source), str(target))
    else:
        os.symlink(str(source), str(target), target_is_directory=True)


def prepare(zips, version: str, root: Path | None = None) -> Path:
    """The new code ready in ``code_next/<version>``; returns its folder."""
    root = program_root() if root is None else Path(root)
    place = root / FOLDER / version
    if (place / READY).exists():
        return place
    part = place.with_name(version + ".part")
    shutil.rmtree(part, ignore_errors=True)
    part.mkdir(parents=True)
    for archive_path in zips:
        if not archive_path:
            continue
        with zipfile.ZipFile(archive_path) as archive:
            for info in archive.infolist():
                name = info.filename
                if name.endswith("/") or not name.startswith(PREFIX):
                    continue
                relative = name[len(PREFIX):]
                if relative.split("/")[0] in SKIP:
                    continue
                target = part.joinpath(*relative.split("/"))
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(info))
    # the data of the program: where the new code looks for it
    for entry in root.iterdir():
        if entry.name == FOLDER or not entry.is_dir() or \
                (part / entry.name).exists():
            continue
        _link(entry, part / entry.name)
    (part / ACTIONS).write_text(json.dumps(list_actions(part)),
                                encoding="utf-8")
    shutil.rmtree(place, ignore_errors=True)
    part.rename(place)
    (place / READY).write_text(json.dumps({
        "version": version, "at": time.strftime("%Y-%m-%d %H:%M:%S")}),
        encoding="utf-8")
    logger.info(t("log_hot_ready"), version, place)
    return place


def list_actions(place: Path) -> list[dict]:
    """The tests the new code has: ``[{"code", "name", "hint"}]``."""
    from . import proc

    try:
        result = subprocess.run(
            [sys.executable, "-m", "modules.test_child", "--list"],
            cwd=str(place), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=180,
            env=proc.child_env(None), **proc.no_window_kwargs())
        found = json.loads(result.stdout.strip().splitlines()[-1])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return []
    return found if isinstance(found, list) else []


def child_root(root: Path | None = None) -> Path:
    """Where a test's process runs: the newest code made ready that is
    newer than the window's, else the program."""
    from . import __version__

    root = program_root() if root is None else Path(root)
    best = None
    try:
        for place in (root / FOLDER).iterdir():
            if not (place / READY).exists():
                continue
            if _key(place.name) > _key(__version__) and (
                    best is None or _key(place.name) > _key(best.name)):
                best = place
    except OSError:
        return root
    return best or root


def extra_actions(known: set[str], root: Path | None = None) -> list[dict]:
    """The tests of the new code the window does not know."""
    place = child_root(root)
    if place == (program_root() if root is None else Path(root)):
        return []
    try:
        found = json.loads((place / ACTIONS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [item for item in found if isinstance(item, dict)
            and item.get("code") and item["code"] not in known]


def order_zips(order: dict) -> list[Path]:
    zips = [Path(order["zip"])]
    if order.get("private"):
        zips.append(Path(order["private"]))
    zips += [Path(part["zip"]) for part in order.get("parts") or []]
    return zips
