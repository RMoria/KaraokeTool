"""v1.0.201: M.3 clears up (commands taken away when done, the rest
aside), K.6 takes its videos from the register, the listing of the
videos by the computer of the storage."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

from modules import housekeeping as hk


def test_the_version_is_201() -> None:
    from modules import __version__, HELPER_VERSION

    assert __version__ == "1.0.201"
    assert HELPER_VERSION == "1.0.197"          # the helper stays


def _old(path: Path, days: float) -> Path:
    moment = time.time() - days * 86400
    os.utime(path, (moment, moment))
    return path


def test_receipts_go_and_commands_stay(tmp_path) -> None:
    commands = tmp_path / "commands"
    commands.mkdir()
    for name in ("start.taken.1.json", "install.taken.2.json",
                 "install.refused.3.json", "after_update.taken.4.json"):
        (commands / name).write_text("{}")
    for name in ("start.json", "status.json", "start.done.json"):
        (commands / name).write_text("{}")
    assert hk.receipts(commands) == 4
    assert sorted(p.name for p in commands.iterdir()) == [
        "start.done.json", "start.json", "status.json"]
    hk.done_with(commands / "start.json")
    hk.done_with(commands / "start.json")       # gone already: no fault
    assert not (commands / "start.json").exists()


def test_older_updates_go_aside_the_newest_and_running_stay(tmp_path):
    updates = tmp_path / "updates"
    (updates / "private_backups").mkdir(parents=True)
    for version in ("1.0.197", "1.0.198", "1.0.199", "1.0.200"):
        (updates / f"KaraokeTool_v{version}.zip").write_text("x")
        (updates / "private_backups" /
         f"KaraokeTool_private_relay_v{version}.zip").write_text("x")
    old = hk.old_updates(updates, "1.0.198")
    assert sorted(p.name for p in old) == [
        "KaraokeTool_private_relay_v1.0.197.zip",
        "KaraokeTool_v1.0.197.zip"]               # 198 runs: it stays
    old = hk.old_updates(updates, "1.0.200")
    assert {p.name for p in old if p.parent == updates} == {
        "KaraokeTool_v1.0.197.zip", "KaraokeTool_v1.0.198.zip"}


def test_old_logs_and_left_overs(tmp_path) -> None:
    logs = tmp_path / "logs"
    (logs / "helpers").mkdir(parents=True)
    (logs / "2026-10-01.log").write_text("x")
    _old(logs / "2026-10-01.log", 60)
    (logs / "2026-12-01.log").write_text("x")
    (logs / "tests_running.json").write_text("{}")
    _old(logs / "tests_running.json", 60)       # state, not a log
    (logs / "helpers" / "w1.txt").write_text("x")
    _old(logs / "helpers" / "w1.txt", 40)
    assert [p.name for p in hk.old_logs(logs)] == ["2026-10-01.log",
                                                   "w1.txt"]
    queue = tmp_path / "kt_work"
    (queue / "_parked_run26").mkdir(parents=True)
    _old(queue / "_parked_run26", 10)
    (queue / "_parked_new").mkdir()
    (queue / "c11_voorbereid.json").write_text("{}")
    assert [p.name for p in hk.left_overs(queue)] == [
        "_parked_run26", "c11_voorbereid.json"]


def test_clear_moves_aside_beside_the_program(tmp_path) -> None:
    root = tmp_path / "Tools" / "KaraokeTool"
    queue = root / "helper" / "kt_work"
    (queue / "commands").mkdir(parents=True)
    (queue / "commands" / "stop.taken.1.json").write_text("{}")
    (queue / "c11_voorbereid.json").write_text("{}")
    (root / "updates").mkdir()
    for version in ("1.0.198", "1.0.199", "1.0.200"):
        (root / "updates" / f"KaraokeTool_v{version}.zip").write_text("x")
    logs = root / "logs"
    logs.mkdir()
    counts = hk.clear(root, logs, queue, "1.0.200")
    assert counts == {"receipts": 1, "updates": 1, "logs": 0,
                      "left_overs": 1}
    aside = tmp_path / "Tools" / "_to_delete" / \
        f"clear_up_{time.strftime('%Y%m%d')}"
    assert (aside / "updates" / "KaraokeTool_v1.0.198.zip").exists()
    assert (aside / "helper" / "kt_work" / "c11_voorbereid.json").exists()


def test_m3_once_a_day(tmp_path, monkeypatch) -> None:
    from modules import work_queue

    root = tmp_path / "KaraokeTool"
    (root / "config").mkdir(parents=True)
    context = SimpleNamespace(paths=SimpleNamespace(
        root=root, config_dir=root / "config", logs_dir=root / "logs"))
    monkeypatch.setattr(work_queue, "queue_for", lambda context: SimpleNamespace(
        root=tmp_path / "queue"))
    assert hk.run_once(context) is not None
    assert hk.run_once(context) is None          # done today
    assert hk.run_once(context, force=True) is not None
    state = json.loads((root / "config" / hk.STATE).read_text())
    assert "receipts" in state["counts"]


def test_commands_are_taken_away_not_kept() -> None:
    root = Path(__file__).resolve().parents[1]
    for name in ("modules/self_update.py", "modules/gui.py",
                 "private/remote_start/__init__.py"):
        path = root / name
        if path.exists():
            source = path.read_text(encoding="utf-8")
            assert ".taken." not in source and "refused." not in source, \
                name
    assert "keep_clearing(context)" in (root / "modules/gui.py").read_text(
        encoding="utf-8")


def test_k6_takes_its_videos_from_the_register(tmp_path, monkeypatch):
    from modules import karafun_check, song_db
    from modules import video_parseq_check as k6

    config = tmp_path / "config"
    config.mkdir()
    db = song_db.connect(song_db.path_of(config))
    song_db.put(db, song_db.KARAFUN, {"karafun/a.mp4": {"complete": "yes"},
                                      "karafun/b.mp4": {"complete": ""}})
    db.close()
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=config))

    def no_listing(*args, **kwargs):
        raise AssertionError("listed the storage")

    monkeypatch.setattr(karafun_check, "karafun_videos", no_listing)
    queue = SimpleNamespace(root=tmp_path / "q")
    seen = []
    monkeypatch.setattr(karafun_check, "_kept_path",
                        lambda queue, key: seen.append(key) or
                        tmp_path / "none.json")
    assert k6.rest_videos(queue, tmp_path / "videos", context=context) == {}
    assert seen == ["karafun/b.mp4"]             # only the one not at 100


def test_the_listing_is_a_task_of_the_storage(tmp_path, monkeypatch):
    from modules import karafun_check, storage_host

    assert "k_listing" in storage_host.TASKS
    (tmp_path / "karafun" / "x").mkdir(parents=True)
    (tmp_path / "karafun" / "x" / "a.mp4").write_bytes(b"0")
    (tmp_path / "other.mp4").write_bytes(b"0")
    assert sorted(karafun_check.listing(str(tmp_path))["keys"]) == [
        "karafun/x/a.mp4", "other.mp4"]
    asked = []
    monkeypatch.setattr(storage_host, "ask", lambda context, task, args,
                        cancelled, code: asked.append(task) or
                        {"keys": ["karafun/x/a.mp4", "other.mp4"]})
    found = karafun_check.karafun_videos(tmp_path, context=object())
    assert asked == ["k_listing"]
    assert found == [tmp_path / "karafun" / "x" / "a.mp4"]
    # no computer of the storage: the program lists itself
    monkeypatch.setattr(storage_host, "ask", lambda *a, **k: None)
    assert karafun_check.karafun_videos(tmp_path, context=object()) == [
        tmp_path / "karafun" / "x" / "a.mp4"]
