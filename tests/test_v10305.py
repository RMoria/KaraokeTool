"""v1.0.305: C.16C on the processors - no batch to a computer that can
take a waiting round itself (C.19), and a batch gives way only after a
quarter of an hour at work (38 batches on Probook came back with 0 words:
each loaded the model and gave way at once)."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _job(folder: Path, name: str, needs, label="#401 C.19 x", for_=""):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps(
        {"id": name, "label": label, "needs": needs, "for": for_}))


def test_no_batch_while_the_computer_has_rounds_of_its_own(tmp_path) -> None:
    from modules import llm_cpu

    jobs = tmp_path / "jobs"
    _job(jobs, "a", ["ffmpeg", "whisper", "ram10"])
    _job(jobs, "b", ["ocr", "gpu"])
    _job(jobs, "c", ["ffmpeg"], for_="Pav")            # for one computer
    _job(jobs, "d", [], label=f"{llm_cpu.CODE} {llm_cpu.LABEL} x")
    queue = SimpleNamespace(jobs=jobs)
    needs = llm_cpu.waiting_needs(queue)
    assert len(needs) == 2
    statuses = [
        {"worker": "Probook-cpu", "can": ["llm_cpu", "ffmpeg", "whisper",
                                         "ram10", "ram12"]},
        {"worker": "Small-cpu", "can": ["llm_cpu", "ffmpeg", "whisper",
                                       "ram8"]}]
    assert llm_cpu.takeable_for(needs, statuses, "Probook") == 1
    assert llm_cpu.takeable_for(needs, statuses, "Small") == 0
    assert llm_cpu.takeable_for(needs, statuses, "Nobody") == 0
    assert llm_cpu.waiting_needs(SimpleNamespace(
        jobs=tmp_path / "none")) == []


def test_a_batch_works_a_while_before_it_gives_way(tmp_path) -> None:
    import inspect

    from modules import llm_cpu
    from tools import llm_host

    job = llm_cpu.batch_job(ROOT, {"folder": str(tmp_path)}, "Probook")
    task = job["payload"]["args"]["data"]["rounds"]["open_words"]
    assert task["give_way_after_s"] == llm_cpu.GIVE_WAY_AFTER_S == 900.0
    source = inspect.getsource(llm_host.open_words)
    assert "time.monotonic() - began >= least" in source
    assert "takeable_for(needs, statuses, host)" in \
        inspect.getsource(llm_cpu.feed)


def test_web_helpers_get_short_batches_and_keep_their_list(tmp_path) -> None:
    import inspect

    from modules import llm_cpu
    from tools import llm_host

    statuses = [{"worker": "EDE-1-cpu", "via_relay": True},
                {"worker": "Probook-cpu"}]
    assert llm_cpu.over_web(statuses, "EDE-1")
    assert not llm_cpu.over_web(statuses, "Probook")
    job = llm_cpu.batch_job(ROOT, {"folder": "x"}, "EDE-1", web=True)
    task = job["payload"]["args"]["data"]["rounds"]["open_words"]
    assert task["seconds"] == llm_cpu.WEB_BATCH_S == 2700.0
    assert task["index_every"] == 1
    task = llm_cpu.batch_job(ROOT, {"folder": "x"}, "Probook")[
        "payload"]["args"]["data"]["rounds"]["open_words"]
    assert task["seconds"] == llm_cpu.BATCH_S and "index_every" not in task
    (tmp_path / llm_cpu.SPEED).write_text(json.dumps(
        {"EDE-1~7b": [{"words": 1000, "s": 3600}]}))
    full = llm_cpu.batch_words(tmp_path, "EDE-1~7b")
    short = llm_cpu.batch_words(tmp_path, "EDE-1~7b", llm_cpu.WEB_TARGET_S)
    assert short < full
    assert llm_cpu.batch_words(tmp_path, "new", llm_cpu.WEB_TARGET_S) < \
        llm_cpu.FIRST_WORDS
    assert 'task.get("index_every")' in inspect.getsource(
        llm_host.open_words)
