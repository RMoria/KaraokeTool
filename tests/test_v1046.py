"""v1.0.46: parts for home use kept apart (B735), links to a karaoke video
of a song (B736) and a song list that finds more names (B737)."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from modules import lyrics_fetch as lf
from modules import lyrics_sites as ls
from modules import plugins
from modules import song_catalog as sc
from modules import song_links
from modules import video_trial as vt

ROOT = Path(__file__).resolve().parents[1]


def _youtube():
    if not plugins.installed():
        pytest.skip("private parts not installed")
    return pytest.importorskip("private.youtube")


@pytest.fixture
def without_private(monkeypatch):
    monkeypatch.setenv(plugins.OFF_VARIABLE, "1")
    plugins.reset()
    yield
    monkeypatch.delenv(plugins.OFF_VARIABLE)
    plugins.reset()


# -- B735: the private parts ------------------------------------------------------------------

def test_without_the_private_parts_only_the_open_database_is_there(
        without_private, tmp_path) -> None:
    assert not plugins.installed()
    names = [site.name for site, _on in ls.sites(ls.load(tmp_path / "x"))]
    assert names == ["lrclib"]
    assert lf.finder_for("genius") is None
    # the program's own reader of any page still reads
    page = "<div>" + "<br>".join(f"line {n} of a song" for n in range(9)) \
        + "</div>"
    assert len(lf.parse_lyrics("genius", page)) >= lf.MIN_LINES


def test_a_site_of_the_private_parts_is_asked_when_they_are_back(
        without_private, tmp_path) -> None:
    lf.fetch_reference("Band", "Song", fetch=lambda url: "[]",
                       cache=tmp_path, pause=lambda s: None,
                       sources=("genius", "lrclib"))
    nothing = json.loads(next(tmp_path.rglob("nothing.json")).read_text())
    assert nothing["asked"] == ["lrclib"]


def test_with_the_private_parts_the_sites_keep_their_first_order(
        tmp_path) -> None:
    if not plugins.installed():
        pytest.skip("private parts not installed")
    names = [site.name for site, _on in ls.sites(ls.load(tmp_path / "x"))]
    assert names[:3] == ["songteksten", "genius", "lrclib"]
    assert lf.finder_for("genius") is not None


def test_a_broken_plugin_does_not_stop_the_program(tmp_path, monkeypatch,
                                                   caplog) -> None:
    root = tmp_path / "private"
    root.mkdir()
    (root / "__init__.py").write_text("")
    (root / "good.py").write_text(
        "def register(r):\n    r.links.append(lambda a, t, l: [])\n")
    (root / "bad.py").write_text("raise RuntimeError('broken')\n")
    monkeypatch.setattr(plugins, "FOLDER", root)
    monkeypatch.delenv(plugins.OFF_VARIABLE, raising=False)
    import sys

    for name in [n for n in sys.modules if n == "private" or
                 n.startswith("private.")]:
        monkeypatch.delitem(sys.modules, name)
    plugins.reset()
    try:
        found = plugins.registry()
        assert found.loaded == ["good"] and len(found.links) == 1
    finally:
        plugins.reset()
        for name in [n for n in sys.modules if n == "private" or
                     n.startswith("private.")]:
            sys.modules.pop(name)


def test_the_private_parts_travel_to_the_helpers_but_never_out() -> None:
    from modules import run_code

    files = [p.relative_to(ROOT).as_posix()
             for p in run_code._code_files(ROOT)]
    if (ROOT / "private").is_dir():
        assert "private/youtube.py" in files
    if not (ROOT / "tools" / "github_export.py").exists():
        pytest.skip("the export tool does not export itself")
    spec = importlib.util.spec_from_file_location(
        "github_export", ROOT / "tools" / "github_export.py")
    export = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(export)
    assert not export._wanted(ROOT / "private" / "youtube.py", ROOT)
    assert "private/" in export.GITIGNORE_TEXT


def test_no_published_module_imports_the_private_parts() -> None:
    for path in (ROOT / "modules").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "from private" not in text and "import private" not in text, \
            path.name


# -- B736: links ---------------------------------------------------------------------------------

def test_without_anything_the_link_is_a_search(without_private) -> None:
    found = song_links.links("Band One", "Long Track", look_up=True)
    assert len(found) == 1 and found[0].kind == "search"
    assert "Band+One+Long+Track+karaoke" in found[0].url


def _answer(*items):
    return json.dumps({"items": [
        {"id": {"videoId": vid}, "snippet": {"title": title,
                                             "channelTitle": channel}}
        for vid, title, channel in items]})


def test_the_video_that_fits_is_found_once_and_kept(tmp_path,
                                                    monkeypatch) -> None:
    yt = _youtube()
    asked = []

    def get(url):
        asked.append(url)
        return _answer(
            ("a", "Long Track - Band One | Karaoke Version", "Zoom Karaoke"),
            ("b", "Long Track (in the style of Band One) karaoke", "Cover"),
            ("c", "Band One - Long Track (Karaoke Version)", "KaraFun"),
            ("d", "Another Song karaoke", "KaraFun"))

    monkeypatch.setattr(yt, "_get", get)
    settings = dict(yt.DEFAULTS, api_key="k")
    cache = tmp_path / "links.json"
    found = yt.find("Band One", "Long Track", True, settings,
                    cache_path=cache)
    assert found["id"] == "c"
    again = yt.find("Band One", "Long Track", True, settings,
                    cache_path=cache)
    assert again["id"] == "c" and len(asked) == 1


def test_the_days_searches_are_kept_to(tmp_path, monkeypatch) -> None:
    yt = _youtube()
    monkeypatch.setattr(yt, "_get", lambda url: _answer())
    settings = dict(yt.DEFAULTS, api_key="k", daily_searches=2)
    cache = tmp_path / "links.json"
    for number in range(4):
        yt.find("Band", f"Song {number}", True, settings, now=1e9,
                cache_path=cache)
    data = json.loads(cache.read_text())
    assert data["used"] == 2 and len(data["none"]) == 2


def test_a_used_up_day_gives_search_links_until_the_next(tmp_path,
                                                         monkeypatch) -> None:
    yt = _youtube()

    def used_up(url):
        raise yt.QuotaUsedUp("quotaExceeded")

    monkeypatch.setattr(yt, "_get", used_up)
    settings = dict(yt.DEFAULTS, api_key="k")
    cache = tmp_path / "links.json"
    assert yt.find("Band", "Song", True, settings, now=1e9,
                   cache_path=cache) is None
    data = json.loads(cache.read_text())
    assert yt.searches_left(settings, data, now=1e9) == 0
    assert yt.searches_left(settings, data, now=1e9 + 86400) > 0


def test_no_key_no_search(tmp_path, monkeypatch) -> None:
    yt = _youtube()
    monkeypatch.setattr(yt, "_get", lambda url: pytest.fail("searched"))
    assert yt.find("Band", "Song", True, dict(yt.DEFAULTS),
                   cache_path=tmp_path / "c.json") is None


def test_the_settings_file_keeps_its_guide(tmp_path) -> None:
    yt = _youtube()
    path = tmp_path / "youtube.json"
    yt.ensure_settings_file(path)
    data = json.loads(path.read_text())
    assert data["_help"] and data["api_key"] == ""
    assert "Zoom Karaoke" in data["avoided_channels"]
    yt.save_settings(dict(yt.load_settings(path), api_key=" abc "), path)
    assert yt.load_settings(path)["api_key"] == "abc"


def test_projects_without_a_video_get_a_link(without_private) -> None:
    known = [vt.Project("p1", "Band One", "Long Track"),
             vt.Project("p2", "Band Two", "Short Song")]
    match = vt.Match(Path("v.mp4"))
    match.project = "p1"
    rows = vt.missing_rows(known, [match])
    assert len([r for r in rows if r.startswith("| p")]) == 1
    assert "Band+Two+Short+Song" in "\n".join(rows)


# -- B737: more names from the song list -----------------------------------------------------------

def test_a_name_with_more_words_still_finds_its_song() -> None:
    catalog = sc.Catalog("x", [("Neil Diamond", "Sweet Caroline"),
                               ("Diamond Band", "Sweet"),
                               ("Queen", "Forever"),
                               ("Queen", "Who Wants to Live Forever")])
    hit = catalog.lookup("Sweet Caroline Neil Diamond KaraFun HD")
    assert hit[:2] == ("Neil Diamond", "Sweet Caroline")
    hit = catalog.lookup("Queen Who Wants To Live Forever from a maker")
    assert hit[:2] == ("Queen", "Who Wants to Live Forever")
    assert catalog.lookup("Something else entirely") is None


def test_two_songs_held_alike_are_no_answer() -> None:
    catalog = sc.Catalog("x", [("Band", "One Song"), ("Other", "Band Song")])
    assert catalog.lookup("band one song other karaoke") is None
