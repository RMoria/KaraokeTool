"""v1.0.307: K.15 - the Dutch songs of USDB we lack (or not at 100 %),
downloaded from the YouTube video their timing belongs to, kept with the
.txt and the timing in kt_media\\usdb; C.19 listens to them too."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

k15 = pytest.importorskip("private.karafun_download.usdb_download")
usdb = pytest.importorskip("private.synced_sources.usdb")

TXT = "\n".join(["#TITLE:Lorum", "#ARTIST:Ipsum", "#BPM:150", "#GAP:1000",
                 "#VIDEO:v=abcdefghijk", ": 0 4 5 Bla", ": 8 4 7  di",
                 "- 20", ": 24 4 5 Foo", "E", ""])


def _song(n, artist, title, language="Dutch"):
    return {"id": str(n), "changed": n, "artist": artist, "title": title,
            "language": language}


def test_which_songs() -> None:
    songs = [_song(1, "Ipsum", "Lorum"), _song(2, "Dolor", "Sit"),
             _song(3, "Amet", "Consectetur"),
             _song(4, "Eng", "Lish", "English"),
             _song(5, "Dolor", "Sit (Live)")]
    done = {usdb.plain("Ipsum") + "|" + usdb.plain("Lorum")}
    every = done | {usdb.plain("Amet") + "|" + usdb.plain("Consectetur")}
    got = k15.wanted(songs, done, every)
    assert [(s["id"], s["state"]) for s in got] == [("2", "new"),
                                                     ("3", "partly")]
    assert k15.safe_name('A/C "D"', "Wat? Nu*") == "AC D - Wat Nu"


class Site:
    def __init__(self, songs, link=True):
        self.catalogue = songs
        self.link = link
        self.txts = 0

    def login(self, user, password):
        return True

    def songs(self, start, newest_first=False):
        return self.catalogue[start:start + usdb.PAGE]

    def txt(self, song_id):
        self.txts += 1
        return TXT if self.link else TXT.replace("#VIDEO:v=abcdefghijk\n",
                                                 "")

    def youtube_on_page(self, song_id):
        return []


def _context(tmp_path, monkeypatch):
    media = tmp_path / "kt_media"
    (media / "carnaval_mp3").mkdir(parents=True)
    (media / "carnaval_mp3" / "Gamma - Delta.mp3").write_bytes(b"x")
    config = tmp_path / "config"
    config.mkdir()
    context = SimpleNamespace(paths=SimpleNamespace(
        config_dir=config, logs_dir=tmp_path / "logs"))
    from modules import carnaval_mp3

    monkeypatch.setattr(carnaval_mp3, "media_root", lambda c: media)
    monkeypatch.setattr(usdb, "data_dir", lambda c: tmp_path / "data")
    usdb.save_login(config, "rob", "x")
    return context, media


def test_a_day_of_downloads(tmp_path, monkeypatch) -> None:
    context, media = _context(tmp_path, monkeypatch)
    songs = [_song(1, "Ipsum", "Lorum"), _song(2, "Gamma", "Delta"),
             _song(3, "Eps", "Ilon")]
    asked = []

    def fetcher(video):
        asked.append(video)
        made = tmp_path / f"{video}.mp3"
        made.write_bytes(b"mp3")
        return made, ""

    k15.run(context, lambda *a: None, lambda: False, site=Site(songs),
            fetcher=fetcher)
    assert asked == ["abcdefghijk", "abcdefghijk"]
    placed = sorted(p.name for p in (media / "usdb").iterdir())
    assert placed == ["Eps - Ilon.mp3", "Eps - Ilon.txt",
                      "Eps - Ilon.usdb.json", "Ipsum - Lorum.mp3",
                      "Ipsum - Lorum.txt", "Ipsum - Lorum.usdb.json"]
    kept = json.loads((media / "usdb" / "Ipsum - Lorum.usdb.json")
                      .read_text())
    assert kept["youtube"] == "abcdefghijk" and kept["usdb_id"] == "1"
    assert kept["lines"][0]["words"][0]["start"] == pytest.approx(1.0)
    overview = (tmp_path / "logs" / k15.OVERVIEW).read_text(
        encoding="utf-8-sig")
    assert overview.count(";abcdefghijk;new;") == 2
    # a second run: nothing again (they are here now)
    again = []
    k15.run(context, lambda *a: None, lambda: False, site=Site(songs),
            fetcher=lambda v: again.append(v) or (None, ""))
    assert again == []
    assert k15.load_plan(context.paths.config_dir)["next"] == 0


def test_no_link_and_the_day_limit(tmp_path, monkeypatch) -> None:
    context, _media = _context(tmp_path, monkeypatch)
    songs = [_song(n, f"A{n}", f"T{n}") for n in range(1, 5)]
    monkeypatch.setattr(k15, "MOST_A_DAY", 2)
    made_count = {"n": 0}

    def fetcher(video):
        made_count["n"] += 1
        made = tmp_path / f"{video}-{made_count['n']}.mp3"
        made.write_bytes(b"mp3")
        return made, ""

    k15.run(context, lambda *a: None, lambda: False, site=Site(songs),
            fetcher=fetcher)
    plan = k15.load_plan(context.paths.config_dir)
    assert plan["fetched"] == 2 and plan["result"]["later"] == 2
    assert plan["next"] > 0
    k15.save_plan(context.paths.config_dir, {})
    k15.run(context, lambda *a: None, lambda: False,
            site=Site([_song(9, "X", "Y")], link=False), fetcher=fetcher)
    overview = (tmp_path / "logs" / k15.OVERVIEW).read_text(
        encoding="utf-8-sig")
    assert ";no_link;" in overview


def test_due_puts_it_in_line(tmp_path, monkeypatch) -> None:
    from modules import portions

    calls = []
    monkeypatch.setattr(portions, "again",
                        lambda root, code: calls.append(code) or True)
    k15.save_plan(tmp_path, {"next": 100.0})
    assert not k15.due(tmp_path, tmp_path, now=50.0)
    assert k15.due(tmp_path, tmp_path, now=150.0) and calls == ["K.15"]
    assert not k15.due(tmp_path, tmp_path, now=200.0)


def test_c19_listens_to_usdb_too(tmp_path) -> None:
    import inspect

    from modules import carnaval_listen

    mp3 = tmp_path / "A - B.mp3"
    mp3.write_bytes(b"x")
    (tmp_path / "A - B.usdb.json").write_text(json.dumps({"lines": [
        {"words": [{"text": "Bla"}, {"text": "dida"}]}]}))
    assert carnaval_listen.usdb_lyric(mp3) == ["Bla", "dida"]
    assert carnaval_listen.usdb_lyric(tmp_path / "none.mp3") == []
    assert "USDB_FOLDER" in inspect.getsource(carnaval_listen.run)
    assert carnaval_listen.lyrics_of(tmp_path, mp3, None)[0] == [
        "Bla", "dida"]


def test_registered() -> None:
    from private import karafun_download

    assert "k15_name" in karafun_download.TRANSLATIONS["nl"]
    assert k15.build().code == "K.15"


def test_links_kept_empty_are_read_again(tmp_path) -> None:
    folder = tmp_path / "txt"
    folder.mkdir()
    (folder / "7.txt").write_text(TXT, encoding="utf-8")
    (folder / "7.youtube.json").write_text("[]", encoding="utf-8")
    got = usdb.fetch(None, tmp_path, "7")
    assert got["youtube"] == ["abcdefghijk"]
