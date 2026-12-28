"""v1.0.340: no words of the language model asked again, the store's index
beside the program, what most listeners heard."""
from __future__ import annotations

import json

from tools import llm_host


def test_version():
    from modules import __version__

    assert __version__


def test_an_answer_that_is_no_word():
    odd = llm_host.garbled
    assert odd("alyticsalz\xadieruntime", ["a", "b"], "a line")
    assert odd("放矢放矢", ["a", "b"], "a line")
    assert odd("availabilityabilityabilityabilityability", ["a"], "a line")
    assert odd("dddddddddddd", ["a"], "a line")
    assert not odd("Kanis", ["kanes", "Kanes"], "a line")
    assert not odd("mañana", ["manana"], "hasta")
    assert not odd("na-na-na-na-na-na", ["na-na-na-na-na-na"], "")


def _task(tmp_path, count):
    base = tmp_path / "taak"
    (base / "open").mkdir(parents=True)
    for number in range(count):
        (base / "open" / f"cd_{number}.json").write_text(json.dumps(
            {"name": str(number), "words": [
                {"id": f"{number}.1", "read": "hause", "line": "my [[hause]]",
                 "offered": ["hause", "house"], "why": "reader"}]}),
            encoding="utf-8")
    return base


def test_the_model_starts_anew_when_it_gives_no_words(tmp_path, monkeypatch):
    base = _task(tmp_path, 8)
    state = {"broken": False, "asked": 0, "started": 0}

    def ask(_messages, *_a, **_k):
        state["asked"] += 1
        if state["asked"] == 3:
            state["broken"] = True
        return ("放矢放矢" if state["broken"] else "house"), 0.1

    def again():
        state["started"] += 1
        state["broken"] = False
        return True

    monkeypatch.setattr(llm_host, "ask", ask)
    monkeypatch.setattr(llm_host, "RESTART", [again])
    monkeypatch.setattr(llm_host, "GARBLED",
                        {"row": 0, "all": 0, "again": 0})
    counts = llm_host.open_words({"folder": str(base)})
    assert state["started"] == 1 and counts["open_garbled"] == 3
    given = [json.loads(path.read_text(encoding="utf-8")) for path in
             (base / "answers_llm").glob("cd_*.json")]
    assert len(given) == 8
    # nothing odd is kept; the two before the start anew are asked later
    assert sum(len(one["answers"]) for one in given) == 6
    assert sum(one["partial"] for one in given) == 2
    assert "放" not in json.dumps(given, ensure_ascii=False)


def test_what_was_no_word_is_asked_again(tmp_path):
    path = tmp_path / "a.json"
    path.write_text(json.dumps({"v": llm_host.MARKED, "asked": ["1", "2"],
                                "answers": {"1": {"choice": "house"},
                                            "2": {"choice": "放矢放矢"}}}),
                    encoding="utf-8")
    assert llm_host._earlier(path)["asked"] == {"1"}


def test_the_index_reads_a_result_once(tmp_path, monkeypatch):
    from modules import result_store as rs

    folder = tmp_path / rs.KINDS[0] / "aa" / "bb"
    folder.mkdir(parents=True)
    (folder / rs.META).write_text(json.dumps({"kind": rs.KINDS[0],
                                              "bytes": 5}), encoding="utf-8")
    rs.write_index(tmp_path)
    (folder / rs.META).write_text("not json any more", encoding="utf-8")
    assert [entry["bytes"] for entry in rs.entries(tmp_path)] == [5]


def test_the_word_most_listeners_heard():
    from modules import carnaval_listen

    whisper = [["ik", 0.0], ["mis", 0.5], ["je", 1.0]]
    other = [["ik", 0.0], ["kus", 0.5], ["je", 1.0]]
    words = carnaval_listen.from_both(whisper, other, {"parakeet": other})
    assert [word[0] for word in words] == ["ik", "kus", "je"]
    assert words[1][1] == 0.5


def test_a_task_of_the_storage_is_for_the_helper_of_before():
    from pathlib import Path

    from modules import storage_host, work_queue

    text = Path(storage_host.__file__).read_text(encoding="utf-8")
    assert '"helper": work_queue.FIRST_OWN_HELPER' in text
    assert not work_queue.too_new({"helper": work_queue.FIRST_OWN_HELPER},
                                  "1.0.300")
