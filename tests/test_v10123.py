"""v1.0.123: a run carried on keeps its version but runs the newest
code."""
import json
import shutil
from pathlib import Path

from modules import run_code as rc
from modules import work_queue as wq
from tests.test_v1032 import _queue, _run, _wjob


def test_a_carried_on_run_takes_the_newest_code(tmp_path: Path,
                                                monkeypatch) -> None:
    queue = _queue(tmp_path)
    state = {"n": 0}

    def cancelled() -> bool:
        state["n"] += 1
        return state["n"] > 2

    _run(queue, [_wjob("a")], "1.0.31", test="1.5.14", cancelled=cancelled)
    (record,) = [json.loads(p.read_text())
                 for p in (queue.root / rc.RUNS_DIR).glob("*.json")]
    real = rc.publish_code

    def newer(root, *args, **kwargs):
        name = real(root, *args, **kwargs)
        target = Path(root) / rc.CODE_DIR / "newer"
        if not target.exists():
            shutil.copytree(Path(root) / rc.CODE_DIR / name, target)
        return "newer"

    monkeypatch.setattr(rc, "publish_code", newer)
    monkeypatch.setattr(rc, "run_round",
                        lambda job, *a, **k: {"ok": "copy"})
    shutil.rmtree(wq.data_root(queue) / "analysis", ignore_errors=True)
    _counts, answers = _run(queue, [_wjob("a")], "1.0.32", test="1.5.14")
    job = answers[0]["job"]
    assert job["version"] == "1.0.31" and job["code"] == "newer"
    assert record["code"] != "newer"


def test_the_settings_say_what_the_last_download_brought(tmp_path) -> None:
    import os
    import time

    import pytest

    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    from private import karafun_download as kd

    counts = {"new": 34, "placed_new": 34, "skip_archive": 10084,
              "skip_cdg": 32, "skip_language": 15, "units": 214}
    settings = kd.after_round(tmp_path, False, time.time(), counts)
    assert settings["result"]["new"] == 34
    assert settings["result"]["skipped"] == 10131
    text = kd.summary_text(kd.load_settings(tmp_path)["result"])
    assert "34" in text and "10131" in text
    assert kd.summary_text({"problem": "no_key"})
    assert kd.summary_text(None) == ""
