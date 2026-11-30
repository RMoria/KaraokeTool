"""v1.0.131: a test whose copies are all made stops feeding (K.1 waited
for ever on a round fed twice); the line of a test that hands out says
what waits for a computer, what a helper has and what this program does
(see tests/test_v10130.py)."""
import inspect
import json


def test_the_feeding_ends_when_the_copies_are_made() -> None:
    from modules import cdg_survey, cdg_videos, karafun_check

    for function in (karafun_check.run, cdg_survey.run, cdg_videos.run):
        source = inspect.getsource(function)
        assert 'portion["out"] <= portion["in"]' not in source
        assert 'fed["out"] <= fed["in"]' not in source


def test_the_line_says_what_waits_where(tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    wanted = {name: {"id": name} for name in ("a", "b", "c", "d")}
    for name, worker in (("b", "Pav-mixed"), ("c", "Pav-extra1"),
                         ("d", "MainPC-program")):
        (queue.claimed / f"{name}.json").write_text("{}")
        (queue.claimed / f"{name}.alive").write_text(json.dumps(
            {"worker": worker}))
    text = work_queue.handing_out_text(queue, "K.1", 5, 9, wanted, True,
                                       None)
    assert "K.1" in text and "5" in text and "9" in text
    assert "Pav 2" in text
    assert work_queue.doing_text("doing_part_waiting", count=1) in text
    assert work_queue.doing_text("doing_part_here", count=1) in text
    assert work_queue.doing_text("doing_still_feeding") in text
    assert work_queue.handing_out_text(queue, "K.1", 5, 9, {}, True,
                                       None) == work_queue.doing_text(
        "doing_waits_for_test", test="K.1", done=5, total=9)
