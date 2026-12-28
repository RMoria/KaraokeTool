"""v1.0.328: the lyrics sites asked at the pace of their location; discs at
100 % put right by the lyrics two sites agree on."""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest


@pytest.fixture
def pace(tmp_path, monkeypatch):
    from modules import site_pace

    monkeypatch.setitem(site_pace._STATE, "root", tmp_path)
    return site_pace


def test_the_version() -> None:
    from modules import HELPER_VERSION, __version__

    assert __version__
    assert HELPER_VERSION


def test_a_location_shares_one_pace(pace) -> None:
    assert pace.turn("genius", 1000.0) == 0
    assert pace.turn("genius", 1000.0) == 1.0         # another computer
    assert pace.turn("genius", 1000.5) == 1.5
    assert pace.turn("qqmusic", 1000.0) == 0
    assert pace.turn("qqmusic", 1000.0) == 3.0


def test_a_refusing_site_rests_and_is_tried_after_enough_time(pace) -> None:
    now = 1_000_000.0
    assert not pace.note("x", False, 404, now=now)     # no refusal
    for n in range(30):
        pace.turn("x", now + 2 * n)
        pace.note("x", True, now=now + 2 * n)
    now += 60
    assert not pace.note("x", False, 500, now=now)
    assert not pace.note("x", False, 500, now=now)
    assert pace.note("x", False, 500, now=now)
    assert pace.turn("x", now + 60) is None and not pace.works("x", now + 60)
    assert pace.state("x")["per_hour"] == 24           # 30, less the room
    # open again: one question; refused, twice as long
    later = now + pace.FIRST_REST_S + 1
    assert pace.turn("x", later) == 0
    assert pace.note("x", False, 500, now=later)
    assert pace.rest_until("x") == later + 2 * pace.FIRST_REST_S
    # it answers: from then on this was long enough, with some room
    again = pace.rest_until("x") + 1
    assert pace.turn("x", again) == 0
    pace.note("x", True, now=again)
    assert pace.works("x", again)
    long_enough = pace.state("x")["rest_ok"]
    assert long_enough == again - now
    for _n in range(3):
        pace.note("x", False, 503, now=again + 10)
    assert pace.rest_until("x") == again + 10 + 1.25 * long_enough


def test_a_time_the_site_names_counts(pace) -> None:
    assert pace.note("x", False, 429, 60.0, now=100.0)
    assert pace.rest_until("x") == 175.0


def test_the_hour_is_not_passed(pace) -> None:
    (pace.folder()).mkdir(parents=True)
    (pace.folder() / "x.json").write_text(json.dumps({"per_hour": 3}))
    now = 5_000_000.0
    assert [pace.turn("x", now + 5 * n) for n in range(3)] == [0, 0, 0]
    assert pace.turn("x", now + 20) is None
    assert pace.turn("x", now + 3700) == 0


def test_the_status_of_an_error() -> None:
    import urllib.error
    from email.message import Message

    from modules import lyrics_fetch, site_pace

    head = Message()
    head["Retry-After"] = "30"
    inner = urllib.error.HTTPError("u", 429, "busy", head, None)
    try:
        raise lyrics_fetch.FetchError("x", 429) from inner
    except lyrics_fetch.FetchError as exc:
        assert site_pace.refusal(exc) == (429, 30.0)
    assert site_pace.refusal(ValueError("x")) == (None, None)


def test_the_times_of_every_location(pace, tmp_path) -> None:
    pace.note("x", False, 429, 60.0, now=100.0)
    pace.merge({"id": pace.place_id(), "location": "a", "sites": {"x": {}}})
    pace.merge({"id": "other", "location": "9.9.9.9",
                "sites": {"genius": {"pause": 2.0, "ok": 7}}})
    places = pace.all_places()
    assert "9.9.9.9" in places and len(places) == 2
    assert pace.sheet(tmp_path / "tijden.csv", places) == 2
    assert "9.9.9.9;genius;2.0" in (tmp_path / "tijden.csv").read_text(
        encoding="utf-8-sig")
    assert pace.said("genius")


def test_a_song_goes_on_without_a_site_at_rest(tmp_path, monkeypatch,
                                               pace) -> None:
    from modules import lyrics_fetch as lf

    song = "\n".join(f"line {n} of a song sung by all" for n in range(12))
    asked = []

    def finder(name):
        def find(artist, title, fetch):
            asked.append(name)
            return lf.Text(song)
        return find

    monkeypatch.setattr(lf, "finder_for", finder)
    monkeypatch.setattr(lf, "_note_health", lambda *a: None)
    monkeypatch.setattr(lf, "parse_lyrics", lambda n, raw: raw.splitlines())
    now = time.time()
    pace.note("two", False, 429, 3600.0, now=now)
    ways = {"cache": tmp_path / "c", "pause": lambda s: None,
            "sources": ("one", "two")}
    found = lf.fetch_one("Band", "Song", **ways)
    assert asked == ["one"] and "two" in found.failed
    asked.clear()
    lf.fetch_one("Band", "Song", **ways)
    assert not asked                              # still at rest
    data = pace.state("two")
    data["rest_until"] = 0
    (pace.folder() / "two.json").write_text(json.dumps(data))
    box = lf.box("Band", "Song", tmp_path / "c")
    kept = json.loads(box.read("reference.json"))
    kept["failed"]["two"] = 1
    box.write("reference.json", json.dumps(kept))
    assert len(lf.fetch_one("Band", "Song", **ways).sources) == 2
    assert asked == ["two"]


