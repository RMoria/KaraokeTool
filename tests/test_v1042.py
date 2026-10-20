"""v1.0.42: the lyrics sites in the settings (B715), the version that fits
what the reader saw (B716), the helpers start at once (B717), the videos
read wider too (B718), the makers (B719) and one installation at a time
(B720)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

from modules import lyrics_fetch as lf
from modules import lyrics_sites as ls
from modules import video_makers as vm
from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None,
                                  reason="ffmpeg is not installed here")

LINES_A = ["first line of the song", "second line goes here",
           "third line of the verse", "fourth line to sing",
           "fifth line of the chorus", "sixth and last line"]
LINES_B = LINES_A + ["an extra verse they sang", "with more words to it",
                     "and then the end"]


# -- B715: the sites -----------------------------------------------------------------

def test_the_sites_keep_the_owners_order_and_choice(tmp_path) -> None:
    _private()
    file = tmp_path / "sites.json"
    assert ls.active_sources(ls.load(file))[:2] == ("songteksten", "genius")
    choice = {"order": ["lrclib", "genius"], "off": ["azlyrics"],
              "custom": [{"label": "My Site",
                          "search": "https://example.com/s?q={query}",
                          "link": "/song/"},
                         {"label": "Broken", "search": "not an address"}]}
    ls.save(choice, file)
    names = [site.name for site, _on in ls.sites(ls.load(file))]
    # his order first, then the rest - also a built-in site that is new
    assert names[:2] == ["lrclib", "genius"]
    assert "custom-my-site" in names and "songtexte" in names
    assert not any(name.startswith("custom-broken") for name in names)
    assert "azlyrics" not in ls.active_sources(ls.load(file))


def _private():
    """v1.0.46 (B735): the site readers are private parts - skipped in
    the published program, where they are not."""
    import pytest

    from modules import plugins

    if not plugins.installed():
        pytest.skip("private parts not installed")
    return pytest.importorskip("private.lyrics_sites")


def test_an_own_site_finds_its_song_page() -> None:
    pages = {
        "https://example.com/s?q=Band+One+Long+Track":
            '<a href="/news/1">News</a><a href="/song/band-one/long-track">'
            'Long Track</a><a href="/song/other/x">Other</a>',
    }
    finder = lf.search_page("https://example.com/s?q={query}", "/song/")
    assert finder("Band One", "Long Track", pages.__getitem__) == \
        "https://example.com/song/band-one/long-track"
    finder = lf.search_page("https://example.com/s?q={query}",
                            r"re:/song/[a-z-]+/long")
    assert finder("Band One", "Long Track", pages.__getitem__).endswith(
        "long-track")


def test_lrclib_gives_its_text_and_keeps_its_times(tmp_path) -> None:
    synced = "\n".join(f"[00:{n:02d}.00] {line}"
                       for n, line in enumerate(LINES_A))
    answers = {
        "https://lrclib.net/api/search?track_name=Long+Track&"
        "artist_name=Band+One": json.dumps([
            {"id": 7, "artistName": "Band One", "trackName": "Long Track"}]),
        "https://lrclib.net/api/get/7": json.dumps(
            {"id": 7, "plainLyrics": "\n".join(LINES_A),
             "syncedLyrics": synced}),
    }
    ref = lf.fetch_reference("Band One", "Long Track",
                             fetch=answers.__getitem__, cache=tmp_path,
                             pause=lambda s: None, sources=("lrclib",))
    assert ref is not None and ref.lines == LINES_A
    kept = next(tmp_path.glob("*/lrclib.json"))
    assert "[00:00.00]" in json.loads(kept.read_text())["syncedLyrics"]
    assert lf.parse_lrclib(json.dumps({"instrumental": True})) == []


def _site_fetch(texts: dict[str, list[str]], asked: list):
    """Fake sites: an own search site per name that has the song."""
    def fetch(url: str) -> str:
        asked.append(url)
        for name, lines in texts.items():
            if url == f"https://{name}.example/song/band-one-long-track":
                return "<div>" + "<br>".join(lines) + "</div>"
            if url.startswith(f"https://{name}.example/s?"):
                return '<a href="/song/band-one-long-track">Long Track</a>'
        raise lf.FetchError("no")
    return fetch


def test_a_new_site_is_asked_and_the_rest_comes_from_the_cache(
        tmp_path, monkeypatch) -> None:
    choice = {"custom": [{"label": n, "search": f"https://{n}.example/s?q="
                          "{query}", "link": "/song/"} for n in ("a", "b")]}
    monkeypatch.setattr(ls, "load", lambda path=None: choice)
    asked: list = []
    fetch = _site_fetch({"a": LINES_A, "b": LINES_B}, asked)
    first = lf.fetch_reference("Band One", "Long Track", fetch=fetch,
                               cache=tmp_path, pause=lambda s: None,
                               sources=("custom-a",))
    assert first.sources == ["custom-a"]
    count = len(asked)
    both = lf.fetch_reference("Band One", "Long Track", fetch=fetch,
                              cache=tmp_path, pause=lambda s: None,
                              sources=("custom-a", "custom-b"))
    assert set(both.versions) == {"custom-a", "custom-b"}
    assert all("a.example" not in url for url in asked[count:])
    # artist and title the other way round: the same song, not asked again
    count = len(asked)
    again = lf.fetch_reference("Long Track", "Band One", fetch=fetch,
                               cache=tmp_path, pause=lambda s: None,
                               sources=("custom-a", "custom-b"))
    assert again is not None and len(asked) == count


# -- B716: the version that fits what was seen ---------------------------------------------

def test_what_the_reader_saw_chooses_the_version() -> None:
    reference = lf.Reference("Band One", "Long Track", LINES_A,
                             ["a", "b"], [], 80.0,
                             versions={"a": LINES_A, "b": LINES_B})
    seen = lf.normal_words(" ".join(LINES_B[:8]))
    chosen = lf.choose_version(reference, seen, "ocr")
    assert chosen.lines == LINES_B and chosen.chosen_by == "ocr"
    assert chosen.sites_choice == "a" and chosen.sources[0] == "b"
    assert chosen.scores["b"] > chosen.scores["a"]
    seen = lf.normal_words(" ".join(LINES_A))
    assert lf.choose_version(reference, seen, "ocr").lines == LINES_A
    # one version, or too little seen: as it was
    single = lf.Reference("x", "y", LINES_A, ["a"], versions={"a": LINES_A})
    assert lf.choose_version(single, seen, "ocr") is single
    assert lf.choose_version(reference, ["one"], "ocr") is reference


def test_e2_takes_the_version_that_fits_too() -> None:
    from modules import video_learning as vlearn

    read = {"lines": [{"text": line} for line in LINES_B[:8]]}
    lines, site = vlearn.best_version({"a": LINES_A, "b": LINES_B}, read, [])
    assert site == "b" and lines[-1]["text"] == "and then the end"


# -- B717: the helpers start at once ----------------------------------------------------

def test_rounds_handed_over_while_the_test_runs(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "helper" / "kt_work").ensure()
    batches = [[_job("a"), _job("b")], [], [_job("c")], None]

    def feed():
        return batches.pop(0)

    answers = []
    counts = wq.run_jobs(queue, [], "1.0.42",
                         {"k": lambda job, q, stop: {"n": job["id"]}},
                         answers.append, lambda: False, poll_s=1,
                         sleep=lambda s: None, test="9.6", feed=feed,
                         feed_kinds=["k"])
    assert counts["answered"] == 3 and not batches
    record = json.loads(next((queue.root / "runs").glob("*.json"))
                        .read_text())
    assert record["state"] == "done"


def _job(name: str) -> dict:
    return {"id": wq.job_id(name), "kind": "k", "class": "c:x",
            "needs": [], "label": name, "payload": {"n": name}}


def test_the_count_grows_with_rounds_found_later() -> None:
    from modules import test_panel

    shown = []
    steps = test_panel.Steps(lambda *a: shown.append(a), "x", 2)
    steps.more(3)
    steps.tick()
    assert shown[-1][-1] == 5 and shown[-1][-2] == 1


@needs_ffmpeg
def test_1_5_21_reads_while_it_still_copies_and_reads_wide_videos_wide(
        tmp_path, monkeypatch) -> None:
    from modules import separation_trial
    from modules import video_trial as vt
    from tests.test_v0149 import _project

    context = _project(tmp_path / "Tools" / "KaraokeTool", "One")
    folder = tmp_path / "Tools" / "karaokevideo" / "load"
    folder.mkdir(parents=True)
    for name, size in (("Band One - Long Track.mp4", "1280x720"),
                       ("Band Two - Small Song.mp4", "320x240")):
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                        f"testsrc=size={size}:rate=5", "-t", "1",
                        str(folder / name)], check=True)
    monkeypatch.setattr(separation_trial, "local_capabilities",
                        lambda: {"ffmpeg", "ocr"})
    # v1.0.44: reading wide only when asked for
    monkeypatch.setattr(vt, "read_wide", lambda: True)
    reference = lf.Reference("Band One", "Long Track", LINES_A, ["a", "b"],
                             versions={"a": LINES_A, "b": LINES_B})
    monkeypatch.setattr(lf, "fetch_reference", lambda *a, **k: reference)
    widths = []

    def reading(job, queue, stop):
        widths.append(job["payload"].get("width", 640))
        return {"read": {"path": "", "duration": 9.0, "lines": [
            {"text": line, "appear": 1.0 + n, "vanish": 2.0 + n,
             "kind": "line", "words": []}
            for n, line in enumerate(LINES_B)]}}

    monkeypatch.setattr(vt, "run_round", reading)
    text = vt.run(context, lambda *a: None, lambda: False)
    assert sorted(widths) == [640, 640, 1280]
    kept = json.loads((Path(context.paths.logs_dir) /
                       "video_trial.json").read_text())
    wide = next(r for r in kept if r["video"].endswith("Long Track.mp4"))
    assert wide["source"]["width"] == 1280 and wide["hires"] is not None
    assert wide["chosen_by"] == "ocr"
    assert "720-1079" in text and "< 480" in text


# -- B719: the makers ----------------------------------------------------------------------

def test_a_name_in_the_intros_of_two_songs_is_a_maker() -> None:
    from modules.video_lyrics import Sighting

    def seen(*texts):
        return [Sighting(time, text, (0, 0, 1, 1), 0.9)
                for time, text in texts]

    found = {
        "v1": vm.candidates(seen((1.0, "SuperSing presents"),
                                 (40.0, "hello world")), {"hello", "world"}),
        "v2": vm.candidates(seen((2.0, "www.supersing.com"),
                                 (50.0, "other words")), {"other", "words"}),
        "v3": vm.candidates(seen((3.0, "Karaoke"), (60.0, "late text")),
                            set()),
        "v4": vm.candidates(seen((4.0, "SuperSing"),), set()),
    }
    makers = vm.assign(found, {"v1": "song a", "v2": "song b",
                               "v3": "song c", "v4": "song d"},
                       general={"karaoke"})
    assert makers == {"v1": "supersing", "v2": "supersing",
                      "v4": "supersing"}
    # one song in two videos is no maker
    assert vm.assign({"v1": {"supersing"}, "v2": {"supersing"}},
                     {"v1": "x", "v2": "x"}, general=set()) == {}


# -- B720: one installation at a time ----------------------------------------------------

def _helper():
    sys.path.insert(0, str(ROOT))
    from tools import helper

    return helper


def test_no_update_while_an_installation_runs(tmp_path) -> None:
    helper = _helper()
    share = tmp_path / "share"
    (share / "helper").mkdir(parents=True)
    (share / "modules").mkdir()
    (share / "helper" / "install_helper.bat").write_text(
        'set "HELPER_VERSION=3.0.1"\r\n')
    (share / "modules" / "__init__.py").write_text('__version__ = "3.0.1"\n')
    import os

    for path in share.rglob("*"):
        os.utime(path, (time.time() - 3600, time.time() - 3600))
    home = tmp_path / "home"
    home.mkdir()
    (home / helper.INSTALLED_FILE).write_text("3.0.0\n")
    assert helper.update_waiting(str(share), home)
    (home / "installing.lock").write_text("now")
    assert not helper.update_waiting(str(share), home)
    assert helper.launch_update(str(share), home) is False


def test_the_installer_waits_for_another_and_for_the_running_helper() -> None:
    raw = (ROOT / "helper" / "install_helper.bat").read_bytes()
    text = raw.decode("cp1252")
    assert b"\r\n" in raw
    assert "Another installation of the helper is running" in text
    assert "call :stop_running_helper" in text
    assert text.index('set "OTHER="') < text.index('set "LOG=')
    assert text.index("call :stop_running_helper") > text.index(
        'installing.lock" echo')
    assert "geinstalleerd" not in text
