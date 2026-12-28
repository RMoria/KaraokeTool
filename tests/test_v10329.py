"""v1.0.329: what stood open on 25 December - the loop of the tests
watched, the large model on the fast disk and in pieces, discs without a
line read once, C.15 beside C.18, C.21 in our own lyrics."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))


def test_the_version() -> None:
    from modules import HELPER_VERSION, __version__

    assert __version__
    assert HELPER_VERSION


def test_the_loop_goes_on_after_an_error(caplog) -> None:
    from modules import loop_watch

    tries = []

    def work():
        tries.append(1)
        if len(tries) < 3:
            raise OSError("share")

    loop_watch.turns(work, lambda: False, pause=lambda s: None)
    assert len(tries) == 3
    with pytest.raises(ValueError):
        loop_watch.turns(lambda: (_ for _ in ()).throw(ValueError()),
                         lambda: True, pause=lambda s: None)


def test_a_loop_that_stands_still_is_said_once_a_while() -> None:
    from modules import loop_watch

    now = [0.0]
    watch = loop_watch.Watch(lambda: now[0])
    assert not watch.look()
    now[0] = 301
    assert watch.look() and not watch.look()
    now[0] = 1300
    assert watch.look()
    watch.beat()
    assert not watch.look()


def test_the_program_uses_the_watched_loop() -> None:
    source = (ROOT / "modules" / "gui.py").read_text(encoding="utf-8")
    assert "loop_watch.turns(go_through" in source
    assert "loop.beat()" in source


def test_a_disc_without_lines_is_read_once_per_reader(monkeypatch) -> None:
    from modules import cdg_text

    monkeypatch.setattr(cdg_text, "_head", lambda folder, disc: (
        10, 5.0, "4:rapidocr", 0))
    now = {"size": 10, "mtime": 5.0}
    assert cdg_text.kept_reason(Path("x"), Path("a.cdg"), "4", now) == ""
    assert cdg_text.kept_reason(Path("x"), Path("a.cdg"), "5", now) == \
        cdg_text.NO_LINES


def test_35b_without_a_word_was_too_slow(tmp_path) -> None:
    from modules import llm_rounds as r

    state = lambda: json.loads((tmp_path / r.CYCLE).read_text())  # noqa: E731
    r.after_run(tmp_path, "q35-35b", ["none"], {"open_words": 0}, now=1e9)
    assert state()["no_35b"] == 1e9 and not state()["empty"]
    r._save_cycle(tmp_path, {"n": 4, "no_35b": 1e9})
    assert r.next_run(tmp_path, 1e9 + 100)[0] == "q35-9b"
    r.after_run(tmp_path, "q35-9b", ["none"],
                {"open_words": 0, "open_left": 30000}, now=1e9 + 200)
    assert not state()["empty"]
    r.after_run(tmp_path, "q35-9b", ["none"], {"open_words": 0}, now=1e9 + 300)
    assert state()["empty"] == {"none": 1e9 + 300}


def test_a_big_model_goes_to_the_fast_disk(tmp_path, monkeypatch) -> None:
    from modules import storage_disk as d

    slow = tmp_path / "g" / "llm_cache"
    slow.mkdir(parents=True)
    model = slow / "m.gguf"
    model.write_bytes(b"12345")
    model.with_suffix(".json").write_text('{"size": 5}')
    fast = tmp_path / "d"
    assert d.to_fast(model, 6, fast) == model        # not whole: stays
    placed = d.to_fast(model, 5, fast)
    assert placed == fast / "llm_cache" / "m.gguf" and placed.is_file()
    assert placed.with_suffix(".json").is_file() and not model.exists()
    monkeypatch.setattr(d, "storage_here", lambda: True)
    monkeypatch.setattr(d, "fixed", lambda drive: True)
    gb = 1024 ** 3
    assert d.fast_home(21 * gb, lambda drive: 60 * gb) is not None
    assert d.fast_home(21 * gb, lambda drive: 45 * gb) is None


def test_a_song_goes_to_the_model_in_numbered_pieces(monkeypatch) -> None:
    import llm_host

    asked = []

    def ask(messages, most, lower, wait_s):
        told = messages[1]["content"]
        asked.append(told)
        if "11. " in told:
            return "11. LINE 11\n13) LINE 13\nand a tale", 1.0
        if "21. " in told:
            raise TimeoutError("slow")
        return "\n".join(f"{n}. LINE {n}" for n in range(1, 11)), 1.0

    monkeypatch.setattr(llm_host, "ask", ask)
    lines = [f"line {n}" for n in range(1, 24)]
    out = llm_host.song_text({"name": "A - B", "title": "B", "lines": lines,
                              "heard": {"x": "word " * 200}}).split("\n")
    assert len(out) == 23 and len(asked) == 3
    assert out[0] == "LINE 1" and out[10:13] == [
        "LINE 11", "line 12", "LINE 13"] and out[22] == "line 23"
    monkeypatch.setattr(llm_host, "ask", lambda *a, **k: ("", 1.0))
    with pytest.raises(RuntimeError):
        llm_host.song_text({"lines": lines})


def test_c15_leaves_the_carnival_songs_to_c18(tmp_path) -> None:
    from modules import library, lyrics_missing, song_db

    config = tmp_path / "config"
    config.mkdir()
    db_path = song_db.path_of(config)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = library.connect(db_path)
    try:
        with db:
            touched = library.put(db, [
                [r"\\p\kt_media\carnaval_mp3\Band - Een.mp3", 1, 1.0, "", ""],
                [r"\\p\kt_media\usdb\Band - Twee.mp3", 1, 1.0, "", ""],
                [r"\\p\kt_media\cd_collectie\Band - Drie.cdg", 1, 1.0, "",
                 ""]])
            library.settle(db, touched)
        names = {name for _key, name in lyrics_missing.wanted(db)}
        assert names == {"Band - Twee.mp3", "Band - Drie.cdg"}
    finally:
        db.close()


def test_one_round_says_nothing_of_the_time_left() -> None:
    from modules import test_board

    assert test_board.pace_left({"code": "X.99", "total": 300, "done": 1,
                                 "phase": ""}) is None


def test_our_own_lyrics_by_what_was_heard(monkeypatch) -> None:
    from modules import carnaval_lyrics_heard as c21, song_store

    line = "we gaan nog lang niet naar huis vanavond met zijn allen"
    text = "\n".join([line, "het bier is koud en de band speelt door",
                      "zing allemaal mee tot het licht weer uit gaat"] * 4)
    heard = text.split()
    rows = [("other-song", "x.txt", "iets heel anders " * 30),
            ("band-naar-huis", "genius.txt", text)]
    own = c21.own_texts({"A - B": heard}, rows)
    assert own == {"A - B": [("band-naar-huis", "genius.txt")]}
    monkeypatch.setattr(song_store, "lyrics_get", lambda key, source: text)
    data = {"heard": len(heard), "lyrics_wrong": True,
            "whisper": [[w, float(n)] for n, w in enumerate(heard)]}
    hit = c21.look_up("A - B", data, search=lambda t_: [],
                      fetch=lambda a, b: None, own=own["A - B"])
    assert hit["key"] == "band-naar-huis" and hit["other_artist"]
    monkeypatch.setattr(c21, "load_found", lambda root: {"A - B": hit})
    assert c21.lyric_for(ROOT, "A - B") == heard


def test_one_large_listener_at_a_time(tmp_path, monkeypatch) -> None:
    import tempfile

    from modules import dutch_listeners as d, proc

    monkeypatch.setattr(tempfile, "gettempdir", lambda: str(tmp_path))
    monkeypatch.setattr(proc, "total_ram_gb", lambda: 15.9)
    waited = []

    class Enough(Exception):
        pass

    def pause(_s):
        waited.append(1)
        raise Enough

    with d.one_big_here(pause):
        with pytest.raises(Enough):
            with d.one_big_here(pause):
                pass
    with d.one_big_here(pause):
        pass
    assert len(waited) == 1
    monkeypatch.setattr(proc, "total_ram_gb", lambda: 31.9)
    with d.one_big_here(pause), d.one_big_here(pause):
        pass


def test_e25_tells_the_others_apart() -> None:
    from modules import dutch_listeners as d

    row = {"on": "1111", "on_other": "0000", "words": 4, "wer": 1.0}
    rows = [(f"{part}: {n}", "whisper", row) for part in ("CV", "NL")
            for n in range(6)]
    text = d.report_text(rows)
    assert "| whisper | 12 |" in text and "| whisper | 6 |" in text


def test_a_lyrics_round_shows_it_lives(monkeypatch, capsys, tmp_path
                                       ) -> None:
    from modules import cdg_survey, download_route, lyrics_fetch, site_pace

    monkeypatch.setitem(site_pace._STATE, "root", tmp_path)
    monkeypatch.setattr(download_route, "own_ip", lambda: "here")
    monkeypatch.setattr(lyrics_fetch, "fetch_reference", lambda *a, **k: None)
    cdg_survey.run_lyrics_round(
        {"payload": {"songs": [["k", "A", "B"], ["l", "C", "D"]]}},
        SimpleNamespace(root=tmp_path), lambda: False)
    assert "song 2/2" in capsys.readouterr().out


def test_e25_asks_no_times_per_word(tmp_path, monkeypatch) -> None:
    from modules import dutch_listeners as d, ffmpeg, side_install
    from modules import disk

    monkeypatch.setattr(disk, "check_model", lambda *a: None)

    asked = []
    monkeypatch.setattr(ffmpeg, "convert_to_wav", lambda *a, **k: "m.wav")
    monkeypatch.setattr(d, "hf_installed", lambda: {"deps": "x"})
    monkeypatch.setattr(d, "one_big_here", __import__(
        "contextlib").nullcontext)
    monkeypatch.setattr(side_install, "run_runner", lambda name, body, deps,
                        args, out, limit: asked.append(args[0]) or {})
    d.listen("mixednl", Path("v"), tmp_path, "nl", word_times=False)
    d.listen("mixednl", Path("v"), tmp_path, "nl")
    assert asked == [d.HF_MODELS["mixednl"] + "|segment",
                     d.HF_MODELS["mixednl"]]
