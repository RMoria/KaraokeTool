"""v1.0.269: dark mode, C.16's subversion, E.23 after an update, V.1."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_dark_mode_is_on_until_turned_off(tmp_path) -> None:
    from modules import dark_mode

    assert dark_mode.is_on(tmp_path) and dark_mode.is_on(None)
    dark_mode.remember(tmp_path, False)
    assert not dark_mode.is_on(tmp_path)
    dark_mode.remember(tmp_path, True)
    assert dark_mode.is_on(tmp_path)


def test_the_blocks_keep_dark_text() -> None:
    from modules import helper_window

    assert "color:#111111" in helper_window.CHIP_BUSY
    gui = (ROOT / "modules" / "gui.py").read_text(encoding="utf-8")
    assert gui.count("color:#111111") >= 5
    assert "dark_mode.apply(app" in gui


def test_c16_says_its_subversion(tmp_path) -> None:
    from modules import llm_rounds

    assert llm_rounds.subversion(ROOT) == "C.16.4"
    assert llm_rounds.subversion(tmp_path) == "C.16"


def test_e23_once_after_an_update(tmp_path) -> None:
    from modules import llm_rules_trial

    assert llm_rules_trial.due_after_update(tmp_path, "1.0.269")
    assert not llm_rules_trial.due_after_update(tmp_path, "1.0.269")
    assert llm_rules_trial.due_after_update(tmp_path, "1.0.270")
    (tmp_path / "held_tests.json").write_text(json.dumps({"E.23": "x"}))
    assert not llm_rules_trial.due_after_update(tmp_path, "1.0.271")


def test_other_videos_and_their_makers() -> None:
    from modules import video_check as k

    assert k.maker_of("pop/A - B [Sing King].mp4") == "Sing King"
    assert k.maker_of("Zoom/A - B.mp4") == "Zoom"
    assert k.maker_of("x.mp4", {"x.mp4": "KaraFun"}) == "KaraFun"
    rows = [{"video": "A - B [SK].mp4", "words": 10, "confirmed": 9,
             "complete": "yes"},
            {"video": "C - D [SK].mp4", "words": 10, "confirmed": 5},
            {"video": "E - F [Zoom].mp4"}]
    assert k.by_maker(rows) == [["SK", 2, 2, 1, 20, 14, "70.0"],
                                ["Zoom", 1, 0, 0, 0, 0, ""]]
