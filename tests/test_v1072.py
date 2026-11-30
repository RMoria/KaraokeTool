"""v1.0.72: the program packed for the helpers went round in circles
through a link back to its own folder (``helper\\kt_code\\<copy>\\helper``)
and held 30 GB; walking the program now never follows a link."""
from __future__ import annotations

import os
import zipfile
from io import BytesIO

import pytest

from modules import filesystem


def _loop(tmp_path):
    root = tmp_path / "KaraokeTool"
    (root / "modules").mkdir(parents=True)
    (root / "modules" / "a.py").write_text("x = 1\n")
    copy = root / "helper" / "kt_code" / "abc"
    copy.mkdir(parents=True)
    (root / "helper" / "helper_start.bat").write_text("rem\n")
    try:
        os.symlink(root / "helper", copy / "helper",
                   target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("no links here")
    return root


def test_walk_files_never_follows_a_link(tmp_path) -> None:
    root = _loop(tmp_path)
    found = [p.relative_to(root).as_posix()
             for p in filesystem.walk_files(root)]
    assert found == ["helper/helper_start.bat", "modules/a.py"]
    assert filesystem.is_link(root / "helper" / "kt_code" / "abc" / "helper")


def test_walk_files_does_not_enter_skipped_folders(tmp_path) -> None:
    root = _loop(tmp_path)
    found = filesystem.walk_files(root, {"helper"})
    assert [p.name for p in found] == ["a.py"]


def test_release_zip_ends_with_a_loop(tmp_path) -> None:
    relay = pytest.importorskip("private.relay")
    root = _loop(tmp_path)
    names = zipfile.ZipFile(BytesIO(relay.release_zip(root))).namelist()
    assert sorted(names) == ["KaraokeTool/helper/helper_start.bat",
                             "KaraokeTool/modules/a.py"]
