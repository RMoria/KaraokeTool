"""v1.0.319: the answers waiting looked up by the computer of the storage
(no traffic on the network), and their names taken from the files'
names."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modules import open_words as ow  # noqa: E402


def _put(path: Path, data, at: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    os.utime(path, (at, at))


def test_names_from_the_file_names(tmp_path, monkeypatch) -> None:
    base = ow.home(tmp_path)
    now = time.time()
    for name in ("A - B [SC Karaoke]", "C_D"):
        _put(base / ow.OPEN / ow._file_name(ow.CD, name),
             {"name": name.replace("_", "?"), "words": []}, now - 100)
        _put(base / "answers_haiku" / ow._file_name(ow.CD, name),
             {"answers": {}}, now)
    read = []
    real = Path.read_text

    def counting(self, *a, **k):
        read.append(self.name)
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", counting)
    names = ow.waiting_answers(tmp_path, ow.CD)
    assert sorted(names) == ["A - B [SC Karaoke]", "C?D"]
    assert [n for n in read if n.startswith("cd_")] == ["cd_C_D.json"]


def test_scan_is_a_task_of_the_storage(tmp_path) -> None:
    from modules import storage_host

    assert "settle_scan" in storage_host.TASKS
    assert "settle_scan" in storage_host.NO_HOLD
    assert ow.scan(str(tmp_path)) == {"cd": [], "video": []}


def test_the_program_asks_the_storage(monkeypatch, tmp_path) -> None:
    from modules import cdg_watch, storage_host

    asked = []

    def ask(context, task, args, cancelled, code, **waits):
        asked.append((task, args, code))
        return {"cd": ["x"], "video": []}

    monkeypatch.setattr(storage_host, "ask", ask)
    got = cdg_watch.scan_on_storage(None, tmp_path / "karaokevideo")
    assert got == {"cd": ["x"], "video": []}
    assert asked[0][0] == "settle_scan" and asked[0][2] == "M.18"
    assert asked[0][1]["tools_folder"] == str(tmp_path)
    monkeypatch.setattr(storage_host, "ask", lambda *a, **k: None)
    assert cdg_watch.scan_on_storage(None, tmp_path) == {}
