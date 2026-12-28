"""v1.0.293: C.16 goes on and keeps its card; K.12 gives up after two
tries; the better karaoke version without a time limit but watched; old
program files pruned at an update; lyrics of another performance noted
for the language model; C.21 lyrics by what was heard."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_c16_goes_in_line_again_when_not_taken() -> None:
    text = (ROOT / "modules" / "llm_rounds.py").read_text(encoding="utf-8")
    part = text[text.index("if isinstance(answer, str) or not answer:"):]
    part = part[:part.index("found = download_route._result")]
    assert "portions.again" in part


def test_the_card_is_kept_for_c16(tmp_path, monkeypatch) -> None:
    from modules import llm_cpu, llm_rounds, llm_trial, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path))
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    monkeypatch.setattr(llm_cpu, "words_left", lambda config_dir: True)
    monkeypatch.setattr(llm_trial, "choose_host", lambda queue: "Pav")
    # v1.0.300: only while C.16 runs
    from modules import test_board

    monkeypatch.setattr(test_board, "is_running", lambda code: True)
    assert llm_rounds.keep_card_host(context)
    assert queue.reserved()["host"] == "Pav"
    # another test's reservation is left alone
    queue.reserve("Pav", "E.23", 1)
    assert not llm_rounds.keep_card_host(context)
    assert queue.reserved()["code"] == "E.23"


def test_k12_gives_up_after_two_tries(tmp_path) -> None:
    nl = pytest.importorskip("private.karafun_download.nl_karaoke")
    assert nl.tried(tmp_path, "abc") == 1
    assert nl.tried(tmp_path, "abc") == nl.TRIES == 2


def test_the_better_karaoke_stops_only_without_progress() -> None:
    from modules import karaoke_better

    now = [0.0]
    watch = karaoke_better.Progress("Dell", clock=lambda: now[0])
    busy = {"worker": "Dell-cpu", "load": {"cpu": 80.0}}
    idle = {"worker": "Dell-cpu", "load": {"cpu": 1.0}}
    queue = SimpleNamespace(active_workers=lambda: [busy])
    now[0] = 5 * 3600.0                   # hours of work: no limit
    assert not watch.still(queue)
    queue = SimpleNamespace(active_workers=lambda: [idle])
    now[0] += karaoke_better.STILL_S - 120
    assert not watch.still(queue)
    now[0] += 240
    assert watch.still(queue)


def test_an_update_sets_old_program_files_aside(tmp_path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "self_update_v10293", ROOT / "tools" / "self_update.py")
    updater = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(updater)
    root = tmp_path / "KaraokeTool"
    for name in ("modules/a.py", "modules/old.py", "tools/karaokevideo/x.mp4",
                 "modules/__pycache__/a.pyc", "config/c.json",
                 "private/part/p.py", "private/other/q.py"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("x")
    archive = tmp_path / "v.zip"
    with zipfile.ZipFile(archive, "w") as handle:
        handle.writestr("KaraokeTool/modules/a.py", "x")
        handle.writestr("KaraokeTool/tools/t.py", "x")
        handle.writestr("KaraokeTool/private/part/new.py", "x")
    backup = tmp_path / "backup"
    # modules/old.py and private/part/p.py (that part is in the zip)
    assert updater.prune(root, [archive], backup) == 2
    assert not (root / "modules/old.py").exists()
    assert not (root / "private/part/p.py").exists()
    assert (backup / "removed/modules/old.py").exists()
    for kept in ("modules/a.py", "tools/karaokevideo/x.mp4", "config/c.json",
                 "private/other/q.py"):
        assert (root / kept).exists(), kept


def test_another_performance_is_told_to_the_model(tmp_path) -> None:
    from modules import open_words

    tools = tmp_path / "tools"
    words = [{"id": "1", "offered": ["a", "b"]}]
    open_words.write_open(tools, open_words.CD, "X - Y", words, "Z - Y")
    path = next((open_words.home(tools) / open_words.OPEN).glob("*.json"))
    assert json.loads(path.read_text(encoding="utf-8"))["lyrics_other"] \
        == "Z - Y"
    text = (ROOT / "tools" / "llm_host.py").read_text(encoding="utf-8")
    assert "another performance" in text


def test_other_artist() -> None:
    from modules import cdg_survey

    assert cdg_survey.other_name("Snollebollekes", "Gebroeders Ko")
    assert not cdg_survey.other_name("Snollebollekes", "snollebollekes")


def test_c21_looks_up_by_what_was_heard(tmp_path, monkeypatch) -> None:
    from modules import carnaval_lyrics_heard as c21

    heard = [[w, n * 0.5] for n, w in enumerate(
        ("we gaan nog lang niet naar huis " * 12).split())]
    data = {"heard": 84, "lyrics_wrong": True, "whisper": heard,
            "murmel_words": heard}
    assert c21.wanted(data) and c21.stretches(data)
    lines = ["we gaan nog lang niet naar huis"] * 12
    hit = c21.look_up(
        "De Feestband - Naar Huis", data,
        search=lambda text: [("Andere Band", "Naar Huis")],
        fetch=lambda artist, title: SimpleNamespace(
            lines=lines if artist else []))
    assert hit["artist"] == "Andere Band" and hit["other_artist"]
    # v1.0.327: the same title of any artist goes first
    hit = c21.look_up(
        "De Feestband - Naar Huis", data, search=lambda text: [],
        fetch=lambda artist, title: SimpleNamespace(lines=lines))
    assert hit["title"] == "Naar Huis" and not hit["artist"]
    assert c21.look_up(
        "X - Y", data, search=lambda text: [("A", "B")],
        fetch=lambda a, b: SimpleNamespace(lines=["iets heel anders"] * 30)
    ) is None


def test_old_extra_lanes_leave_the_list(tmp_path) -> None:
    import os
    import time

    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    ghost = queue.workers / "Nel-extra1.json"
    ghost.write_text(json.dumps({"worker": "Nel-extra1",
                                 "state": "working"}))
    past = time.time() - work_queue.STALE_EXTRA_S - 60
    os.utime(ghost, (past, past))
    (queue.workers / "Nel-cpu.json").write_text(json.dumps(
        {"worker": "Nel-cpu", "state": "waiting"}))
    queue.active_workers()
    assert not ghost.exists()
