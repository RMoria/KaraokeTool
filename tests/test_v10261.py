"""v1.0.261: the language model gets the rules for an open word (OCR may
be wrong; the lyrics' word "probably this"; another way to write it kept;
never a misspelling); answers of before are asked again."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location(
        "llm_host", ROOT / "tools" / "llm_host.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


def test_old_answers_are_asked_again(tmp_path) -> None:
    import os
    import time

    script = _script()
    opened = tmp_path / "cd_a.json"
    opened.write_text("{}", encoding="utf-8")
    target = tmp_path / "ans.json"
    target.write_text(json.dumps({"answers": {}, "v": 2}), encoding="utf-8")
    later = time.time() + 10
    os.utime(target, (later, later))
    assert not script._answered(opened, target)
    target.write_text(json.dumps({"answers": {}, "v": script.MARKED}),
                      encoding="utf-8")
    os.utime(target, (later, later))
    assert script._answered(opened, target)


def test_a_correction_two_chose_is_taken() -> None:
    from modules import open_words

    line = {"start": 1.0, "words": []}
    word = {"text": "maI", "x0": 5}
    line["words"].append(word)
    key = open_words.cd_word_id(line, word)
    song = {"lines": [line]}
    one = {"answers": {key: {"choice": "man", "votes": 1}}}
    assert open_words.cd_settle(song, one) == 0
    two = {"answers": {key: {"choice": "man", "votes": 2}}}
    assert open_words.cd_settle(song, two) == 1
    assert word["text"] == "man"


def test_a_stopped_task_leaves_the_queue(tmp_path) -> None:
    from modules import llm_trial, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.jobs / "t.json").write_text(json.dumps(
        {"id": "t", "run": "r1", "label": "C.16 LLM"}), encoding="utf-8")
    assert llm_trial.withdraw_task(queue, "t")
    assert not (queue.jobs / "t.json").exists()
    assert not llm_trial.withdraw_task(queue, "gone")
