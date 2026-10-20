"""v1.0.30: reference lyrics from three sites, compared with each other.

The pages are made up here; they only follow the shape of the real ones
(a search page with links, a JSON answer, lyrics marked or not, a menu and
other things around them).
"""
from __future__ import annotations

import pathlib

import json
from pathlib import Path

import pytest

from modules import lyrics_fetch as lf

SONG = ["Clatter clatter clatter clatter", "Clatter clatter oh oh", "",
        "Miles of track are rushing under me",
        "I am on my way to you", "Because I am mad about you", "",
        "Left early in the morning", "In the quiet after night",
        "I missed you so", "Tonight I will be home"]


def _menu() -> str:
    return ("<nav><ul>" + "".join(f"<li><a href='/x{i}'>Menu {i}</a></li>"
                                  for i in range(12)) + "</ul></nav>")


def _plain_page(lines=SONG) -> str:
    body = "<br>\n".join(lines)
    return (f"<html><head><title>x</title><script>var a='b\\nc';</script>"
            f"</head><body>{_menu()}<h1>Long Track</h1>"
            f"<p>This is the text of a song you can read here, and its "
            f"lines are all far too long to be sung, like a piece of "
            f"explanation by the website itself.</p>"
            f"<div class='content'>{body}</div>"
            f"<footer><a href='/a'>About us</a><br><a href='/b'>Privacy</a>"
            f"</footer></body></html>")


def _genius_page(lines=SONG) -> str:
    body = "<br/>".join(
        (f"<a href='#n'><span>{line}</span></a>" if line else "")
        for line in ["[Verse 1]"] + lines)
    return ("<html><body><div data-lyrics-container='true' "
            "data-exclude-from-selection='true'>1 Contributor Translations"
            "</div><div data-lyrics-container='true'>" + body +
            "</div><div class='related'>"
            + "<br>".join(f"Other song {i}" for i in range(10))
            + "</div></body></html>")


def _az_page(lines=SONG) -> str:
    return ("<html><body><div class='ringtone'>x</div><b>\"Long Track\"</b>"
            "<br><br><!-- Usage of azlyrics.com content by any third-party "
            "lyrics provider is prohibited by our licensing agreement. "
            "Sorry about that. -->\n<div>\n" + "<br>\n".join(lines)
            + "\n</div><div class='x'>Submit Corrections</div></body></html>")


def _private():
    """v1.0.46 (B735): the site readers are private parts - skipped in
    the published program, where they are not."""
    import pytest

    from modules import plugins

    if not plugins.installed():
        pytest.skip("private parts not installed")
    return pytest.importorskip("private.lyrics_sites")


def test_a_plain_page_gives_the_lines_and_not_the_menu() -> None:
    got = lf.parse_lyrics("songteksten", _plain_page())
    assert [line for line in got if line] == [line for line in SONG if line]
    assert not any("Menu" in line or "Privacy" in line for line in got)


def test_genius_marks_its_lyrics_and_the_headers_go() -> None:
    _private()
    got = lf.parse_lyrics("genius", _genius_page())
    assert [line for line in got if line] == [line for line in SONG if line]
    assert not any("Contributor" in line or "[" in line for line in got)


def test_azlyrics_hides_the_lyrics_behind_a_comment() -> None:
    _private()
    got = lf.parse_lyrics("azlyrics", _az_page())
    assert [line for line in got if line] == [line for line in SONG if line]


def test_a_page_without_lyrics_gives_nothing() -> None:
    page = "<html><body><p>Sorry, not found.</p><p>Please try again"\
           "</p></body></html>"
    assert lf.parse_lyrics("songteksten", page) == []
    assert lf.parse_lyrics("azlyrics", page) == []
    assert lf.parse_lyrics("genius", "") == []


