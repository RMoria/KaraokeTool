"""v1.0.136: the Linux installer for a normal Linux computer (curl, no Qt,
no cache, room and memory checked), every helper needs 7 GB of memory,
QQ Music and YouTube Music as lyrics sites, E.4 on a sample without Kugou,
a numba cache per process of the pool (see tests/test_v10135.py)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_linux_installer_fits_a_normal_computer() -> None:
    text = (ROOT / "helper" / "install_helper.sh").read_text(
        encoding="utf-8")
    assert "ffmpeg curl" in text and "UV_NO_CACHE=1" in text
    assert "requirements_linux.txt" in text and "PySide6|pytest" in text
    assert "--prefetch-whisper" not in text
    assert "7 * 1024 * 1024" in text and "10 * 1024 * 1024" in text
    assert "SUDO_USER" in text


def test_a_helper_below_7_gb_takes_no_work(tmp_path, monkeypatch) -> None:
    import tools.helper as helper

    said = []
    monkeypatch.setattr(helper, "_total_ram", lambda: 3.8)
    monkeypatch.setattr(helper, "_tell", said.append)
    monkeypatch.setattr(helper, "plan_lanes", lambda requested: (
        _ for _ in ()).throw(AssertionError("no lanes")))
    assert helper.serve("", tmp_path) == 0
    assert "3.8" in said[0] and "7" in said[0]
    assert helper.MIN_RAM_GB == 7.0


# -- E.4 and the music services as lyrics sites ------------------------------------------------

def _private(name):
    import os

    import pytest

    if os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        pytest.skip("private part left out")
    return pytest.importorskip(name)


def test_e4_asks_a_sample_of_the_karafun_videos() -> None:
    e4 = _private("private.synced_sources")

    class M:
        def __init__(self, video):
            self.video = video

    matches = [M(f"karafun/{n}.mp4") for n in range(1000)] + \
        [M("other/a.mp4")]
    chosen = e4.sample_videos(matches, most=10)
    assert len(chosen) == 11 and chosen[0].video == "other/a.mp4"
    assert "Kugou" not in e4.SOURCES and e4.KARAFUN_MOST == 300


def test_music_services_are_lyrics_sites(monkeypatch) -> None:
    sites = _private("private.lyrics_sites")
    from modules import lyrics_fetch, plugins

    names = {site.name for site in plugins.registry().sites}
    assert {"qqmusic", "ytmusic"} <= names
    lines = sites.parse_timed(
        "[ti:Song]\n[00:00.00]作词 : Somebody\n[00:01.00]Lyrics by: X\n"
        "[00:02.00]first line here\n[00:04.00]second line here")
    assert lines == ["first line here", "second line here"]
    e4 = _private("private.synced_sources")
    monkeypatch.setitem(e4.OWN, "QQMusic", lambda terms, duration, plain=False:
                        "[00:01.00]hello")
    found = sites._timed_finder("QQMusic")("A", "B", None)
    assert isinstance(found, lyrics_fetch.Text) and "hello" in found

    def broken(terms, duration, plain=False):
        raise KeyError("videoId")

    monkeypatch.setitem(e4.OWN, "YTMusic", broken)
    import pytest

    with pytest.raises(OSError):
        sites._timed_finder("YTMusic")("A", "B", None)


def test_a_finder_may_give_the_text_itself(tmp_path) -> None:
    from modules import lyrics_fetch as lf, plugins

    text = "\n".join(f"line number {n} of the song" for n in range(12))
    reg = plugins.registry()
    old = reg.finders.get("demo")
    reg.finders["demo"] = lambda artist, title, fetch: lf.Text(text)
    reg.parsers["demo"] = lambda raw: raw.splitlines()

    def no_fetch(url):
        raise AssertionError("no page to fetch")

    try:
        found = lf.fetch_one("A", "B", fetch=no_fetch, cache=tmp_path,
                             pause=lambda s: None, sources=("demo",))
    finally:
        if old is None:
            reg.finders.pop("demo", None)
            reg.parsers.pop("demo", None)
    assert found is not None and found.lines
