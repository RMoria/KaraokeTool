"""v1.0.286: the lists of messages back at their newest lines after five
minutes; a new helper installation without leftovers, with Python; the
helpers' logs sent once a day."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _helper():
    spec = importlib.util.spec_from_file_location(
        "helper_v10286", ROOT / "tools" / "helper.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_version() -> None:
    from modules import HELPER_VERSION, __version__

    assert HELPER_VERSION >= "1.0.286"


@pytest.fixture
def qapp():
    pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_a_list_goes_down_after_five_quiet_minutes(qapp) -> None:
    from PySide6.QtWidgets import QPlainTextEdit

    from modules import scroll_home

    view = QPlainTextEdit()
    view.resize(200, 100)
    view.setPlainText("\n".join(str(n) for n in range(500)))
    view.show()
    qapp.processEvents()
    now = [0.0]
    watch = scroll_home.follow(view, clock=lambda: now[0])
    bar = view.verticalScrollBar()
    bar.setValue(10)
    watch.touched()
    now[0] = 299.0
    assert not watch.look() and bar.value() == 10
    now[0] = 301.0
    assert watch.look() and bar.value() == bar.maximum()
    assert not watch.look()            # at the bottom: nothing to do


def test_only_the_message_lists_follow() -> None:
    gui = (ROOT / "modules" / "gui.py").read_text(encoding="utf-8")
    window = (ROOT / "modules" / "helper_window.py").read_text(
        encoding="utf-8")
    assert gui.count("scroll_home.follow(") == 2
    assert "scroll_home.follow(self._log_view)" in gui
    assert "scroll_home.follow(self._activity_view)" in gui
    assert window.count("scroll_home.follow(") == 1


def test_a_new_installation_clears_what_is_left() -> None:
    text = (ROOT / "helper" / "install_helper.bat").read_text()
    block = text[text.index("v1.0.286 (the owner, 15 December"):]
    block = block[:block.index("if not exist \"%REC%\" if exist")]
    assert "if not defined UPDATE (" in block
    for name in ("remove.flag", "stop_now.flag", "stop_before.json"):
        assert name in block
    assert 'del "%REC%"' in block and 'rd /s /q "%APP%"' in block
    # before the running helper is stopped (its remove tick gone first)
    assert text.index("remove.flag") < text.index("call :stop_running_helper")
    assert 'set "ASK=auto"' in text and 'set "ASK=ask"' not in text


def test_python_comes_from_python_org_when_winget_brings_none() -> None:
    text = (ROOT / "tools" / "find_python.bat").read_text()
    assert text.index("winget install") < text.index("\n:python_org")
    assert "get_python.ps1" in text and '>> "%LOG%" 2>&1' in text
    script = (ROOT / "tools" / "get_python.ps1").read_text()
    assert "https://www.python.org/ftp/python/" in script
    assert "InstallAllUsers=0" in script and "/quiet" in script


def test_no_note_means_nothing_of_the_helper() -> None:
    helper = _helper()
    import tempfile

    with tempfile.TemporaryDirectory() as folder:
        assert helper.installed_by_helper(Path(folder)) == set()


def test_logs_sent_every_day(monkeypatch) -> None:
    helper = _helper()
    import threading

    sent = []
    done = threading.Event()

    class Relay:
        @staticmethod
        def upload_logs(client, logs, host, days=2.0):
            sent.append(days)
            done.set()

    waits = []

    def wait(seconds):
        waits.append(seconds)
        if len(waits) > 1:
            threading.Event().wait()        # the thread stays asleep
        return False

    helper._keep_sending_logs(Relay, object(), wait=wait)
    done.wait(5)
    assert waits[0] == helper.SEND_LOGS_EVERY_S == 86400.0
    assert sent and sent[0] == 1.5
    helper._keep_sending_logs(Relay, object(), wait=wait)   # once only


def test_the_web_installation_sends_its_log() -> None:
    text = (ROOT / "helper" / "install_helper.bat").read_text()
    assert "send_log.ps1" in text
    script = (ROOT / "helper" / "send_log.ps1").read_text()
    assert "logs/helpers/$Computer/" in script and "X-KT-Key" in script
