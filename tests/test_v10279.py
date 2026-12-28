"""v1.0.279: the site's numbers first; listings hold no update."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_site_numbers_go_before_the_listing() -> None:
    source = (ROOT / "modules" / "library.py").read_text(encoding="utf-8")
    body = source[source.index("def keep_in_step"):]
    assert body.index("site_stats.keep_publishing") < body.index("sync(")


def test_reading_tasks_hold_no_update() -> None:
    from modules import storage_host

    assert {"lib_listing", "k_listing", "k1_cd_lines"} <= \
        storage_host.NO_HOLD
