"""v1.0.43: a helper sees a new version also when the queue's code copies
hold links it cannot follow; sites that refuse the program start off."""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from modules import lyrics_sites as ls

ROOT = Path(__file__).resolve().parents[1]


def _helper():
    sys.path.insert(0, str(ROOT))
    from tools import helper

    return helper


def _private():
    """v1.0.46 (B735): the site readers are private parts - skipped in
    the published program, where they are not."""
    import pytest

    from modules import plugins

    if not plugins.installed():
        pytest.skip("private parts not installed")
    return pytest.importorskip("private.lyrics_sites")


def test_links_and_data_beside_the_program_are_not_walked(tmp_path) -> None:
    helper = _helper()
    share = tmp_path / "share"
    (share / "modules").mkdir(parents=True)
    (share / "helper" / "kt_code" / "abc").mkdir(parents=True)
    (share / "helper" / "kt_data").mkdir()
    (share / "helper" / "install_helper.bat").write_text(
        'set "HELPER_VERSION=4.0.1"\r\n')
    (share / "modules" / "__init__.py").write_text('__version__ = "4.0.1"\n')
    # a link that leads nowhere, and one that leads back up (a loop)
    os.symlink(tmp_path / "gone", share / "helper" / "kt_code" / "abc" /
               "assets")
    os.symlink(share, share / "modules" / "loop")
    old = time.time() - 3600
    for path in [share / "modules" / "__init__.py",
                 share / "helper" / "install_helper.bat"]:
        os.utime(path, (old, old))
    # something new in the data beside the program does not count
    (share / "helper" / "kt_data" / "fresh.json").write_text("{}")
    assert helper.share_ready(str(share), "4.0.1")
    (share / "modules" / "new.py").write_text("x = 1\n")
    assert not helper.share_ready(str(share), "4.0.1")


def test_sites_can_be_switched_off_and_on(tmp_path) -> None:
    _private()
    file = tmp_path / "sites.json"
    active = ls.active_sources(ls.load(file))
    # v1.0.75: Letras and AZLyrics are gone (never used)
    assert "letras" not in active and "azlyrics" not in active
    assert "lrclib" in active and "songtexte" in active
    ls.save({"order": [], "off": ["genius"], "on": ["letras"],
             "custom": []}, file)
    active = ls.active_sources(ls.load(file))
    assert "letras" not in active and "genius" not in active


def test_trying_a_site_names_the_page_it_got(monkeypatch) -> None:
    from modules import lyrics_fetch as lf

    monkeypatch.setattr(lf, "FINDERS", dict(lf.FINDERS, songteksten=lambda
                                            a, b, f: "https://x.example/p"))
    said = ls.try_site("songteksten", "a", "b", fetch=lambda url:
                       "<html><title>Just a moment...</title>hi</html>")
    assert "Just a moment..." in said
