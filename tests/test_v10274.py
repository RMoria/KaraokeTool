"""v1.0.274: E.23 only when what it measures changed."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_stamp_follows_the_question(tmp_path) -> None:
    from modules import llm_rules_trial

    stamp = llm_rules_trial.question_stamp(ROOT)
    assert stamp == llm_rules_trial.question_stamp(ROOT)
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "llm_host.py").write_text("other")
    assert llm_rules_trial.question_stamp(tmp_path) != stamp
    assert llm_rules_trial.due_after_update(tmp_path, stamp)
    assert not llm_rules_trial.due_after_update(tmp_path, stamp)


def test_own_rounds_only_of_its_own_kinds() -> None:
    source = (ROOT / "modules" / "work_queue.py").read_text(
        encoding="utf-8")
    assert 'if job.get("kind") not in handlers:' in source
