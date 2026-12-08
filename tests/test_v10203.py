"""v1.0.203: K.6 does the videos not at 100 % first and only a sample of
the lines of those at 100 %; a test that went first goes first again
after a restart. (The letters: tests/test_v10200.py.)"""
from __future__ import annotations

from pathlib import Path


def test_a_video_at_100_gets_a_sample_of_its_lines() -> None:
    from modules import video_parseq_check as k6

    looks = [{"n": n, "words": ["a"]} for n in range(40)]
    looks[5]["wipe"] = [1, 2]
    chosen = k6.sample(looks)
    assert len(chosen) == k6.LINES_AT_100
    assert any(item["n"] == 5 for item in chosen)
    assert [item["n"] for item in chosen] == sorted(
        item["n"] for item in chosen)
    assert chosen[-1]["n"] >= 30                  # spread over the song
    assert k6.sample(looks[:3]) == looks[:3]


SOURCE = (Path(__file__).resolve().parents[1] / "modules" /
          "video_parseq_check.py").read_text(encoding="utf-8")


def test_the_rest_goes_first_and_only_it_looks_for_missing_lines() -> None:
    block = SOURCE[SOURCE.index("def copy_all"):]
    assert block.index('sorted(rest.items())') < block.index(
        "for v in videos]")
    assert '"gaps": rest[name]["gaps"] if name in rest else []' in block
    assert "looks = sample(looks)" in block


def test_first_is_kept_for_a_restart(tmp_path) -> None:
    from modules import test_panel

    test_panel.remember_running(tmp_path, ["C.11"], "all")
    test_panel.add_running(tmp_path, "K.6", first=True)
    test_panel.add_running(tmp_path, "E.1")
    assert test_panel.running_codes(tmp_path) == ["C.11", "K.6", "E.1"]
    assert test_panel.running_first(tmp_path) == ["K.6"]
    test_panel.done_running(tmp_path, "K.6")
    assert test_panel.running_first(tmp_path) == []


def test_a_resume_puts_the_first_ones_first() -> None:
    from modules import cdg_watch

    source = (Path(__file__).resolve().parents[1] / "modules" /
              "gui.py").read_text(encoding="utf-8")
    block = source[source.index("def _resume_tests"):]
    block = block[:block.index("def _finish_tests")]
    assert "test_panel.running_first(" in block
    assert "cdg_watch.ask(code, first=True)" in block
    assert "test_panel.add_running(logs_dir, code, first=first)" in source
    cdg_watch.ask("X.9", first=True)
    assert cdg_watch.asked_first("X.9")
    assert not cdg_watch.asked_first("K.1") and cdg_watch.is_first("K.1")
    cdg_watch.done_first("X.9")
    cdg_watch.take_asked()
