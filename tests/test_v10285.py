"""v1.0.285: C.16 passes the open files answered before without reading
them again."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location(
        "llm_host", ROOT / "tools" / "llm_host.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


def test_answered_files_are_passed_from_the_list(tmp_path, monkeypatch):
    script = _script()
    monkeypatch.setenv("COMPUTERNAME", "PAV")
    monkeypatch.setattr(script, "ask", lambda messages, most=4, lower=True:
                        ("man", 0.1))
    (tmp_path / "open").mkdir()
    for n in range(3):
        (tmp_path / "open" / f"cd_{n}.json").write_text(json.dumps(
            {"words": [{"id": "1", "line": "[[x]]", "read": "x",
                        "offered": ["x", "y"]}]}), encoding="utf-8")
    first = script.open_words({"folder": str(tmp_path)})
    assert first["open_files"] == 3
    kept = json.loads((tmp_path / "answers_llm" / "_answered_PAV.idx")
                      .read_text(encoding="utf-8"))
    assert sorted(kept) == ["cd_0.json", "cd_1.json", "cd_2.json"]
    read = []
    monkeypatch.setattr(script, "_answered", lambda path, target:
                        read.append(path) or True)
    second = script.open_words({"folder": str(tmp_path)})
    assert second["open_files"] == 0 and read == []
    # a file written anew is looked at again
    import os
    import time

    later = time.time() + 10
    os.utime(tmp_path / "open" / "cd_1.json", (later, later))
    script.open_words({"folder": str(tmp_path)})
    assert [path.name for path in read] == ["cd_1.json"]


def test_another_computers_list_counts_too(tmp_path):
    script = _script()
    answered = tmp_path / "answers_llm"
    answered.mkdir()
    (answered / "_answered_PROBOOK.idx").write_text(json.dumps(
        {"a.json": [1.0, script.MARKED], "b.json": [1.0, 1]}))
    (answered / "_answered_X.idx").write_text("not json")
    assert script._index_read(answered) == {"a.json": [1.0, script.MARKED]}
