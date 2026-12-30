"""v1.0.356: one seat, also when many reach for it at the same moment."""
from __future__ import annotations

import time


def test_version() -> None:
    from modules import __version__

    assert __version__


def test_one_seat_with_many_who_want_it(tmp_path, monkeypatch) -> None:
    import os
    import subprocess
    import sys
    from pathlib import Path

    code = """
import sys, time
from pathlib import Path
from modules import site_pace
site_pace.use(Path(sys.argv[1]))
until = float(sys.argv[2])
while time.time() < until:
    time.sleep(0.001)
with site_pace.Seat() as mine:
    print('mine' if mine else 'no')
    time.sleep(2.0 if mine else 0)
"""
    root = Path(__file__).resolve().parents[1]
    begin = str(time.time() + 1.5)
    lanes = [subprocess.Popen([sys.executable, "-c", code, str(tmp_path),
                               begin], cwd=root, text=True,
                              stdout=subprocess.PIPE,
                              env={**os.environ, "HOSTNAME": str(number)})
             for number in range(6)]
    said = [lane.communicate(timeout=30)[0].strip() for lane in lanes]
    assert said.count("mine") == 1, said


def test_a_seat_nobody_can_write_is_not_mine(tmp_path, monkeypatch) -> None:
    from modules import site_pace

    monkeypatch.setattr(site_pace.Seat, "held", 0)
    monkeypatch.setattr(site_pace, "_change", lambda *_a, **_k: None)
    monkeypatch.setattr(site_pace.time, "sleep", lambda _s: None)
    with site_pace.Seat() as mine:
        assert not mine
