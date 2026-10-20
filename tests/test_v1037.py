"""v1.0.37: a test of the experiments box goes on after a restart, and the
helper's installation never copies what grows next to the queue."""
from __future__ import annotations

from pathlib import Path

from modules import test_panel, work_queue

ROOT = Path(__file__).resolve().parents[1]


def test_an_experiment_goes_on_after_a_restart(tmp_path: Path) -> None:
    test_panel.remember_running(tmp_path, ["E.1", "1.5.21", "9.9.9"], "all")
    found = test_panel.interrupted(tmp_path)
    assert found is not None and found["codes"] == ["E.1", "1.5.21"]
    assert (tmp_path / test_panel.RUNNING_FILE).exists()


def test_the_installation_leaves_out_what_grows_beside_the_queue() -> None:
    raw = (ROOT / "helper" / "install_helper.bat").read_bytes()
    assert b"\n" not in raw.replace(b"\r\n", b"")
    text = raw.decode("cp1252")
    line = next(row for row in text.splitlines()
                if row.startswith('robocopy "%SHARE%" "%APP%" /MIR'))
    queue = work_queue.Queue(Path("helper") / work_queue.QUEUE_NAME)
    for folder in (work_queue.QUEUE_NAME, work_queue.data_root(queue).name,
                   "kt_code"):
        assert f" {folder} " in line, folder
    assert 'rd /s /q "%APP%\\helper\\kt_data"' in text
    assert 'rd /s /q "%APP%\\helper\\kt_code"' in text


def test_the_program_keeps_its_own_copies_of_run_code_in_kt_code() -> None:
    source = (ROOT / "modules" / "work_queue.py").read_text(encoding="utf-8")
    assert 'queue.root.parent / "kt_code"' in source


def test_the_github_copy_leaves_them_out_too() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "github_export", ROOT / "tools" / "github_export.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert {"kt_work", "kt_data", "kt_code"} <= module.SKIPPED_FOLDERS
