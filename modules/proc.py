"""Utilities to start external processes without a window, and to kill
them when the user aborts.

On Windows every console program started via :mod:`subprocess` opens
its own cmd window when the GUI runs windowless (``pythonw.exe``).
Those windows flash distractingly on screen during, among others,
"Detect words" (ffmpeg/ffprobe) and the vocal separation (Demucs).

**Standing policy:** every new ``subprocess`` call in this project runs
through :func:`run` (or at least passes the kwargs of
:func:`no_window_kwargs`), so that a window never flashes up. On other
operating systems nothing changes. A test guards this.

A second reason for that one door (B356): a subprocess does not listen
to the Stop button. ``subprocess.run`` waits until the program is done,
so an abort during a Demucs separation still took the full three
minutes. Everything that runs through :func:`run` is registered, and
:func:`terminate_all` really does kill it.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any, Sequence

logger = logging.getLogger(__name__)

#: Everything that is running right now, so that it can be killed on an
#: abort (B356). A set and not one process: two projects can be busy at
#: the same time (the test panel runs two at a time).
_RUNNING: set = set()
_RUNNING_LOCK = threading.Lock()
#: How often :func:`terminate_all` was called: work that does not run as
#: a process of its own (a round a helper does, v1.0.20) looks at this to
#: see that Stop was pressed.
_STOPS = 0

#: ``CREATE_NO_WINDOW`` (0x08000000). On non-Windows the flag is absent.
_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def is_windows() -> bool:
    """Is this running on Windows?"""
    return sys.platform.startswith("win")


def no_window_kwargs() -> dict[str, Any]:
    """Kwargs for :mod:`subprocess` that hide the window on Windows.

    Combines ``creationflags=CREATE_NO_WINDOW`` with a hidden
    ``STARTUPINFO`` (doubled up; some programs ignore the one or the
    other). On other platforms an empty dict, so that the call remains
    unchanged there.
    """
    if not is_windows():
        return {}
    startupinfo = subprocess.STARTUPINFO()  # type: ignore[attr-defined]
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW  # type: ignore[attr-defined]
    startupinfo.wShowWindow = subprocess.SW_HIDE  # type: ignore[attr-defined]
    return {"creationflags": _CREATE_NO_WINDOW, "startupinfo": startupinfo}


def windowless_python() -> str:
    """Path to a windowless Python interpreter (for subprocesses).

    On Windows a subprocess that itself creates processes again (such
    as Demucs via ``torch``/multiprocessing) starts new windows when
    the interpreter is ``python.exe``. By using ``pythonw.exe`` those
    child processes inherit a windowless interpreter. If
    ``pythonw.exe`` does not exist, this falls back to
    ``sys.executable``.
    """
    executable = sys.executable
    if is_windows() and executable:
        candidate = Path(executable)
        if candidate.name.lower() == "python.exe":
            pythonw = candidate.with_name("pythonw.exe")
            if pythonw.exists():
                return str(pythonw)
    return executable


def hidden_console_python() -> str:
    """v1.0.28 (B658): ``python.exe`` also when this process runs under
    ``pythonw.exe`` - for a child that starts programs of its own.

    A child started with ``CREATE_NO_WINDOW`` gets a console without a
    window, and every console program IT starts (ffmpeg under Demucs or
    the Roformer library, torch's worker processes) shares that hidden
    console. Under ``pythonw.exe`` the child has no console at all, and
    each of those grandchildren opens a window of its own: the flash the
    owner saw whenever a helper began a round.
    """
    executable = sys.executable
    if is_windows() and executable:
        candidate = Path(executable)
        if candidate.name.lower() == "pythonw.exe":
            console = candidate.with_name("python.exe")
            if console.exists():
                return str(console)
    return executable


def child_env(env: dict | None = None) -> dict:
    """v1.0.28 (B657): what a child gets on top of its environment: its
    output as UTF-8 (a cp1252 decode of tqdm's bars crashed a helper)
    and no progress bars (nobody sees them; they only fill the pipe)."""
    out = dict(os.environ if env is None else env)
    out.setdefault("PYTHONIOENCODING", "utf-8")
    out.setdefault("TQDM_DISABLE", "1")
    return out


def run(command: Sequence[str], *, timeout: float | None = None,
        check: bool = True, capture: bool = True,
        text: bool = True, env: dict | None = None,
        cwd: str | None = None) -> subprocess.CompletedProcess:
    """Run an external program, windowless and killable (B356).

    The one door for every external program in this project. Registers
    the process while it runs, so that :func:`terminate_all` can really
    stop it - ``subprocess.run`` on its own waits until the program is
    finished, however hard the user presses Stop.
    """
    # v1.0.28 (B657): read as UTF-8, and a byte that is not is replaced
    # - never a crash on what a program prints.
    extra = {"encoding": "utf-8", "errors": "replace"} if text else {}
    process = subprocess.Popen(
        list(command),
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
        text=text, env=child_env(env), cwd=cwd, **extra,
        **no_window_kwargs())
    with _RUNNING_LOCK:
        _RUNNING.add(process)
    try:
        out, err = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        out, err = process.communicate()
        raise
    finally:
        with _RUNNING_LOCK:
            _RUNNING.discard(process)
    result = subprocess.CompletedProcess(list(command), process.returncode,
                                         out, err)
    if check and process.returncode != 0:
        raise subprocess.CalledProcessError(process.returncode, list(command),
                                            out, err)
    return result


def register(process) -> None:
    """Note a process that was started elsewhere (B356).

    For the one case that cannot go through :func:`run`: the video
    render pipes frames into ffmpeg's stdin and therefore keeps the
    process itself. Registering it means Stop can still kill it.
    """
    with _RUNNING_LOCK:
        _RUNNING.add(process)


def unregister(process) -> None:
    """Counterpart of :func:`register`."""
    with _RUNNING_LOCK:
        _RUNNING.discard(process)



def kill_tree(process) -> None:
    """v1.0.32: a process and everything it started (a round of a test
    starts ffmpeg, Demucs ...). ``process.kill()`` only ends the first."""
    try:
        if is_windows():
            subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                           capture_output=True, timeout=30,
                           **no_window_kwargs())
        else:
            process.kill()
    except (OSError, subprocess.SubprocessError):
        try:
            process.kill()
        except OSError:
            pass


class _Tree:
    """What :func:`terminate_all` kills for a process of :func:`start`."""

    def __init__(self, process) -> None:
        self.process = process

    def kill(self) -> None:
        kill_tree(self.process)


_TREES: dict = {}


def start(command: Sequence[str], *, cwd: str | None = None,
          env: dict | None = None):
    """v1.0.32: start a program whose lines are read while it runs (a
    round of a test, in a process of its own): windowless, its error
    output in its output, registered so that Stop ends it and what it
    started."""
    process = subprocess.Popen(
        list(command), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, encoding="utf-8", errors="replace",
        env=child_env(env), cwd=cwd, **no_window_kwargs())
    tree = _Tree(process)
    with _RUNNING_LOCK:
        _RUNNING.add(tree)
        _TREES[process.pid] = tree
    return process


def launch_detached(command: Sequence[str], *, cwd: str | None = None):
    """v1.0.57 (B775): start a program that outlives this one (the
    program itself, anew, after an update): windowless, in a process
    group of its own and not registered, so that neither Stop nor this
    program's end takes it along."""
    kwargs = dict(no_window_kwargs())
    if is_windows():
        kwargs["creationflags"] = kwargs.get("creationflags", 0) | getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        kwargs["start_new_session"] = True
    return subprocess.Popen(
        list(command), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, env=child_env(None), cwd=cwd,
        close_fds=True, **kwargs)


def finished(process) -> None:
    """Counterpart of :func:`start`."""
    with _RUNNING_LOCK:
        _RUNNING.discard(_TREES.pop(process.pid, None))


def terminate_all() -> int:
    """Kill everything that is running right now (B356).

    Used by the Stop button when a polite abort takes too long: a
    running Demucs or ffmpeg does not look at the cancel event and
    would otherwise simply finish. Returns how many processes were
    killed.
    """
    global _STOPS
    with _RUNNING_LOCK:
        processes = list(_RUNNING)
        _STOPS += 1
    for process in processes:
        try:
            process.kill()
        except OSError:          # already gone between looking and killing
            continue
    if processes:
        logger.info(t_or_plain("log_processes_killed"), len(processes))
    return len(processes)


def stops() -> int:
    return _STOPS


def stopped_since(count: int):
    """A ``cancelled()`` for work that started when :func:`stops` was
    ``count``."""
    return lambda: _STOPS != count


def t_or_plain(key: str) -> str:
    """Translation if available; this module must stay importable on its
    own (the translation table imports nothing from here, but a circular
    import in the future would be nasty)."""
    try:
        from .translations import t
        return t(key)
    except Exception:  # noqa: BLE001 - logging may never be the cause
        return "%d process(es) stopped"


# ---------------------------------------------------------------------------
# v1.0.59 (B780): how much a process and everything it started computed
# ---------------------------------------------------------------------------

def tree_cpu_seconds(pid: int) -> float | None:
    """The processor time (user + kernel, seconds) the process ``pid``
    and all its descendants used so far; ``None`` when it cannot be
    told. Standard library only: ``/proc`` on Linux, the Windows API
    through ctypes on Windows."""
    try:
        if is_windows():
            return _tree_cpu_windows(int(pid))
        return _tree_cpu_proc(int(pid))
    except Exception:  # noqa: BLE001 - a measure, never a failure
        return None


def _tree_cpu_proc(pid: int) -> float | None:
    root = Path("/proc")
    if not (root / str(pid)).exists():
        return None
    parents: dict[int, int] = {}
    times: dict[int, float] = {}
    tick = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
    for entry in root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "stat").read_text()
        except OSError:
            continue
        rest = raw[raw.rfind(")") + 2:].split()
        # fields after the name: state ppid ... utime(12) stime(13)
        parents[int(entry.name)] = int(rest[1])
        times[int(entry.name)] = (int(rest[11]) + int(rest[12])) / tick
    return _sum_tree(pid, parents, times)


def _sum_tree(pid: int, parents: dict[int, int],
              times: dict[int, float]) -> float | None:
    if pid not in times:
        return None
    children: dict[int, list[int]] = {}
    for child, parent in parents.items():
        children.setdefault(parent, []).append(child)
    total, todo, seen = 0.0, [pid], set()
    while todo:
        current = todo.pop()
        if current in seen:
            continue
        seen.add(current)
        total += times.get(current, 0.0)
        todo.extend(children.get(current, ()))
    return total


def _tree_cpu_windows(pid: int) -> float | None:
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD),
                    ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p),
                    ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_char * 260)]

    snap = kernel.CreateToolhelp32Snapshot(0x2, 0)       # TH32CS_SNAPPROCESS
    if snap in (0, -1, ctypes.c_void_p(-1).value):
        return None
    parents: dict[int, int] = {}
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        more = kernel.Process32First(snap, ctypes.byref(entry))
        while more:
            parents[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            more = kernel.Process32Next(snap, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snap)
    wanted, todo = set(), [pid]
    children: dict[int, list[int]] = {}
    for child, parent in parents.items():
        if child != parent:
            children.setdefault(parent, []).append(child)
    while todo:
        current = todo.pop()
        if current in wanted:
            continue
        wanted.add(current)
        todo.extend(children.get(current, ()))
    if pid not in parents:
        return None
    times: dict[int, float] = {}
    for current in wanted:
        handle = kernel.OpenProcess(0x1000, False, current)  # QUERY_LIMITED
        if not handle:
            continue
        try:
            made, ended = wintypes.FILETIME(), wintypes.FILETIME()
            user, own = wintypes.FILETIME(), wintypes.FILETIME()
            if kernel.GetProcessTimes(handle, ctypes.byref(made),
                                      ctypes.byref(ended), ctypes.byref(own),
                                      ctypes.byref(user)):
                ticks = ((own.dwHighDateTime << 32) | own.dwLowDateTime) + \
                    ((user.dwHighDateTime << 32) | user.dwLowDateTime)
                times[current] = ticks / 1e7
        finally:
            kernel.CloseHandle(handle)
    return sum(times.values()) if times else None


def system_cpu_times() -> tuple[float, float] | None:
    """v1.0.59 (B780): ``(busy, total)`` processor seconds of the whole
    computer since it started (all cores); the share of two readings
    apart is how busy it was in between. ``None`` when unknown."""
    try:
        if is_windows():
            import ctypes
            from ctypes import wintypes

            idle, kernel, user = (wintypes.FILETIME(), wintypes.FILETIME(),
                                  wintypes.FILETIME())
            if not ctypes.windll.kernel32.GetSystemTimes(  # type: ignore[attr-defined]
                    ctypes.byref(idle), ctypes.byref(kernel),
                    ctypes.byref(user)):
                return None

            def seconds(value) -> float:
                return ((value.dwHighDateTime << 32)
                        | value.dwLowDateTime) / 1e7

            total = seconds(kernel) + seconds(user)   # kernel holds idle
            return total - seconds(idle), total
        with open("/proc/stat", encoding="ascii") as handle:
            fields = [float(x) for x in handle.readline().split()[1:]]
        tick = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100
        total = sum(fields[:8]) / tick
        idle = (fields[3] + (fields[4] if len(fields) > 4 else 0.0)) / tick
        return total - idle, total
    except Exception:  # noqa: BLE001 - a measure, never a failure
        return None


def _memory_status():
    import ctypes

    class Status(ctypes.Structure):
        _fields_ = [("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]

    status = Status()
    status.dwLength = ctypes.sizeof(Status)
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(  # type: ignore[attr-defined]
            ctypes.byref(status)):
        return None
    return status


def total_ram_gb() -> float | None:
    """v1.0.59 (B781): the computer's physical memory in GB, ``None``
    when unknown."""
    try:
        if is_windows():
            status = _memory_status()
            return None if status is None else \
                status.ullTotalPhys / 1024 ** 3
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") \
            / 1024 ** 3
    except Exception:  # noqa: BLE001 - a measure, never a failure
        return None


def free_ram_mb() -> float | None:
    """v1.0.332: the physical memory free now (MB), ``None`` when
    unknown."""
    try:
        if is_windows():
            status = _memory_status()
            return None if status is None else \
                status.ullAvailPhys / 1024 ** 2
        for line in Path("/proc/meminfo").read_text().splitlines():
            if line.startswith("MemAvailable:"):
                return float(line.split()[1]) / 1024
    except Exception:  # noqa: BLE001 - a measure, never a failure
        pass
    return None


def asked_ram() -> float | None:
    """v1.0.336: how many times the physical memory all programs together
    asked for (1.0: all of it; what is over stands on the disk), ``None``
    when unknown."""
    try:
        status = _memory_status() if is_windows() else None
        if status is None or not status.ullTotalPhys:
            return None
        return (status.ullTotalPageFile - status.ullAvailPageFile) / \
            status.ullTotalPhys
    except Exception:  # noqa: BLE001 - a measure, never a failure
        return None


#: B781: a computer with at least this much memory can hold a whole song
#: round (Demucs, Whisper, WhisperX and MMS); the 8 GB computers crashed
#: at the end of such rounds (access violation) and hung on them.
BIG_RAM_GB = 11.0
#: B781: the capability that says so, asked by the song rounds.
BIG_RAM = "ram12"


def big_ram() -> bool:
    found = total_ram_gb()
    return found is None or found >= BIG_RAM_GB


def tree_rss_mb(pid: int) -> float | None:
    """v1.0.60 (B789): the memory (resident, MB) the process ``pid`` and
    all its descendants hold now; ``None`` when it cannot be told."""
    try:
        if is_windows():
            return _tree_rss_windows(int(pid))
        return _tree_rss_proc(int(pid))
    except Exception:  # noqa: BLE001 - a measure, never a failure
        return None


def _tree_rss_proc(pid: int) -> float | None:
    root = Path("/proc")
    parents: dict[int, int] = {}
    sizes: dict[int, float] = {}
    page = os.sysconf("SC_PAGE_SIZE") if hasattr(os, "sysconf") else 4096
    for entry in root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            raw = (entry / "stat").read_text()
            rest = raw[raw.rfind(")") + 2:].split()
            parents[int(entry.name)] = int(rest[1])
            sizes[int(entry.name)] = int(rest[21]) * page / 1024 ** 2
        except (OSError, IndexError, ValueError):
            continue
    return _sum_tree(pid, parents, sizes)


def _tree_rss_windows(pid: int) -> float | None:
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)  # type: ignore[attr-defined]
    psapi = ctypes.WinDLL("psapi", use_last_error=True)  # type: ignore[attr-defined]

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD),
                    ("cntUsage", wintypes.DWORD),
                    ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_void_p),
                    ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD),
                    ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_char * 260)]

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD),
                    ("PageFaultCount", wintypes.DWORD),
                    ("PeakWorkingSetSize", ctypes.c_size_t),
                    ("WorkingSetSize", ctypes.c_size_t),
                    ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                    ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                    ("PagefileUsage", ctypes.c_size_t),
                    ("PeakPagefileUsage", ctypes.c_size_t)]

    snap = kernel.CreateToolhelp32Snapshot(0x2, 0)
    if snap in (0, -1, ctypes.c_void_p(-1).value):
        return None
    parents: dict[int, int] = {}
    try:
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        more = kernel.Process32First(snap, ctypes.byref(entry))
        while more:
            parents[int(entry.th32ProcessID)] = int(entry.th32ParentProcessID)
            more = kernel.Process32Next(snap, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snap)
    if pid not in parents:
        return None
    children: dict[int, list[int]] = {}
    for child, parent in parents.items():
        if child != parent:
            children.setdefault(parent, []).append(child)
    total, todo, seen = 0.0, [pid], set()
    while todo:
        current = todo.pop()
        if current in seen:
            continue
        seen.add(current)
        todo.extend(children.get(current, ()))
        handle = kernel.OpenProcess(0x1000 | 0x0010, False, current)
        if not handle:
            continue
        try:
            counters = Counters()
            counters.cb = ctypes.sizeof(Counters)
            if psapi.GetProcessMemoryInfo(handle, ctypes.byref(counters),
                                          counters.cb):
                total += counters.WorkingSetSize / 1024 ** 2
        finally:
            kernel.CloseHandle(handle)
    return total


