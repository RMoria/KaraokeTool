"""v1.0.290: C.16 does not stop on an empty listing; a withdrawn final
round stops at once; E.17 alone on a computer; K.14 in the settings;
dialect words confirmed in a dialect song."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest


def test_the_version() -> None:
    from modules import HELPER_VERSION, __version__

    assert HELPER_VERSION >= "1.0.286"


def test_dialect_is_told_and_its_words_count(tmp_path, monkeypatch) -> None:
    from modules import dialect, language_packs

    monkeypatch.setattr(language_packs, "words_folder", lambda: tmp_path)
    monkeypatch.setattr(language_packs, "words",
                        lambda lang, **_: frozenset({"zo", "dat", "je"}))
    dialect._cache.clear()
    flemish = ("Zo zedde ge da nie gij zijt een plezant menneke "
               "zo zedde ge da")
    assert dialect.is_dialect(flemish)
    assert not dialect.is_dialect("Zo zeg je dat niet, je bent een "
                                  "leuke jongen, zo zeg je dat")
    assert "zedde" in dialect.lexicon("nl", flemish)
    assert "zedde" not in dialect.lexicon("nl", "zo zeg je dat")
    # a word coming back in two dialect songs is a dialect word
    song = flemish + " amai"
    assert dialect.learn(song, "A - X") == 0
    assert dialect.learn(song, "B - Y") >= 1
    assert "amai" in dialect.words()
    dialect._cache.clear()


def test_c16_goes_on_when_the_listing_came_back_empty(tmp_path,
                                                      monkeypatch) -> None:
    from modules import llm_rounds

    (tmp_path / "open").mkdir()
    (tmp_path / "answers_llm").mkdir()
    (tmp_path / "open" / "cd_a.json").write_text("{}")
    (tmp_path / "open" / "cd_b.json").write_text("{}")
    (tmp_path / "answers_llm" / "cd_a.json").write_text("{}")
    monkeypatch.setattr(llm_rounds, "open_task",
                        lambda context: {"folder": str(tmp_path)})
    assert llm_rounds.still_open(None, {"open_left": 0}) == 1
    assert llm_rounds.still_open(None, {"open_error": "x"}) == 1
    (tmp_path / "answers_llm" / "cd_b.json").write_text("{}")
    assert llm_rounds.still_open(None, {}) == 0


def test_an_empty_folder_is_looked_at_again(tmp_path, monkeypatch) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "llm_host_v10290",
        Path(__file__).resolve().parents[1] / "tools" / "llm_host.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setattr(script, "EMPTY_WAIT_S", 0)
    (tmp_path / "open").mkdir()
    counts = script.open_words({"folder": str(tmp_path)})
    assert counts["open_error"] and counts["open_files"] == 0


def test_a_withdrawn_final_round_stops_at_once(tmp_path) -> None:
    from modules import cdg_survey

    queue = SimpleNamespace(root=tmp_path, out_dir=lambda job_id:
                            tmp_path / "out" / job_id)
    (tmp_path / "t.json").write_text("{}")
    job = {"id": "r1", "payload": {"table": "t.json", "discs": [
        {"name": f"{n}.cdg", "file": f"gone/{n}.json"} for n in range(20)]}}
    import modules.cdg_glyphs as glyphs

    original = glyphs.Table.load
    glyphs.Table.load = classmethod(lambda cls, path: None)
    try:
        answer = cdg_survey.run_finish_round(job, queue, None)
    finally:
        glyphs.Table.load = original
    assert "r1" in answer["failed"]


def test_a_claim_keeps_its_files(tmp_path) -> None:
    from modules import cdg_survey, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    base = queue.files / "cdg_finish" / "c3"
    old = base / "20261215_142428"
    (old / "r").mkdir(parents=True)
    (old / "r" / "1.json").write_text("{}")
    job = {"id": "r", "kind": cdg_survey.FINISH_KIND, "payload": {
        "folder": (old / "r").relative_to(queue.root).as_posix(),
        "table": ""}}
    (queue.claimed / "r.json").write_text(json.dumps({"job": job}))
    cdg_survey.withdraw_finish_rounds(queue, base)
    assert (old / "r" / "1.json").exists()


def test_alone_keeps_a_computer_for_its_trial(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.alone("Dell", 1)
    assert queue.alone_host() == "Dell"
    queue.alone("")
    assert queue.alone_host() == ""


def test_k14_in_the_settings(tmp_path) -> None:
    ky = pytest.importorskip("private.karafun_download.carnaval_youtube")
    assert ky.save_searches(tmp_path, "carnaval {year}\n\nalaaf {year}") == \
        ["carnaval {year}", "alaaf {year}"]
    assert ky.save_searches(tmp_path, "  ") == list(ky.FIRST_SEARCHES)
    ky.save_plan(tmp_path, {"enabled": False})
    assert not ky.due(tmp_path, tmp_path / "q", now=1e12)
