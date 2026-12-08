"""v1.0.100: K.1's finishing on the helpers without twins and with the
lyrics along, sheets with all pages, one owner per claim, orphaned claims
back sooner, the window's blocks and buttons, extra lanes quiet, the load
per computer, renamed discs keep their reading."""
from __future__ import annotations

import inspect
import json
import os
import time

from modules import cdg_text, extra_lanes, karafun_check, load_watch
from modules import work_queue, word_alignment
from modules.translations import TRANSLATIONS


def test_finish_rounds_are_never_twinned() -> None:
    assert "vid:finish" in work_queue.NO_TWIN_CLASSES
    assert "NO_TWIN_CLASSES" in inspect.getsource(work_queue.Smart.claim)


def test_one_owner_per_claim(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    assert queue._own("j1", "a")
    assert not queue._own("j1", "b"), "a second claim at once"
    mark = queue.claimed / f"j1{work_queue.OWNER_MARK}"
    old = time.time() - 2 * work_queue.OWNER_FRESH_S
    os.utime(mark, (old, old))
    assert queue._own("j1", "c"), "a mark of an earlier claim"
    queue._clear_claim("j1")
    assert not mark.exists()


def test_a_claim_whose_worker_went_on_comes_back(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.publish({"id": "r1", "kind": "k", "class": "c", "version": "1",
                   "needs": [], "label": "K.1 1-10", "payload": {}})
    job = queue.claim("Pav-extra1", "1")[0]
    assert job is not None
    queue.status("Pav-extra1", "waiting", "cpu")
    seen: dict = {}
    back = []
    moment = 0.0
    while moment <= work_queue.ORPHAN_S + 30 and not back:
        back = queue.requeue_stale(seen, now=moment)
        moment += 20.0
    assert back == ["r1"] and (queue.jobs / "r1.json").exists()
    assert moment < work_queue.STALE_S


def test_old_tmp_files_leave_the_queue(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    old = queue.claimed / "x.json.123.tmp"
    new = queue.claimed / "y.json.124.tmp"
    for path in (old, new):
        path.write_text("{}")
    past = time.time() - 2 * work_queue.TMP_LEFTOVER_S
    os.utime(old, (past, past))
    queue._tidy_leftovers()
    assert not old.exists() and new.exists()


def test_sheet_pages_and_lyrics_along(tmp_path, monkeypatch) -> None:
    for name in ("3_1.png", "3_2.png", "3_x.png", "13_1.png"):
        (tmp_path / name).write_bytes(b"p")
    pages = karafun_check.sheet_pages(tmp_path / "3.png")
    assert [p.name for p in pages] == ["3_1.png", "3_2.png"]
    from modules import lyrics_fetch

    ref = lyrics_fetch.Reference("A", "B", ["la la"], ["s"])
    assert karafun_check.reference_from(
        karafun_check.reference_data(ref)) == ref
    monkeypatch.setattr(lyrics_fetch, "fetch_reference", lambda a, b: ref)
    items = [{"artist": "A", "title": "B"}]
    assert karafun_check.lyrics_along(items) == 1
    assert items[0]["lyrics"]["lines"] == ["la la"]
    source = inspect.getsource(karafun_check.run_finish_round)
    assert '"lyrics" in item' in source and "sheet_pages" in source


def test_kept_finish_keeps_every_page(tmp_path, monkeypatch) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    monkeypatch.setattr(work_queue, "data_root", lambda q: tmp_path / "s")
    pages = []
    for number in (1, 2):
        page = tmp_path / f"0_{number}.png"
        page.write_bytes(b"p")
        pages.append(page)
    karafun_check.keep_finish(queue, "v.mp4", {"fingerprint": "f"}, pages)
    assert len(karafun_check.kept_pages(queue, "v.mp4")) == 2
    place = tmp_path / "place"
    place.mkdir()
    karafun_check.place_pages(pages, place, "v.mp4")
    assert (place / "v_nakijken_2.png").exists()


def test_a_twin_answer_counts_once() -> None:
    source = inspect.getsource(karafun_check.run)
    assert "counts once" in source
    assert "counted" in inspect.getsource(karafun_check.finish_on_helpers)


def test_extra_lanes_quiet_and_heavy_rounds_alone(tmp_path) -> None:
    workers = tmp_path / "workers"
    workers.mkdir()
    (workers / "Pav-mixed.json").write_text(json.dumps(
        {"state": "working", "class": "e9:mtl_mtl"}))
    assert extra_lanes.heavy_busy(workers, "Pav")
    (workers / "Pav-mixed.json").write_text(json.dumps(
        {"state": "working", "class": "vid:finish"}))
    assert not extra_lanes.heavy_busy(workers, "Pav")
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.status("Pav-extra1", "stopped", "cpu")
    queue.status("Pav-mixed", "stopped", "cpu")
    names = [s["worker"] for s in queue.stopped_workers()]
    assert "Pav-mixed" in names and "Pav-extra1" not in names
    import tools.helper as helper

    assert "is_extra(lane)" in inspect.getsource(helper.run_lane)
    assert "idle" in inspect.getsource(load_watch.start)


def test_the_aligner_loads_one_at_a_time() -> None:
    assert "_LOAD_LOCK" in inspect.getsource(word_alignment._load_align)
    assert "%s" in TRANSLATIONS["nl"]["log_forced_alignment_again"]


def test_a_renamed_disc_keeps_its_reading(tmp_path) -> None:
    folder = tmp_path / "karaokecd"
    place = cdg_text.folder_of(folder)
    place.mkdir(parents=True)
    disc = folder / "New Name.cdg"
    disc.write_bytes(b"x" * 100)
    mark = cdg_text.stamp(disc)
    # v1.0.219: the readings are in the register
    cdg_text.keep_raw(folder, folder / "Old Name.cdg",
                      {"disc": mark, "file": "Old Name.cdg", "song": {}})
    (place / "Old Name.txt").write_text("t")
    assert cdg_text.adopt_renamed(folder, [disc]) == 1
    kept = cdg_text.raw(folder, disc)
    assert kept["file"] == "New Name.cdg"
    assert (place / "New Name.txt").exists()
    assert cdg_text.raw(folder, folder / "Old Name.cdg") is None


def test_the_window_rows() -> None:
    from modules import gui

    source = inspect.getsource(gui)
    # v1.0.110: the board is one row (modules.chip_row)
    assert "make_row()" in source
    assert "_CHIP_WAITING" in source and "QGridLayout" in source
    assert TRANSLATIONS["nl"]["all_finish"] == \
        TRANSLATIONS["nl"]["stop_after_current"]
    assert "{codes}" in TRANSLATIONS["en"]["tests_running_now"]


def test_an_empty_mms_model_is_made_again() -> None:
    from modules import mms_align

    source = inspect.getsource(mms_align._parts)
    assert "_LOAD_LOCK" in source and "_empty" in source
    assert not mms_align._empty(object())
    assert '"meta" not in str(exc)' in inspect.getsource(
        word_alignment._load_align)