def test_markup_that_is_left_open_does_not_swallow_the_page() -> None:
    page = ("<html><body><ul><li>one<li>two</ul><div class='menu'><p>open"
            "</div><div>" + "<br>".join(SONG) + "</div></body></html>")
    got = lf.parse_lyrics("songteksten", page)
    assert "I am on my way to you" in got


def test_names_are_cleaned_and_split() -> None:
    assert lf.clean_title(
        "Band One & Friends - Long Track (Clatter Clatter) (Audio Only)") \
        == ("Band One & Friends", "Long Track (Clatter Clatter)")
    assert lf.clean_title("give me a moment lyrics") == (
        "", "give me a moment")
    assert lf.clean_title("SINGER - Free of wanting [Official Video]") == (
        "SINGER", "Free of wanting")
    assert lf.clean_title('"Some Singer - Blood, Sweat And Tears"') == (
        "Some Singer", "Blood, Sweat And Tears")
    assert lf.clean_title("") == ("", "")


def test_slugs_and_words() -> None:
    assert lf.slug("Band One & Friends") == "band-one-friends"
    assert lf.slug("Beyoncé – Déjà Vu", keep="") == "beyoncedejavu"
    assert lf.normal_words("Ça va, J'étais l’homme!") == [
        "ca", "va", "j'etais", "l'homme"]


def test_songtext_search_picks_the_page_of_the_song() -> None:
    search = ("<a href='/lyric/192/109493/band-one/not-so-long.html'>"
              "Not So Long - Band One</a>"
              "<a href='/lyric/192/5699/band-one/long-track.html'>"
              "Long Track - Band One</a>")
    asked = []

    def fetch(url):
        asked.append(url)
        return search
    page = _private().songtext_page("Band One", "Long Track", fetch)
    assert page == "https://songteksten.net/lyric/192/5699/band-one/" \
                   "long-track.html"
    assert "q=Band+One+Long+Track" in asked[0]
    assert _private().songtext_page("Iemand", "Heel Anders", fetch) is None


def test_genius_search_reads_the_json() -> None:
    answer = json.dumps({"response": {"sections": [{"hits": [
        {"result": {"title": "Long Track (Clatter Clatter)",
                    "url": "https://genius.com/Band-one-long-track-lyrics",
                    "primary_artist": {"name": "Band One"}}},
        {"result": {"title": "Andere",
                    "url": "https://genius.com/Iemand-andere-lyrics",
                    "primary_artist": {"name": "Iemand"}}}]}]}})
    page = _private().genius_page("Band One", "Long Track", lambda url: answer)
    assert page == "https://genius.com/Band-one-long-track-lyrics"
    assert _private().genius_page("A", "B", lambda url: "not json") is None


def test_azlyrics_address_follows_from_the_names() -> None:
    page = _private().azlyrics_page("Band One & Friends", "Long Track (Clatter)",
                            lambda url: "")
    assert page == "https://www.azlyrics.com/lyrics/bandone/longtrack.html"
    assert _private().azlyrics_page("The Police", "Don't Stand So Close To Me",
                            lambda url: "").endswith(
        "/lyrics/police/dontstandsoclosetome.html")
    assert _private().azlyrics_page("", "x", lambda url: "") is None


def test_the_sites_are_compared_and_a_strange_one_is_left_out() -> None:
    other = ["This is quite another song", "About something else",
             "One more line", "And one more", "So it goes on",
             "Until the end comes", "Then it is over"]
    slightly = [line.replace("I missed you so", "I missed you too")
                for line in SONG]
    ref = lf.consensus({"songteksten": SONG, "genius": slightly,
                        "azlyrics": other}, "Band", "Long Track")
    assert ref is not None
    assert ref.sources and "azlyrics" in ref.dropped
    assert set(ref.sources) == {"songteksten", "genius"}
    assert ref.agreement > 90
    single = lf.consensus({"genius": SONG})
    assert single is not None and single.sources == ["genius"]
    assert lf.consensus({"genius": ["a", "b"]}) is None
    assert lf.consensus({}) is None


