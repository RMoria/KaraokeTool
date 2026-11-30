"""v1.0.41 (B714): a helper does not fetch a new version that is still
being put on the share."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _helper():
    sys.path.insert(0, str(ROOT))
    from tools import helper

    return helper


def _share(tmp_path: Path, installer: str, program: str, age: float):
    share = tmp_path / "Tools" / "KaraokeTool"
    (share / "helper").mkdir(parents=True)
    (share / "modules").mkdir()
    (share / "helper" / "install_helper.bat").write_text(
        f'set "HELPER_VERSION={installer}"\r\n', encoding="utf-8")
    (share / "modules" / "__init__.py").write_text(
        f'__version__ = "{program}"\n', encoding="utf-8")
    (share / "modules" / "work.py").write_text("x = 1\n", encoding="utf-8")
    for path in share.rglob("*"):
        os.utime(path, (time.time() - age, time.time() - age))
    return share


def test_a_whole_quiet_new_version_is_an_update(tmp_path) -> None:
    helper = _helper()
    share = _share(tmp_path, "2.0.1", "2.0.1", 3600)
    home = tmp_path / "home"
    home.mkdir()
    (home / helper.INSTALLED_FILE).write_text("2.0.0\n")
    assert helper.update_waiting(str(share), home)


def test_not_while_the_program_is_still_the_old_one(tmp_path) -> None:
    helper = _helper()
    share = _share(tmp_path, "2.0.1", "2.0.0", 3600)
    home = tmp_path / "home"
    home.mkdir()
    (home / helper.INSTALLED_FILE).write_text("2.0.0\n")
    assert not helper.update_waiting(str(share), home)


def test_not_while_files_are_still_being_copied(tmp_path) -> None:
    helper = _helper()
    share = _share(tmp_path, "2.0.1", "2.0.1", 3600)
    (share / "modules" / "work.py").write_text("x = 2\n", encoding="utf-8")
    home = tmp_path / "home"
    home.mkdir()
    (home / helper.INSTALLED_FILE).write_text("2.0.0\n")
    assert not helper.update_waiting(str(share), home)
    later = time.time() + helper.QUIET_S + 1
    assert helper.share_ready(str(share), "2.0.1", now=later)


def test_the_installer_checks_what_it_fetched() -> None:
    text = (ROOT / "helper" / "install_helper.bat").read_text(
        encoding="cp1252")
    assert 'set "COPIED=%ERRORLEVEL%"' in text
    assert "if %COPIED% GEQ 8" in text
    # v1.0.159: the helper version of what it fetched
    assert 'HELPER_VERSION = \\"%HELPER_VERSION%\\"' in text
    assert b"\r\n" in (ROOT / "helper" / "install_helper.bat").read_bytes()
