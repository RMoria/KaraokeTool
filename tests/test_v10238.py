"""v1.0.238: E.18 holds an update, waits for its own task still out after
a restart (no second one), and works in a folder of its own per run."""
from __future__ import annotations

import inspect
import json
from pathlib import Path


def test_a_task_of_e18_still_out_is_found(tmp_path) -> None:
    from modules import llm_trial, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    assert llm_trial.open_job(queue) is None
    (queue.jobs / "x.json").write_text(json.dumps(
        {"id": "x", "label": "C.11 iets"}))
    (queue.claimed / "e.json").write_text(json.dumps(
        {"id": "e", "label": "E.18 LLM", "token": "t"}))
    found = llm_trial.open_job(queue)
    assert found["id"] == "e" and "token" not in found


def test_e18_reuses_its_task() -> None:
    from modules import llm_trial

    # v1.0.242: the sending is shared with E.20 (llm_trial.send)
    source = inspect.getsource(llm_trial.send)
    # v1.0.260: no longer holds an update - it goes on after a restart
    assert "update_hold.hold(" not in source
    assert "open_job(queue, code)" in source
    script = (Path(__file__).resolve().parents[1] / "tools" /
              "llm_host.py").read_text(encoding="utf-8")
    assert 'f"run_{os.getpid()}"' in script and "llama-server.exe" in script
