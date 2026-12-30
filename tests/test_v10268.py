"""v1.0.268: C.16 asks only new words, artist names, discs without
picture, processor and card together, the model on the processor, C.18."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location(
        "llm_host", ROOT / "tools" / "llm_host.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    return script


def test_a_file_written_anew_asks_only_its_new_words(tmp_path,
                                                     monkeypatch) -> None:
    import os
    import time

    script = _script()
    asked = []
    monkeypatch.setattr(script, "ask", lambda messages, most=4, lower=True, **_k:
                        asked.append(messages) or ("man", 0.1))
    opened = tmp_path / "open" / "cd_a.json"
    opened.parent.mkdir()
    words = [{"id": "1", "line": "[[maI]]", "read": "maI",
              "offered": ["maI", "man"]}]
    opened.write_text(json.dumps({"words": words}), encoding="utf-8")
    script.open_words({"folder": str(tmp_path)})
    assert len(asked) == 1
    words.append({"id": "2", "line": "[[mcn]]", "read": "mcn",
                  "offered": ["mcn", "man"]})
    opened.write_text(json.dumps({"words": words}), encoding="utf-8")
    later = time.time() + 10
    os.utime(opened, (later, later))
    script.open_words({"folder": str(tmp_path)})
    assert len(asked) == 2
    answer = json.loads((tmp_path / "answers_llm" / "cd_a.json").read_text(
        encoding="utf-8"))
    assert set(answer["answers"]) == {"1", "2"}
    assert answer["asked"] == ["1", "2"]


def test_the_same_open_words_are_not_written_again(tmp_path) -> None:
    from modules import open_words

    words = [{"id": "1", "offered": ["a", "b"]}]
    assert open_words.write_open(tmp_path, "cd", "x", words)
    assert not open_words.write_open(tmp_path, "cd", "x", words)


def test_artist_names_as_their_files_write_them() -> None:
    import sqlite3

    db = sqlite3.connect(":memory:")
    db.executescript(
        "CREATE TABLE artist (key TEXT, name TEXT);"
        "CREATE TABLE song (key TEXT, artist_key TEXT);"
        "CREATE TABLE file (name TEXT, song_key TEXT);"
        "INSERT INTO artist VALUES ('tim mcgraw', 'Tim Mcgraw');"
        "INSERT INTO artist VALUES ('bob mcfly', 'Bob Mcfly');"
        "INSERT INTO song VALUES ('tim mcgraw - x', 'tim mcgraw');")
    for name in ["Tim McGraw - X.cdg"] * 3 + ["Tim Mcgraw - X.cdg"]:
        db.execute("INSERT INTO file VALUES (?, 'tim mcgraw - x')", (name,))
    from modules import library

    assert library.best_names(db) == 2
    names = dict(db.execute("SELECT key, name FROM artist"))
    assert names == {"tim mcgraw": "Tim McGraw", "bob mcfly": "Bob McFly"}


def test_discs_without_picture_go_aside(tmp_path) -> None:
    from modules import no_graphics

    folder = tmp_path / "karaokecd"
    folder.mkdir()
    for name in ("A - B (No Graphics).cdg", "A - B (No Graphics).mp3",
                 "C - D.cdg"):
        (folder / name).write_text("x")
    # v1.0.283: as the register knows them
    found = no_graphics.found_in(folder, [str(folder /
                                              "A - B (No Graphics).cdg")])
    assert len(found) == 2
    moved = no_graphics.move_aside(found, folder, tmp_path / "aside")
    assert len(moved) == 2 and [p.name for p in folder.iterdir()] == \
        ["C - D.cdg"]


def test_the_model_on_the_processor_goes_to_free_computers(tmp_path) -> None:
    from modules import llm_cpu

    statuses = [{"worker": "Dell-cpu", "can": ["llm_cpu"],
                 "state": "waiting"},
                {"worker": "Dell-extra1", "state": "waiting"},
                {"worker": "Probook-cpu", "can": ["llm_cpu"],
                 "state": "working"},
                {"worker": "Pav-mixed", "can": ["llm"], "state": "waiting"}]
    assert llm_cpu.free_hosts(statuses) == ["Dell"]
    (tmp_path / "tools").mkdir()
    (tmp_path / "tools" / "llm_host.py").write_text("x")
    job = llm_cpu.batch_job(tmp_path, {"folder": "f"}, "Dell")
    data = job["payload"]["args"]["data"]
    assert data["cpu"] and data["rounds"]["open_words"]["seconds"] == \
        llm_cpu.BATCH_S and data["rounds"]["open_words"]["reverse"]
    assert llm_cpu.ours(job) and job["for"] == "Dell"
    assert not job["payload"]["args"]["card"]


def test_a_batch_stops_after_its_time(tmp_path, monkeypatch) -> None:
    script = _script()
    monkeypatch.setattr(script, "ask", lambda messages, most=4, lower=True, **_k:
                        ("man", 0.1))
    (tmp_path / "open").mkdir()
    for n in range(3):
        (tmp_path / "open" / f"cd_{n}.json").write_text(json.dumps(
            {"words": [{"id": "1", "line": "[[x]]", "read": "x",
                        "offered": ["x", "y"]}]}), encoding="utf-8")
    counts = script.open_words({"folder": str(tmp_path), "seconds": -1})
    assert counts["open_files"] == 0 and counts["open_left"] == 3


def test_carnival_names_cleaned_and_planned() -> None:
    from modules import carnaval_mp3 as c

    assert c.clean_name("03 - Boney M - Daddy Cool 1976 HQ") == \
        ("Boney M", "Daddy Cool")
    assert c.clean_name("Z_Frank Sinatra - My Funny Valentine "
                        "(Remastered 1998)") == ("Frank Sinatra",
                                                 "My Funny Valentine")
    assert c.clean_name("3 Doors Down - Kryptonite")[0] == "3 Doors Down"
    assert c.clean_name("022_Mijn zoon") == ("", "Mijn zoon")
    files = [(Path("Boney M - Daddy Cool.mp3"), 4_000_000),
             (Path("03 - Boney M - Daddy Cool (HQ).mp3"), 5_000_000),
             (Path("alaaf 3x.mp3"), 900_000),
             (Path("02 - Dear Lord.mp3"), 4_000_000),
             (Path("04 - Lucky star.mp3"), 4_000_000)]
    rows = c.plan(files, None,
                  tags=lambda p: "Madonna" if "Lucky" in p.name else "")
    whys = {row["path"].name: row["why"] for row in rows}
    assert whys == {"Boney M - Daddy Cool.mp3": "double",
                    "03 - Boney M - Daddy Cool (HQ).mp3": "",
                    "alaaf 3x.mp3": "small",
                    "02 - Dear Lord.mp3": "no_artist",
                    "04 - Lucky star.mp3": ""}


def test_a_helper_keeps_the_sites_health_between_rounds(tmp_path) -> None:
    from modules import lyrics_fetch

    passing = tmp_path / "kt_lyrics_abc"
    assert lyrics_fetch.health_place(passing) == Path(lyrics_fetch.CACHE_DIR)
    assert lyrics_fetch.health_place(tmp_path) == tmp_path
    lyrics_fetch.merge_health({"Dell": {"genius": {"asked": 3}}}, tmp_path)
    assert lyrics_fetch.site_health(tmp_path)["Dell"]["genius"]["asked"] == 3
