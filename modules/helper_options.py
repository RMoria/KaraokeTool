"""What the owner switches off on a helper (v1.0.31): the Roformer
environment and the text reader, for a computer with little room.

A switch is a marker file in the helper's folder (``no_roformer.txt``,
``no_ocr.txt``); the installer and :func:`tools.helper.capabilities` both
follow it. Switching off also takes the environment away at once; what is
in use and stays is taken away by the installer. Switching on takes the
marker away and leaves a ``reinstall.flag``: the next start sees it as an
update waiting, runs the installer, and that puts the environment back.
"""
from __future__ import annotations

import logging
import shutil
import sys
from pathlib import Path

from . import proc
from .translations import t

logger = logging.getLogger(__name__)

#: Switch -> marker file in the helper's folder.
MARKERS = {"roformer": "no_roformer.txt", "ocr": "no_ocr.txt"}
#: Left behind by a switch: the next start runs the installer.
REINSTALL_FLAG = "reinstall.flag"
#: The text reader's package, taken out of the helper's environment.
OCR_PACKAGE = "rapidocr-onnxruntime"


def is_on(home: Path, key: str) -> bool:
    """Is the part switched ON (no marker)?"""
    return not (Path(home) / MARKERS[key]).exists()


def reinstall_waiting(home: Path) -> bool:
    return (Path(home) / REINSTALL_FLAG).exists()


def _app_python(home: Path) -> str:
    python = Path(home) / "app" / "venv" / "Scripts" / "python.exe"
    return str(python) if python.exists() else sys.executable


def remove_environment(home: Path, key: str) -> bool:
    """Take the environment of the part away; True when nothing is left."""
    app = Path(home) / "app"
    if key == "roformer":
        for folder in (app / "venv_separator",
                       app / "models" / "audio_separator"):
            shutil.rmtree(folder, ignore_errors=True)
        return not (app / "venv_separator").exists() and \
            not (app / "models" / "audio_separator").exists()
    try:
        result = proc.run([_app_python(home), "-m", "pip", "uninstall", "-y",
                           OCR_PACKAGE], check=False, timeout=600)
    except Exception as exc:                            # noqa: BLE001
        logger.warning(t("log_helper_option_failed"), key, exc)
        return False
    return result.returncode == 0


def set_on(home: Path, key: str, on: bool) -> str:
    """Switch a part on or off; returns the text for the window."""
    home = Path(home)
    marker = home / MARKERS[key]
    flag = home / REINSTALL_FLAG
    try:
        if on:
            marker.unlink(missing_ok=True)
            flag.write_text("1", encoding="utf-8")
            return t("helper_option_on").format(part=t(f"helper_part_{key}"))
        marker.write_text("1\n", encoding="utf-8")
    except OSError as exc:
        logger.warning(t("log_helper_option_failed"), key, exc)
        return t("helper_option_failed").format(
            part=t(f"helper_part_{key}"), problem=str(exc)[:200])
    if not remove_environment(home, key):
        # Something is still in use: the installer finishes it.
        try:
            flag.write_text("1", encoding="utf-8")
        except OSError:
            pass
        return t("helper_option_off_later").format(
            part=t(f"helper_part_{key}"))
    return t("helper_option_off").format(part=t(f"helper_part_{key}"))
