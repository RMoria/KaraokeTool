"""The program's own update, after it closed itself (v1.0.69).

Started by the program (:mod:`modules.self_update`) when an installation
was made ready and its own round was done; the program closes right
after. This script waits until it is gone, checks the zip(s), puts the
files in place, and starts the program again - which goes on with the
tests that ran. Only the standard library: the program's own files are
being replaced under it.

Usage (by the program):
    python tools/self_update.py --root <program folder> --pid <pid>
        --zip <program zip> [--private <private zip>]... --version <new>
        [--sha <sha256 of zip>] [--private-sha <sha256>]...

v1.0.84: ``--private`` may come more than once (a zip per private part),
each with its ``--private-sha`` in the same order.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Loaded now, before any file is replaced: the texts stay in memory.
from modules import proc  # noqa: E402
from modules.translations import set_language, t  # noqa: E402

#: Never touched: the user's data, the environment, what the program
#: keeps (the same rules as every installation so far).
SKIP = {"config", "cache", "venv", "venv_separator", "kt_data", "kt_work",
        "logs", "input", "output", "models", "bin", "_to_delete",
        "__pycache__"}
PREFIX = "KaraokeTool/"


def log(root: Path, text: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {text}"
    try:
        (root / "logs").mkdir(parents=True, exist_ok=True)
        with open(root / "logs" / "self_update.log", "a",
                  encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass


def wait_gone(pid: int, timeout_s: float = 180.0) -> bool:
    """Wait until the process ``pid`` has ended."""
    end = time.monotonic() + timeout_s
    if sys.platform.startswith("win"):
        import ctypes

        kernel = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel.OpenProcess(0x00100000, False, int(pid))  # SYNCHRONIZE
        if not handle:
            return True
        try:
            left = max(0, int((end - time.monotonic()) * 1000))
            return kernel.WaitForSingleObject(handle, left) == 0
        finally:
            kernel.CloseHandle(handle)
    while time.monotonic() < end:
        try:
            os.kill(int(pid), 0)
        except OSError:
            return True
        time.sleep(1.0)
    return False


def end_process(pid: int) -> bool:
    """End the process ``pid`` (Windows: TerminateProcess)."""
    if sys.platform.startswith("win"):
        import ctypes

        kernel = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel.OpenProcess(0x0001, False, int(pid))  # TERMINATE
        if not handle:
            return True
        try:
            return bool(kernel.TerminateProcess(handle, 1))
        finally:
            kernel.CloseHandle(handle)
    try:
        import signal

        os.kill(int(pid), signal.SIGTERM)
        return True
    except OSError:
        return True


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def check(path: Path, wanted: str = "") -> str | None:
    """Why the zip cannot be used, or ``None``."""
    if not path.is_file():
        return t("self_update_missing").format(path=path)
    if wanted and sha256(path) != wanted.lower():
        return t("self_update_sha").format(name=path.name)
    try:
        with zipfile.ZipFile(path) as archive:
            bad = archive.testzip()
    except zipfile.BadZipFile as exc:
        return t("self_update_not_zip").format(name=path.name, error=exc)
    if bad is not None:
        return t("self_update_damaged").format(name=bad)
    return None


def install(root: Path, archive_path: Path, backup: Path) -> tuple[int, int]:
    """Put the files of the zip in place; what was there goes to
    ``backup`` first. ``(written, same)``."""
    written = same = 0
    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            name = info.filename
            if name.endswith("/") or not name.startswith(PREFIX):
                continue
            relative = name[len(PREFIX):]
            if any(part in SKIP for part in relative.split("/")):
                continue
            target = root.joinpath(*relative.split("/"))
            data = archive.read(info)
            if target.exists():
                if target.read_bytes() == data:
                    same += 1
                    continue
                keep = backup.joinpath(*relative.split("/"))
                keep.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, keep)
            else:
                marker = backup / ".new_files.txt"
                marker.parent.mkdir(parents=True, exist_ok=True)
                with open(marker, "a", encoding="utf-8") as handle:
                    handle.write(relative + "\n")
            target.parent.mkdir(parents=True, exist_ok=True)
            spare = target.with_name(target.name + ".update_tmp")
            spare.write_bytes(data)
            _replace(spare, target)
            written += 1
    return written, same


#: v1.0.293: the folders of the program whose files are its version's:
#: one no longer in the zips goes to the backup. ``private`` and ``parts``
#: per part (a part not installed now is left alone).
PRUNED = ("modules", "tools", "tests", "languages")
PER_PART = ("private", "parts")
#: Never pruned: what the program writes there itself.
KEEP_NAMES = {"helper_files.sha"}
KEEP_FOLDERS = {"karaokevideo", "kt_code", "web_src"}


def prune(root: Path, archives, backup: Path) -> int:
    names = set()
    for archive_path in archives:
        with zipfile.ZipFile(archive_path) as archive:
            names |= {name[len(PREFIX):] for name in archive.namelist()
                      if name.startswith(PREFIX) and not name.endswith("/")}
    places = {name.split("/")[0] for name in names
              if name.split("/")[0] in PRUNED}
    places |= {"/".join(name.split("/")[:2]) for name in names
               if name.split("/")[0] in PER_PART and name.count("/") >= 2}
    gone = 0
    for place in sorted(places):
        folder = root.joinpath(*place.split("/"))
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(root).as_posix()
            parts = relative.split("/")
            if relative in names or path.name in KEEP_NAMES or \
                    any(part in SKIP or part in KEEP_FOLDERS
                        for part in parts) or \
                    path.suffix in (".pyc", ".update_tmp"):
                continue
            target = backup / "removed" / relative
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(path), str(target))
                gone += 1
            except OSError:
                continue
    return gone


#: v1.0.163 (23 November: 1.0.162 failed - "Toegang geweigerd" on
#: helper\install_helper.bat, which a helper was running from the share at
#: that moment): a file in use is tried again this often, this far apart.
REPLACE_TRIES = 90
REPLACE_WAIT_S = 2.0


def _replace(spare: Path, target: Path, sleep=time.sleep) -> None:
    for attempt in range(REPLACE_TRIES):
        try:
            os.replace(spare, target)
            return
        except PermissionError:
            if attempt == REPLACE_TRIES - 1:
                raise
            sleep(REPLACE_WAIT_S)


def restore(root: Path, backup: Path) -> None:
    """Undo a half installation: the old files back, the new ones away
    (moved aside - nothing is deleted)."""
    for path in backup.rglob("*"):
        if path.is_file() and path.name != ".new_files.txt":
            relative = path.relative_to(backup)
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)
    marker = backup / ".new_files.txt"
    if marker.exists():
        aside = backup / "_new_files_set_aside"
        for line in marker.read_text(encoding="utf-8").splitlines():
            target = root.joinpath(*line.split("/"))
            if target.exists():
                (aside / line).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(target), str(aside / line))


def start_program(root: Path) -> None:
    if sys.platform.startswith("win"):
        command = ["cmd.exe", "/c", str(root / "KaraokeToolGUI.bat")]
    else:
        command = [sys.executable, str(root / "KaraokeTool.py")]
    proc.launch_detached(command, cwd=str(root))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--pid", type=int, required=True)
    parser.add_argument("--zip", required=True)
    parser.add_argument("--private", action="append", default=[])
    parser.add_argument("--version", default="?")
    parser.add_argument("--sha", default="")
    parser.add_argument("--private-sha", action="append", default=[])
    parser.add_argument("--no-start", action="store_true")
    parser.add_argument("--language", default="nl")
    args = parser.parse_args(argv)
    set_language(args.language)
    root = Path(args.root)
    log(root, t("self_update_waiting").format(version=args.version,
                                               pid=args.pid))
    if not wait_gone(args.pid):
        # v1.0.107 (3 November: the program had closed its window and
        # finished its round, but its process stayed - nothing was
        # installed and nobody started it again): the process is ended
        log(root, t("self_update_ending"))
        if not (end_process(args.pid) and wait_gone(args.pid, 60.0)):
            log(root, t("self_update_not_closed"))
            return 2
    zips = [(Path(args.zip), args.sha)]
    shas = list(args.private_sha) + [""] * len(args.private)
    for number, path in enumerate(args.private):
        if path:
            zips.append((Path(path), shas[number]))
    for path, wanted in zips:
        why = check(path, wanted)
        if why is not None:
            log(root, t("self_update_refused").format(why=why))
            if not args.no_start:
                start_program(root)
            return 3
    backup = root.parent / "_to_delete" / \
        f"update_backup_{time.strftime('%Y%m%d_%H%M%S')}_{args.version}"
    try:
        for path, _wanted in zips:
            written, same = install(root, path, backup)
            log(root, t("self_update_written").format(
                name=path.name, written=written, same=same))
        # v1.0.293 (16 December: 15 files of older versions were still
        # there - karafun_check.py, song_catalog.py, ...): what is no
        # longer in the version goes aside too
        gone = prune(root, [path for path, _wanted in zips], backup)
        if gone:
            log(root, t("self_update_pruned").format(count=gone))
    except Exception as exc:  # noqa: BLE001 - whatever it was: undo
        log(root, t("self_update_failed").format(
            error=f"{type(exc).__name__}: {exc}"))
        try:
            restore(root, backup)
        except Exception as again:  # noqa: BLE001
            log(root, t("self_update_restore_failed").format(error=again))
        if not args.no_start:
            start_program(root)
        return 4
    log(root, t("self_update_done").format(version=args.version))
    if not args.no_start:
        start_program(root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
