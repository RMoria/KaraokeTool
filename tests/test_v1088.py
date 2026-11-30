"""v1.0.88: a new last pass of C.3 takes the waiting rounds of the pass
before out of the line and works in a folder of its own, so no helper
gets a round whose files were wiped."""
from __future__ import annotations

import json

from modules import cdg_survey, work_queue


def _job(folder, name, kind, payload):
    (folder / f"{name}.json").write_text(json.dumps(
        {"id": name, "kind": kind, "payload": payload}))


def test_the_rounds_of_an_earlier_pass_leave_the_line(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    base = queue.files / "cdg_finish" / "c3"
    old_flat = base / "abc"                 # the layout up to v1.0.87
    old_flat.mkdir(parents=True)
    (old_flat / "0.json").write_text("{}")
    (base / "glyphs.json").write_text("{}")
    busy = base / "20261026_120000" / "def"
    busy.mkdir(parents=True)
    (busy / "0.json").write_text("{}")
    _job(queue.jobs, "w1", cdg_survey.FINISH_KIND,
         {"folder": "files/cdg_finish/c3/abc"})
    _job(queue.jobs, "other", "cdg_read", {})
    _job(queue.claimed, "c1", cdg_survey.FINISH_KIND,
         {"folder": "files/cdg_finish/c3/20261026_120000/def"})
    assert cdg_survey.withdraw_finish_rounds(queue, base) == 1
    assert not (queue.jobs / "w1.json").exists()
    assert (queue.jobs / "other.json").exists()
    assert not old_flat.exists() and not (base / "glyphs.json").exists()
    # the round a worker is on keeps its files
    assert (busy / "0.json").exists()


def test_each_pass_has_its_own_folder() -> None:
    import inspect

    source = inspect.getsource(cdg_survey.finish_on_helpers)
    assert "withdraw_finish_rounds(queue, base," in source
    assert 'place = base / time.strftime("%Y%m%d_%H%M%S")' in source
