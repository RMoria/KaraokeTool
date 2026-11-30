"""v1.0.174: one test stopped and tests held back; K.10 counts what it
read without copying it again; helpers on the web site update there and
never give up; K.12 looks further (channels, artists, more terms)."""
import json
import os
from collections import Counter

import pytest


def test_one_test_stops_and_held_tests_are_left_out(tmp_path) -> None:
    from modules import test_hold

    assert test_hold.stop(["K.1", ""]) == ["K.1"]
    assert test_hold.stopping("K.1") and not test_hold.stopping("K.10")
    test_hold.stopped("K.1")
    assert not test_hold.stopping("K.1")
    (tmp_path / test_hold.HELD).write_text(json.dumps(
        {"K.1": "until K.10 is judged"}), encoding="utf-8")
    assert test_hold.without_held(tmp_path, ["K.10", "K.1", "C.3"]) == \
        ["K.10", "C.3"]
    assert test_hold.without_held(tmp_path / "none", ["K.1"]) == ["K.1"]


def test_the_window_asks_the_hold_everywhere_it_starts_by_itself() -> None:
    import inspect

    from modules import gui

    source = inspect.getsource(gui)
    assert source.count("test_hold.without_held(") >= 4
    assert "test_hold.stopping(action.code)" in source


@pytest.mark.skipif(os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
                    reason="private part left out")
def test_a_stop_file_with_tests_stops_only_those(tmp_path) -> None:
    from modules import test_hold
    from private import remote_start

    (tmp_path / remote_start.STOP).write_text(json.dumps(
        {"tests": ["K.1"]}), encoding="utf-8")

    class Window:
        stopped = False

        def tests_busy(self):
            return True

        def _stop_current(self):
            self.stopped = True

    window = Window()
    assert remote_start.stop_due(window, tmp_path) is False
    assert not window.stopped and test_hold.stopping("K.1")
    answer = json.loads((tmp_path / remote_start.STOP_ANSWER).read_text())
    assert answer["tests"] == ["K.1"]
    assert not (tmp_path / remote_start.STOP).exists()
    test_hold.stopped("K.1")


def test_k10_counts_what_it_read_and_tidies_the_copies(tmp_path) -> None:
    from modules import karafun_colour_check as k10
    from modules import work_queue

    keep = tmp_path / "colour"
    keep.mkdir()
    (keep / f"{work_queue.job_id('A - B')}.json").write_text(json.dumps(
        {"lines": [{"text": "x"}]}), encoding="utf-8")
    assert k10._kept(keep, "A - B") == [{"text": "x"}]
    assert k10._kept(keep, "C - D") is None

    class Queue:
        files = tmp_path / "files"
        jobs = tmp_path / "jobs"
        claimed = tmp_path / "claimed"

    waiting = work_queue.job_id("k10|v1|C - D")
    taken = work_queue.job_id("k10|v1|E - F")
    for name in (waiting, taken, "old1", "old2"):
        (Queue.files / "k10" / name).mkdir(parents=True)
    Queue.jobs.mkdir()
    Queue.claimed.mkdir()
    (Queue.jobs / f"{waiting}.json").write_text("{}")
    (Queue.claimed / f"{taken}.answered").write_text("{}")
    # v1.0.177: only the copies of rounds in the queue stay
    assert k10._tidy_copies(Queue) == 2
    assert sorted(p.name for p in (Queue.files / "k10").iterdir()) == \
        sorted([waiting, taken])


def test_k10_skips_before_copying() -> None:
    import inspect

    from modules import karafun_colour_check as k10

    source = inspect.getsource(k10.run)
    assert source.index("_kept_file(keep, key)") < source.index(
        "def copy_all")
    assert "sorted(todo.items())" in source


@pytest.mark.skipif(os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
                    reason="private part left out")
def test_a_helper_of_the_web_site_never_gives_up(monkeypatch,
                                                 tmp_path) -> None:
    import tools.helper as helper

    class Down:
        RETRY_WAIT_S = 600.0

        class Client:
            def __init__(self, url, key):
                pass

            def ping(self):
                raise OSError("away")

    monkeypatch.setattr(helper, "HOME", tmp_path)
    monkeypatch.setattr(helper, "_relay_failures", [0])
    waits = []
    monkeypatch.setattr(helper, "_wait", lambda s, sleep=None: waits.append(s))
    config = {"url": "https://x/", "key": "k", "always": True}
    codes = [helper.relay_session("auto", {}, Down, config, None, None)
             for _ in range(12)]
    assert codes == [None] * 12
    assert waits == [60.0, 60.0] + [600.0] * 10
    assert not hasattr(helper, "RELAY_GAVE_UP")


@pytest.mark.skipif(os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
                    reason="private part left out")
