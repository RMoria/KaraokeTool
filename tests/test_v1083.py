"""v1.0.83: the final pass of the karaoke CDs on the helpers, with where
it is; the CDs to videos from a button, our way for the discs read
completely, with a folder, a quality and how long it takes."""
from __future__ import annotations

import json
import threading
from pathlib import Path

from modules import cdg_survey, cdg_text, cdg_videos
from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]


def _discs(tmp_path, count=3):
    discs = tmp_path / "karaokevideo" / "karaokecd"
    discs.mkdir(parents=True)
    out = []
    for number in range(count):
        disc = discs / f"Artist {number} - Song {number}.cdg"
        disc.write_bytes(b"\0" * 96)
        cdg_text.save(discs, disc, {"lines": [], "reader": "4"},
                      {"status": "read"}, "4", f"Artist {number}",
                      f"Song {number}")
        out.append(disc)
    return discs, out


def test_the_final_pass_goes_out_as_rounds(tmp_path, monkeypatch) -> None:
    from modules import cdg_glyphs, lyrics_fetch

    monkeypatch.setattr(lyrics_fetch, "fetch_reference",
                        lambda *a, **k: None)
    monkeypatch.setattr(cdg_survey, "FINISH_BATCH", 2)
    discs, ready = _discs(tmp_path)
    queue = wq.Queue(tmp_path / "kt_work").ensure()
    kept = []
    said = []
    cdg_survey.finish_on_helpers(
        discs, ready, cdg_glyphs.Table(), queue, "1.0", "C.3",
        lambda *args: said.append(args), lambda: False,
        lambda disc, song, numbers, row, reader: kept.append(disc.name))
    assert sorted(kept) == sorted(d.name for d in ready)
    assert not (queue.files / "cdg_finish" / "c3").exists()


def test_a_finished_disc_is_kept_by_the_program(tmp_path) -> None:
    from modules import cdg_glyphs

    discs, ready = _discs(tmp_path, 1)
    numbers, row = cdg_survey.finish_song(ready[0].name, {"lines": []},
                                          cdg_glyphs.Table(), None, "4")
    assert row["artist"] == "Artist 0" and "own_text" not in row
    row = cdg_survey.keep_finished(discs, ready[0], {"lines": []}, numbers,
                                   row, "4")
    assert row["own_text"] == "" and cdg_text.load(discs, ready[0])


def test_where_says_how_far_and_when() -> None:
    import time

    text = cdg_survey._where("{done} of {count} ({share}%)", 10, 40,
                             time.monotonic() - 60)
    assert text.startswith("10 of 40 (25%)") and " - " in text


def test_a_test_finishing_may_take_its_own_rounds() -> None:
    hold, inside = threading.Event(), threading.Event()
    seen = {}

    def run() -> None:
        with wq.finishing_here():
            seen["mine"] = wq.resting()          # its own: not counted
            inside.set()
            hold.wait(5)

    thread = threading.Thread(target=run)
    thread.start()
    assert inside.wait(5) and wq.resting()       # for the others: yes
    assert seen["mine"] is False
    hold.set()
    thread.join(5)


def test_a_disc_read_completely_is_made_our_way(tmp_path) -> None:
    timing = {"singers": {"A": "Ann"}, "lines": [
        {"singer": "A", "words": [
            {"text": "hello", "start": 1.0, "end": 1.5, "syllables": [
                {"text": "hel", "start": 1.0, "end": 1.2},
                {"text": "lo", "start": 1.2, "end": 1.5}]},
            {"text": "you", "start": 1.6, "end": 2.0, "syllables": []}]},
        {"words": []}]}
    lines, singers = cdg_videos.timed_lines(timing)
    assert len(lines) == 1
    assert [s.text for s in lines[0].syllables] == ["hel", "lo", " you"]
    assert lines[0].text == "hello you"
    assert singers == {"names": {"A": "Ann"}, "lines": [[0, "A"]]}
    discs = tmp_path / "karaokevideo" / "karaokecd"
    discs.mkdir(parents=True)
    done = tmp_path / "karaokecd_read"
    done.mkdir()
    (done / "A - B.cdg").write_bytes(b"x")
    (done / "A - B.timing.json").write_text(json.dumps(timing))
    (done / "C - D.cdg").write_bytes(b"x")          # no timing: not ours
    assert [d.name for d in cdg_videos.read_discs(discs)] == ["A - B.cdg"]
    assert cdg_videos.is_own(done / "A - B.cdg")
    order = {"out": str(tmp_path / "out")}
    assert cdg_videos.target_of(discs, done / "A - B.cdg", order) == \
        tmp_path / "out" / "A - B.mp4"
    assert cdg_videos.out_folder(discs) == discs / "cdg_videos"


def test_quality_and_how_long() -> None:
    assert cdg_videos.QUALITY["fast"][:3] == (960, 540, 25)
    seconds, workers = cdg_videos.estimate_s(None, 10, "fast")
    assert workers == 1 and seconds == 10 * 20.0 * 3.5
    gui = (ROOT / "modules" / "gui.py").read_text(encoding="utf-8")
    assert "def _make_cdg_videos" in gui
    source = (ROOT / "modules" / "cdg_render.py").read_text(encoding="utf-8")
    assert 'look.preset or "veryfast"' in source
