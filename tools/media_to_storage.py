"""v1.0.104: media that is not at 100 % to the storage on Pav.

The owner (31 October): videos and CDs that are NOT at 100 % go to the
storage on Pav (``\\\\10.0.0.242\\g\\...``); what is at 100 % stays on the
laptop (network load and the laptop hanging). What is at 100 % is already
small (music, text and timing in ``karaokecd_read`` and ``karafun_read``);
what is still in ``karaokecd`` and ``karafun`` is not at 100 %.

Nothing is deleted: a file is copied, checked (size) and the original goes
to ``_to_delete``. The default is a plan; ``--do`` moves. Not while tests
run (a test reads these files) unless ``--force``.

    python tools/media_to_storage.py <videos folder> <storage folder>
        [--trash <folder>] [--do] [--force]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

#: Folders of the videos folder that hold what is not at 100 %.
SOURCES = ("karaokecd", "karafun")


def tests_running(logs: Path) -> list[str]:
    try:
        data = json.loads((Path(logs) / "tests_running.json").read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [str(code) for code in data.get("codes") or []]


def plan(videos: Path, storage: Path) -> list[tuple[Path, Path]]:
    """``(source, target)`` for every file in the source folders; a
    target that exists is never overwritten (it is left out)."""
    found = []
    for name in SOURCES:
        top = Path(videos) / name
        if not top.is_dir():
            continue
        for path in sorted(top.rglob("*")):
            if path.is_file():
                target = Path(storage) / name / path.relative_to(top)
                if not target.exists():
                    found.append((path, target))
    return found


def move(items: list[tuple[Path, Path]], videos: Path, trash: Path,
         say=print) -> tuple[int, int]:
    """Copy, check, and put the original in ``trash`` (same relative
    place). Returns (moved, failed)."""
    moved = failed = 0
    for source, target in items:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
            if target.stat().st_size != source.stat().st_size:
                target.unlink(missing_ok=True)
                raise OSError("size differs after the copy")
            aside = Path(trash) / source.relative_to(videos)
            aside.parent.mkdir(parents=True, exist_ok=True)
            if aside.exists():
                aside = aside.with_name(f"{aside.stem}_{int(time.time())}"
                                        f"{aside.suffix}")
            shutil.move(str(source), str(aside))
            moved += 1
        except OSError as exc:
            failed += 1
            say(f"FAILED {source.name}: {exc}")
    return moved, failed


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("videos")
    parser.add_argument("storage")
    parser.add_argument("--trash", default="")
    parser.add_argument("--logs", default="")
    parser.add_argument("--do", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    videos, storage = Path(args.videos), Path(args.storage)
    items = plan(videos, storage)
    size = sum(source.stat().st_size for source, _t in items)
    print(f"{len(items)} files, {size / 1e9:.1f} GB to {storage}")
    if not args.do:
        return 0
    running = tests_running(Path(args.logs)) if args.logs else []
    if running and not args.force:
        print("Tests are running: " + ", ".join(running) + "; not moved.")
        return 3
    trash = Path(args.trash) if args.trash else \
        videos.parent / "_to_delete" / time.strftime("media_moved_%Y%m%d")
    moved, failed = move(items, videos, trash)
    print(f"moved {moved}, failed {failed}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
