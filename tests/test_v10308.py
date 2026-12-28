"""v1.0.308: C.16 runs go for a real number of words (about two hours at
the model's pace, two hours a goal and not a hard edge), and the helper's
window says the model, its words and what is still open - for C.16C too."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_the_words_of_a_run(tmp_path) -> None:
    from modules import llm_rounds as r

    assert r.run_words(tmp_path, "q35-35b") == r.DEFAULT_WORDS
    assert r.left_of(tmp_path, ["none"]) is None
    r.keep_speed(tmp_path, 7200, 300, 40900, model="q35-35b",
                 groups=["none"], words=1500)
    r.keep_speed(tmp_path, 3600, 100, 2000, model="q35-9b",
                 groups=["same"], words=1800)
    r.keep_speed(tmp_path, 30, 1, 2000, model="q35-9b", groups=["same"],
                 words=5)                        # too short to count
    r.keep_speed(tmp_path, 7000, 200, 900)       # before 1.0.308
    assert r.run_words(tmp_path, "q35-35b") == 1500
    assert r.run_words(tmp_path, "q35-9b") == 3600
    assert r.left_of(tmp_path, ["none"]) == 40900
    assert r.left_of(tmp_path, ["same"]) == 2000
    assert r.SAFETY_S > r.RUN_S


def test_a_short_9b_run_by_its_words(tmp_path) -> None:
    from modules import llm_rounds as r

    r.after_run(tmp_path, "q35-9b", ["same"], {"open_words": 1900},
                now=1000.0, seconds=60, most=2000)
    assert r._cycle(tmp_path)["collect"] == {}
    r.after_run(tmp_path, "q35-9b", ["same"], {"open_words": 300},
                now=1000.0, seconds=7300, most=2000)
    assert "same" in r._cycle(tmp_path)["collect"]


def test_what_the_window_says() -> None:
    from modules import llm_cpu, llm_rounds as r
    from tools import llm_host

    label = r.run_label("q35-35b", ["none"])
    assert label.startswith("35B (") and label.endswith(")")
    said = llm_host.open_phase({"label": label, "left": 40900}, 371, 2000)
    assert "35B" in said and "371" in said and "2000" in said
    assert "40.900" in said and "1000000" not in said
    plain = llm_host.open_phase({}, 3, 10)
    assert "3" in plain and "10" in plain
    job = llm_cpu.batch_job(ROOT, {"folder": "x"}, "Probook", 1200,
                            model="q35-9b", groups=["same", "none"])
    task = job["payload"]["args"]["data"]["rounds"]["open_words"]
    assert task["label"].startswith("9B (") and task["most"] == 1200


def test_a_run_asks_its_number(tmp_path) -> None:
    import inspect

    from modules import llm_rounds as r

    source = inspect.getsource(r.run)
    assert "most=most" in source and "seconds=SAFETY_S" in source
    assert "10 ** 6" not in source
