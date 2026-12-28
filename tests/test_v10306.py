"""v1.0.306: more 35B on the card while 9B has little to do - a 9B run
that ran out of words early lets its group collect for six hours, and
meanwhile the card runs 35B."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_9b_collects_while_35b_runs(tmp_path) -> None:
    from modules import llm_rounds as r

    now = 1_000_000.0
    assert r.next_run(tmp_path, now=now) == ("q35-9b", ["same"])
    # a full 9B run: no collecting
    r.after_run(tmp_path, "q35-9b", ["same"], {"open_words": 900},
                now=now, seconds=r.RUN_S)
    assert r.next_run(tmp_path, now=now) == ("q35-9b", ["same"])
    # a short one: 35B until the group collected for six hours
    r.after_run(tmp_path, "q35-9b", ["same"], {"open_words": 40},
                now=now, seconds=0.3 * r.RUN_S)
    for _ in range(3):
        assert r.next_run(tmp_path, now=now + 60) == ("q35-35b", ["none"])
        r.after_run(tmp_path, "q35-35b", ["none"], {"open_words": 500},
                    now=now + 60, seconds=r.RUN_S)
    later = now + r.COLLECT_S + 1
    r.after_run(tmp_path, "q35-35b", ["none"], {"open_words": 500},
                now=later, seconds=r.RUN_S)
    assert r.next_run(tmp_path, now=later) == ("q35-9b", ["same"])


def test_35b_not_possible_then_9b_on_the_other_group(tmp_path) -> None:
    from modules import llm_rounds as r

    now = 2_000_000.0
    r.after_run(tmp_path, "q35-9b", ["same"], {"open_words": 10},
                now=now, seconds=60)
    r.after_run(tmp_path, "q35-35b", ["none"], {"error": "memory"},
                now=now)
    assert r.next_run(tmp_path, now=now) == ("q35-9b", ["none"])


def test_a_9b_run_that_failed_does_not_collect(tmp_path) -> None:
    from modules import llm_rounds as r

    now = 3_000_000.0
    r.after_run(tmp_path, "q35-9b", ["same"], {"error": "x"}, now=now,
                seconds=60)
    assert r._cycle(tmp_path).get("collect") == {}
