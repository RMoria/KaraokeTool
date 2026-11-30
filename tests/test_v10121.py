"""v1.0.121: a helper of the web site updates from the program the web
site gave, not from the local address in share.txt."""
from pathlib import Path

from tools import helper

ROOT = Path(__file__).resolve().parents[1]


def test_the_installer_is_told_where_the_program_is(tmp_path,
                                                     monkeypatch) -> None:
    source = tmp_path / "web_src" / "KaraokeTool"
    (source / helper.INSTALLER).parent.mkdir(parents=True)
    (source / helper.INSTALLER).write_text("rem")
    started = []
    monkeypatch.setattr(helper.subprocess, "Popen",
                        lambda command, **kwargs: started.append(command))
    monkeypatch.setattr(helper, "_installing", lambda home=None: False)
    from modules import keep_awake

    monkeypatch.setattr(keep_awake, "hold_during_update",
                        lambda home: None)
    assert helper.launch_update(str(source), tmp_path)
    assert started[0][-2:] == ["/update", str(source)]


def test_the_installer_tries_the_laptop_first_then_the_web() -> None:
    text = (ROOT / "helper" / "install_helper.bat").read_text(
        encoding="cp1252")
    order = [text.index(line) for line in (
        'if defined STORED call :try_source "%STORED%"',
        'call :try_source "%%~fI"',
        'if not "%~2"=="" call :try_source "%~2"',
        "call :try_web",
        "--fetch-web")]
    assert order == sorted(order)
    assert 'set "WEB_SRC=%HOME_DIR%\\web_src\\KaraokeTool"' in text
    assert 'if not defined FROM_WEB > "%HOME_DIR%\\share.txt"' in text


def test_the_web_copy_is_fetched_without_installing(tmp_path,
                                                     monkeypatch) -> None:
    from types import SimpleNamespace

    monkeypatch.setattr(helper, "HOME", tmp_path)
    fetched = []

    class Relay:
        Client = staticmethod(lambda url, key: SimpleNamespace(url=url))

        @staticmethod
        def helper_config(home):
            return {"url": "u", "key": "k"}

        @staticmethod
        def fetch_release(client, target):
            fetched.append(target)
            return target / "KaraokeTool"

    assert helper.fetch_from_web(Relay) == tmp_path / "web_src" / \
        "KaraokeTool"
    assert fetched == [tmp_path / "web_src"]



# -- from the logs of 6-9 November ----------------------------------------------

def test_a_network_fault_does_not_stop_the_trial() -> None:
    from modules import work_queue

    assert work_queue.passing_fault(
        "OSError: [WinError 59] Er is een onverwachte netwerkfout")
    assert not work_queue.passing_fault("ValueError: no lyrics")
    trial = work_queue.Trial([{"id": "a", "kind": "k", "label": "a"}])
    seen = []
    answer = trial.wrap(seen.append)
    answer({"job": {"id": "a", "label": "a"},
            "result": {"failed": "OSError: [WinError 59] netwerkfout"}})
    assert not trial.faults and trial.feed() == []


def test_a_long_title_gets_a_short_cache_folder(tmp_path) -> None:
    from modules import lyrics_fetch

    folder = lyrics_fetch._folder("Someone", "word " * 80, tmp_path)
    other = lyrics_fetch._folder("Someone", "word " * 81, tmp_path)
    assert len(folder.name) <= lyrics_fetch.SLUG_MAX and folder != other
    assert lyrics_fetch._folder("A", "B", tmp_path).name == "a-b"


def test_a_disc_of_a_taken_name_follows_the_rule(tmp_path) -> None:
    from modules import cdg_done

    discs = tmp_path / "karaokevideo" / "karaokecd"
    (discs / "cdg_text").mkdir(parents=True)
    read = cdg_done.read_folder(discs)
    read.mkdir(parents=True)
    (discs / "A - B.cdg").write_bytes(b"x" * 20)
    (discs / "A - B.mp3").write_bytes(b"m")
    (read / "A - B.cdg").write_bytes(b"y" * 10)
    (read / "A - B.mp3").write_bytes(b"n")
    assert cdg_done.settle_twin(discs, discs / "A - B.cdg", read)
    assert not (read / "A - B.cdg").exists()        # the smaller went aside
    aside = list((tmp_path / "_to_delete" / cdg_done.TWINS).rglob("*"))
    assert any(p.name == "A - B.cdg" for p in aside)
    (read / "A - B.cdg").write_bytes(b"z" * 30)       # now a bigger one
    assert not cdg_done.settle_twin(discs, discs / "A - B.cdg", read)
    assert not (discs / "A - B.cdg").exists() and \
        not (discs / "A - B.mp3").exists()


def test_the_watch_names_the_other_work() -> None:
    import threading
    import time

    from modules import gui_watchdog

    stop = []

    def busy() -> None:
        while not stop:
            sum(range(1000))

    thread = threading.Thread(target=busy, name="busy_one", daemon=True)
    thread.start()
    try:
        time.sleep(0.05)
        text = gui_watchdog.others_busy(threading.get_ident())
        assert "[busy_one]" in text
    finally:
        stop.append(1)


# -- is there really a colour running through? ---------------------------------

