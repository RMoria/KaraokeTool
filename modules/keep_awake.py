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
Python, which the installation may replace). v1.0.256: a process apart
that holds on until the new helper says it took over.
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
#: v1.0.167: a script of its own, copied out of the program first (the
#: installation replaces the program).
SCRIPT = "keep_awake.ps1"
RUN_COPY = "keep_awake_update.ps1"
#: v1.0.256 (the owner, 9 December: the EDE laptops fell asleep during an
#: update again; a process apart, ended when the new helper takes over,
#: only with the tick on): the keeper waits for this signal (as the
#: owner's KeepAwake.ps1 waits for its own), given by the new helper once
#: it holds the computer awake itself.
SIGNAL = "KaraokeToolHelperAwake"
#: Windows: a process of its own, not ended with the helper.
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_BREAKAWAY_FROM_JOB = 0x01000000


def update_command(home: Path, script: Path | None = None) -> list[str]:
    """PowerShell that keeps the computer awake until the new helper gives
    :data:`SIGNAL`, at most :data:`UPDATE_MAX_MIN` minutes."""
    script = script or Path(home) / RUN_COPY
    return ["powershell", "-NoProfile", "-NonInteractive",
            "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden",
            "-File", str(script), "-Signal", SIGNAL,
            "-Minutes", str(UPDATE_MAX_MIN)]


def _start_apart(command: list[str]):
    """The keeper as a process of its own: the helper stops for the
    update, the keeper goes on (outside the helper's job when Windows
    allows it)."""
    import subprocess

    from . import proc

    apart = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    try:
        return subprocess.Popen(command, **_flags(
            proc.no_window_kwargs(), apart | CREATE_BREAKAWAY_FROM_JOB))
    except OSError:
        return subprocess.Popen(command, **_flags(
            proc.no_window_kwargs(), apart))


def _flags(kwargs: dict, extra: int) -> dict:
    return dict(kwargs, creationflags=kwargs.get("creationflags", 0) | extra)


def hold_during_update(home: Path, start=None) -> bool:
    """Keep the computer awake through an update when the tick says so
    (v1.0.256: no longer always - the owner: "Alleen als het vinkje zo
    staat"; "laat de helper een apart proces starten om de laptop wakker
    te houden ... Dat proces kan worden afgesloten als de nieuwe versie
    helper het weer overneemt"), in a process of its own that the new helper ends
    (:func:`taken_over`)."""
    if not wanted(home):
        return False
    if start is None:
        if not sys.platform.startswith("win"):
            return False
        start = _start_apart
    try:
        import shutil

        shutil.copyfile(Path(__file__).resolve().parents[1] / "helper" /
                        SCRIPT, Path(home) / RUN_COPY)
        start(update_command(home))
        return True
    except OSError:
        return False


def taken_over(signal=None) -> bool:
    """v1.0.256: the new helper holds the computer awake itself (or the
    tick is off): a keeper of the update may stop. True when one heard
    it."""
    if signal is None:
        if not sys.platform.startswith("win"):
            return False
        import ctypes

        kernel = ctypes.windll.kernel32

        def signal(name: str) -> bool:
            handle = kernel.OpenEventW(0x0002, False, name)
            if not handle:
                return False                # no keeper waiting
            try:
                return bool(kernel.SetEvent(handle))
            finally:
                kernel.CloseHandle(handle)
    try:
        return bool(signal(SIGNAL))
    except Exception:  # noqa: BLE001 - a help, never the helper
        return False
