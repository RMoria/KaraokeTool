"""v1.0.303: E.30 - UltraStar (USDB) with the owner's own login: the list,
the overlap with his songs, only the .txt and the YouTube links, and the
word times laid on the fixed yardsticks of C.13 and K.13."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

usdb = pytest.importorskip("private.synced_sources.usdb")

TXT = """#TITLE:Lorum
#ARTIST:Ipsum Band
#BPM:150
#GAP:2000
#VIDEO:v=abcdefghijk,co=cover.jpg
: 0 4 5 Bla
: 4 2 5 ~
: 8 4 7  di
: 12 4 7 da
- 20
* 24 4 5 Foo
F 28 4 5  bar
E
"""


def test_ultrastar_words_and_seconds() -> None:
    found = usdb.parse_txt(TXT)
    assert found["headers"]["ARTIST"] == "Ipsum Band"
    assert not found["duet"]
    one, two = found["lines"]
    # a beat is 60 / (150 * 4) = 0.1 s, after a gap of 2 s
    assert [w["text"] for w in one["words"]] == ["Bla", "dida"]
    assert one["words"][0]["start"] == pytest.approx(2.0)
    assert one["words"][0]["end"] == pytest.approx(2.6)
    assert one["words"][1]["start"] == pytest.approx(2.8)
    assert [w["text"] for w in two["words"]] == ["Foo", "bar"]
    assert two["start"] == pytest.approx(4.4)
    assert usdb.parse_txt("#BPM:100\nP1\n: 0 1 1 a\n")["duet"]
    assert usdb.parse_txt("#BPM:0\n: 0 1 1 a\n")["lines"] == []


def test_youtube_links_from_the_header_and_a_page() -> None:
    assert usdb.youtube_ids("v=abcdefghijk,co=x") == []
    # v1.0.307: USDB's own way: a=audio first, then v=video
    assert usdb.header_ids("v=abcdefghijk,co=x") == ["abcdefghijk"]
    assert usdb.header_ids("v=abcdefghijk,a=ABCDEFGHIJK,co=x") == \
        ["ABCDEFGHIJK", "abcdefghijk"]
    assert usdb.header_ids("co=cover.jpg") == []
    assert usdb.youtube_ids(
        '<iframe src="https://www.youtube.com/embed/abcdefghijk">'
        '<a href="https://youtu.be/ABCDEFGHIJK">'
        '<a href="https://www.youtube.com/watch?v=abcdefghijk">') == \
        ["abcdefghijk", "ABCDEFGHIJK"]


def test_the_header_link_is_read(tmp_path) -> None:
    class Site:
        def __init__(self):
            self.pages = 0

        def txt(self, song_id):
            return TXT.replace("v=abcdefghijk",
                               "https://youtu.be/abcdefghijk")

        def youtube_on_page(self, song_id):
            self.pages += 1
            return []

    site = Site()
    got = usdb.fetch(site, tmp_path, "12")
    assert got["youtube"] == ["abcdefghijk"] and site.pages == 0
    assert (tmp_path / "txt" / "12.txt").exists()
    # kept: not asked again
    site.txt = lambda song_id: pytest.fail("asked again")
    assert usdb.fetch(site, tmp_path, "12")["youtube"] == ["abcdefghijk"]


def _row(song_id: str, artist: str, title: str, language: str) -> str:
    return (f'<tr class="list_tr1" data-songid="{song_id}" '
            f'data-lastchange="17000000{song_id}"><td></td>'
            '<td class="x"><img src="c.jpg" alt=""></td>'
            f"<td>{artist}</td>\n<td><a href=\"?link=detail\">{title}</a></td>\n"
            "<td>Pop</td>\n<td>1999</td>\n<td></td>\n<td>0</td>\n"
            f"<td>{language}</td>\n<td>maker</td>\n<td>5</td>\n<td>10</td>")


def test_the_list_and_matching() -> None:
    page = _row("1", "Ipsum &amp; Band", "Lorum (Live)", "Dutch") + \
        _row("2", "Dolor", "Sit", "English")
    songs = usdb.parse_list(page)
    assert [s["id"] for s in songs] == ["1", "2"]
    assert songs[0]["artist"] == "Ipsum & Band"
    assert songs[0]["title"] == "Lorum (Live)"
    index = usdb.index_of(songs)
    assert usdb.match(index, "03 - Ipsum & Band - Lorum.mp3")["id"] == "1"
    assert usdb.match(index, "Dolor - Sit")["id"] == "2"
    assert usdb.match(index, "Sit")["id"] == "2"
    assert usdb.match(index, "Dolor - Amet") is None


def _lines(shift: float, tempo: float = 1.0) -> list[dict]:
    out = []
    for n in range(12):
        words = [{"text": f"w{n}x{k}",
                  "start": tempo * (10.0 + 4 * n + k) + shift,
                  "end": tempo * (10.5 + 4 * n + k) + shift}
                 for k in range(3)]
        out.append({"text": " ".join(w["text"] for w in words),
                    "start": words[0]["start"], "end": words[-1]["end"],
                    "words": words})
    return out


def test_measured_on_another_recording() -> None:
    found = usdb.measure(_lines(0.0), _lines(-3.5, 1.02))
    assert found["ok"] and found["words_right"] == 36
    assert found["within_01"] == 1.0 and found["median_ms"] == 0
    assert usdb.measure(_lines(0.0), _lines(0.0)[:3])["why"] == "too_few"


def test_the_login_is_kept_protected(tmp_path) -> None:
    usdb.save_login(tmp_path, " rob ", "geheim!")
    text = (tmp_path / usdb.LOGIN_FILE).read_text()
    assert "geheim!" not in text
    assert usdb.load_login(tmp_path) == {"user": "rob",
                                         "password": "geheim!"}
    assert usdb.load_login(tmp_path / "none") == {}


class FakeSite:
    def __init__(self, songs, refuse=False):
        self.catalogue = songs
        self.refuse = refuse
        self.txts = 0
        self.logins = []

    def login(self, user, password):
        self.logins.append(user)
        return not self.refuse

    def songs(self, start, newest_first=False):
        return self.catalogue[start:start + usdb.PAGE]

    def txt(self, song_id):
        self.txts += 1
        body = "\n".join(
            f": {int(10 * w['start'])} {5} 5 {' ' if k else ''}{w['text']}"
            + ("\n- 0" if k == 2 else "")
            for line in _lines(1.0) for k, w in enumerate(line["words"]))
        return "#BPM:150\n#GAP:0\n" + body + "\nE\n"

    def youtube_on_page(self, song_id):
        return ["abcdefghijk"]


def _context(tmp_path, monkeypatch, songs, sticks, ours):
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path))
    monkeypatch.setattr(usdb, "data_dir", lambda c: tmp_path / "usdb")
    monkeypatch.setattr(usdb, "yardsticks", lambda c: sticks)
    monkeypatch.setattr(usdb, "our_songs", lambda c: ours)
    return context


def test_a_run(tmp_path, monkeypatch) -> None:
    songs = [{"id": str(n), "changed": n, "artist": f"Artist{n}",
              "title": f"Title{n}", "language": "Dutch"}
             for n in range(1, 4)]
    sticks = {"Artist1 - Title1.zip": {"source": "C.13",
                                       "lines": _lines(0.0)}}
    ours = [("karafun", "Artist2 - Title2"), ("cd", "Nobody - None")]
    context = _context(tmp_path, monkeypatch, songs, sticks, ours)
    said = usdb.run(context, lambda *a: None, lambda: False)
    assert said == usdb.t("usdb_no_login")
    usdb.save_login(tmp_path, "rob", "geheim!")
    site = FakeSite(songs)
    said = usdb.run(context, lambda *a: None, lambda: False, site=site)
    assert site.logins == ["rob"] and site.txts == 2
    measured = json.loads((tmp_path / "usdb" / "measure.json").read_text())
    row = measured["Artist1 - Title1.zip"]
    assert row["ok"] and row["within_01"] == 1.0
    overlap = (tmp_path / "usdb" / usdb.OVERLAP).read_text(
        encoding="utf-8-sig")
    assert "https://youtu.be/abcdefghijk" in overlap
    assert "Nobody" not in overlap
    for path in (tmp_path / "usdb").rglob("*"):
        if path.is_file():
            assert "geheim!" not in path.read_text(encoding="utf-8-sig")
    assert "| C.13 | 1/1 | 1 | 36 | 100% | 100% | 0 |" in said
    # the list is kept: a second run asks no list and no txt again
    site2 = FakeSite([])
    usdb.run(context, lambda *a: None, lambda: False, site=site2)
    assert site2.txts == 0
    assert usdb.run(context, lambda *a: None, lambda: False,
                    site=FakeSite(songs, refuse=True)) == \
        usdb.t("usdb_login_refused")


def test_at_most_a_portion_a_run(tmp_path, monkeypatch) -> None:
    songs = [{"id": str(n), "changed": n, "artist": f"A{n}",
              "title": f"T{n}", "language": "Dutch"} for n in range(1, 6)]
    ours = [("cd", f"A{n} - T{n}") for n in range(1, 6)]
    context = _context(tmp_path, monkeypatch, songs, {}, ours)
    usdb.save_login(tmp_path, "rob", "x")
    monkeypatch.setattr(usdb, "MOST_A_RUN", 2)
    site = FakeSite(songs)
    usdb.run(context, lambda *a: None, lambda: False, site=site)
    assert site.txts == 2
    overlap = (tmp_path / "usdb" / usdb.OVERLAP).read_text(
        encoding="utf-8-sig")
    assert overlap.count(";later") == 3


def test_the_list_is_refreshed_from_the_newest(tmp_path) -> None:
    old = [{"id": str(n), "changed": n, "artist": "a", "title": f"t{n}",
            "language": ""} for n in range(3)]
    site = FakeSite(old)
    got = usdb.the_list(site, tmp_path, lambda: False, lambda *a: None,
                        now=1000.0)
    assert len(got) == 3
    site.catalogue = [{"id": "9", "changed": 9, "artist": "b",
                       "title": "n", "language": ""}] + old
    assert len(usdb.the_list(site, tmp_path, lambda: False,
                             lambda *a: None, now=2000.0)) == 3
    got = usdb.the_list(site, tmp_path, lambda: False, lambda *a: None,
                        now=2000.0 + usdb.LIST_AGAIN_S)
    assert len(got) == 4


def test_registered_in_the_private_part() -> None:
    from private import synced_sources

    assert "usdb_name" in synced_sources.TRANSLATIONS["nl"]
    assert usdb.build().code == "E.30"
