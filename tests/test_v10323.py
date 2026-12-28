"""v1.0.323: answers taken over now and then leave the pace alone."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PRIVATE = not os.environ.get("KT_NO_PRIVATE") and \
    (ROOT / "private" / "karafun_download").is_dir()
needs_private = pytest.mark.skipif(not PRIVATE, reason="private part")


def test_taken_over_between_the_others(tmp_path, monkeypatch) -> None:
    from modules import test_board

    clock = [1000.0]
    monkeypatch.setattr(test_board.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(test_board, "PACE_FILE", tmp_path / "pace.json")
    monkeypatch.setattr(test_board, "known_duration", lambda code: 1.2)
    test_board.clear()
    done = 0
    test_board.running("C.19", 0, 3200, phase="x")
    for _number in range(40):
        clock[0] += 50.0
        done += 1
        test_board.running("C.19", done, 3200, phase="x")
        for _old in range(2):
            done += 1
            test_board.running("C.19", done, 3200, phase="x")
            test_board.taken_over("C.19")
    left, rough = test_board.estimate(test_board.snapshot()[0])
    assert abs(left / ((3200 - done) * 50.0) - 1) < 0.1 and not rough
    assert (tmp_path / "pace.json").exists()
    test_board.clear()


@needs_private
def test_two_slow_listeners_do_not_hold_the_text_up(tmp_path, monkeypatch
                                                    ) -> None:
    from modules import carnaval_listen, dutch_listeners as dl
    from modules import work_queue as wq
    from private.karafun_download import priority_song as k16

    queue = wq.Queue(tmp_path / "kt_work").ensure()
    place = queue.files / "carnaval" / "x"
    place.mkdir(parents=True)
    monkeypatch.setattr(wq, "queue_for", lambda context: queue)
    monkeypatch.setattr(wq, "run_version", lambda *a, **k: "1")
    monkeypatch.setattr(carnaval_listen, "song_folder", lambda q, m: place)
    clock = [0.0]
    monkeypatch.setattr(k16.time, "monotonic", lambda: clock[0])
    asked = []

    def run_jobs(q, jobs, version, handlers, on_answer, stop, **more):
        asked.append([job["payload"]["system"] for job in jobs])
        for job in jobs[:-2]:
            on_answer({"job": job, "result": {"heard": [["a", 1.0]]}})
        assert not stop()
        clock[0] += k16.SLOW_S - 1
        assert not stop()
        clock[0] += 2
        assert stop() and stop()

    monkeypatch.setattr(wq, "run_jobs", run_jobs)
    mp3 = tmp_path / "A - B.mp3"
    assert len(k16.listen_all(None, mp3, lambda: False)) == \
        len(dl.SYSTEMS) - 2
    # those with a text already are not asked again
    monkeypatch.setattr(wq, "run_jobs", lambda q, jobs, v, h, on_answer,
                        stop, **more: asked.append([
                            job["payload"]["system"] for job in jobs])
                        or stop() or pytest.fail("waited"))
    late: list = []
    k16.listen_all(None, mp3, lambda: False, tuple(dl.SYSTEMS[:4]), late)
    assert [job["payload"]["system"] for job in late] == \
        list(dl.SYSTEMS[4:])
    assert asked[1] == list(dl.SYSTEMS[4:])


@needs_private
def test_only_the_missing_listeners_hear_it_again(tmp_path, monkeypatch
                                                  ) -> None:
    from contextlib import nullcontext

    from modules import test_board
    from private.karafun_download import priority_song as k16

    mp3 = tmp_path / "A - B.mp3"
    mp3.write_bytes(b"x")
    k16.write_text(tmp_path / f"{mp3.stem}{k16.HEARD}.txt", mp3.stem,
                   ["een twee"])
    k16.write_text(tmp_path / f"{mp3.stem} - whisper.txt", mp3.stem,
                   ["een twee"])
    monkeypatch.setattr(k16, "folder_of", lambda context: tmp_path)
    monkeypatch.setattr(k16, "rest_paused", lambda context: nullcontext())
    had = []
    monkeypatch.setattr(k16, "listen_all", lambda context, song, cancelled,
                        names, late: had.append(names) or {
                            "murmel": [["een", 1.0], ["twee", 1.5]]})
    told = {}
    monkeypatch.setattr(k16, "corrected", lambda context, cancelled, name,
                        lines, heard=None: told.update(
                            lines=lines, heard=heard) or (lines, "m"))
    monkeypatch.setattr(test_board, "running", lambda *a, **k: None)
    k16.one(SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path)),
            "A - B", lambda: False)
    assert had == [("whisper",)] and told["lines"] == ["een twee"]
    assert set(told["heard"]) == {"whisper", "murmel"}
