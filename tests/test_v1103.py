"""v1.0.103: C.3's learning in a process of its own."""
from __future__ import annotations

import inspect
import json

from modules import cdg_glyphs, cdg_learn_child, cdg_survey


def test_the_learning_runs_apart(tmp_path) -> None:
    table_file = tmp_path / "table.json"
    cdg_glyphs.Table().save(table_file)
    job = tmp_path / "job.json"
    job.write_text(json.dumps({"table": str(table_file),
                               "discs_folder": str(tmp_path),
                               "items": [{"disc": "x.cdg"}]}))
    said = []
    assert cdg_learn_child.learn_job(job, say=said.append) == 0
    assert said[-1] == "1 1" and table_file.exists()
    source = inspect.getsource(cdg_survey.final_pass)
    assert "LEARN_APART" in source and "learn_apart(" in source
    from modules import gui

    assert "LEARN_APART = True" in inspect.getsource(gui.run_gui)
