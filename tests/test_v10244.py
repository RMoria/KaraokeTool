"""v1.0.244: the program puts C.16 in line once a night (about 02:00)."""
from __future__ import annotations

import inspect
import json
import time


def _at(hour: int, day: int = 8) -> float:
    return time.mktime((2026, 12, day, hour, 5, 0, 0, 0, -1))


def test_c16_is_put_in_line_once_a_night(tmp_path) -> None:
    from modules import llm_rounds

    config, queue = tmp_path / "config", tmp_path / "queue"
    config.mkdir()
    assert not llm_rounds.due(config, queue, _at(23))
    assert not llm_rounds.due(config, queue, _at(14))
    assert llm_rounds.due(config, queue, _at(2))
    order = json.loads((queue / "commands" / "start.json").read_text())
    assert order["tests"] == ["C.16"]
    assert not llm_rounds.due(config, queue, _at(3))      # once a night
    assert llm_rounds.due(config, queue, _at(2, day=9))   # the next one


def test_the_window_watches_for_it() -> None:
    from modules import gui

    assert "llm_rounds.watch(self)" in inspect.getsource(
        gui.MainWindow._start_watchers) if hasattr(gui, "MainWindow") \
        else "llm_rounds.watch(self)" in inspect.getsource(gui)


def test_storage_tasks_go_while_pav_is_kept() -> None:
    from modules import storage_host

    assert '"exclusive": True' in inspect.getsource(storage_host.ask)


def test_c16_goes_on_while_words_are_open() -> None:
    from modules import llm_rounds

    source = inspect.getsource(llm_rounds.run)
    assert 'result.get("open_left")' in source and "portions.again(" in source
    assert llm_rounds.OPEN_MOST == 4000           # v1.0.251


def test_videos_first_then_discs_fewest_words_first(tmp_path,
                                                    monkeypatch) -> None:
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "tools" / "llm_host.py"
    spec = importlib.util.spec_from_file_location("llm_host", path)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    base = tmp_path / "t"
    (base / "open").mkdir(parents=True)
    for name, many in (("cd_a.json", 1), ("video_b.json", 3),
                       ("video_c.json", 1), ("x_d.json", 1)):
        (base / "open" / name).write_text(json.dumps({"words": [
            {"id": str(n), "line": "[[a]]", "offered": ["a", "b"]}
            for n in range(many)]}), encoding="utf-8")
    asked = []

    def ask(messages, most=4):
        asked.append(messages[1]["content"])
        return "b", 0.1

    monkeypatch.setattr(script, "ask", ask)
    out = script.open_words({"folder": str(base), "most": 4})
    assert out["open_words"] == 4 and out["open_left"] == 2
    assert sorted(p.name for p in (base / "answers_llm").glob("*.json")) \
        == ["video_b.json", "video_c.json"]