def _fetcher(pages: dict[str, str]):
    asked: list[str] = []

    def fetch(url: str) -> str:
        asked.append(url)
        for key, page in pages.items():
            if key in url:
                if isinstance(page, Exception):
                    raise page
                return page
        raise lf.FetchError(f"no page {url}")
    fetch.asked = asked                                  # type: ignore
    return fetch


def test_the_reference_is_fetched_kept_and_not_fetched_twice(
        tmp_path: Path) -> None:
    _private()
    pages = {
        "songteksten.net/search": "<a href='/lyric/1/2/band-one/"
                                  "long-track.html'>Long Track</a>",
        "songteksten.net/lyric": _plain_page(),
        "genius.com/api/search": json.dumps({"hits": [{
            "title": "Long Track", "url": "https://genius.com/g-long-track",
            "primary_artist": {"name": "Band One"}}]}),
        "genius.com/g-long-track": _genius_page(),
        "azlyrics.com": lf.FetchError("captcha"),
    }
    fetch = _fetcher(pages)
    said: list[str] = []
    ref = lf.fetch_reference("Band One", "Long Track", fetch=fetch,
                             cache=tmp_path, pause=lambda s: None,
                             say=said.append)
    assert ref is not None and set(ref.sources) == {"songteksten", "genius"}
    assert [x for x in ref.lines if x] == [x for x in SONG if x]
    folder = tmp_path / "band-one-long-track"
    assert (folder / "reference.json").exists()
    assert (folder / "genius.txt").exists()
    assert any("azlyrics" in line for line in said)
    before = len(fetch.asked)
    again = lf.fetch_reference("Band One", "Long Track", fetch=fetch,
                               cache=tmp_path, pause=lambda s: None)
    assert again is not None and again.lines == ref.lines
    assert len(fetch.asked) == before
    lf.fetch_reference("Band One", "Long Track", fetch=fetch, refresh=True,
                       cache=tmp_path, pause=lambda s: None)
    assert len(fetch.asked) > before


def test_nothing_found_is_none_and_nothing_is_kept(tmp_path: Path) -> None:
    fetch = _fetcher({})
    ref = lf.fetch_reference("Niemand", "Niets", fetch=fetch, cache=tmp_path,
                             pause=lambda s: None)
    assert ref is None
    # v1.0.42: only that nothing was found is kept, so the sites are not
    # asked again for a week
    kept = [p.name for p in tmp_path.rglob("*") if p.is_file()]
    assert kept == ["nothing.json"]
    asked = len(fetch.asked)
    assert lf.fetch_reference("Niemand", "Niets", fetch=fetch,
                              cache=tmp_path, pause=lambda s: None) is None
    assert len(fetch.asked) == asked


def test_the_pause_is_taken_between_requests(tmp_path: Path) -> None:
    _private()
    waits: list[float] = []
    fetch = _fetcher({"azlyrics.com": _az_page()})
    ref = lf.fetch_reference("Band One", "Long Track", fetch=fetch,
                             cache=tmp_path, pause=waits.append,
                             sources=("azlyrics",))
    assert ref is not None and ref.sources == ["azlyrics"]
    assert waits and all(w == lf.PAUSE_S for w in waits)


def test_the_cache_lies_where_the_export_does_not_look() -> None:
    # the real path (v1.0.52: every test points CACHE_DIR elsewhere)
    assert (lf._ROOT / "cache" / "reference_lyrics").parts[-2:] == \
        ("cache", "reference_lyrics")
    assert 'CACHE_DIR = _ROOT / "cache" / "reference_lyrics"' in \
        pathlib.Path(lf.__file__).read_text(encoding="utf-8")


def test_http_fetch_wraps_errors(monkeypatch) -> None:
    def broken(request, timeout=None):
        raise OSError("no network")

    monkeypatch.setattr(lf.urllib.request, "urlopen", broken)
    with pytest.raises(lf.FetchError):
        lf.http_fetch("https://example.invalid/")
