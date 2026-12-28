"""v1.0.324: the language model of K.16 only takes its own answer; the
slow listeners still bring their text, after it."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PRIVATE = not os.environ.get("KT_NO_PRIVATE") and \
    (ROOT / "private" / "karafun_download").is_dir()
needs_private = pytest.mark.skipif(not PRIVATE, reason="private part")


def test_another_rounds_answer_is_not_the_models(tmp_path, monkeypatch
                                                 ) -> None:
    from modules import download_route, work_queue as wq

    monkeypatch.setattr(wq, "queue_for", lambda context: wq.Queue(
        tmp_path / "kt_work"))
    monkeypatch.setattr(wq, "run_version", lambda *a, **k: "1")
    came = []

    def run_jobs(q, jobs, version, handlers, on_answer, stop, **more):
        on_answer({"job": {"id": "canary"}, "result": {"failed": "x"}})
        assert not came and not stop()
        on_answer({"job": {"id": "model"}, "result": {"result": {}}})
        assert stop()

    monkeypatch.setattr(wq, "run_jobs", run_jobs)
    download_route._run(None, [{"id": "model"}], lambda: False,
                        came.append, 60.0, code="K.16")
    assert [answer["job"]["id"] for answer in came] == ["model"]


@needs_private
def test_the_slow_ones_after_the_text(tmp_path, monkeypatch) -> None:
    from modules import llm_rounds, test_board, work_queue as wq
    from private.karafun_download import priority_song as k16

    context = type("C", (), {"paths": type("P", (), {
        "config_dir": tmp_path})()})()
    mp3 = tmp_path / "A - B.mp3"
    job = {"id": "j", "urgent": True, "payload": {"system": "buzz"}}
    order = []
    (tmp_path / k16.INBOX).write_text("A - B\n", encoding="utf-8")

    def _run(context, report, cancelled, config_dir, late):
        (tmp_path / k16.INBOX).write_text("", encoding="utf-8")
        late.append((mp3, [job]))
        order.append("text")
        return "done"

    def run_jobs(q, jobs, version, handlers, on_answer, stop, **more):
        order.append("late")
        assert not jobs[0]["urgent"] and not stop()
        on_answer({"job": {"id": "other"}, "result": {}})
        on_answer({"job": {"id": "j"}, "result": {
            "heard": [["een", 1.0]]}})
        assert stop()

    monkeypatch.setattr(k16, "_run", _run)
    monkeypatch.setattr(llm_rounds, "priority_mark", lambda context, hours:
                        order.append("card" if hours else "card free"))
    monkeypatch.setattr(test_board, "running", lambda *a, **k: None)
    monkeypatch.setattr(wq, "queue_for", lambda context: wq.Queue(
        tmp_path / "kt_work"))
    monkeypatch.setattr(wq, "run_version", lambda *a, **k: "1")
    monkeypatch.setattr(wq, "run_jobs", run_jobs)
    assert k16.run(context, None, lambda: False) == "done"
    assert order == ["card", "text", "card free", "late"]
    assert "een" in (tmp_path / "A - B - buzz.txt").read_text(
        encoding="utf-8-sig")
