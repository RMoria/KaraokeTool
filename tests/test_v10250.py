"""v1.0.250: the program's computer takes light rounds beside the helpers,
below the window."""
from __future__ import annotations

import inspect


def test_light_rounds_only_beside_the_helpers() -> None:
    from modules import work_queue

    assert work_queue.light_round({"class": "lyrics"})
    assert work_queue.light_round({"class": "cdg:read"})
    assert not work_queue.light_round({"class": "sep:roformer"})
    assert not work_queue.light_round({"class": "own:x"})
    source = inspect.getsource(work_queue._run_jobs)
    assert "not light_round(job)" in source and "light_round(found)" in source


def test_its_rounds_run_below_the_window() -> None:
    from modules import work_queue

    assert "_below_normal()" in inspect.getsource(work_queue._child_start)
    work_queue._below_normal()           # nothing on this system
