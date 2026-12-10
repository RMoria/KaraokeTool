"""v1.0.267: lyrics sites in time, C.3 beside C.11, an extra lane for the
rounds that wait for the sites."""
from __future__ import annotations

import json
import threading
import time


def test_the_version_is_267() -> None:
    from modules import HELPER_VERSION, __version__

    assert __version__ == "1.0.267" and HELPER_VERSION == "1.0.267"


def test_a_hanging_site_is_left_and_skipped(tmp_path, monkeypatch) -> None:
    from modules import lyrics_fetch

    stop = threading.Event()
    monkeypatch.setattr(lyrics_fetch, "SITE_DEADLINE_S", 0.3)
    hung = lambda artist, title, fetch: stop.wait(5)  # noqa: E731
    monkeypatch.setattr(lyrics_fetch, "finder_for", lambda name: hung)
    began = time.monotonic()
    got = lyrics_fetch.fetch_one("A", "T", cache=tmp_path, sources=("x",),
                                 pause=lambda s: None)
    stop.set()
    assert got is None and time.monotonic() - began < 3
    assert "x" in lyrics_fetch.slow_sites(tmp_path)
    row = next(iter(lyrics_fetch.site_health(tmp_path).values()))["x"]
    assert row["asked"] == 1 and row["timeouts"] == 1
    said = []
    lyrics_fetch.fetch_one("A", "T2", cache=tmp_path, sources=("x",),
                           pause=lambda s: None, say=said.append)
    assert said and "x" in said[0]


def test_variants_stop_at_the_budget(monkeypatch) -> None:
    from modules import lyrics_fetch

    asked = []
    monkeypatch.setattr(lyrics_fetch, "fetch_one",
                        lambda a, t_, **kw: asked.append(a) or None)
    monkeypatch.setattr(lyrics_fetch, "SONG_BUDGET_S", -1)
    assert lyrics_fetch.fetch_reference("The Band", "A Long Song Here") \
        is None
    assert len(asked) == 1


def _item(label, seq, run, name):
    return (0.0, 0.0, name, None, {"label": label, "seq": seq, "run": run,
                                   "id": name, "kind": "cdg_read"})


def test_c3_takes_turns_with_c11() -> None:
    from modules import round_order

    found = [_item(f"#246 C.11 song{n}", 10, "246", f"a{n}")
             for n in range(4)] + \
        [_item(f"#353 C.3 disc{n}", 20, "353", f"b{n}") for n in range(2)]
    ids = [item[4]["id"] for item in
           round_order.order(found, {}, False, {"246": 3})]
    assert ids[:2] == ["b0", "b1"]


def test_one_extra_lane_for_the_sites(tmp_path) -> None:
    from modules import extra_lanes

    workers = tmp_path / "workers"
    workers.mkdir()
    samples = [{"cpu": 95.0, "ram_total_mb": 16000, "ram_mb": 8000}] * 3
    assert extra_lanes.net_lane(samples, 0, 5, False)
    assert not extra_lanes.net_lane(samples, 0, 0, False)
    assert not extra_lanes.net_lane(samples, 0, 5, True)
    hot = [dict(s, gpu=90.0) for s in samples]
    assert not extra_lanes.net_lane(hot, 0, 5, False)
    (workers / "H-extra1.json").write_text(json.dumps(
        {"state": "working", "class": "lyrics"}), encoding="utf-8")
    assert extra_lanes.busy_with(workers, "H")
    assert not extra_lanes.busy_with(workers, "H", but="H-extra1")
    assert extra_lanes.busy_with(workers, "H", extra_only=True)
    assert extra_lanes.busy_with(tmp_path / "none", "H")
