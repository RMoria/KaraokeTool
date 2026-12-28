"""v1.0.338: no answer stays unread; long songs laid in pieces."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from modules import HELPER_VERSION, __version__, heard_timing, work_queue


def test_version() -> None:
    assert __version__ and HELPER_VERSION == "1.0.338"


def test_an_answer_not_readable_at_first_is_read_later(tmp_path,
                                                       monkeypatch) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.done / "a.json").write_text('{"job": {"id": "a"}, "result": {}}',
                                       encoding="utf-8")
    real, tries = work_queue._read_json, []

    def held(path):
        tries.append(path)
        return None if len(tries) == 1 else real(path)

    monkeypatch.setattr(work_queue, "_read_json", held)
    assert queue.answers() == []
    assert [a["job"]["id"] for a in queue.answers()] == ["a"]
    # and from then on from the memory
    assert len(queue.answers()) == 1 and len(tries) == 2


def test_a_long_line_goes_in_pieces() -> None:
    words = [{"text": str(n), "start": n * 0.5} for n in range(10)]
    assert heard_timing.in_pieces(words) == [words]
    words[6:] = [dict(w, start=w["start"] + 5) for w in words[6:]]
    assert [len(p) for p in heard_timing.in_pieces(words)] == [6, 4]
    slow = [{"text": str(n), "start": n * 2.0} for n in range(20)]
    parts = heard_timing.in_pieces(slow)
    assert sum(parts, []) == slow
    assert all(p[-1]["start"] - p[0]["start"] <= heard_timing.WINDOW_S
               for p in parts)


def test_the_aligner_leaves_the_memory(monkeypatch) -> None:
    from modules import mms_align

    monkeypatch.setattr(mms_align, "_bundle", ("model", "x", "y"))
    mms_align.release()
    assert mms_align._bundle is None


def test_the_language_model_says_what_came_back(monkeypatch) -> None:
    spec = importlib.util.spec_from_file_location(
        "llm_host_338", Path(__file__).resolve().parents[1] / "tools" /
        "llm_host.py")
    host = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(host)
    monkeypatch.setattr(host, "ask", lambda *a, **k: ("een\ntwee", 0.1))
    with pytest.raises(RuntimeError, match="8 letters in 2 lines for 3"):
        host.song_text({"name": "A - B", "lines": ["a", "b", "c"]})
