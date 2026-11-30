"""v1.0.135: a simple helper for Linux from the web site (processor only),
and a helper removed revokes its own key there (see tests/test_v10134.py)."""
import json
from pathlib import Path

import pytest


def test_the_linux_installer_carries_the_version_and_reads() -> None:
    import subprocess

    root = Path(__file__).resolve().parents[1]
    script = root / "helper" / "install_helper.sh"
    text = script.read_text(encoding="utf-8")
    from modules import HELPER_VERSION

    # v1.0.155: the helper's own version (tests/test_helper_files.py)
    assert f'HELPER_VERSION="{HELPER_VERSION}"' in text and \
        "\r\n" not in text
    assert "whl/cpu" in text and "--headless" in text
    assert subprocess.run(["bash", "-n", str(script)]).returncode == 0


def test_a_linux_helper_updates_outside_its_service(tmp_path,
                                                    monkeypatch) -> None:
    import tools.helper as helper

    share = tmp_path / "share"
    (share / "helper").mkdir(parents=True)
    (share / "helper" / "install_helper.sh").write_text("exit 0\n")
    started = []
    monkeypatch.setattr(helper.os, "name", "posix")
    monkeypatch.setattr(helper.subprocess, "Popen",
                        lambda command, **kw: started.append(command))
    monkeypatch.setattr(helper.shutil if hasattr(helper, "shutil") else
                        __import__("shutil"), "which", lambda name: None)
    assert helper.launch_update(str(share), tmp_path)
    assert started[0][:3] == ["bash", str(tmp_path /
                                          "install_helper_run.sh"), "/update"]


def test_the_helper_runs_without_a_window() -> None:
    import inspect

    import tools.helper as helper

    assert "--headless" in inspect.getsource(helper.main)
    source = inspect.getsource(helper.headless)
    assert "session(" in source and "None, relay" in source


def test_the_web_site_offers_a_linux_installer() -> None:
    root = Path(__file__).resolve().parents[1]
    page = root / "private" / "relay" / "web_relay" / "index.php"
    if not page.exists():
        pytest.skip("private part left out")
    text = page.read_text(encoding="utf-8")
    assert "function installer_sh" in text and "value=\"linux\"" in text
    assert "install_helper.sh\" /install" in text


def test_a_removed_web_helper_revokes_only_its_own_key(tmp_path,
                                                       monkeypatch) -> None:
    import tools.helper as helper

    left = []

    class Client:
        def __init__(self, url, key, timeout=60.0):
            self.key = key

        def leave(self, host=""):        # v1.0.145: with its name
            left.append(self.key)
            return {"ok": True}

    class Relay:
        def helper_config(self, home):
            return json.loads((home / "relay.json").read_text())

    Relay.Client = Client
    monkeypatch.setattr(helper, "_relay", lambda: Relay())
    (tmp_path / "relay.json").write_text(json.dumps(
        {"url": "u", "key": "shared", "always": False}))
    assert not helper.leave_web(tmp_path) and left == []
    (tmp_path / "relay.json").write_text(json.dumps(
        {"url": "u", "key": "own", "always": True}))
    assert helper.leave_web(tmp_path) and left == ["own"]
    assert not (tmp_path / "relay.json").exists()
    root = Path(__file__).resolve().parents[1]
    assert "leave_web()" in (root / "tools" / "helper.py").read_text(
        encoding="utf-8")
    assert "--leave-web" in (root / "helper" / "install_helper.sh"
                             ).read_text(encoding="utf-8")
    page = root / "private" / "relay" / "web_relay" / "index.php"
    if page.exists():
        assert "case 'leave':" in page.read_text(encoding="utf-8")
