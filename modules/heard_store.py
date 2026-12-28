"""v1.0.328: what was heard in the loose songs, in the register.

The owner, 25 December: "Dat hoort in de database te staan, samen met de
rest van de informatie".

C.19 kept what it heard of every song in ``nakijken\\carnaval\\timing\\
<song>.json``. Now the register holds it (table ``reading``, place
:data:`PLACE`, by the song's name), beside its file, its lyrics and its
artist. The callers keep naming a song by that path; a computer without the
register (and a test) has the files as before. :func:`bring_in` takes the
files there are, once.
"""
from __future__ import annotations

import json
from pathlib import Path

PLACE = "carnaval_heard"


def _register(path: Path) -> bool:
    """Only the program's own songs, where the register is."""
    from . import song_store

    root = Path(__file__).resolve().parents[1]
    return song_store.here() and root in Path(path).resolve().parents


def read(path: Path) -> dict | None:
    from . import song_store

    if _register(path):
        found = song_store.get(PLACE, Path(path).name)
        if found is not None:
            return found if isinstance(found, dict) else None
    try:
        found = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def write(path: Path, data: dict) -> bool:
    from . import song_store

    if _register(path) and song_store.put(PLACE, Path(path).name, data,
                                          "c19"):
        return True
    try:
        Path(path).write_text(json.dumps(data, ensure_ascii=False),
                              encoding="utf-8")
    except OSError:
        return False
    return True


def paths(timing: Path) -> list[Path]:
    """Every song heard, as the path that names it."""
    from . import song_store

    names = {path.name for path in Path(timing).glob("*.json")} \
        if Path(timing).is_dir() else set()
    if _register(Path(timing) / "x.json"):
        names |= set(song_store.names(PLACE))
    return [Path(timing) / name for name in sorted(names)]


def bring_in(timing: Path) -> int:
    """The files of before into the register (what is there already stays)
    and out of the way, to ``in_database`` beside the folder."""
    from . import song_store

    timing = Path(timing)
    if not timing.is_dir() or not _register(timing / "x.json"):
        return 0
    there = song_store.names(PLACE)
    aside = timing.parent / "in_database"
    done = 0
    for path in sorted(timing.glob("*.json")):
        try:
            if path.name not in there:
                data = json.loads(path.read_text(encoding="utf-8"))
                if not song_store.put(PLACE, path.name, data, "file",
                                      at=path.stat().st_mtime):
                    return done
            aside.mkdir(parents=True, exist_ok=True)
            if not (aside / path.name).exists():
                path.rename(aside / path.name)
            done += 1
        except (OSError, ValueError):
            continue
    return done