def test_a_disc_at_100_is_put_right_a_part_each_time(tmp_path, monkeypatch
                                                     ) -> None:
    from modules import cdg_done, cdg_text, leading_lyrics as ll
    from modules import lyrics_fetch, song_store

    discs = tmp_path / "karaokevideo" / "karaokecd"
    discs.mkdir(parents=True)
    read = cdg_done.read_folder(discs)
    read.mkdir(parents=True)
    disc = read / "Band - Song.cdg"
    disc.write_bytes(b"\0" * 96)
    lines = [f"Hello my love number {n} again" for n in range(8)]
    song = {"lines": [{"start": n, "end": n + 1.0, "words": [
        {"text": "eeyes" if w == "love" and n == 0 else w, "start": n,
         "end": n + 0.1, "exact": True, "confirmed": "lyrics"}
        for w in line.split()]} for n, line in enumerate(lines)]}
    cdg_text.save(read, disc, song, {"complete": "yes"}, "r", "Band", "Song")
    timing = read / "Band - Song.timing.json"
    timing.write_text("{}")
    monkeypatch.setattr(ll, "waiting", lambda *a, **k: [disc.name])
    monkeypatch.setattr(lyrics_fetch, "load_cached", lambda a, b:
                        lyrics_fetch.Reference(a, b, lines, ["x", "y"], [],
                                               100, {"x": lines, "y": lines}))
    assert ll.settle_read(discs) == {"discs": 1, "words": 1}
    assert "eeyes" not in timing.read_text(encoding="utf-8")
    assert "love" in timing.read_text(encoding="utf-8")
    word = cdg_text.raw(read, disc)["song"]["lines"][0]["words"][2]
    assert word["read"].lower() == "eeyes"


def test_a_loose_song_is_in_the_library_but_no_karaoke(tmp_path, monkeypatch
                                                       ) -> None:
    from modules import carnaval_mp3, case_rules, library, song_db

    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(case_rules, "PROGRAM_CONFIG", config)
    db_path = song_db.path_of(config)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    library.connect(db_path).close()
    folder = tmp_path / "kt_media" / "carnaval_mp3"
    usdb = tmp_path / "kt_media" / "usdb"
    folder.mkdir(parents=True)
    usdb.mkdir()
    song = folder / "Band - Song.mp3"
    song.write_bytes(b"x")
    other = usdb / "Band - Two.mp3"
    other.write_bytes(b"x")
    (usdb / "Band - Two.usdb.json").write_text("{}")
    assert library.kind_of(folder / "karaoke" / "Band - Song.mp3") is None
    assert library.touch(song, other) == 2
    assert library.paths_under(folder, ("mp3",)) == [song]
    db = library.connect(db_path)
    try:
        key = carnaval_mp3.song_key("Band", "Song")
        assert db.execute("SELECT timing FROM file WHERE name=?",
                          (other.name,)).fetchone()[0].endswith(".usdb.json")
        assert not carnaval_mp3.known(db, key, folder)
        with db:
            library.put(db, [[r"\\pav\kt_media\cd_collectie\Band - Song.cdg",
                              1, 1.0, "", ""]])
        assert carnaval_mp3.known(db, key, folder)
    finally:
        db.close()


def test_what_was_heard_goes_into_the_register(tmp_path, monkeypatch) -> None:
    from modules import heard_store, song_store

    timing = tmp_path / "timing"
    timing.mkdir()
    (timing / "A - B.json").write_text('{"whisper": [["x", 1.0]]}')
    assert heard_store.read(timing / "A - B.json")["whisper"]
    kept: dict = {}
    monkeypatch.setattr(heard_store, "_register", lambda path: True)
    monkeypatch.setattr(song_store, "names", lambda place: set(kept))
    monkeypatch.setattr(song_store, "get", lambda place, name: kept.get(name))
    monkeypatch.setattr(song_store, "put", lambda place, name, data, *a, **k:
                        kept.update({name: data}) or True)
    assert heard_store.bring_in(timing) == 1
    assert not list(timing.glob("*.json"))
    assert (tmp_path / "in_database" / "A - B.json").exists()
    assert heard_store.write(timing / "C - D.json", {"heard": 3})
    assert [p.stem for p in heard_store.paths(timing)] == ["A - B", "C - D"]
    assert heard_store.read(timing / "C - D.json") == {"heard": 3}
    assert heard_store.read(timing / "E.json") is None


def test_e25_keeps_its_songs(tmp_path, monkeypatch) -> None:
    from types import SimpleNamespace

    from modules import carnaval_mp3, dutch_listeners as d

    (tmp_path / "config").mkdir()
    (tmp_path / "config" / d.SONGS_FILE).write_text(json.dumps(
        [{"name": "A - B", "lyric": ["la"]}]))
    monkeypatch.setattr(carnaval_mp3, "media_root", lambda c: tmp_path)
    found = d.carnival_songs(SimpleNamespace(
        paths=SimpleNamespace(root=tmp_path)))
    assert [(p.name, w) for p, w in found] == [("A - B.mp3", ["la"])]
    (tmp_path / d.OTHER_FILE).write_text("as it was")
    d.put_others([("A", tmp_path, "nl")], [["new"]])
    assert d.other_words(tmp_path) == ["as", "it", "was"]
