"""v1.0.86: rounds of a quarter of an hour at most on this computer, a
test that is done does not begin again, C.3's last pass through the web
helpers (its readings travel along), the web helpers get the rounds with
little to send, C.7 goes on where it was, and the server script fixes."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from modules import song_tags, test_panel, work_queue

ROOT = Path(__file__).resolve().parents[1]


# -- a test that is done does not begin again --------------------------------

def test_a_finished_test_is_not_resumed(tmp_path) -> None:
    import os as _os

    import pytest as _pytest

    if _os.environ.get("KT_NO_PRIVATE"):
        _pytest.skip("v1.0.271: the KaraFun tests are private")
    test_panel.remember_running(tmp_path, ["C.3", "C.7", "K.1"], "all")
    test_panel.done_running(tmp_path, "C.7")
    test_panel.add_running(tmp_path, "C.4")
    test_panel.add_running(tmp_path, "C.4")
    found = json.loads((tmp_path / test_panel.RUNNING_FILE).read_text())
    assert found["codes"] == ["C.3", "K.1", "C.4"]
    assert test_panel.interrupted(tmp_path)["codes"] == ["C.3", "K.1",
                                                         "C.4"]
    for code in ("C.3", "K.1", "C.4"):
        test_panel.done_running(tmp_path, code)
    assert test_panel.interrupted(tmp_path) is None


def test_the_run_marks_what_is_done() -> None:
    source = (ROOT / "modules" / "gui.py").read_text(encoding="utf-8")
    assert "test_panel.done_running(logs_dir, action.code)" in source
    assert "test_panel.add_running(logs_dir, code, first=first)" in source


# -- v1.0.87: a round may take longer here; an update waits for it ------

def test_no_limit_on_the_length_of_a_round_here() -> None:
    assert not hasattr(work_queue, "too_long_here")
    assert not hasattr(work_queue, "MAX_OWN_ROUND_S")


# -- C.3's last pass through the web helpers ----------------------------------

def test_the_readings_of_a_round_travel_to_the_relay(tmp_path) -> None:
    relay = pytest.importorskip("parts.relay")
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    folder = queue.files / "cdg_finish" / "c3" / "k1"
    folder.mkdir(parents=True)
    (folder / "0.json").write_text("{}")
    (folder.parent / "glyphs.json").write_text("{}")
    job = {"id": "k1", "kind": "cdg_finish", "payload": {
        "table": "files/cdg_finish/c3/glyphs.json",
        "discs": [{"name": "A - B.cdg",
                   "file": "files/cdg_finish/c3/k1/0.json"}],
        "search": True}}
    publisher = relay.Publisher(queue, None, tmp_path, "1.0.86")
    files = publisher.payload_files(job)
    assert "kt_work/files/cdg_finish/c3/k1/0.json" in files
    assert "kt_work/files/cdg_finish/c3/glyphs.json" in files


def test_a_round_that_finished_nothing_fails(tmp_path) -> None:
    from modules import cdg_glyphs, cdg_survey

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    table = cdg_glyphs.Table({}, {})
    place = queue.files / "t"
    place.mkdir(parents=True)
    cdg_survey._keep_table(table, place / cdg_glyphs.TABLE)
    answer = cdg_survey.run_finish_round({"id": "j", "payload": {
        "table": f"files/t/{cdg_glyphs.TABLE}",
        "discs": [{"name": "A - B.cdg", "file": "files/t/missing.json"}]}},
        queue, None)
    assert answer.get("failed")
    assert not answer.get("files")


def test_the_last_pass_names_its_folder() -> None:
    import inspect

    from modules import cdg_survey

    source = inspect.getsource(cdg_survey.finish_on_helpers)
    assert '"folder": folder.relative_to(' in source


# -- the web helpers: little to send per second of work ----------------------

def test_the_web_gets_the_light_rounds_first(tmp_path) -> None:
    relay = pytest.importorskip("parts.relay")
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    me = work_queue.own_worker()
    (queue.root / "speeds.json").write_text(json.dumps(
        {me: {"heavy": [600.0, 1], "light": [600.0, 1]}}))
    for name, size, cls in (("big", 50_000_000, "heavy"),
                            ("small", 10_000, "light")):
        folder = queue.files / name
        folder.mkdir(parents=True)
        (folder / "data.bin").write_bytes(b"\0" * size)
        (queue.jobs / f"{name}.json").write_text(json.dumps(
            {"id": name, "kind": "x", "class": cls,
             "payload": {"folder": f"files/{name}"}}))

    class Client:
        def workers(self):
            return [{"worker": "web-cpu"}]

    publisher = relay.Publisher(queue, Client(), tmp_path, "1.0.86")
    chosen = publisher.choose({"big", "small"}, 1)
    assert [job["id"] for job in chosen] == ["small"]
    # 1.0.187: about what the web helpers there take soon
    assert publisher.room(0) == relay.Publisher.PER_LANE
    assert publisher.room(100) == 0
    assert publisher.choose({"big", "small"}, 0) == []


# -- C.7 goes on where it was --------------------------------------------------

def test_c7_skips_what_it_did(tmp_path) -> None:
    music = tmp_path / "A - B.mp3"
    music.write_bytes(b"x")
    done = song_tags.Done(tmp_path)
    assert not done.has(music)
    done.add(music)
    done.save()
    again = song_tags.Done(tmp_path)
    assert again.has(music)
    music.write_bytes(b"changed")
    assert not again.has(music)


# -- the server script ---------------------------------------------------------

def _script(tmp_path, server: dict) -> str:
    relay = pytest.importorskip("parts.relay")
    from modules import translations

    translations.add(relay.TRANSLATIONS)
    relay.server_files(tmp_path, {"key": "k", "server": server})
    return (tmp_path / relay.SCRIPT_NAME).read_text(encoding="utf-8")


def test_the_script_knows_the_primary_ibay(tmp_path) -> None:
    relay = pytest.importorskip("parts.relay")
    assert relay.SERVER_DEFAULTS["ibay"] == "Primary"
    text = _script(tmp_path, {"nas": "//10.0.0.242/g"})
    assert "IBAY='Primary'" in text
    assert 'PAGE="$IBAY/$WEBSUB"' in text and 'PAGE="$WEBSUB"' in text
    assert "rpm -q cifs-utils" in text
    assert "^username=..*" in text
    assert 'read -r -p "' in text and "NAS_USER" in text
    assert "journalctl -u \"$UNIT\" -n 8 --no-pager" in text
    assert "command rm -f" in text
    bash = subprocess.run(["bash", "-n", str(tmp_path / relay.SCRIPT_NAME)],
                          capture_output=True)
    assert bash.returncode == 0, bash.stderr
