"""v1.0.295: packages for a trial, beside the program.

The owner, 17 December: "Maak tests voor alle nieuwe dingen" - the models
and versions of the update check (``beheer\\modellen_en_programmas.md``).
Several need packages the program does not carry (Transformers, onnx-asr,
a newer PyTorch). They go in a folder of their own under
``%LOCALAPPDATA%`` (like murmel-flash, E.10), installed with
``pip --target``, and run in a process of their own with that folder
first on the path: the program's own packages are never touched.

``keep`` names packages that are never put in the folder (the program's
PyTorch and numpy, unless a trial is about another PyTorch).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from pathlib import Path
from typing import Sequence

#: Never installed beside the program unless a trial asks for them.
KEEP = frozenset({"torch", "torchaudio", "torchvision", "numpy"})


def root_of(name: str) -> Path:
    """Where the part ``name`` is installed. v1.0.317 (the owner, 24
    December: four folders of the program in a helper's AppData\\Local,
    one is enough): on a helper inside its own folder (``parts``); a part
    installed before beside it is moved in once (when it is in use it
    stays where it is until the next time)."""
    base = Path(os.environ.get("LOCALAPPDATA") or str(Path.home()))
    old = base / name
    from . import secret_box

    home = secret_box.helper_home()
    if not home:
        return old
    new = Path(home) / PARTS / name
    if new.exists():
        return new
    if not old.exists():
        return new
    try:
        new.parent.mkdir(parents=True, exist_ok=True)
        os.replace(old, new)
        return new
    except OSError:
        return old


#: v1.0.317: the folder of the parts inside a helper's own folder.
PARTS = "parts"


def name_of(spec: str) -> str:
    return re.split(r"[\s<>=!~\[(;]", spec, maxsplit=1)[0].strip()


def requirements_of(deps: Path, package: str) -> list[str]:
    """What ``package`` asks for (no extras), from its metadata."""
    stem = package.replace("-", "_").lower()
    out = []
    for meta in Path(deps).glob("*.dist-info/METADATA"):
        if not meta.parent.name.lower().startswith(stem + "-"):
            continue
        for line in meta.read_text(encoding="utf-8",
                                   errors="replace").splitlines():
            if not line.startswith("Requires-Dist:") or "extra ==" in line:
                continue
            spec = line.split(":", 1)[1].split(";")[0].strip()
            if spec:
                out.append(spec)
    return out


def ensure(name: str, packages: Sequence[str], *, keep=KEEP,
           index_url: str = "", with_deps: Sequence[str] = ()) -> dict:
    """The folder ``name`` with ``packages`` (each without its own
    dependencies, those then added except ``keep``) and ``with_deps``
    (with theirs): ``{"deps", "size_mb", "seconds"}``. Once: a marker
    says it is complete."""
    root = root_of(name)
    root.mkdir(parents=True, exist_ok=True)
    with _alone(root / "installing.lock"):
        return _ensure(root, packages, keep, index_url, with_deps)


class _alone:
    """One install at a time on a computer (two lanes may start a round
    of the same trial); a lock older than two hours was left behind."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def __enter__(self):
        for _ in range(7200):
            try:
                os.close(os.open(self.path, os.O_CREAT | os.O_EXCL))
                return self
            except FileExistsError:
                try:
                    if time.time() - self.path.stat().st_mtime > 7200:
                        self.path.unlink()
                        continue
                except OSError:
                    pass
                time.sleep(1)
        return self

    def __exit__(self, *exc) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass


