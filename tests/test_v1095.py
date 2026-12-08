"""v1.0.95: discs towards 100% (confirmation rules, glyphs put right by
the lyrics, words without spaces, other queries for lyrics), a helper
that stopped goes from the window, "remove after stopping", a status
said again, and the laptop first for every helper."""
from __future__ import annotations

import inspect
import time
from collections import Counter
from pathlib import PureWindowsPath

from modules import cdg_glyphs, lyrics_fetch, text_check, work_queue


def test_the_leftover_words_are_confirmed() -> None:
    lyrics = {"yeah", "here", "on", "shit", "realize", "colour", "baby",
              "you"} | text_check.joined_pairs(["off-key", "hands", "on"])
    for word in ("ye.....ah", "here!''", "o..n", "s*t", "S**T", "realise",
                 "color", "b.b.baby", "offkey", "handson"):
        assert text_check.confirmed(word, lyrics), word
    assert text_check.confirmed("wlthout", lyrics) is None


def test_words_without_their_spaces() -> None:
    lyrics = {"need", "you", "to", "know"}
    assert text_check.split_in_words("NEEDYOU", lyrics) == ["NEED", "YOU"]
    assert text_check.split_in_words("needyoutoknow", lyrics) == [
        "need", "you", "to", "know"]
    assert text_check.split_in_words("need", lyrics) is None
    assert text_check.split_in_words("xyzzyq", lyrics) is None


def test_a_glyph_is_put_right_by_the_lyrics() -> None:
    table = cdg_glyphs.Table()
    for key, label in {"e": "e", "v": "v", "r": "r", "y": "y",
                       "i": "i", "n": "n", "g": "g"}.items():
        table.votes[key] = Counter({label: 10})
    # the joined "th" was explained from its pixels as three letters
    table.explain = lambda key: "tbh" if key == "X" else None
    word = ["e", "v", "e", "r", "y", "X", "i", "n", "g"]
    glyphs = [[k, i * 10, i * 10 + 8, 1.0 + i * 0.1, 1.05 + i * 0.1, k]
              for i, k in enumerate(word)]
    song = {"lines": [{"glyphs": glyphs}], "shapes": {}}
    table.gap_for = lambda font: 5
    assert table.learn_near("d", song, ["everything", "fine"], stamp="1") == 1
    assert table.votes["X"]["th"] > 0
    assert table.learn_near("d", song, ["everything"], stamp="1") == 0
    assert table.choice("X")[0] == "th"


def test_other_queries_for_lyrics() -> None:
    found = lyrics_fetch.search_variants("Sia Ft Kendrick Lamar",
                                         "The Greatest (Radio Version)")
    assert ("Sia", "The Greatest") in found
    found = lyrics_fetch.search_variants("Beatles, The",
                                         "House Of The Rising Sun, The")
    assert ("The Beatles", "The House Of The Rising Sun") in found
    # v1.0.237: with "The" in front, and the name turned round last
    assert lyrics_fetch.search_variants("Adele", "Hello") == [
        ("Adele", "The Hello"), ("Hello", "Adele")]
    asked = []

    def one(artist, title, **kwargs):
        asked.append((artist, title))
        return type("R", (), {"lines": ["x"]})() \
            if artist == "Sia" else None

    real = lyrics_fetch.fetch_one
    lyrics_fetch.fetch_one = one
    try:
        assert lyrics_fetch.fetch_reference(
            "Sia Ft Kendrick Lamar", "The Greatest (Live)") is not None
    finally:
        lyrics_fetch.fetch_one = real
    assert asked[0] == ("Sia Ft Kendrick Lamar", "The Greatest (Live)")


def test_a_stopped_helper_is_no_chip() -> None:
    from modules import gui

    source = inspect.getsource(gui.MainWindow._show_helpers) \
        if hasattr(gui, "MainWindow") else ""
    text = (__import__("pathlib").Path(gui.__file__)).read_text(
        encoding="utf-8")
    assert "log_helper_stopped_neatly" in text
    assert "stopped_chip_text(status))\n            chip" not in text
    assert source == "" or "gone" not in source


def test_remove_after_stopping_is_a_tick() -> None:
    from modules import helper_window
    import tools.helper as helper

    assert "QCheckBox(t(\"helper_remove_after\"))" in inspect.getsource(
        helper_window.HelperWindow.__init__)
    assert "set_flag(REMOVE_FLAG, False)" not in inspect.getsource(
        helper.main) if hasattr(helper, "main") else True


def test_the_status_is_said_again(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    queue.status("A-cpu", "working", "cpu")
    assert not queue.refresh_status(60.0)
    queue._said = (queue._said[0], time.monotonic() - 120)
    assert queue.refresh_status(60.0)
    assert "keep" in inspect.getsource(work_queue.work)


def test_leftovers_go(tmp_path) -> None:
    import os

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    old = queue.workers / "A-cpu.json.123.tmp"
    old.write_text("{}")
    beat = queue.claimed / "x.alive"
    beat.write_text("{}")
    moment = time.time() - 2 * 24 * 3600
    for path in (old, beat):
        os.utime(path, (moment, moment))
    queue.active_workers()
    assert not old.exists() and not beat.exists()


def test_the_laptop_says_its_shares() -> None:
    listing = ("Share name   Resource                        Remark\n\n"
               "C$           C:\\                             Default share\n"
               "Tools        C:/Muziek\n"
               "Music        D:\\Music\n")
    assert work_queue.shares_from(listing, PureWindowsPath(
        r"C:/Muziek/KaraokeTool"), "MainPC") == [
            "\\\\MainPC\\Tools\\KaraokeTool"]


def test_a_helper_of_the_web_site_finds_the_laptop(tmp_path,
                                                   monkeypatch) -> None:
    import tools.helper as helper

    monkeypatch.setattr(helper, "HOME", tmp_path)
    helper.remember_laptop({"host": "MainPC", "addresses": ["10.0.0.18"],
                            "shares": ["\\\\MainPC\\Tools\\KaraokeTool"]})
    places = helper.candidates("", helper._known())
    assert "\\\\MainPC\\Tools\\KaraokeTool" in places
    assert "share = find(stored)" in inspect.getsource(helper.session)
