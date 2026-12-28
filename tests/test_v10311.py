"""v1.0.311: downloads at 02:00, the helpers with another address at
14:00; yt-dlp updated at every start and after a failed download (tried
once more); the monthly check of models, tools and packages is Claude's
task, no longer the program's; one-off tools gone from tools/."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _at(day: int, hour: int, minute: int = 0) -> float:
    return time.mktime((2026, 12, day, hour, minute, 0, 0, 0, -1))


def test_the_next_hour() -> None:
    from modules import download_route as dr

    assert dr.DOWNLOAD_HOUR == 2 and dr.ELSEWHERE_HOUR == 14
    assert time.localtime(dr.next_at(2, _at(22, 16))).tm_mday == 23
    assert time.localtime(dr.next_at(2, _at(22, 1))).tm_mday == 22
    assert time.localtime(dr.next_at(14, _at(22, 2, 5))).tm_hour == 14
    assert time.localtime(dr.next_at(14, _at(22, 2, 5))).tm_mday == 22
    week = dr.next_at(2, _at(22, 2, 30), 7 * 86400 - 12 * 3600)
    assert time.localtime(week).tm_mday == 29
    assert not dr.elsewhere_time(_at(22, 2, 30))
    assert dr.elsewhere_time(_at(22, 14, 1))


def test_karafun_rounds_at_night_and_the_rest_at_two_pm(tmp_path) -> None:
    kd = pytest.importorskip("private.karafun_download")
    night = _at(22, 2, 30)
    week = kd.after_round(tmp_path, False, night)
    assert time.localtime(week["next"])[2:4] == (29, 2)
    more = kd.after_round(tmp_path, True, night)
    assert time.localtime(more["next"])[2:4] == (23, 2)
    waits = kd.after_round(tmp_path, True, night, elsewhere_waits=True)
    assert time.localtime(waits["next"])[2:4] == (22, 14)
    ky = pytest.importorskip("private.karafun_download.carnaval_youtube")
    assert time.localtime(ky.next_day(_at(22, 16)))[2:4] == (23, 2)


def test_ytdlp_after_an_error(tmp_path, monkeypatch) -> None:
    from modules import tool_updates as tu

    asked = []
    monkeypatch.setattr(tu.sys, "platform", "win32")
    monkeypatch.setattr(tu.shutil, "which", lambda name: "winget")
    monkeypatch.setattr(tu, "version_of", lambda tool: "2026.12.20")
    assert tu.after_error(tmp_path, run=lambda p: asked.append(p) or "ok",
                          now=10_000.0)
    assert asked == ["yt-dlp.yt-dlp"]
    # not again within ten minutes
    assert not tu.after_error(tmp_path, run=lambda p: asked.append(p),
                              now=10_000.0 + 60)
    assert tu.after_error(tmp_path, run=lambda p: asked.append(p) or "ok",
                          now=10_000.0 + tu.AFTER_ERROR_S + 1)
    assert tu.worth_updating("ERROR: Unable to extract nsig")
    assert not tu.worth_updating("ERROR: Video unavailable")
    assert tu.IDS == {"yt-dlp": ("yt-dlp.yt-dlp",)}


def test_at_every_start_and_no_more_monthly_checks() -> None:
    import inspect

    from modules import gui, tool_updates

    assert "every_s" not in inspect.getsource(tool_updates.log_versions)
    for gone in ("behind", "restart_due", "publish", "due"):
        assert not hasattr(tool_updates, gone)
    assert "model_updates" not in inspect.getsource(gui)
    assert not (ROOT / "modules" / "model_updates.py").exists()
    assert "report_pending" not in (ROOT / "KaraokeTool.py").read_text(
        encoding="utf-8")
    assert "check_updates" not in (ROOT / "KaraokeToolGUI.bat").read_text(
        encoding="utf-8")


def test_the_downloads_try_once_more() -> None:
    import inspect

    try:
        from private import karafun_download as kd
        from private.karafun_download import (carnaval_youtube, nl_karaoke,
                                              usdb_download)
    except ImportError:
        return
    for function in (kd.round_once, carnaval_youtube.run, nl_karaoke.run,
                     usdb_download.run):
        assert "tool_updates.after_error(config_dir)" in \
            inspect.getsource(function)


def test_one_off_tools_gone() -> None:
    for name in ("migrate_b299.py", "migrate_texts.py", "rename_module.py",
                 "rename_identifiers.py", "media_to_storage.py",
                 "check_updates.py"):
        assert not (ROOT / "tools" / name).exists()
