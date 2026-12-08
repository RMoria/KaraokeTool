"""v1.0.219: step 2 of the database - the program asks and keeps what was
read of a song, K.1's finishes and the lyrics only in the register
(modules.song_store); M.6 sweeps the loose files of before in and puts
them aside; the helpers and the computer of the storage get what they
need from the program; the tests have a register of their own."""
from __future__ import annotations

import gzip
import json
import re
import types
from pathlib import Path

from modules import cdg_text, db_import
from modules import library as lib
from modules import song_db, song_store

SONG = {"lines": [{"singer": "", "start": 1.0, "words": [
    {"text": "hello", "start": 1.0, "end": 1.5, "exact": True}]}]}


def _disc(folder: Path, name: str = "A - B.cdg") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    disc = folder / name
    disc.write_bytes(b"\0" * 96)
    return disc


def test_a_reading_is_kept_in_the_register_only(tmp_path) -> None:
    discs = tmp_path / "karaokecd"
    disc = _disc(discs)
    assert song_store.here()                    # every test has its own
    cdg_text.save(discs, disc, json.loads(json.dumps(SONG)), {}, "4", "A",
                  "B")
    assert not (discs / "cdg_text" / "A - B.json").exists()
    assert (discs / "cdg_text" / "A - B.txt").exists()   # the owner's
    assert cdg_text.kept_stems(discs) == {"A - B"}
    assert cdg_text.load(discs, disc, "4")["song"]["lines"]
    assert cdg_text.is_kept(discs, disc, "4")
    assert cdg_text.kept_reason(discs, disc, "5") == cdg_text.OLD_READER
    assert cdg_text.kept_reason(discs, disc, "4", now={
        "size": 1, "mtime": 1.0}) == cdg_text.OTHER_DISC
    assert song_store.head("karaokecd", "A - B.cdg")[3] == 1
    # the collection, the discs at 100 % and C.9's readings: places
    assert cdg_text.place_of(tmp_path / "cd_collectie") == "collection"
    assert cdg_text.place_of(tmp_path / "karaokecd_read") == "karaokecd_read"
    assert cdg_text.place_of(tmp_path / "karaokecd_read" / "nacontrole") \
        == "nacontrole"


def test_a_reading_of_before_comes_in_once_until_the_sweep(tmp_path):
    discs = tmp_path / "karaokecd"
    disc = _disc(discs)
    old = discs / "cdg_text" / "A - B.json"
    old.parent.mkdir()
    old.write_text(json.dumps({"disc": cdg_text.stamp(disc), "song": SONG,
                               "reader_version": "4"}), encoding="utf-8")
    assert cdg_text.load(discs, disc)["song"] == SONG
    assert song_store.get("karaokecd", "A - B.cdg")["song"] == SONG
    other = _disc(discs, "C - D.cdg")
    (discs / "cdg_text" / "C - D.json").write_text(json.dumps(
        {"song": SONG}), encoding="utf-8")
    db = song_store.connect()
    song_db.set_meta(db, song_store.SWEPT, 1)
    db.commit()
    song_store.use(song_store.db_path())       # a fresh look
    assert cdg_text.raw(discs, other) is None  # swept: files are not read


def test_a_helper_without_the_register_keeps_its_file(tmp_path) -> None:
    song_store.use(tmp_path / "none" / "kt_songs.db")
    assert not song_store.here()
    discs = tmp_path / "karaokecd"
    disc = _disc(discs)
    cdg_text.save(discs, disc, json.loads(json.dumps(SONG)), {}, "4", "A",
                  "B")
    assert (discs / "cdg_text" / "A - B.json").exists()
    assert cdg_text.load(discs, disc)["song"]["lines"]


def test_to_100_the_reading_goes_along_and_the_move_is_an_event(tmp_path):
    from modules import cdg_done

    discs = tmp_path / "kt_media" / "karaokevideo" / "karaokecd"
    disc = _disc(discs)
    cdg_text.save(discs, disc, json.loads(json.dumps(SONG)), {}, "4", "A",
                  "B")
    assert cdg_done.move_complete(discs, [{"file": disc.name,
                                           "complete": "yes"}])
    read = cdg_done.read_folder(discs)
    assert cdg_text.raw(read, read / disc.name)["song"]
    assert song_store.get("karaokecd", disc.name) is None
    db = song_store.connect()
    assert db.execute("SELECT detail FROM event WHERE what='moved_100'"
                      ).fetchone()[0] == str(disc)
    assert not (read / "verplaatst.csv").exists()


