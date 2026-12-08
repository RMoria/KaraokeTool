"""Keep the computer awake while the helper runs (v1.0.114).

The owner (4 November) handed his ``KeepAwake.ps1``: Windows' own
``SetThreadExecutionState`` with ``ES_CONTINUOUS | ES_SYSTEM_REQUIRED``,
no power settings changed and no administrator needed. The helper window
has a tick for it; the choice is kept as ``keep_awake.flag`` in the
helper's folder. The request belongs to the thread that made it (the
window's) and ends with the helper; switched off it is taken back at once.
The screen may still go dark - only the sleep of the computer is held
off.

v1.0.117 (the owner: EDE fell asleep during an update - the window is
closed then, and the installation took long): an update started with the
tick on is kept awake by a small PowerShell of its own (not the helper's
Python, which the installation may replace) while the installation's
lock is there, and two minutes after - the new window takes over.
"""
from __future__ import annotations

import sys
from pathlib import Path

FLAG = "keep_awake.flag"
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def wanted(home: Path) -> bool:
    return (Path(home) / FLAG).exists()


def remember(home: Path, on: bool) -> None:
    path = Path(home) / FLAG
    try:
        if on:
            path.write_text("1", encoding="utf-8")
        else:
            path.unlink(missing_ok=True)
    except OSError:
        pass


def apply(on: bool, call=None) -> bool:
    """Ask Windows to stay awake (or no longer); True when it took it."""
    if call is None:
        if not sys.platform.startswith("win"):
            return False
        import ctypes

        call = ctypes.windll.kernel32.SetThreadExecutionState
    flags = ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0)
    try:
        return call(flags) != 0
    except Exception:  # noqa: BLE001 - a help, never the helper
        return False


#: The longest an update is kept awake (minutes). v1.0.167: four hours.
UPDATE_MAX_MIN = 240
LOCK = "installing.lock"
#: v1.0.167 (the owner: helpers with "no sleep" still fell asleep during an
#: update - the PowerShell given on the command line did not survive the
#: quoting): a script of its own, copied out of the program first (the
#: installation replaces the program).
SCRIPT = "keep_awake.ps1"
RUN_COPY = "keep_awake_update.ps1"


def update_command(home: Path, script: Path | None = None) -> list[str]:
    """PowerShell that keeps the computer awake while the installation in
    ``home`` runs (its lock), at most :data:`UPDATE_MAX_MIN` minutes."""
    script = script or Path(home) / RUN_COPY
    return ["powershell", "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
            "-File", str(script), "-Lock", str(Path(home) / LOCK),
            "-Minutes", str(UPDATE_MAX_MIN)]


def hold_during_update(home: Path, start=None) -> bool:
    """Keep the computer awake through an update. v1.0.234 (the owner, 7
    December: "Ede-I valt uit bij updaten van de helper wegens
    slaapstand"): always, also with the tick off - an update half done
    leaves a helper that does not start."""
    if start is None:
        if not sys.platform.startswith("win"):
            return False
        import subprocess

        from . import proc

        def start(command):
            # not through proc.start: a stop of the helper may not end it
            return subprocess.Popen(command, **proc.no_window_kwargs())
    try:
        import shutil

        shutil.copyfile(Path(__file__).resolve().parents[1] / "helper" /
                        SCRIPT, Path(home) / RUN_COPY)
        start(update_command(home))
        return True
    except OSError:
        return False
