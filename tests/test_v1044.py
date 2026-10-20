"""v1.0.44: a round that hangs is stopped and handed on (B723), lines read
in pieces become one line (B724), a fair count of the lines a video breaks
up (B725), the colour held against a line that has faded in (B726), what
the lyrics sites put around a text goes (B727), and the makers."""
from __future__ import annotations

import json

import numpy as np

from modules import lyrics_fetch as lf
from modules import run_code as rc
from modules import video_lyrics as vl
from modules import video_makers as vm
from modules import video_trial as vt
from modules import work_queue as wq
from tests.test_v1032 import HANDLERS, _job, _program


# -- B723: a round that hangs ---------------------------------------------------------

def test_a_round_that_hangs_is_stopped_and_handed_on(tmp_path) -> None:
    root = _program(tmp_path, HANDLERS.replace("while not stop():",
                                               "while True:"))
    queue = tmp_path / "q"
    name = rc.publish_code(queue, root)
    answer = rc.run_round(_job("wait", name), queue, lambda: False,
                          tmp_path / "local", root, say=lambda s: None,
                          limit_s=1.5)
    assert answer["too_long"] and answer["release"] and answer["failed"]


def _private():
    """v1.0.46 (B735): the site readers are private parts - skipped in
    the published program, where they are not."""
    import pytest

    from modules import plugins

    if not plugins.installed():
        pytest.skip("private parts not installed")
    return pytest.importorskip("private.lyrics_sites")


def test_the_limit_follows_how_long_rounds_of_the_class_take() -> None:
    job = {"class": "vid:read"}
    assert wq.round_limit({}, job) == wq.LIMIT_UNKNOWN_S
    speeds = {"a-cpu": {"vid:read": [600.0, 2]},       # 300 s a round
              "b-cpu": {"vid:read": [3000.0, 3]}}      # 1000 s a round
    # v1.0.50: four times a usual worker (the median, 650 s), the slowest
    # its own time and a half
    assert wq.round_limit(speeds, job) == 2600.0
    assert wq.round_limit({"a": {"vid:read": [10.0, 1]}}, job) == \
        wq.LIMIT_MIN_S
    assert wq.round_limit({"a": {"vid:read": [600.0, 2]},
                           "b": {"vid:read": [4000.0, 1]},
                           "c": {"vid:read": [600.0, 2]}}, job) == 6000.0
    assert not wq.overdue(speeds, job, 1250.0)
    assert wq.overdue(speeds, job, 1350.0)


def test_an_idle_worker_does_a_hanging_round_too(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "helper" / "kt_work").ensure()
    queue.note_speed("b-cpu", "c:x", 100.0)
    smart = wq.Smart(queue, "a-cpu")
    job = {"id": "j", "class": "c:x"}
    # its holder says nothing is left - it has been at it for an hour
    assert smart.twin_worth_it(job, {"worker": "b-cpu", "beat": 12})
    assert not smart.twin_worth_it(job, {"worker": "b-cpu", "beat": 0})


def test_a_worker_leaves_a_round_it_stopped_to_others(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "helper" / "kt_work").ensure()
    job = {"id": wq.job_id("h"), "kind": "k", "class": "c:x", "needs": [],
           "label": "h", "payload": {}, "version": "1"}
    queue.publish(job)
    tries = []

    def hangs(job, q, stop):
        tries.append(1)
        return {"failed": "hung", "release": True, "too_long": True}

    said = []
    wq.work(queue, "a-cpu", "cpu", "1", {"k": hangs},
            stop=lambda: bool(tries) and "helper_waiting" in said,
            say=lambda key, values: said.append(key), idle_s=0,
            sleep=lambda s: None)
    assert tries == [1] and "helper_round_too_long" in said
    assert list(queue.jobs.glob("*.json"))       # back for another


# -- B724: a line read in pieces -----------------------------------------------------------

def _line(text, box, appear=10.0, vanish=15.0, words=()):
    return vl.LyricLine(text, appear, vanish, "front" if words else "line",
                        [vl.WordTime(w, s, s + 0.3) for w, s in words],
                        box=box)


def test_a_piece_inside_a_whole_line_goes_and_gives_its_times() -> None:
    whole = _line("we sing this line together", (100, 50, 400, 80))
    piece = _line("together", (300, 50, 400, 80), 11.0, 14.0,
                  [("together", 12.5)])
    out = vl._pieces_together([whole, piece])
    assert len(out) == 1 and out[0].text.startswith("we sing")
    assert out[0].words and out[0].words[0].start == 12.5


def test_pieces_side_by_side_become_one_line() -> None:
    left = _line("first part", (100, 50, 220, 80), words=[("first", 11.0)])
    right = _line("second part", (230, 50, 360, 80))
    other_row = _line("another row", (100, 100, 300, 130))
    out = vl._pieces_together([right, other_row, left])
    texts = sorted(line.text for line in out)
    assert texts == ["another row", "first part second part"]