def _ensure(root: Path, packages, keep, index_url, with_deps) -> dict:
    from . import proc
    from .aligners import folder_size_mb

    deps, marker = root / "deps", root / "installed.json"
    wanted = sorted(list(packages) + list(with_deps))
    try:
        found = json.loads(marker.read_text(encoding="utf-8"))
        if found.get("wanted") == wanted:
            # v1.0.318 (24 December: after the move into the helper's
            # folder the marker still named the old place - "No module
            # named 'murmel_flash'"): where it is now
            return dict(found, deps=str(deps))
    except (OSError, ValueError, AttributeError):
        pass
    from . import disk

    disk.check(root, 2.0, root.name)
    began = time.monotonic()
    shutil.rmtree(deps, ignore_errors=True)
    deps.mkdir(parents=True, exist_ok=True)
    pip = [sys.executable, "-m", "pip", "install", "--quiet",
           "--disable-pip-version-check", "--target", str(deps)]
    if index_url:
        pip += ["--extra-index-url", index_url]
    if packages:
        _pip(pip + ["--no-deps"] + list(packages))
    extra: list[str] = list(with_deps)
    for package in packages:
        for spec in requirements_of(deps, name_of(package)):
            if name_of(spec).lower() not in keep and spec not in extra:
                extra.append(spec)
    if extra:
        _pip(pip + extra)
    # what may have come along anyway goes: the program's own decide
    for path in deps.iterdir():
        base = path.name.split("-")[0].lower()
        if base in keep and not any(name_of(p).lower() == base
                                    for p in list(packages) + list(with_deps)):
            shutil.rmtree(path, ignore_errors=True)
    found = {"deps": str(deps), "size_mb": folder_size_mb(root),
             "seconds": round(time.monotonic() - began, 1), "wanted": wanted}
    marker.write_text(json.dumps(found), encoding="utf-8")
    return found


def _pip(command: list[str]) -> None:
    """pip; v1.0.298 (E.28 said only "CalledProcessError"): what pip said
    last is the error."""
    import subprocess

    from . import proc

    try:
        proc.run(command, timeout=3600)
    except subprocess.CalledProcessError as exc:
        said = [line for line in str(exc.stderr or exc.stdout or "")
                .splitlines() if line.strip()]
        from .translations import t

        raise RuntimeError(t("err_side_pip").format(why=(
            " | ".join(said[-3:]) or str(exc.returncode))[:300])) from exc


#: The measuring part every runner starts with: the folder first on the
#: path, and the peak memory of the process.
PREAMBLE = r'''
import json, os, sys, time

def peak_mb():
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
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
            counters = Counters()
            counters.cb = ctypes.sizeof(counters)
            process = ctypes.windll.kernel32.GetCurrentProcess()
            ctypes.windll.psapi.GetProcessMemoryInfo(
                ctypes.c_void_p(process), ctypes.byref(counters), counters.cb)
            return round(counters.PeakWorkingSetSize / 2 ** 20)
        import resource
        return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
    except Exception:
        return None

if sys.argv[1] != "-":
    sys.path.insert(0, sys.argv[1])
'''


def write_runner(name: str, body: str) -> Path:
    """The runner ``body`` (after :data:`PREAMBLE`) in the folder ``name``;
    its first argument is the folder of packages (``-``: the program's)."""
    root = root_of(name)
    root.mkdir(parents=True, exist_ok=True)
    path = root / "kt_runner.py"
    text = PREAMBLE + body
    if not path.exists() or path.read_text(encoding="utf-8") != text:
        path.write_text(text, encoding="utf-8")
    return path


def run_runner(name: str, body: str, deps: str, args: Sequence[str],
               out: Path, timeout: float, env: dict | None = None) -> dict:
    """The runner in a process of its own: what it wrote to ``out``, or
    ``{"failed": the last line it said}``."""
    from . import proc

    result = proc.run([sys.executable, str(write_runner(name, body)), deps]
                      + [str(a) for a in args] + [str(out)],
                      timeout=timeout, check=False,
                      **({"env": env} if env is not None else {}))
    if result.returncode != 0 or not Path(out).exists():
        tail = (result.stderr or result.stdout or "").strip().splitlines()
        # v1.0.321 (24 December: mixed-nl "failed" with a mere warning of
        # transformers): a runner that died without its own word says how
        said = tail[-1] if tail else ""
        if not re.match(r"[\w.]*(Error|Exception|Exit|Interrupt|Fail)\w*\b",
                        said):
            said = f"exit {result.returncode}: {said}".rstrip(": ")
        return {"failed": said[:200]}
    return json.loads(Path(out).read_text(encoding="utf-8"))
