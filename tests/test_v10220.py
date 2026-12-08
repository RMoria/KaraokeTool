"""v1.0.220: the last loose files of the songs in the register - K.6's
readers, K.1's judgements, K.10's readings per video, C.8's discs, the
languages of the CDs - with M.6's second sweep; the day copy of the
register in pieces."""
from __future__ import annotations

import inspect
import json
import re
import types
from pathlib import Path

from modules import cdg_text, db_import
from modules import library as lib
from modules import song_db, song_store


def test_per_video_in_the_register(tmp_path) -> None:
    from modules import karafun_check

    queue = types.SimpleNamespace(root=tmp_path / "q")
    karafun_check.keep_readers(queue, "karafun/v.mp4", {"1.0": ["a"]})
    assert karafun_check.kept_readers(queue, "karafun/v.mp4") == {
        "1.0": ["a"]}
    assert not karafun_check.readers_dir(queue).exists()
    karafun_check.keep_read(queue, "karafun/v.mp4", "p", {"read": 1})
    assert karafun_check.kept_read(queue, "karafun/v.mp4", "p") == {
        "read": 1}
    assert karafun_check.kept_read(queue, "karafun/v.mp4", "q") is None
    # one of before comes in once (until the second sweep)
    old = karafun_check._readers_path(queue, "karafun/w.mp4")
    old.parent.mkdir(parents=True)
    old.write_text(json.dumps({"x": 1}), encoding="utf-8")
    assert karafun_check.kept_readers(queue, "karafun/w.mp4") == {"x": 1}
    assert song_store.get(karafun_check.READERS_PLACE, "w.mp4") == {"x": 1}


def test_c8_keeps_its_discs_in_the_register(tmp_path, monkeypatch) -> None:
    from modules import cdg, cdg_truth, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    disc = tmp_path / "A - B.cdg"
    disc.write_bytes(b"\0" * 96)
    song = {"lines": [{"words": [{"text": "hi"}]}]}
    monkeypatch.setattr(cdg, "read_song", lambda disc: song)
    assert cdg_truth.read_disc(queue, disc) == song
    assert song_store.get(cdg_truth.C8_PLACE, disc.name)["song"] == song
    assert not list(tmp_path.rglob("A - B.json"))


def test_the_languages_go_with_the_readings(tmp_path) -> None:
    from modules import cdg_survey

    discs = tmp_path / "karaokecd"
    disc = discs / "Doe Maar - Sinds 1 Dag Of 2.cdg"
    discs.mkdir()
    disc.write_bytes(b"\0" * 96)
    cdg_text.save(discs, disc, {"lines": []}, {}, "4", "Doe Maar", "S")
    cdg_survey.save_languages(discs, {disc.name: "nl", "X.cdg": "en"})
    assert not (discs / "cdg_text" / "languages.json").exists()
    assert cdg_survey.load_languages(discs) == {disc.name: "nl",
                                                 "X.cdg": "en"}
    assert cdg_text.raw(discs, disc)                 # the reading stays
    cdg_text.save(discs, disc, {"lines": []}, {}, "5", "Doe Maar", "S")
    assert cdg_survey.load_languages(discs)[disc.name] == "nl"
    # the library takes the language of the reading
    db = song_store.connect()
    with db:
        lib.settle(db, lib.put(db, [[str(disc), 1, 1.0, "", ""]]))
    assert db.execute("SELECT language FROM song").fetchone()[0] == "nl"


def test_the_second_sweep(tmp_path, monkeypatch) -> None:
    from modules import (cd_collection, housekeeping, karafun_check,
                         storage_host, work_queue)

    root = tmp_path / "KaraokeTool"
    (root / "config").mkdir(parents=True)
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        root=root, config_dir=root / "config"))
    media = tmp_path / "kt_media"
    discs = media / "karaokevideo" / "karaokecd"
    (discs / "cdg_text").mkdir(parents=True)
    (discs / "cdg_text" / "languages.json").write_text(json.dumps(
        {"A.cdg": "nl"}), encoding="utf-8")
    queue = work_queue.Queue(root / "helper" / "kt_work").ensure()
    readers = karafun_check.readers_dir(queue)
    readers.mkdir(parents=True)
    (readers / f"{work_queue.job_id('karafun/V.mp4')}.json").write_text(
        json.dumps({"1": ["a"]}), encoding="utf-8")
    db = song_store.connect()
    with db:
        lib.put(db, [[str(media / "karaokevideo" / "karafun" / "V.mp4"), 1,
                      1.0, "", ""]])
    monkeypatch.setattr(song_db, "path_of",
                        lambda config: song_store.db_path())
    monkeypatch.setattr(lib, "media_of", lambda context: media)
    monkeypatch.setattr(cd_collection, "folder_of", lambda context: None)
    monkeypatch.setattr(storage_host, "ask", lambda *a, **k: None)
    monkeypatch.setattr(work_queue, "queue_for", lambda context:
                        types.SimpleNamespace(ensure=lambda: queue))
    monkeypatch.setattr(housekeeping, "aside_folder",
                        lambda root, day=None: tmp_path / "aside_here")
    found = db_import.run_second(context)
    assert found[karafun_check.READERS_PLACE] == 1
    assert found["languages"] == 1
    assert song_store.get(karafun_check.READERS_PLACE, "V.mp4") == {
        "1": ["a"]}
    assert song_store.languages("karaokecd") == {"A.cdg": "nl"}
    assert not list(readers.glob("*.json"))
    assert not (discs / "cdg_text" / "languages.json").exists()
    assert not song_store.legacy(song_store.SWEPT_2)
    assert db_import.run_second(context) == {}       # once


def test_the_day_copy_goes_in_pieces() -> None:
    source = inspect.getsource(song_db.backup)
    assert "read_bytes" not in source and "shutil.copyfile" in source


def test_nothing_reads_these_places_past_the_one_way() -> None:
    root = Path(__file__).resolve().parents[1]
    allowed = {
        r"readers_dir\(queue\) /": {"karafun_check.py"},
        r"_read_path\(": {"karafun_check.py"},
        r"LANGUAGES_FILE\)?\.read_text|languages\.json\"\)": {"cdg_survey.py",
                                                         "db_import.py"},
        r"\"cdg\" / \(disc": {"cdg_truth.py"},
    }
    found = []
    for path in sorted((root / "modules").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for pattern, places in allowed.items():
            if path.name not in places and re.search(pattern, text):
                found.append(f"{path.name}: {pattern}")
    assert not found, found
