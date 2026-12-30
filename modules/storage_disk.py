"""v1.0.312: the disks of the computer the storage hangs on (Pav).

The owner, 23 December: "Alle modellen bij pav zorgen wel dat de C schijf
vol loopt. Kijk of het naar G kan, in ieder geval die voor de test" - on
the computer whose own fixed disk holds ``kt_media`` the language models
are kept on that disk (:func:`models_home`), not on C:.

And: "de backup op pav naar F-schijf is klaar. Laat het programma het nu
zelf bijhouden. iedere dag om 4 uur" - every day at :data:`BACKUP_HOUR`
the originals are copied from the storage to the backup disk
(:func:`backup_once`, :func:`keep_backup`). Robocopy without ``/MIR``:
what is gone from the storage stays on the backup.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

#: The storage's own disk and the backup disk, as on Pav.
STORAGE = "G:\\"
BACKUP = "F:\\"
MEDIA = "kt_media"
BACKUP_FOLDER = "kt_backup"
MODELS = "kt_models"
#: The fast disk (SSD) of Pav, and what stays free on it (GB).
FAST = "D:\\"
FAST_ROOM_GB = 30
#: v1.0.331: beside a big model on C at least this stays free (GB), and
#: the folder it stands in (not ``llm_cache``: that one moves away).
SYSTEM_ROOM_GB = 20
FAST_FOLDER = "llm_fast"
#: The folders of originals (the owner, 21 December: CDG, KaraFun,
#: karaoke video, mp3 and carnaval_2027 - not carnaval_mp3).
FOLDERS = ("cd_collectie", "karaokevideo", "karaokecd_read", "karafun_read",
           "carnaval_2027", "video_clips")
BACKUP_HOUR = 4
STATE = "backup_state.json"
#: Robocopy: from this code on something failed.
FAILED_FROM = 8
_DRIVE_FIXED = 3
_STARTED: list = []


def fixed(drive: str) -> bool:
    """``drive`` (``"G:\\"``) is a disk of this computer itself (not a
    share mapped to a letter)."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes

        return ctypes.windll.kernel32.GetDriveTypeW(drive) == _DRIVE_FIXED
    except Exception:  # noqa: BLE001 - not known: not ours
        return False


def storage_here() -> bool:
    """This computer holds the storage on a disk of its own."""
    return fixed(STORAGE) and (Path(STORAGE) / MEDIA).is_dir()


def models_home() -> Path | None:
    """Where the language models are kept here, when not in the user's
    folder on C:."""
    return Path(STORAGE) / MODELS if storage_here() else None


def fast_homes() -> list[Path]:
    """Where a big model may stand, the fastest first."""
    here = os.environ.get("LOCALAPPDATA")
    return ([Path(here) / "KaraokeToolHelper" / FAST_FOLDER] if here else
            []) + [Path(FAST) / MODELS]


def fast_home(size: int, free=None) -> Path | None:
    """v1.0.329 (the owner, 25 December: there is room on Pav's D - the 35B
    model does not fit the memory and is read from the disk all the time;
    from the USB disk it did nothing in three hours): where a model of
    ``size`` bytes stands on a fast disk, when that keeps enough free
    beside it. v1.0.331 (from D it did nothing in three hours either - 54
    MB a second; on 22 and 23 December, from C, seven runs of about 2,000
    words): C first, only for this kind of model."""
    import shutil

    if not storage_here():
        return None
    rooms = {str(Path(FAST) / MODELS): FAST_ROOM_GB}
    for home in fast_homes():
        drive = home.anchor or str(home)
        if not fixed(drive):
            continue
        try:
            left = (free or shutil.disk_usage)(drive)
            left = getattr(left, "free", left)
        except OSError:
            continue
        if left - size >= rooms.get(str(home), SYSTEM_ROOM_GB) * 1024 ** 3:
            return home
    return None


def to_fast(path: Path, size: int, home: Path | None = None) -> Path:
    """The model in ``path`` on the fast disk: copied whole, its size
    looked at, then the slow copy goes; ``path`` itself when it cannot."""
    import shutil

    path = Path(path)
    if home is None:
        home = fast_home(size)
        if home is None:
            return path
    target = Path(home) / path.parent.name / path.name
    if target == path:
        return path
    spare = target.with_name(target.name + ".part")
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, spare)
        if spare.stat().st_size != size:
            spare.unlink()
            return path
        spare.replace(target)
        meta = path.with_suffix(".json")
        if meta.is_file():
            shutil.copyfile(meta, target.with_suffix(".json"))
        path.unlink()
        meta.unlink(missing_ok=True)
    except OSError:
        spare.unlink(missing_ok=True)
        return target if target.is_file() and \
            target.stat().st_size == size else path
    return target


#: v1.0.333: the models of the listeners (Hugging Face) on the storage's
#: disk, beside the language models.
HUB = "hf_hub"


def use_hub() -> None:
    """Every round of this computer reads the listeners' models where they
    were moved to."""
    home = models_home()
    if home is not None and (home / HUB).is_dir():
        os.environ["HF_HUB_CACHE"] = str(home / HUB)


