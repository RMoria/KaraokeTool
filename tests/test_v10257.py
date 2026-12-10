"""v1.0.257: the trial separation of the installation only when something
of the separation changed."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_trial_separation_is_skipped_when_nothing_changed() -> None:
    text = (ROOT / "helper" / "install_helper.bat").read_text(
        encoding="utf-8")
    skip = text.index('fc /b "%HOME_DIR%\\selftest_now.txt"')
    trial = text.index("roformer_separate.py\" --selftest")
    assert skip < trial
    assert "pip freeze > \"%HOME_DIR%\\selftest_now.txt\"" in text
    # kept only after a trial that went well
    line = text[trial:text.index("\n", trial)]
    assert '&& copy /y "%HOME_DIR%\\selftest_now.txt"' in line
    assert text.index('del "%HOME_DIR%\\selftest_ok.txt"') < trial


def test_c16_says_when_it_is_ready(tmp_path) -> None:
    from modules import llm_rounds

    assert llm_rounds.estimate(tmp_path) == (None, "")
    llm_rounds.keep_speed(tmp_path, 9000, 1200, 40000)
    llm_rounds.keep_speed(tmp_path, 9400, 1200, 36000)
    seconds, text = llm_rounds.estimate(tmp_path, now=0.0)
    assert seconds == 9200
    assert "36000" in text and "~30" in text


def test_the_board_counts_down(monkeypatch) -> None:
    import threading

    from modules import llm_trial, test_board

    seen = []
    monkeypatch.setattr(test_board, "running",
                        lambda code, **kw: seen.append(kw))
    ended = threading.Event()
    llm_trial._count_down("C.16", "x", 3600.0, ended)
    ended.set()
    for _ in range(50):
        if seen:
            break
        threading.Event().wait(0.02)
    assert seen and 3500 < seen[0]["left_s"] <= 3600
