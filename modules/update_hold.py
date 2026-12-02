"""v1.0.198: work that an update waits for.

The owner, 2 December: at an installation nothing may be broken off
again. A part of the program that should not be broken off (a task on the
computer of the storage, the filling of the register) says so with
:func:`hold` - a file in ``commands\\holds`` while it runs. A waiting
update (:class:`modules.self_update.Waiter`) waits while there is a fresh
one, at most :data:`MAX_S` (a hold left behind by a process that fell is
old after :data:`FRESH_S`: it is renewed while the work runs).
"""
from __future__ import annotations

import json
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path

FOLDER = "holds"
#: A hold is renewed this often while its work runs ...
RENEW_S = 60.0
#: ... and is old (left behind) after this long without renewal.
FRESH_S = 300.0
#: An update waits for holds this long at most.
MAX_S = 2 * 3600.0


def folder_of(commands: Path) -> Path:
    return Path(commands) / FOLDER


@contextmanager
def hold(commands: Path, code: str, why: str):
    """While the ``with`` runs, a waiting update waits."""
    path = folder_of(commands) / f"{code}_{os.getpid()}_" \
        f"{threading.get_ident()}.json"
    done = threading.Event()

    def write() -> None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"code": code, "why": why,
                                        "at": time.time()}),
                            encoding="utf-8")
        except OSError:
            pass

    def renew() -> None:
        while not done.wait(RENEW_S):
            write()

    write()
    thread = threading.Thread(target=renew, daemon=True, name="hold")
    thread.start()
    try:
        yield
    finally:
        done.set()
        try:
            path.unlink()
        except OSError:
            pass


def holding(commands: Path, now: float | None = None) -> list[str]:
    """The fresh holds, as ``code: why``; old ones are taken away."""
    now = time.time() if now is None else now
    out = []
    try:
        paths = sorted(folder_of(commands).glob("*.json"))
    except OSError:
        return out
    for path in paths:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            moment = float(data.get("at") or 0)
        except (OSError, ValueError, TypeError, AttributeError):
            continue
        if now - moment > FRESH_S:
            try:
                path.unlink()
            except OSError:
                pass
            continue
        out.append(f"{data.get('code', '?')}: {data.get('why', '')}")
    return out