def make_room(size: int, old: Path | None = None, free=None) -> list[str]:
    """v1.0.333 (the owner, 26 December: when C on Pav has not enough room,
    move other models to G): the 35B model of ``size`` bytes must stand on
    C; when it would leave less than :data:`SYSTEM_ROOM_GB`, the listeners'
    models go to the storage's disk. The names moved."""
    import shutil

    home = models_home()
    if home is None:
        return []
    old = Path(old or Path.home() / ".cache" / "huggingface" / "hub")
    try:
        left = (free or shutil.disk_usage)(old.anchor)
        left = getattr(left, "free", left)
    except OSError:
        return []
    if left - size >= SYSTEM_ROOM_GB * 1024 ** 3 or not old.is_dir():
        return []
    moved = [folder.name for folder in sorted(old.glob("models--*"))
             if _move_model(folder, home / HUB / folder.name)]
    use_hub()
    return moved


def _move_model(folder: Path, target: Path) -> bool:
    """One model: its files copied whole, looked at, then the old folder
    goes. Only what a reader needs (``snapshots`` as real files, ``refs``);
    the links into ``blobs`` need rights Windows does not give everybody."""
    import shutil

    from .checked_fetch import sha_of

    if target.exists() or not (folder / "snapshots").is_dir():
        return False
    spare = target.with_name(target.name + ".part")
    try:
        shutil.rmtree(spare, ignore_errors=True)
        for part in ("snapshots", "refs"):
            if (folder / part).is_dir():
                shutil.copytree(folder / part, spare / part)
        # (v1.0.351: the contents, not the size alone)
        if any(path.is_file() and sha_of(path) != sha_of(
                spare / path.relative_to(folder))
               for path in (folder / "snapshots").rglob("*")):
            shutil.rmtree(spare, ignore_errors=True)
            return False
        spare.replace(target)
    except (OSError, shutil.Error):
        shutil.rmtree(spare, ignore_errors=True)
        return False
    shutil.rmtree(folder, ignore_errors=True)
    return True


def move_into(old: Path, new: Path) -> list[str]:
    """What lies in ``old`` moved into ``new`` (once; what ``new`` has
    already stays); the names moved."""
    import shutil

    moved = []
    try:
        items = sorted(Path(old).iterdir())
    except OSError:
        return moved
    Path(new).mkdir(parents=True, exist_ok=True)
    for item in items:
        target = Path(new) / item.name
        if target.exists():
            continue
        try:
            shutil.move(str(item), str(target))
            moved.append(item.name)
        except OSError:
            continue
    try:
        Path(old).rmdir()
    except OSError:
        pass
    return moved


# -- the daily backup ---------------------------------------------------------

def backup_here() -> bool:
    """The storage and the backup disk are both disks of this computer."""
    return storage_here() and fixed(BACKUP) and \
        (Path(BACKUP) / BACKUP_FOLDER).is_dir()


def command(folder: str, log: Path) -> list[str]:
    """Robocopy for one folder, as the backup by hand of 21 December."""
    return ["robocopy", str(Path(STORAGE) / MEDIA / folder),
            str(Path(BACKUP) / BACKUP_FOLDER / MEDIA / folder), "*.*",
            "/S", "/E", "/DCOPY:T", "/COPY:DAT", "/NP", "/NDL", "/NFL",
            "/MT:4", "/R:2", "/W:5", "/XD", "_to_delete",
            "/XF", "Thumbs.db", "desktop.ini", "*.part", "*.tmp",
            f"/LOG+:{log}"]


def backup_once(now: float | None = None, run=None) -> dict:
    """Every folder copied; ``{"at", "codes": {folder: code},
    "failed": [folder]}``, also written beside the backup."""
    now = time.time() if now is None else now
    if run is None:
        from . import proc

        def run(args):
            return proc.run(args, check=False, capture=False).returncode
    root = Path(BACKUP) / BACKUP_FOLDER
    log = root / time.strftime("backup_%Y%m%d_%H%M.log", time.localtime(now))
    codes = {}
    for folder in FOLDERS:
        if not (Path(STORAGE) / MEDIA / folder).is_dir():
            continue
        try:
            codes[folder] = int(run(command(folder, log)))
        except (OSError, ValueError):
            codes[folder] = 16
    result = {"at": now, "codes": codes,
              "failed": [name for name, code in codes.items()
                         if code >= FAILED_FROM], "log": str(log)}
    try:
        (root / STATE).write_text(json.dumps(result, indent=1),
                                  encoding="utf-8")
    except OSError:
        pass
    return result


def keep_backup(tell, wait=None, now=None, once: bool = False) -> bool:
    """On the computer with both disks: :func:`backup_once` every day at
    :data:`BACKUP_HOUR`, in the background; ``tell`` hears how it went.
    False where it is not done (or already kept)."""
    if not backup_here() or (_STARTED and not once):
        return False
    _STARTED.append(True)
    from . import download_route
    from .translations import t

    pause = wait or threading.Event().wait
    clock = now or time.time

    def loop() -> None:
        while True:
            pause(max(1.0, download_route.next_at(BACKUP_HOUR, clock())
                      - clock()))
            try:
                done = backup_once(clock())
            except Exception:  # noqa: BLE001 - tried again tomorrow
                continue
            if done["failed"]:
                tell(t("backup_failed").format(
                    folders=", ".join(done["failed"]), log=done["log"]))
            else:
                tell(t("backup_done").format(count=len(done["codes"])))
            if once:
                return

    if once:
        loop()
    else:
        threading.Thread(target=loop, daemon=True,
                         name="media_backup").start()
    return True