def test_a_helper_of_the_share_on_the_web_site_updates_there(
        monkeypatch, tmp_path) -> None:
    import tools.helper as helper

    class Up:
        class Client:
            def __init__(self, url, key):
                pass

            def ping(self):
                return {}

            def get(self, path):
                raise OSError("no")

        @staticmethod
        def newer_offered(client, version):
            return "9.9.9"

        @staticmethod
        def fetch_release(client, target):
            return target

    from modules import work_queue

    monkeypatch.setattr(helper, "HOME", tmp_path)
    monkeypatch.setattr(helper, "_relay_failures", [0])
    asked = []
    config = {"url": "https://x/", "key": "k", "always": False}
    code = helper.relay_session("auto", {}, Up, config, None,
                                lambda source: asked.append(source) or True)
    assert code == work_queue.UPDATE_EXIT and asked
    assert helper._updated_from_relay[0] is True


def test_every_relay_lane_looks_for_a_newer_helper() -> None:
    import inspect

    import tools.helper as helper

    source = inspect.getsource(helper.run_lane)
    assert "_helper_version()))) if always else None" not in source
    assert "newer_offered(" in source


def test_the_lane_on_the_web_site_looks_at_every_known_place(
        monkeypatch, tmp_path) -> None:
    import tools.helper as helper

    monkeypatch.setattr(helper, "HOME", tmp_path)
    (tmp_path / "known.json").write_text(json.dumps(
        {"host": "MainPC", "addresses": ["10.0.0.18"],
         "share": r"\\MainPC\Tools\KaraokeTool"}))
    places = helper.candidates(r"\\MainPC\Tools\KaraokeTool",
                               helper._known())
    assert r"\\10.0.0.18\Tools\KaraokeTool" in places
    import inspect

    assert "candidates(share or _stored_share(), _known())" in \
        inspect.getsource(helper._switch_watch)


def test_the_helper_says_where_it_looked_once(monkeypatch) -> None:
    import tools.helper as helper

    said = []
    monkeypatch.setattr(helper, "_tell", said.append)
    monkeypatch.setattr(helper, "_NOT_FOUND_SAID", [None])
    helper._say_not_found([r"\\a\b", r"\\c\b"])
    helper._say_not_found([r"\\a\b", r"\\c\b"])
    assert len(said) == 1 and r"\\c\b" in said[0]


def _nl():
    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    import importlib

    return importlib.import_module("private.karafun_download.nl_karaoke")


def test_k12_reads_more_titles_and_knows_dutch_artists() -> None:
    nl = _nl()
    assert nl.name_of("André Hazes | Zij gelooft in mij | Karaoke",
                      "x")[0] == "André Hazes - Zij gelooft in mij"
    assert nl.name_of("Frans Bauer – Heb je even voor mij (karaoke)",
                      "x")[0] == "Frans Bauer - Heb je even voor mij"
    items = [{"id": "a", "title": "Frans Bauer - Mooi (Karaoke)",
              "channel": "Any", "from": "artist: Frans Bauer"},
             {"id": "b", "title": "Some Band - Song (Karaoke)",
              "channel": "Any", "from": "channel"},
             {"id": "c", "title": "Geen karaoke hier", "channel": "Any",
              "from": "search: x"}]
    why = Counter()
    chosen = nl.choose(items, {}, set(), {"frans bauer"}, why)
    assert [item["id"] for item in chosen] == ["a"]
    assert why == {"not_dutch": 1, "no_name": 1}


def test_k12_artists_rotate_and_channels_are_kept(tmp_path) -> None:
    nl = _nl()
    artists = {"A": 1, "B": 5, "C": 2}
    first = nl.artists_today(tmp_path, artists, most=2)
    assert first == ["B", "C"]
    nl.mark_searched(tmp_path, first)
    # the same day: the same artists (from the day's store, free)
    assert nl.artists_today(tmp_path, artists, most=2) == ["B", "C"]
    added = nl.keep_channels(tmp_path, [
        {"channel_id": "UCabc", "channel": "Zing Mee"},
        {"channel_id": "UCkf", "channel": "KaraFun"},
        {"channel_id": "", "channel": "x"}])
    assert added == 1 and nl.load_channels(tmp_path) == {"UCabc": "Zing Mee"}
    assert nl.keep_channels(tmp_path, [{"channel_id": "UCabc",
                                        "channel": "Zing Mee"}]) == 0


def test_k12_asks_youtube_once_a_day_per_source(tmp_path) -> None:
    nl = _nl()
    calls = []
    day = nl.Day(tmp_path)
    assert day.get("search:x", lambda: calls.append(1) or [{"id": "a"}]) \
        == [{"id": "a"}]
    assert nl.Day(tmp_path).get("search:x", lambda: calls.append(1)
                                or []) == [{"id": "a"}]
    assert calls == [1]
