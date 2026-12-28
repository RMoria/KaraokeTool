"""v1.0.276: C.16 finds its task by its run's label; C.19 without
Roformer on a processor."""
from __future__ import annotations

import json
from pathlib import Path


def test_c16_finds_its_task_with_the_run_in_front(tmp_path) -> None:
    from types import SimpleNamespace

    from modules import llm_trial

    (tmp_path / "claimed").mkdir()
    (tmp_path / "jobs").mkdir()
    (tmp_path / "claimed" / "a.json").write_text(json.dumps(
        {"id": "a", "label": "#356 C.16 LLM", "for": "Pav"}))
    queue = SimpleNamespace(claimed=tmp_path / "claimed",
                            jobs=tmp_path / "jobs")
    assert llm_trial.open_job(queue, "C.16")["for"] == "Pav"
    assert llm_trial.open_job(queue, "C.1") is None


def test_no_singing_no_karaoke(tmp_path) -> None:
    from modules import carnaval_listen, carnaval_mp3

    rows = carnaval_mp3.plan([(Path("Mozart's march from Amadeus on "
                                    "harpsichord - Le nozze.mp3"),
                               4_000_000)], None, tags=lambda p: "x")
    assert rows[0]["why"] == "instrumental"
    folder = tmp_path / "carnaval_mp3"
    folder.mkdir()
    (folder / "a.mp3").write_text("x")
    assert carnaval_listen.aside(folder / "a.mp3", "instrumental")
    assert not (folder / "a.mp3").exists()
    assert list((tmp_path / "_to_delete").rglob("a.mp3"))
