"""v1.0.132: the time of every answer counts, also of a test that is not
running; a round each computer never did gets a time from the others or
from its family; an extra lane never takes a heavy round
(see tests/test_v10131.py)."""
import json

import pytest


def test_answers_of_a_test_not_running_count(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.done / "a.json").write_text(json.dumps(
        {"job": {"id": "a", "class": "alone:cdg", "version": "1.0.128"},
         "result": {"seconds": 600}, "worker": "Pav-mixed"}))
    (queue.done / "b.json").write_text(json.dumps(
        {"job": {"id": "b", "class": "alone:cdg"},
         "result": {"failed": "x", "seconds": 5}, "worker": "Pav-mixed"}))
    assert queue.note_done_speeds() == 1
    assert queue.note_done_speeds() == 0               # once
    speeds = queue.read_speeds()
    assert work_queue.estimate(speeds, "Pav-mixed", "alone:cdg") == 600
    # the test taking the same answer later does not count it again
    queue.note_speed("Pav-mixed", "alone:cdg", 600, "1.0.128", job_id="a")
    assert queue.read_speeds(history=True)["Pav-mixed"]["alone:cdg"] == [
        600.0, 1]


def test_a_first_round_gets_a_time() -> None:
    from modules import work_queue

    speeds = {"Pav-mixed": {"alone:cdg": [600.0, 1], "sep:x": [100.0, 1]},
              "MiniPC3-cpu": {"sep:x": [200.0, 1]},
              "EDE-cpu": {"alone:video": [400.0, 1]}}
    # a computer nothing is known of: what the others took
    assert work_queue.estimate(speeds, "New-cpu", "alone:cdg") == 600
    # a kind it never did: the others, scaled to it (twice as slow)
    assert work_queue.estimate(speeds, "MiniPC3-cpu", "alone:cdg") == \
        pytest.approx(1200)
    # a kind nobody did: its family
    assert work_queue.estimate(speeds, "EDE-cpu", "alone:combined") == 400
    assert work_queue.estimate(speeds, "Pav-mixed", "nothing") is None


def test_an_extra_lane_never_takes_a_heavy_round() -> None:
    from modules import extra_lanes

    table = {"sep:roformer_karaoke_trio": {"samples": 80, "cpu": 19.0},
             "mus:roformer_karaoke": {"samples": 80, "cpu": 4.0},
             "alone:cdg": {"samples": 80, "cpu": 10.0},
             "vid:read": {"samples": 80, "cpu": 12.0}}
    found = extra_lanes.light_classes([table])
    assert "vid:read" in found and "vid:finish" in found
    assert not {"sep:roformer_karaoke_trio", "mus:roformer_karaoke",
                "alone:cdg"} & found
