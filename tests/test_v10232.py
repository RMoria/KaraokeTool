"""v1.0.232: lyrics written out whole (M.9, and every new download); the
lyrics of the songs that have none (C.15); the capitals of C.14 on every
new CD result; a helper clears its own leftovers; E.18 finds the CUDA
build of llama.cpp under its present name."""
from __future__ import annotations

import json
import os
import re
import time
import zlib
from pathlib import Path
from types import SimpleNamespace


def test_choruses_and_repeats_are_written_out() -> None:
    from modules.lyrics_fetch import _tidy, expand_repeats

    text = ["[Verse 1]", "a one", "a two", "", "[Chorus]", "c one",
            "c two", "", "[Verse 2]", "b one", "", "[Chorus]", "",
            "Refrein 2x", "", "la la (x2)", "Repeat", "[Bridge]", "",
            "Chorus x2"]
    lines, left = expand_repeats(text)
    assert left == 1                                   # the bridge
    assert _tidy(text) == [
        "a one", "a two", "", "c one", "c two", "", "b one", "",
        "c one", "c two", "", "c one", "c two", "", "c one", "c two", "",
        "la la", "la la", "la la", "la la", "", "c one", "c two", "",
        "c one", "c two"]
    # a number in a line is no mark
    assert expand_repeats(["Over 2 days", "Room 101"])[0] == \
        ["Over 2 days", "Room 101"]
    assert expand_repeats(["I love you 2x"])[0] == ["I love you"] * 2


def test_m9_writes_the_register_out_once(tmp_path) -> None:
    from modules import library, lyrics_whole

    path = tmp_path / "data" / "kt_songs.db"
    db = library.connect(path)
    with db:
        db.execute("INSERT INTO lyrics (cache_key, source, data) VALUES "
                   "('a', 'site.txt', ?)", (zlib.compress(
                       "Chorus:\nc1\nc2\n\nv1\n\nRepeat chorus\n".encode()),))
        db.execute("INSERT INTO lyrics (cache_key, source, data) VALUES "
                   "('a', 'reference.json', ?)", (zlib.compress(json.dumps(
                       {"lines": ["v1", "", "Repeat chorus"]}).encode()),))
        db.execute("INSERT INTO lyrics (cache_key, source, data) VALUES "
                   "('b', 'site.txt', ?)", (zlib.compress(b"plain\ntext\n"),))
    db.close()
    context = SimpleNamespace(paths=SimpleNamespace(
        config_dir=tmp_path / "config", root=tmp_path))
    (tmp_path / "config").mkdir()
    counts = lyrics_whole.run(context, db_path=path)
    assert counts == {"texts": 3, "marked": 2, "written": 2, "open": 1}
    db = library.connect(path)
    text = zlib.decompress(db.execute(
        "SELECT data FROM lyrics WHERE cache_key='a' AND source='site.txt'"
    ).fetchone()[0]).decode()
    db.close()
    assert text == "c1\nc2\n\nv1\n\nc1\nc2\n"
    assert "a;reference.json;1" in (tmp_path / "nakijken" / "songteksten" /
                                    "open_marks.csv").read_text(
        encoding="utf-8-sig")
    assert lyrics_whole.run(context, db_path=path)["texts"] == 0   # done


def test_c15_asks_the_songs_without_lyrics_read_ones_first(tmp_path):
    from modules import library, lyrics_missing

    db = library.connect(tmp_path / "kt_songs.db")
    with db:
        for key, name in (("a - x", "A - X.cdg"), ("b - y", "B - Y.cdg"),
                          ("c - z", "C - Z.cdg")):
            db.execute("INSERT INTO song (key, artist_key, title) VALUES "
                       "(?, '', '')", (key,))
            db.execute("INSERT INTO file (path, song_key, name, kind) VALUES "
                       "(?, ?, ?, 'cdg')", (f"/{name}", key, name))
        db.execute("INSERT INTO reading (place, name, data) VALUES "
                   "('collection', 'C - Z.cdg', x'00')")
        db.execute("INSERT INTO lyrics (cache_key, source, song_key, data) "
                   "VALUES ('a', 'x.txt', 'a - x', x'00')")
    assert lyrics_missing.wanted(db) == [("c - z", "C - Z.cdg"),
                                         ("b - y", "B - Y.cdg")]
    db.close()


def test_new_cd_results_get_the_capitals_of_c14() -> None:
    import inspect

    from modules import case_rules, cdg_recheck, cdg_text

    assert "case_rules.apply_new(song)" in inspect.getsource(cdg_text.save)
    assert "case_rules.apply_new(song)" in inspect.getsource(cdg_recheck)
    song = {"lines": [{"text": "We Love The Night",
                       "words": [{"text": "We"}, {"text": "Love"},
                                 {"text": "The"}, {"text": "Night"}]}]}
    assert case_rules.fix_song(song, {}) == 3
    assert song["lines"][0]["text"] == "We love the night"


def test_a_helper_clears_its_own_leftovers(tmp_path) -> None:
    import importlib

    helper = importlib.import_module("tools.helper")
    home = tmp_path / "KaraokeToolHelper"
    app = home / "app"
    for folder in ("data/x", "updates", "modules", "nakijken/s"):
        (app / folder).mkdir(parents=True)
    (home / "web_src" / "KaraokeTool").mkdir(parents=True)
    (home / "web_src.zip").write_bytes(b"z")
    old = time.time() - 2 * 3600
    for path in (home / "web_src", home / "web_src.zip"):
        os.utime(path, (old, old))
    gone = helper.clear_leftovers(app, home)
    assert set(gone) == {"app/data", "app/updates", "app/nakijken",
                         "web_src", "web_src.zip"}
    assert (app / "modules").is_dir()
    # never in the program's own folder
    root = tmp_path / "KaraokeTool"
    (root / "data").mkdir(parents=True)
    assert helper.clear_leftovers(root, tmp_path) == []
    assert (root / "data").is_dir()


def test_m3_puts_old_script_outputs_aside(tmp_path) -> None:
    from modules import housekeeping

    folder = tmp_path / "nakijken" / "scripts"
    folder.mkdir(parents=True)
    for name in ("a.out.json", "b.out.json", "a.py"):
        (folder / name).write_text("x")
    old = time.time() - 40 * 86400
    os.utime(folder / "a.out.json", (old, old))
    os.utime(folder / "a.py", (old, old))
    assert housekeeping.old_outputs(folder) == [folder / "a.out.json"]


def test_e18_finds_the_cuda_build_by_its_names() -> None:
    source = (Path(__file__).resolve().parents[1] / "tools" /
              "llm_host.py").read_text(encoding="utf-8")
    body = source[source.index("    def cuda12"):
                  source.index("    main = sorted")]
    space: dict = {"re": re, "CPU": {"on": False}}
    exec("def make():\n" + body + "    return cuda12\n", space)  # noqa: S102
    cuda12 = space["make"]()
    assert cuda12("llama-b7100-bin-win-cuda-cu12.4-x64.zip")
    assert cuda12("llama-b7100-bin-win-cuda-12.4-x64.zip")
    assert cuda12("cudart-llama-bin-win-cu12.4-x64.zip")
    assert not cuda12("llama-b7100-bin-win-cpu-x64.zip")
    assert not cuda12("llama-b7100-bin-win-cuda-13.0-x64.zip")
