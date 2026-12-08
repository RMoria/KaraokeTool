"""v1.0.249: a computer kept for one task closes its extra lanes; the
helper shows what the language model does; E.22 - learning the timing from
the program's own measurements."""
from __future__ import annotations

import inspect
import json


def test_a_kept_computer_closes_its_extra_lanes() -> None:
    import importlib.util
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "tools" /
              "helper.py").read_text(encoding="utf-8")
    assert "kept = queue.reserved()" in source
    from modules import work_queue

    assert not hasattr(work_queue, "ASIDE_TESTS")
    assert importlib


def test_the_script_says_what_it_does(tmp_path, monkeypatch) -> None:
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "tools" / "llm_host.py"
    spec = importlib.util.spec_from_file_location("llm_host", path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    where = tmp_path / "script_phase.json"
    monkeypatch.setenv("KT_PHASE", str(where))
    script.phase("titles 1/10")
    assert json.loads(where.read_text())["text"] == "titles 1/10"
    from modules import helper_script

    assert "KT_PHASE" in inspect.getsource(helper_script.script)


def _entry(starts, hand, heard=1.0):
    return {"starts": starts, "hand": hand, "diagnosis": {"lines": [
        {"heard": heard, "gap_before": 3.0, "quality": "high"}
        for _ in starts]}}


def test_e22_learns_a_shift_and_holds_it_apart() -> None:
    from modules import timing_learn

    results = {}
    for n in range(8):
        hand = [10.0 * i + n for i in range(15)]
        made = [h - 0.4 for h in hand]          # always 0.4 s early
        results[f"song{n}|baseline|1.0.47"] = _entry(made, hand)
        results[f"song{n}|baseline|1.0.40"] = _entry(hand, hand)  # older
    songs = timing_learn.newest(results)
    assert len(songs) == 8
    found = timing_learn.judge({"jamendo": songs, "own": songs})
    half = found["jamendo"]["half_1"]
    assert half["none"]["within"] == 0.0
    assert half["one_shift"]["within"] == 100.0
    assert half["one_shift"]["shift"] == -0.4
    assert found["jamendo_on_own"]["per_kind"]["within"] == 100.0


def test_e22_is_a_test_beside_the_others() -> None:
    from modules import experiments, gui

    assert "E.22" in [action.code for action in experiments.actions()]
    assert "E.22" in gui.ASIDE_HERE


def test_a_kept_task_has_a_colour_of_its_own() -> None:
    from modules import helper_window, work_queue

    assert helper_window.EXCLUSIVE_COLOUR
    assert '"exclusive": bool(' in inspect.getsource(work_queue.Queue.status)
    assert "EXCLUSIVE_COLOUR" in inspect.getsource(
        helper_window) and "setBackground" in inspect.getsource(helper_window)