def test_k1_finishes_in_the_register(tmp_path) -> None:
    from modules import karafun_check

    queue = types.SimpleNamespace(root=tmp_path / "q")
    karafun_check.keep_finish(queue, "karafun/v.mp4",
                              {"fingerprint": "f", "lines": [1]})
    assert not karafun_check._kept_path(queue, "karafun/v.mp4").exists()
    assert karafun_check.finish_of(queue, "karafun/v.mp4")["lines"] == [1]
    assert karafun_check.kept_finish(queue, "karafun/v.mp4", "f")
    assert karafun_check.kept_finish(queue, "karafun/v.mp4", "g") is None
    # one of before comes in once
    old = karafun_check._kept_path(queue, "karafun/w.mp4")
    old.write_text(json.dumps({"fingerprint": "h"}), encoding="utf-8")
    assert karafun_check.finish_of(queue, "karafun/w.mp4") == {
        "fingerprint": "h"}
    assert song_store.get("karafun", "w.mp4") == {"fingerprint": "h"}


def test_the_lyrics_are_kept_in_the_register(tmp_path, monkeypatch):
    from modules import lyrics_fetch, synced_lyrics

    monkeypatch.setattr(lyrics_fetch, "CACHE_DIR", tmp_path / "cache")
    kept = lyrics_fetch.box("ABBA", "SOS")
    assert kept.db
    kept.write("genius.txt", "one\ntwo")
    kept.write("reference.json", json.dumps(
        {"artist": "ABBA", "title": "SOS", "lines": ["one", "two"],
         "sources": ["genius"]}))
    assert not (tmp_path / "cache").exists()
    assert lyrics_fetch.is_cached("ABBA", "SOS")
    found = lyrics_fetch.load_cached("ABBA", "SOS")
    assert found.lines == ["one", "two"] and "genius" in found.versions
    db = song_store.connect()
    assert db.execute("SELECT song_key FROM lyrics WHERE source="
                      "'genius.txt'").fetchone()[0] == "abba - sos"
    # a folder of before comes in once
    folder = lyrics_fetch._folder("X", "Y", tmp_path / "cache")
    folder.mkdir(parents=True)
    (folder / "lrclib.json").write_text(json.dumps({"syncedLyrics": ""}),
                                        encoding="utf-8")
    assert lyrics_fetch.box("X", "Y").read("lrclib.json")
    assert synced_lyrics.load("Q", "Z") is None
    # a folder of its own (a helper's round) stays a folder
    own = lyrics_fetch.box("ABBA", "SOS", tmp_path / "own")
    assert not own.db and not own.exists("reference.json")


def test_the_owners_links_are_the_registers_links(tmp_path) -> None:
    from modules import counterparts

    (tmp_path / "counterparts.json").write_text(json.dumps(
        {"Project": ["ABBA - SOS.mp4"]}), encoding="utf-8")
    assert counterparts.links(tmp_path) == {"Project": ["ABBA - SOS.mp4"]}
    db = song_store.connect()
    assert [tuple(row) for row in db.execute(
        "SELECT song_key, target FROM link")] == [("abba - sos", "Project")]
    (tmp_path / "counterparts.json").write_text("{}", encoding="utf-8")
    counterparts.links(tmp_path)
    assert db.execute("SELECT COUNT(*) FROM link").fetchone()[0] == 0


def test_the_storage_leaves_the_readings_to_the_program(tmp_path) -> None:
    from modules import cd_collection, cdg, karafun_check, storage_host

    assert "c13_choose" not in storage_host.TASKS      # the program's now
    assert {"pack_readings", "set_aside"} <= set(storage_host.TASKS)
    collection = tmp_path / "cd_collectie"
    disc = _disc(collection)
    discs = tmp_path / "karaokevideo" / "karaokecd"
    discs.mkdir(parents=True)
    cdg_text.save(discs, disc, json.loads(json.dumps(SONG)),
                  {"complete": "yes"}, cdg.READER_VERSION, "A", "B")
    got = cd_collection.check(str(collection), str(discs), [], [disc.name],
                              readings=False)
    row = got["rows"][disc.name]
    assert row["reason"] == cd_collection.ASK
    cd_collection.read_reasons(collection, discs, got["rows"])
    assert row["complete"] == "yes"
    # K.1: the CDs at 100 % by the storage, the readings here
    cds = karafun_check.cd_index(tmp_path / "karaokevideo", None,
                                 timings=False)
    assert any(cds.values())


def _context(tmp_path):
    root = tmp_path / "KaraokeTool"
    (root / "config").mkdir(parents=True)
    return types.SimpleNamespace(paths=types.SimpleNamespace(
        root=root, config_dir=root / "config"))


