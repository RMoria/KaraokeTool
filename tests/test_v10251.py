"""v1.0.251: the script's progress where the helper's window looks; C.16
rounds that stay under the three hours of a script."""
from __future__ import annotations

from pathlib import Path


def test_the_phase_goes_to_the_helpers_folder(monkeypatch, tmp_path) -> None:
    from modules import helper_script

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert helper_script.phase_path(Path("x/code/abc")) == \
        tmp_path / "KaraokeToolHelper" / helper_script.PHASE_FILE
    monkeypatch.delenv("LOCALAPPDATA")
    assert helper_script.phase_path(tmp_path / "app") == \
        tmp_path / helper_script.PHASE_FILE


def test_a_c16_round_stays_under_the_scripts_limit() -> None:
    from modules import helper_script, llm_rounds

    # 1.1 s a word and the model fetched: well under the limit
    assert llm_rounds.OPEN_MOST * 1.1 + 1800 < helper_script.TIMEOUT_S


def test_a_kept_computer_takes_its_own_tasks_in_one_lane() -> None:
    source = (Path(__file__).resolve().parents[1] / "tools" /
              "helper.py").read_text(encoding="utf-8")
    assert "_own_task_waiting(queue)" in source
    assert 'job.get("class") != "storage:script"' in source
