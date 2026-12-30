"""v1.0.346: the helpers know the rounds of E.34 and E.35; one reader that
does not work stops itself alone."""
from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest


def test_version():
    from modules import __version__

    assert __version__


def test_the_helpers_know_the_new_rounds():
    from modules import own_reader, queue_jobs, word_set

    found = queue_jobs.handlers()
    assert found[word_set.MAKE] is word_set.make_round
    assert found[word_set.READ] is word_set.read_round
    assert found[own_reader.JOB_KIND] is own_reader.run_round


def test_every_kind_a_test_hands_out_is_known():
    """What went wrong on 28 December: a kind handed out, known to no
    helper."""
    import importlib
    import re

    from modules import queue_jobs

    known = set(queue_jobs.handlers())
    root = Path(__file__).resolve().parents[1] / "modules"
    missing = []
    for path in sorted(root.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        names = set(re.findall(r'"kind":\s*([A-Z][A-Z_]*)\b', text))
        if not names or "run_jobs(" not in text:
            continue
        module = importlib.import_module(f"modules.{path.stem}")
        missing += [f"{path.stem}.{name}" for name in names
                    if isinstance(getattr(module, name, None), str) and
                    getattr(module, name) not in known]
    assert not missing


def test_no_room_goes_to_another_computer(tmp_path, monkeypatch):
    from modules import disk, own_reader, word_set

    queue = type("Q", (), {"root": tmp_path, "out_dir":
                           lambda self, job: tmp_path / "out" / job})()

    def full(*_a, **_k):
        raise disk.NotEnoughRoom("vol")

    monkeypatch.setattr(own_reader, "installed", full)
    found = own_reader.run_round({"id": "1", "payload": {
        "set": "x", "minutes": 1, "turn": 0}}, queue, None)
    assert found["release"] and found["no_room"]
    with zipfile.ZipFile(tmp_path / "w.zip", "w") as box:
        box.writestr("index.json", "[]")
    monkeypatch.setattr(word_set, "_open_reader", full)
    found = word_set.read_round({"id": "1", "payload": {
        "reader": "openocr2", "set": "w.zip", "from": 0, "to": 1}},
        queue, None)
    assert found["release"] and found["no_room"]


@pytest.mark.parametrize("broken", ["parseq", "glm_ocr"])
def test_a_reader_that_fails_leaves_the_others(tmp_path, monkeypatch,
                                               broken):
    from modules import word_set, work_queue

    queue = type("Q", (), {"root": tmp_path / "kt_work"})()
    folder = tmp_path / "set"
    folder.mkdir()
    with zipfile.ZipFile(folder / "test.zip", "w") as box:
        box.writestr("index.json", json.dumps(
            [{"file": "0.png", "truth": "ja", "hard": True, "kind": "cd"}]))
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "llm_host.py").write_text("x = 1")
    monkeypatch.setattr(work_queue, "queue_for", lambda _c: type(
        "Q", (), {"ensure": lambda self: queue})())
    monkeypatch.setattr(work_queue, "run_version", lambda *a, **k: "1")
    monkeypatch.setattr(word_set, "place", lambda _q: folder)
    monkeypatch.setattr(word_set, "relative", lambda _q, path: str(path))
    monkeypatch.setattr(word_set, "ready", lambda *a: True)

    def rounds(_c, _q, _v, jobs, _h, on_answer, _s, _phase):
        for job in jobs:
            if job["payload"]["reader"] == broken:
                raise work_queue.StoppedEarly("stuk\nmeer")
            on_answer({"job": job, "result": {"texts": ["ja"],
                                              "seconds": 1.0}})

    monkeypatch.setattr(word_set, "_rounds", rounds)
    context = type("C", (), {"paths": type("P", (), {"root": tmp_path})})
    text = word_set.run(context, None, lambda: False)
    assert "| rapid3 |" in text and "| openocr2 |" in text
    assert f"| {broken} |" not in text and "stuk" in text
