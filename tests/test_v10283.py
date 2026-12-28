"""v1.0.283: the window not held; no card task on an extra lane."""
from __future__ import annotations

import sqlite3


def test_the_version_is_283() -> None:
    from modules import HELPER_VERSION, __version__

    assert HELPER_VERSION >= "1.0.283"


def test_discs_without_picture_from_the_register(tmp_path) -> None:
    from modules import no_graphics

    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE file (path TEXT, name TEXT, status TEXT)")
    db.execute("INSERT INTO file VALUES ('x/A (No Graphics).cdg', "
               "'A (No Graphics).cdg', 'present')")
    db.execute("INSERT INTO file VALUES ('x/B.cdg', 'B.cdg', 'present')")
    assert no_graphics.register_names(db) == ["x/A (No Graphics).cdg"]
    assert no_graphics.found_in(tmp_path / "elsewhere",
                                [str(tmp_path / "x" / "a.cdg")]) == []


def test_a_card_task_is_no_extra_lanes() -> None:
    from modules import work_queue

    assert work_queue.card_task({"payload": {"args": {"card": True}}})
    assert not work_queue.card_task({"payload": {"args": {}}})
    assert not work_queue.card_task({"kind": "lyrics"})


def test_the_line_is_written_when_it_changed() -> None:
    from modules import round_order

    assert round_order.REFRESH_S > round_order.EVERY_S
