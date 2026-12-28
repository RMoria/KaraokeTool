"""v1.0.316: the reviewers' answers taken by the program at once (a
ledger of what was taken, one listing per folder), the answers to videos
too; a disc whose open words are no text goes to no reviewer."""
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


def _write(path: Path, data, at: float) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    os.utime(path, (at, at))


def test_waiting_and_ledger(tmp_path) -> None:
    base = ow.home(tmp_path)
    now = time.time()
    for name in ("A", "B", "C"):
        _write(base / ow.OPEN / f"cd_{name}.json",
               {"name": name, "words": []}, now - 100)
    _write(base / "answers_haiku" / "cd_A.json", {"answers": {}}, now - 10)
    _write(base / "answers_codex" / "cd_B.json", {"answers": {}}, now - 200)
    _write(base / "answers_haiku" / "video_A.json", {"answers": {}}, now)
    assert ow.waiting_answers(tmp_path, ow.CD) == ["A"]
    ow.mark_settled(tmp_path, ow.CD, ["A"])
    assert ow.waiting_answers(tmp_path, ow.CD) == []
    # a later answer is taken again
    _write(base / "answers_codex" / "cd_A.json", {"answers": {}},
           time.time() + 60)
    assert ow.waiting_answers(tmp_path, ow.CD) == ["A"]


def test_unreadable() -> None:
    junk = [{"why": "unknown", "read": r} for r in ("D", ">Y", "-", "Dw")]
    assert ow.unreadable(junk * 6)
    assert not ow.unreadable(junk * 4)                  # too few
    words = [{"why": "unknown", "read": "hello"}] * 30
    assert not ow.unreadable(words)                     # read as words
    assert ow.rubbish(">Y") and ow.rubbish("D") and ow.rubbish("l|l")
    assert not ow.rubbish("don't") and not ow.rubbish("(INSTRUMENTAL")


def test_keep_unreadable(tmp_path) -> None:
    ow.keep_unreadable(tmp_path, "X", [{"why": "unknown"}] * 3)
    path = ow.home(tmp_path) / ow.UNREADABLE
    assert json.loads(path.read_text(encoding="utf-8"))["X"]["unknown"] == 3
    ow.keep_unreadable(tmp_path, "X", [])
    assert "X" not in json.loads(path.read_text(encoding="utf-8"))


def test_cd_unreadable_goes_to_no_reviewer(tmp_path, monkeypatch) -> None:
    from modules import cdg_survey

    discs = tmp_path / "videos" / "karaokecd"
    discs.mkdir(parents=True)
    song = {"lines": [{"start": 1.0, "words": [
        {"text": t, "x0": i, "x1": i + 1, "why": "unknown"}
        for i, t in enumerate(["D", ">Y", "-", "Dw"] * 6)]}]}
    monkeypatch.setattr(cdg_survey, "readers_confirm", lambda *a: 0)
    row: dict = {}
    cdg_survey.with_task(discs, discs / "S.cdg", song, {}, row)
    tools = tmp_path
    assert row["unreadable"] == "yes"
    assert not (ow.home(tools) / ow.OPEN / "cd_S.json").exists()
    assert "S" in json.loads((ow.home(tools) / ow.UNREADABLE).read_text(
        encoding="utf-8"))


def test_video_settle(tmp_path, monkeypatch) -> None:
    from modules import song_store, video_check

    videos = tmp_path / "videos"
    base = ow.home(tmp_path)
    now = time.time()
    _write(base / ow.OPEN / "video_V.json", {"name": "V", "words": []},
           now - 100)
    _write(base / "answers_haiku" / "video_V.json", {"answers": {}}, now)
    kept = {"V.mp4": {"key": "x/V.mp4", "numbers": {}, "lines": []}}
    put: list = []
    monkeypatch.setattr(song_store, "names", lambda place: set(kept))
    monkeypatch.setattr(song_store, "get",
                        lambda place, name: kept.get(name))
    monkeypatch.setattr(song_store, "put",
                        lambda place, name, data, source: put.append(name))
    monkeypatch.setattr(video_check, "with_task",
                        lambda folder, key, found: 3)
    out = video_check.settle_answers(videos)
    assert out == {"videos": 1, "words": 3, "complete": 0, "moved": 0}
    assert put == ["V.mp4"]
    assert ow.waiting_answers(tmp_path, ow.VIDEO) == []
