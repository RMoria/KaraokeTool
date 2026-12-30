"""v1.0.302: the Qwen models together in C.16 - each model answers the
groups of words E.29 found it best at, in runs of two hours on the card
(9B : 35B = 4 : 1, 35B with nothing beside it and only with memory free),
7B and 9B in batches on the processors (9B only with 12 GB or more); a
file is done only when all its words were asked; only rounds a C.16C
computer could take make its batches give way."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_groups_of_words() -> None:
    from tools import llm_host

    assert llm_host.group_of({"read": "hond", "offered": ["hond"]}) == "none"
    assert llm_host.group_of({"read": "zon", "lyrics": "zon"}) == "same"
    assert llm_host.group_of({"read": "rnaan", "lyrics": "maan"}) == "differ"


def _open(base: Path, name: str, words: list) -> None:
    (base / "open").mkdir(parents=True, exist_ok=True)
    (base / "open" / name).write_text(json.dumps({"words": words}))


def test_runs_by_group_finish_a_file_together(tmp_path, monkeypatch) -> None:
    from tools import llm_host

    words = [{"id": "1", "read": "zon", "lyrics": "zon",
              "offered": ["zon", "zon"]},
             {"id": "2", "read": "rnaan", "lyrics": "maan", "why": "differs",
              "offered": ["rnaan", "maan"]}]
    _open(tmp_path, "cd_a.json", words)
    asked = []

    def choice(item):
        asked.append(item["id"])
        return item["offered"][-1]

    monkeypatch.setattr(llm_host, "neutral_choice", choice)
    monkeypatch.setattr(llm_host, "phase", lambda text: None)
    task = {"folder": str(tmp_path), "most": 100}
    first = llm_host.open_words(dict(task, groups=["same"]))
    assert first["open_words"] == 1 and asked == ["1"]
    answer = json.loads((tmp_path / "answers_llm" / "cd_a.json").read_text())
    assert answer["partial"] is True
    # the same group again: nothing left there
    again = llm_host.open_words(dict(task, groups=["same"]))
    assert again["open_words"] == 0
    # the other group finishes the file
    last = llm_host.open_words(dict(task, groups=["differ"]))
    assert last["open_words"] == 1 and asked == ["1", "2"]
    answer = json.loads((tmp_path / "answers_llm" / "cd_a.json").read_text())
    assert answer["partial"] is False and set(answer["answers"]) == {"1", "2"}
    # a run of all groups finds nothing more
    assert llm_host.open_words(task)["open_words"] == 0


def test_an_ungrouped_run_takes_what_a_group_run_left(tmp_path,
                                                      monkeypatch) -> None:
    from tools import llm_host

    words = [{"id": "1", "read": "zon", "lyrics": "zon",
              "offered": ["zon", "zon"]},
             {"id": "2", "read": "x", "offered": ["x", "y"]}]
    _open(tmp_path, "cd_b.json", words)
    monkeypatch.setattr(llm_host, "neutral_choice",
                        lambda item: item["offered"][0])
    monkeypatch.setattr(llm_host, "phase", lambda text: None)
    task = {"folder": str(tmp_path), "most": 100}
    assert llm_host.open_words(dict(task, groups=["same"]))["open_words"] \
        == 1
    assert llm_host.open_words(task)["open_words"] == 1


def test_the_turn_on_the_card(tmp_path) -> None:
    from modules import llm_rounds

    seen = []
    for _ in range(5):
        model, groups = llm_rounds.next_run(tmp_path)
        seen.append(model)
        llm_rounds.after_run(tmp_path, model, groups, {"open_words": 5})
    assert seen == ["q35-9b"] * 4 + ["q35-35b"]


def test_an_empty_group_and_no_35b_fall_back(tmp_path) -> None:
    from modules import llm_rounds

    now = time.time()
    llm_rounds.after_run(tmp_path, "q35-9b", ["same"], {"open_words": 0},
                         now=now)
    assert llm_rounds.next_run(tmp_path, now=now) == ("q35-35b", ["none"])
    state = llm_rounds._cycle(tmp_path)
    state["n"] = 4
    llm_rounds._save_cycle(tmp_path, state)
    llm_rounds.after_run(tmp_path, "q35-35b", ["none"],
                         {"error": "not enough memory"}, now=now)
    state = llm_rounds._cycle(tmp_path)
    state["n"] = 4
    llm_rounds._save_cycle(tmp_path, state)
    assert llm_rounds.next_run(tmp_path, now=now) == ("q35-9b", ["none"])
    assert not llm_rounds.nothing_now(tmp_path, now=now)


def test_processor_turns(tmp_path) -> None:
    from modules import llm_cpu

    big = [llm_cpu.host_model(tmp_path, "Probook", 16.0)[0]
           for _ in range(3)]
    small = [llm_cpu.host_model(tmp_path, "Dell", 11.9)[0]
             for _ in range(2)]
    assert big == ["q35-9b", "q35-9b", "7b"] and small == ["7b", "7b"]
    statuses = [{"worker": "Probook-cpu",
                 "load": {"ram_total_mb": 16211}}]
    assert round(llm_cpu.ram_gb(statuses, "Probook")) == 16


def test_only_takeable_rounds_make_batches_give_way(tmp_path) -> None:
    from modules import llm_cpu, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.jobs / "a.json").write_text(json.dumps(
        {"id": "a", "kind": "ocr", "needs": ["ocr3", "parseq"]}))
    cans = [{"llm_cpu", "demucs"}]
    assert llm_cpu.waiting_jobs(queue, cans)[0] == 0
    assert llm_cpu.waiting_jobs(queue)[0] == 1


def test_35b_needs_memory(monkeypatch) -> None:
    from tools import llm_host

    assert llm_host.NEEDS_FREE_GB["q35-35b"] >= 8
    assert llm_host.free_gb() > 0


def test_k14_not_dutch_by_artist(tmp_path) -> None:
    import pytest

    k14 = pytest.importorskip("private.karafun_download.carnaval_youtube")
    folder = tmp_path / "carnaval_2027"
    folder.mkdir()
    rows = [{"id": "a", "file": "Band X - Song 1.mp3", "state": "here"},
            {"id": "b", "file": "Band X - Song 2.mp3", "state": "here"},
            {"id": "c", "file": "Solo Y - Song.mp3", "state": "here"},
            {"id": "d", "file": "Solo Z - Lied.mp3", "state": "here"},
            {"id": "e", "file": "Mixed W - One.mp3", "state": "here"},
            {"id": "f", "file": "Mixed W - Two.mp3", "state": "here"}]
    said = {"a": "en", "b": "en", "c": "de", "d": "en", "e": "en",
            "f": "nl"}
    countries = {"solo y": "DE", "solo z": "NL"}
    out = k14.not_dutch(rows, said, folder,
                        country=lambda artist: countries.get(artist, ""))
    moved = sorted(row["id"] for row, _why in out)
    # two of Band X go; Solo Y is German; Solo Z Dutch stays; Mixed W
    # sings in Dutch too and stays
    assert moved == ["a", "b", "c"]


def _timing(folder: Path, name: str, lyric: list, heard: list) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.json").write_text(json.dumps({
        "lyrics": True, "lyrics_wrong": False,
        "words": [[w, 1.0, True, True] for w in lyric],
        "whisper": [[w, 1.0] for w in heard]}))


def test_learning_from_what_was_heard(tmp_path, monkeypatch) -> None:
    from modules import heard_learning

    monkeypatch.setattr(heard_learning, "LEAST_SONGS", 3)
    timing = tmp_path / "timing"
    for n in range(4):
        _timing(timing, f"s{n}", ["de", "zon", "schijnt", "hier"],
                ["ondertiteling", "de", "zoon", "schijnt", "hier"])
    _timing(timing, "s9", ["de", "maan"], ["de", "maan"])
    found = heard_learning.learn(timing)
    assert found["songs"] == 5
    assert set(found["hallucinations"]) == {"ondertiteling"}
    assert found["misheard"].get("zoon|zon") == 4
    heard_learning.save(tmp_path, found)
    assert "ondertiteling" in heard_learning.learned_hallucinations(tmp_path)


def test_common_words_are_no_hallucination(tmp_path, monkeypatch) -> None:
    from modules import heard_learning

    monkeypatch.setattr(heard_learning, "LEAST_SONGS", 2)
    timing = tmp_path / "timing"
    for n in range(3):
        _timing(timing, f"a{n}", ["het", "feest"], ["het", "feest", "en"])
    for n in range(3):
        _timing(timing, f"b{n}", ["en", "bier"], ["en", "bier"])
    assert "en" not in heard_learning.learn(timing)["hallucinations"]
