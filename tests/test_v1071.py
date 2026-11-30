"""v1.0.71: the waiting jobs looked at once per change (C.3's 5610 rounds
were all read again at every look), and the memory tracer that names the
part of the program that holds what grows."""
from __future__ import annotations

import json

from modules import memory_watch, work_queue


def test_many_waiting_jobs_are_read_once(tmp_path, monkeypatch) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    for n in range(30):
        (queue.jobs / f"j{n}.json").write_text(json.dumps(
            {"id": f"j{n}", "kind": "x", "needs": []}))
    reads = []
    real = work_queue._read_json

    def counting(path):
        reads.append(path)
        return real(path)

    monkeypatch.setattr(work_queue, "_read_json", counting)
    monkeypatch.setattr(work_queue, "_WAITING", {})
    monkeypatch.setattr(work_queue, "WAITING_CACHE", 50000)
    files = queue.waiting_files()
    assert len(files) == 30
    for path, moment in files:
        queue._waiting_job(path, moment)
    first = len(reads)
    for path, moment in queue.waiting_files():
        queue._waiting_job(path, moment)
    assert len(reads) == first                  # nothing read again
    (queue.jobs / "j0.json").unlink()
    queue.waiting_files()
    assert not any(key.endswith("j0.json") for key in work_queue._WAITING)


def test_the_cache_holds_far_more_than_c3_put_out() -> None:
    assert work_queue.WAITING_CACHE >= 20000


def test_the_tracer_names_the_caller() -> None:
    import tracemalloc

    tracemalloc.start(memory_watch.FRAMES)
    try:
        held = [bytearray(20_000_000) for _ in range(3)]
        found = memory_watch.top_lines(5)
    finally:
        tracemalloc.stop()
    assert held and found
    assert any("test_v1071.py" in where.split(" <- ")[0] for _size, where in found), found
