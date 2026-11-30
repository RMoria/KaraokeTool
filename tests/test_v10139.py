"""v1.0.139: another test's clearing leaves the folders of rounds alone
(E.7 stopped on "WinError 3") (see tests/test_v10138.py)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_a_rounds_folder_is_kept_by_another_tests_clearing(tmp_path) -> None:
    import json

    from modules import work_queue
    from modules.separation_trial import _clear_files

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    kept = queue.files / "alone" / "a1"
    gone = queue.files / "alone" / "b2"
    kept.mkdir(parents=True)
    gone.mkdir(parents=True)
    (queue.jobs / "j.json").write_text(json.dumps(
        {"id": "j", "kind": "k", "payload": {
            "folder": "../kt_work/files/alone/a1"}}))
    assert work_queue._from_files("files/alone/a1") == "files/alone/a1"
    import os
    import time

    old = time.time() - 2 * 86400
    for folder in (kept, gone):
        os.utime(folder, (old, old))
    young = queue.files / "alone" / "c3"
    young.mkdir()
    _clear_files(queue, "alone")
    assert young.is_dir()
    assert kept.is_dir() and not gone.exists()
