"""v1.0.277: the model on Probook's processor, in batches of words."""
from __future__ import annotations

import json


def test_batches_of_words_towards_two_hours(tmp_path) -> None:
    from modules import llm_cpu

    assert llm_cpu.batch_words(tmp_path, "Probook") == 500
    llm_cpu.keep_speed(tmp_path, "Probook", 500, 3600)
    assert llm_cpu.batch_words(tmp_path, "Probook") == 1000
    llm_cpu.keep_speed(tmp_path, "Probook", 1000, 3600)
    assert llm_cpu.batch_words(tmp_path, "Probook") == 1500
    assert llm_cpu.batch_words(tmp_path, "Dell") == 500


def test_a_forced_computer(tmp_path) -> None:
    from modules import llm_cpu

    assert llm_cpu.forced_hosts(tmp_path) == []
    (tmp_path / llm_cpu.FORCED).write_text(json.dumps({"host": "Probook"}))
    assert llm_cpu.forced_hosts(tmp_path) == ["Probook"]
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "llm_host.py").write_text("x")
    job = llm_cpu.batch_job(tmp_path, {"folder": "f"}, "Probook", 700)
    task = job["payload"]["args"]["data"]["rounds"]["open_words"]
    assert task["most"] == 700 and task["seconds"] == llm_cpu.BATCH_S