# -- B725: a video breaks the text into shorter lines --------------------------------------

def test_a_line_read_as_two_shorter_lines_is_found() -> None:
    reference = lf.Reference("A", "B", ["one two three four five six seven",
                                        "eight nine ten eleven twelve"])
    read = vl.VideoLyrics("v", 30.0, [
        _line("one two three", (0, 0, 9, 9)),
        _line("four five six seven", (0, 0, 9, 9)),
        _line("eightnine ten eleven twelve", (0, 0, 9, 9))])
    found = vt.compare(read, reference)
    assert found.real == 3 and found.covered == 2


# -- B726: a line that fades in --------------------------------------------------------------

def test_a_line_that_fades_in_is_still_coming() -> None:
    level = np.array([0.0, 0.5, 0.88, 0.93, 0.96, 0.99, 1.0, 1.0, 1.0, 0.98])
    first, last = vl.steady_span(level)
    assert first == 6 and last == 9


def test_a_line_is_followed_in_its_own_strip(tmp_path) -> None:
    import shutil
    import subprocess

    if shutil.which("ffmpeg") is None:
        return
    video = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "testsrc=size=640x360:rate=10", "-t", "1", str(video)],
                   check=True)
    whole = vl.read_frames(video, 0.0, 1.0, 10, (640, 360))
    strip = vl.read_frames(video, 0.0, 1.0, 10, (640, 360),
                           crop=(100, 40, 300, 80))
    assert len(strip) == len(whole) and strip[0][1].shape == (40, 200, 3)
    assert np.abs(strip[3][1].astype(int)
                  - whole[3][1][40:80, 100:300].astype(int)).mean() < 2


# -- B727: what the sites put around a text ---------------------------------------------------

def test_what_a_site_puts_around_a_text_goes() -> None:
    lines = ["Example.net - Lyrics: Band One - Long Track", "",
             "Band One - Long Track", "", "the first line of the song",
             "[Chorus]", "(background)", "You might also like",
             "the last line", "Example.net has permission to show this"]
    assert lf.clean_text(lines, "Band One", "Long Track") == [
        "the first line of the song", "(background)", "the last line"]


def test_genius_translations_are_no_hits() -> None:
    data = {"response": {"sections": [{"hits": [
        {"result": {"url": "https://genius.com/genius-translations-x",
                    "full_title": "Long Track (Translation) by Band One",
                    "title": "Long Track",
                    "primary_artist": {"name": "Genius Translations"}}},
        {"result": {"url": "https://genius.com/band-one-long-track",
                    "full_title": "Long Track by Band One",
                    "title": "Long Track",
                    "primary_artist": {"name": "Band One"}}}]}]}}
    page = _private().genius_page("Band One", "Long Track",
                          lambda url: json.dumps(data))
    assert page == "https://genius.com/band-one-long-track"


def test_a_tie_stays_what_the_sites_chose() -> None:
    lines = [f"line number {n} of the song" for n in range(8)]
    other = lines[:7] + ["line number seven of the songs"]
    reference = lf.Reference("A", "B", lines, ["a", "b"],
                             versions={"a": lines, "b": other})
    seen = lf.normal_words(" ".join(other[:6]))
    assert lf.choose_version(reference, seen, "ocr").lines == lines


# -- the makers ------------------------------------------------------------------------------

def test_misread_names_and_names_shown_together_are_one_maker() -> None:
    found = {"v1": {"karafun"}, "v2": {"karafun"}, "v3": {"xarafun"},
             "v4": {"zoom", "entertainments"}, "v5": {"zoom",
                                                      "entertainments"},
             "v6": {"zoom", "entertainments"}, "v7": {"inthe"}}
    songs = {f"v{n}": f"song {n}" for n in range(1, 8)}
    found["v7"] |= {"inthe"}
    found["v1"] |= {"inthe"}
    found["v2"] |= {"inthe"}
    makers = vm.assign(found, songs, general=set())
    assert makers["v1"] == makers["v3"]                  # one letter off
    assert makers["v4"] == makers["v5"] == makers["v6"]  # shown together
    assert "v7" not in makers                            # "in" + "the"


# -- B728: the store elsewhere ------------------------------------------------------------------

def test_the_store_goes_where_the_owner_put_it(tmp_path) -> None:
    from modules import result_store as rs

    data = tmp_path / "kt_data"
    assert rs.location(data) == data / "store"
    elsewhere = tmp_path / "nas" / "kt_store"
    assert rs.set_location(data, str(elsewhere)) is None
    assert rs.location(data) == elsewhere and elsewhere.is_dir()
    # gone (the network disk away): v1.0.60 (B792) still that place -
    # what is made meanwhile waits beside the work queue
    elsewhere.rmdir()
    assert rs.location(data) == elsewhere
    assert rs.set_location(data, "") is None
    assert not (data / rs.LOCATION_FILE).exists()
