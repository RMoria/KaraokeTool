"""v1.0.336: memory Windows puts on the disk counts too."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_version() -> None:
    from modules import __version__

    assert __version__


def test_a_round_goes_when_far_too_much_is_asked(tmp_path, monkeypatch
                                                 ) -> None:
    from modules import round_room as room

    monkeypatch.setattr(room, "folder", lambda: tmp_path / "rounds_now")
    job = {"label": "E.25 buzz", "kind": "dutch_listen", "class": "e25:buzz",
           "needs": ["ram16"]}
    asked, now = [1.2], [0.0]
    kinds = {"free": lambda: 8000.0, "asked": lambda: asked[0]}
    assert room.fits(job, **kinds)
    assert room.enter(job, free=kinds["free"])
    try:
        watch = room.Watch(job, clock=lambda: now[0], **kinds)
        for step in range(20):              # much, but it fits
            now[0] += 5
            assert not watch.look(lambda: 4000.0)
        # memory enough is free, yet more than twice of it was asked
        asked[0] = 2.1
        went = []
        for step in range(8):
            now[0] += 5
            went.append(watch.look(lambda: 4000.0))
        assert not went[0] and went[-1]
        # far too much: within seconds
        asked[0] = 1.0
        now[0] += 5
        assert not watch.look(lambda: 4000.0)
        asked[0] = 3.6
        now[0] += 5
        assert not watch.look(lambda: 4000.0)
        now[0] += 5
        assert watch.look(lambda: 4000.0)
        # the language model never goes for it
        model = room.Watch({"label": "C.16 LLM 35B"},
                           clock=lambda: now[0], **kinds)
        for step in range(8):
            now[0] += 5
            assert not model.look(lambda: 4000.0)
    finally:
        room.done()
    assert not room.fits(job, **kinds)      # and nothing new begins


def test_what_was_asked_is_counted_with_the_disk(monkeypatch) -> None:
    import types

    from modules import proc

    gb = 1024 ** 3
    monkeypatch.setattr(proc, "is_windows", lambda: True)
    monkeypatch.setattr(proc, "_memory_status", lambda: types.SimpleNamespace(
        ullTotalPhys=16 * gb, ullTotalPageFile=64 * gb,
        ullAvailPageFile=6 * gb))
    assert proc.asked_ram() == 58 / 16
    monkeypatch.setattr(proc, "_memory_status", lambda: None)
    assert proc.asked_ram() is None
