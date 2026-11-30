"""v1.0.101: one model load at a time; an empty MMS model is made again."""
from __future__ import annotations

import inspect

from modules import mms_align, word_alignment


def test_models_load_one_at_a_time() -> None:
    assert "_LOAD_LOCK" in inspect.getsource(mms_align._parts)
    assert "_LOAD_LOCK" in inspect.getsource(word_alignment._load_align)
    assert not mms_align._empty(object())


def test_less_network_on_the_laptop_of_the_program() -> None:
    from modules import karafun_check
    import tools.helper as helper

    source = inspect.getsource(karafun_check.run_finish_round)
    assert "direct.exists()" in source
    assert helper.EXTRA_IDLE_S > 15.0
    assert "EXTRA_IDLE_S" in inspect.getsource(helper.run_lane)


def test_every_stop_counts_for_the_extra_lanes() -> None:
    import tools.helper as helper

    source = inspect.getsource(helper._supervise)
    assert "_stop_before_set()" in source and "stopping" in source