def test_a_front_behind_a_flash_is_found_back() -> None:
    import numpy as np

    from modules import video_lyrics as vl

    letters = np.full(100, 5)
    columns = np.array([5 + c // 10 for c in range(100)], float)
    columns[[3, 30, 55, 80, 97, 12, 44, 66, 71, 88, 22, 60, 92, 35, 77,
             50, 5, 15, 25, 40, 65, 85]] = 40          # a flash, scattered
    assert vl.settled_curve(columns) is None
    curve = vl.rescued_curve(columns, letters)
    assert curve is not None and np.isnan(curve[30])


def test_a_few_changed_columns_are_no_front() -> None:
    import numpy as np

    from modules import video_lyrics as vl

    letters = np.full(300, 5)
    columns = np.full(300, np.nan)
    columns[100:130] = np.arange(30) // 3            # rises, but 10 %
    columns[[10, 200, 250]] = 2
    assert vl.rescued_curve(columns, letters) is None


def test_a_video_without_fronts_is_timed_by_its_lines() -> None:
    from modules import karafun_check

    times = karafun_check.line_times(["one", "three"], 10.0, 18.0)
    assert times[0][0] == 10.0 and times[-1][1] == 18.0
    assert all(item[2] for item in times)
    assert times[0][1] - times[0][0] < times[1][1] - times[1][0]
    assert karafun_check.READ_VERSION >= "2" and \
        karafun_check.FINISH_VERSION >= "3"


def test_check_times_a_video_without_fronts_by_its_lines() -> None:
    from modules import karafun_check, video_lyrics

    read = video_lyrics.VideoLyrics("v", 30, [
        video_lyrics.LyricLine("hold me now", 2.0, 5.0, "line"),
        video_lyrics.LyricLine("never let go", 5.0, 9.0, "line")])

    class Ref:
        lines = ["hold me now", "never let go"]

        def words(self):
            return " ".join(self.lines).split()

    found = karafun_check.check(read, Ref(), vote=False)
    numbers = found["numbers"]
    assert numbers["timing"] == "line"
    assert numbers["timed"] == numbers["words"] == 6
    assert numbers["complete"] == "yes"


# -- songs without lyrics ------------------------------------------------------

def _read(lines):
    from modules import video_lyrics

    return video_lyrics.VideoLyrics("v", 60, [
        video_lyrics.LyricLine(text, 2.0 * k, 2.0 * k + 2, "line")
        for k, text in enumerate(lines)])


class _Packs:
    @staticmethod
    def detect(text):
        return ""

    @staticmethod
    def words(lang):
        return frozenset()


def test_the_site_that_fits_the_video_is_taken() -> None:
    from modules import karafun_check, lyrics_fetch

    read = _read(["walking down the road", "under a sky of blue",
                  "singing all the way home"])
    sites = {"genius": ["another song entirely", "nothing alike here",
                        "far away from this one"],
             "songteksten": ["walking down the road", "under a sky of blue",
                             "singing all the way home"]}
    found = karafun_check._other_lyrics(read, "A", "B", {}, _Packs,
                                        lyrics_fetch, sites)
    assert found["numbers"]["lyrics_from"] == "site:songteksten"
    assert found["numbers"]["coverage"] == 100.0


def test_a_cover_is_found_by_its_title(monkeypatch) -> None:
    from modules import karafun_check, lyrics_fetch

    read = _read(["walking down the road", "under a sky of blue",
                  "singing all the way home"])
    right = lyrics_fetch.Reference("Original", "Song", [
        "walking down the road", "under a sky of blue",
        "singing all the way home"], ["genius"])
    wrong = lyrics_fetch.Reference("Other", "Song", [
        "a different text", "with other words", "and other lines"],
        ["genius"])
    asked = []
    monkeypatch.setattr(lyrics_fetch, "fetch_one",
                        lambda a, t: {"Original": right,
                                      "Other": wrong}.get(a))
    monkeypatch.setattr(lyrics_fetch, "search_by_text",
                        lambda q, limit=3: asked.append(q) or
                        [("Other", "Song"), ("Original", "Song")])
    found = karafun_check._other_lyrics(read, "Standards", "Song", None,
                                        _Packs, lyrics_fetch, {})
    assert found["numbers"]["lyrics_from"].startswith("title: Original")
    assert asked == ["Song"]
    # nothing that fits: no lyrics, and not called wrong
    monkeypatch.setattr(lyrics_fetch, "search_by_text",
                        lambda q, limit=3: [("Other", "Song")])
    found = karafun_check._other_lyrics(read, "Standards", "Song", None,
                                        _Packs, lyrics_fetch, {})
    assert not found["numbers"]["reference_lines"]
    assert "wrong_lyrics" not in found["numbers"]


# -- CD words that were read but did not count -----------------------------------

def test_marks_and_twins_of_a_disc_count_as_read() -> None:
    from modules.cdg_glyphs import is_read

    assert is_read({"text": "?Cause", "exact": True, "confirmed": "lexicon"})
    assert is_read({"text": "you?", "exact": True, "confirmed": "lyrics"})
    assert not is_read({"text": "y?u", "exact": False, "filled": "x",
                        "confirmed": "lyrics"})
    assert is_read({"text": "little", "exact": False, "why": "twin",
                    "confirmed": "lyrics"})
    assert not is_read({"text": "little", "exact": False, "why": "twin",
                        "confirmed": "sound"})
    assert not is_read({"text": "l?ttle", "exact": False, "why": "unknown",
                        "confirmed": "lyrics"})
