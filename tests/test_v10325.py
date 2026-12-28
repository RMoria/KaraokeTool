"""v1.0.325: only the model's own task is waited for."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_a_listener_is_not_the_model(tmp_path) -> None:
    """24 December: two hours of waiting for a round of mixed-nl."""
    from modules import llm_trial, work_queue as wq

    queue = wq.Queue(tmp_path / "kt_work").ensure()
    (queue.claimed / "a.json").write_text(json.dumps(
        {"id": "a", "label": "#508 K.16 A - B (mixednl)"}))
    assert llm_trial.open_job(queue, "K.16") is None
    (queue.claimed / "b.json").write_text(json.dumps(
        {"id": "b", "label": "#508 K.16 LLM"}))
    assert llm_trial.open_job(queue, "K.16")["id"] == "b"