def test_the_sweep_brings_in_and_puts_aside(tmp_path, monkeypatch) -> None:
    from modules import (cd_collection, housekeeping, karafun_check,
                         lyrics_fetch, storage_host, work_queue)

    context = _context(tmp_path)
    media = tmp_path / "kt_media"
    discs = media / "karaokevideo" / "karaokecd"
    disc = _disc(discs)
    (discs / "cdg_text").mkdir()
    (discs / "cdg_text" / "A - B.json").write_text(json.dumps(
        {"disc": cdg_text.stamp(disc), "song": SONG}), encoding="utf-8")
    (discs / "cdg_text" / "languages.json").write_text("{}")   # no reading
    read = media / "karaokecd_read"
    read.mkdir()
    (read / "verplaatst.csv").write_text("at;file\n2026-12-01 10:00;E.cdg\n",
                                         encoding="utf-8-sig")
    (read / "E.timing.json").write_text("{}")                  # a product
    finished = tmp_path / "finished"
    finished.mkdir()
    (finished / f"{work_queue.job_id('karafun/V.mp4')}.json").write_text(
        json.dumps({"lines": []}), encoding="utf-8")
    cache = context.paths.root / "cache" / "reference_lyrics"
    (cache / "abba-sos").mkdir(parents=True)
    (cache / "abba-sos" / "genius.txt").write_text("x", encoding="utf-8")
    db = song_store.connect()
    with db:
        lib.put(db, [[str(media / "karaokevideo" / "karafun" / "V.mp4"), 1,
                      1.0, "", ""]])
    monkeypatch.setattr(song_db, "path_of",
                        lambda config: song_store.db_path())
    monkeypatch.setattr(lib, "media_of", lambda context: media)
    monkeypatch.setattr(cd_collection, "folder_of", lambda context: None)
    monkeypatch.setattr(storage_host, "ask", lambda *a, **k: None)
    monkeypatch.setattr(lyrics_fetch, "CACHE_DIR", cache)
    monkeypatch.setattr(karafun_check, "finished_dir",
                        lambda queue: finished)
    monkeypatch.setattr(work_queue, "queue_for", lambda context:
                        types.SimpleNamespace(ensure=lambda: None))
    monkeypatch.setattr(housekeeping, "aside_folder",
                        lambda root, day=None: tmp_path / "aside_here")
    found = db_import.run(context)
    assert (found["cd"], found["moved"], found["karafun"],
            found["lyrics_songs"]) == (1, 1, 1, 1)
    assert song_store.get("karaokecd", "A - B.cdg")["song"] == SONG
    assert song_store.get("karafun", "V.mp4") == {"lines": []}
    assert song_store.lyrics_get("abba-sos", "genius.txt") == "x"
    # aside: the files brought in, not what is no reading or a product
    assert not (discs / "cdg_text" / "A - B.json").exists()
    assert (discs / "cdg_text" / "languages.json").exists()
    assert (read / "E.timing.json").exists()
    assert not (read / "verplaatst.csv").exists()
    assert list((media / "_to_delete").rglob("A - B.json"))
    assert not list(finished.glob("*.json")) and not list(cache.iterdir())
    assert not list((media / "_import").glob("*"))
    assert not song_store.legacy()
    assert db_import.run(context) == {}              # once


def test_the_pack_and_the_tidying(tmp_path) -> None:
    text = tmp_path / "cdg_text"
    text.mkdir()
    (text / "A - B.json").write_text('{"song": {"lines": []}}')
    (text / "A - B.timing.json").write_text("{}")
    out = tmp_path / "p.jsonl.gz"
    assert db_import.pack_readings([str(text)], str(out))["count"] == 1
    with gzip.open(out, "rt", encoding="utf-8") as handle:
        assert json.loads(handle.readline())["name"] == "A - B.json"
    db = song_store.connect()
    with db:
        db.execute("INSERT INTO reading (place, name, data) VALUES "
                   "('karaokecd', 'languages.cdg', ?)",
                   (song_store.pack({"A.cdg": "en"}),))
        db.execute("INSERT INTO reading (place, name, data) VALUES "
                   "('karafun', '#0123', ?)", (song_store.pack({}),))
    assert db_import.tidy(db)["not_readings"] == 2


def test_nothing_reads_the_places_of_before_past_the_one_way() -> None:
    """The program, the helpers and the tests look in the right place:
    the readings of the CDs only through cdg_text, K.1's finishes only
    through karafun_check, the lyrics only through lyrics_fetch's Box."""
    root = Path(__file__).resolve().parents[1]
    allowed = {
        r"cdg_text\.paths\(": {"cdg_text.py", "cdg_done.py"},
        r"_kept_path\(": {"karafun_check.py"},
        r"lyrics_fetch\._folder\(|\b_folder\(artist": {"lyrics_fetch.py"},
        r"disc\.with_suffix\(\"\.json\"\)": set(),
        r"\"reference\.json\"\)\.(read|write|exists|is_file)": set(),
    }
    found = []
    for path in sorted((root / "modules").glob("*.py")) + \
            sorted((root / "tools").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for pattern, places in allowed.items():
            if path.name not in places and re.search(pattern, text):
                found.append(f"{path.name}: {pattern}")
    assert not found, found
