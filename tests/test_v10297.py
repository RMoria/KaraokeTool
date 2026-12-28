"""v1.0.297: tasks for a computer with a dash in its name; no trial for
tasks; E.29, the Qwen models together on a new set."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from types import SimpleNamespace


def test_lane_or_computer() -> None:
    from modules import work_queue

    assert work_queue.is_lane_name("Pav-extra1")
    assert work_queue.is_lane_name("EDE-1PY1TM4-cpu")
    assert work_queue.is_lane_name("MainPC-program")
    assert not work_queue.is_lane_name("EDE-1PY1TM4")
    assert not work_queue.is_lane_name("Ninkear-Freek")


def test_a_task_for_a_dashed_computer_waits(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    for target, name in (("EDE-1PY1TM4", "a"), ("Pav-extra9", "b")):
        (queue.jobs / f"{name}.json").write_text(json.dumps(
            {"id": name, "kind": "storage", "for": target,
             "label": name}))
    gone = queue.fail_orphaned_pinned(silent_s=60)
    assert gone == ["b"]                 # the lost lane, not the computer
    assert (queue.jobs / "a.json").exists()


def test_tasks_are_not_a_trial(monkeypatch) -> None:
    from modules import work_queue

    seen = {}

    def run(*args, **kwargs):
        seen["jobs"] = list(args[1])
        seen["feed"] = kwargs.get("feed")
        return {}

    run.__wrapped__ = work_queue._run_jobs      # the same signature
    monkeypatch.setattr(work_queue, "_run_jobs", run)
    monkeypatch.setattr(work_queue, "is_new_test", lambda test: True)
    jobs = [{"id": str(n), "kind": "storage", "for": host,
             "payload": {"name": host}}
            for n, host in enumerate(["EDE-1PY1TM4", "Ninkear-Freek",
                                      "Ninkear-Nel"])]
    work_queue.run_jobs(None, jobs, "v", {}, lambda a: None, lambda: False,
                        test="M.16")
    assert len(seen["jobs"]) == 3 and seen["feed"] is None


def test_new_set_leaves_the_old_discs(tmp_path, monkeypatch) -> None:
    from modules import llm_combo, llm_rules_trial

    place = tmp_path / "nakijken" / "llm"
    place.mkdir(parents=True)
    (place / llm_rules_trial.SET_FILE).write_text(json.dumps(
        {"items": [{"disc": "old1"}, {"disc": "old2"}]}))
    asked = {}

    def build(db, per_kind=None, seed=0, skip_discs=()):
        asked.update(per_kind=per_kind, seed=seed, skip=set(skip_discs))
        return []

    monkeypatch.setattr(llm_rules_trial, "build_set", build)
    llm_combo.make_set(tmp_path)(None)
    assert asked["skip"] == {"old1", "old2"}
    assert asked["seed"] == llm_combo.SEED
    assert asked["per_kind"]["ocr_wrong"] == \
        2 * llm_rules_trial.PER_KIND["ocr_wrong"]


def test_combination_judged() -> None:
    from modules import llm_combo

    items = [
        {"id": "1", "read": "Hond", "lyric": "", "truth": "hand"},
        {"id": "2", "read": "zon", "lyric": "zon", "truth": "zon"},
        {"id": "3", "read": "rnaan", "lyric": "maan", "truth": "maan"},
    ]
    answers = {"7b": {"1": "hond", "2": "zoen", "3": "maan"},
               "q35-9b": {"1": "hand", "2": "zon", "3": "rnaan"},
               "q35-35b": {"1": "hand", "2": "zon", "3": "rnaan"}}
    judged = llm_combo.judge(items, answers)
    assert judged["route"]["all"] == [3, 3]
    assert judged["7b"]["all"] == [1, 3]
    assert judged["vote"]["all"] == [2, 3]
    assert judged["best"]["all"] == [3, 3]
    assert [llm_combo.group_of(i) for i in items] == ["none", "same",
                                                       "differ"]


def test_combination_report(tmp_path) -> None:
    from modules import llm_combo

    (tmp_path / llm_combo.SET_FILE).write_text(json.dumps({"items": [
        {"id": "1", "read": "a", "lyric": "a", "truth": "a"}]}))
    for model in llm_combo.MODELS:
        (tmp_path / llm_combo.result_file(model)).write_text(json.dumps(
            {"answers": {"1": "a"}}))
    text = llm_combo.report_text(tmp_path)
    assert "| q35-9b |" in text and "1/1" in text


def test_e29_is_there() -> None:
    from modules import experiments, gui, test_child

    assert "E.29" in [a.code for a in experiments.actions()]
    assert "E.29" in gui.ASIDE_HERE and "E.29" in test_child.CODES