#: v1.0.60 (B789): the memory sizes a computer is told by (GB).
RAM_STEPS = (4, 6, 8, 10, 12, 16, 24, 32, 48, 64)
#: Kept free for the system beside a round (GB).
RAM_HEADROOM_GB = 2.5


def ram_capabilities(total_gb: float | None = None) -> set[str]:
    """B789: ``ram<N>`` for every size this computer has (``ram8`` on a
    computer of 8 GB, which Windows reports as 7.9); unknown: all."""
    total = total_ram_gb() if total_gb is None else total_gb
    if total is None:
        return {f"ram{n}" for n in RAM_STEPS}
    return {f"ram{n}" for n in RAM_STEPS if n <= total + 0.5}


#: v1.0.301 (the owner, 19 December: on MiniPC3 many C.19 rounds failed
#: - Demucs on a whole song does not fit 8 GB beside the system): a round
#: that separates a whole song asks this much at least.
SEPARATION_LEAST_GB = 10


def at_least(need: str, gb: int = SEPARATION_LEAST_GB) -> str:
    """``need`` (``ram<n>``) raised to ``ram<gb>`` when it is less."""
    try:
        have = int(str(need)[3:])
    except ValueError:
        return f"ram{gb}"
    return need if have >= gb else f"ram{gb}"


def ram_need(peak_mb: float | None) -> str:
    """B789: the capability a round needs whose rounds held ``peak_mb``
    at most (with :data:`RAM_HEADROOM_GB` for the system); without a
    measurement the old rule, ``ram12``."""
    if not peak_mb:
        return BIG_RAM
    need = peak_mb / 1024 + RAM_HEADROOM_GB
    for n in RAM_STEPS:
        if n >= need:
            return f"ram{n}"
    return f"ram{RAM_STEPS[-1]}"
