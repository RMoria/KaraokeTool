"""v1.0.271: KaraFun tests private, C.16 finds its task, sites.csv."""
from __future__ import annotations

import json


def test_the_karafun_tests_are_no_public_tests() -> None:
    from pathlib import Path

    from modules import experiments

    source = Path(experiments.__file__).read_text(encoding="utf-8")
    for code in ("K.1", "K.5", "K.10", "K.13"):
        assert f'TestAction("{code}"' not in source


def test_c16_finds_its_claimed_task(tmp_path) -> None:
    from types import SimpleNamespace

    from modules import llm_trial

    claimed = tmp_path / "claimed"
    jobs = tmp_path / "jobs"
    claimed.mkdir()
    jobs.mkdir()
    (claimed / "a.json").write_text(json.dumps(
        {"job": {"id": "a", "label": "C.16 LLM", "for": "Pav"},
         "token": "t"}), encoding="utf-8")
    queue = SimpleNamespace(claimed=claimed, jobs=jobs)
    assert llm_trial.open_job(queue, "C.16")["for"] == "Pav"


def test_the_sites_per_computer_in_a_sheet(tmp_path) -> None:
    from modules import lyrics_fetch

    lyrics_fetch.merge_health({"Dell": {"genius": {
        "asked": 4, "found": 3, "timeouts": 1, "seconds": 40.0}}}, tmp_path)
    assert lyrics_fetch.health_sheet(tmp_path / "s.csv", tmp_path) == 1
    text = (tmp_path / "s.csv").read_text(encoding="utf-8-sig")
    assert "Dell;genius;4;3;0;0;1;10.0" in text
