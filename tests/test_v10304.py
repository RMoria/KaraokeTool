"""v1.0.304: the work folders of rounds in %TEMP% cleared - at every
start of the helper and the program, and a second try at a round's end."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_the_version() -> None:
    from modules import HELPER_VERSION

    assert HELPER_VERSION >= "1.0.304"


def _old(path: Path, age: float) -> None:
    stamp = time.time() - age
    for item in [path, *path.rglob("*")]:
        os.utime(item, (stamp, stamp))


def test_old_work_folders_go(tmp_path) -> None:
    from modules import temp_tidy

    empty_old = tmp_path / "kt_alone_abc"
    empty_old.mkdir()
    _old(empty_old, 3600)
    empty_new = tmp_path / "kt_c19_new"
    empty_new.mkdir()
    full_old = tmp_path / "kt_jamendo_x"
    (full_old / "sub").mkdir(parents=True)
    (full_old / "sub" / "a.wav").write_bytes(b"x" * 1000)
    _old(full_old, 2 * 86400)
    full_busy = tmp_path / "kt_best_y"
    full_busy.mkdir()
    (full_busy / "b.wav").write_bytes(b"x")
    _old(full_busy, 2 * 86400)
    (full_busy / "c.wav").write_bytes(b"x")      # written just now
    numba = tmp_path / "kt_numba_123"
    numba.mkdir()
    _old(numba, 30 * 86400)
    yardstick = tmp_path / "karaoketool_yardstick"
    yardstick.mkdir()
    _old(yardstick, 30 * 86400)
    other = tmp_path / "KaraokeToolHelper"
    other.mkdir()
    _old(other, 30 * 86400)
    script = tmp_path / "kt_helper_remove_12.bat"
    script.write_text("x")
    _old(script, 2 * 86400)
    found = temp_tidy.tidy(tmp_path)
    assert found == {"folders": 2, "files": 1, "bytes": 1000}
    assert not empty_old.exists() and not full_old.exists()
    assert not script.exists()
    for kept in (empty_new, full_busy, numba, yardstick, other):
        assert kept.exists()


def test_a_work_dir_is_tried_again(tmp_path, monkeypatch) -> None:
    import shutil

    from modules import temp_tidy

    with temp_tidy.work_dir("kt_test_") as folder:
        assert os.path.isdir(folder) and isinstance(folder, str)
        Path(folder, "a.txt").write_text("x")
    assert not os.path.exists(folder)
    calls = []
    real = shutil.rmtree

    def held_once(path, ignore_errors=False):
        calls.append(path)
        if len(calls) > 1:
            real(path, ignore_errors=ignore_errors)

    monkeypatch.setattr(temp_tidy.shutil, "rmtree", held_once)
    with temp_tidy.work_dir("kt_test_", again_s=0.01) as folder:
        pass
    for _ in range(200):
        if not os.path.exists(folder):
            break
        time.sleep(0.01)
    assert not os.path.exists(folder) and len(calls) == 2


def test_rounds_use_it() -> None:
    import re

    left = []
    for path in sorted((ROOT / "modules").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        if re.search(r'TemporaryDirectory\(\s*prefix="kt_', text):
            left.append(path.name)
    assert left == []
    helper = (ROOT / "tools" / "helper.py").read_text(encoding="utf-8")
    assert helper.count("    tidy_temp()") == 3
    assert "_temp_tidy.in_background()" in (
        ROOT / "modules" / "gui.py").read_text(encoding="utf-8")
