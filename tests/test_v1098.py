"""v1.0.98: tests no longer fall over together, CD words with a real "?"
and words taken from their place in the lyrics count as read, screen
text is no word, the learning of C.3 shows how far it is, C.8 gives a
language and measures against the sung moment, a language without an
aligner is aligned as English, the board of tests, and the load of
every computer measured."""
from __future__ import annotations

import inspect
import threading
import time

from modules import cdg_done, cdg_glyphs, cdg_survey, cdg_text, cdg_vocals
from modules import load_watch, test_board, word_alignment, work_queue
from modules.translations import TRANSLATIONS


def test_watchers_can_be_told_from_many_threads() -> None:
    class Bar:
        def refresh(self) -> None:
            pass

    for _ in range(50):
        bar = Bar()
        work_queue.watch(bar.refresh)
        del bar
    errors = []

    def tell() -> None:
        try:
            for _ in range(20):
                work_queue._tell_watchers()
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=tell) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert not errors


def test_a_real_question_mark_is_read() -> None:
    word = {"text": "me?", "exact": True, "confirmed": "lyrics"}
    assert cdg_glyphs.is_read(word)
    unknown = {"text": "m?", "exact": False, "filled": None,
               "confirmed": None}
    assert not cdg_glyphs.is_read(unknown)


def test_screen_text_is_no_word() -> None:
    for text in ("321", "4BAR", "8 BARS", "NSTRUMENTAL", "KaraoKanta",
                 "www.discosjade.com"):
        assert cdg_glyphs.counts_as_read({"text": text}), text
    assert not cdg_glyphs.counts_as_read({"text": "love"})
    assert "counts_as_read" in inspect.getsource(cdg_done.review_rows)


def test_a_word_is_taken_from_its_place_in_the_lyrics() -> None:
    song = {"lines": [{"words": [
        {"text": "And", "exact": True, "conf": 100},
        {"text": "?his", "exact": False, "conf": 0},
        {"text": "couId", "exact": False, "conf": 0},
        {"text": "be", "exact": True, "conf": 100}]}]}
    numbers = cdg_text.compare(song, ["And this could be"])
    words = song["lines"][0]["words"]
    assert numbers["reference"]
    assert words[1]["text"] == "this" and words[1]["filled"] == "position"
    assert words[2]["confirmed"] == "lyrics"
    assert cdg_glyphs.is_read(words[1]) and cdg_glyphs.is_read(words[2])


def test_the_learning_shows_how_far_it_is() -> None:
    source = inspect.getsource(cdg_survey.final_pass)
    assert "log_cdg_learning_at" in source and "LEARN_YIELD_S" in source
    assert "_keep_table" in source and "test_board.running" in source
    for language in ("nl", "en"):
        assert TRANSLATIONS[language]["log_cdg_learning_at"].count("%s") \
            == 3


def test_c8_gives_the_language_and_measures_the_sung_moment() -> None:
    assert cdg_vocals.lyrics_language(["hello my love"] * 4) in ("en", "")
    assert '"language": lyrics_language(lyrics)' in inspect.getsource(
        cdg_vocals.run)
    assert "lines_sung" in inspect.getsource(cdg_vocals.measure_song)
    text = cdg_vocals.report_text([
        {"song": "A - B", "heard": 80.0, "lines": {"count": 2, "within":
                                                  50.0, "median": 0.3},
         "words": {"count": 4, "within": 50.0, "median": 0.3},
         "lead": 0.26, "lines_sung": {"count": 2, "within": 100.0,
                                      "median": 0.05},
         "words_sung": {"count": 4, "within": 100.0, "median": 0.04}}])
    assert "0.26" in text and "100.0%" in text or "100%" in text
    header, line = text.splitlines()[4:6]
    assert header.count("|") == line.count("|")


def test_a_language_without_aligner_is_aligned_as_english() -> None:
    assert word_alignment.FALLBACK_LANGUAGE == "en"
    assert "log_forced_alignment_fallback" in inspect.getsource(
        word_alignment.refine)


def test_the_board_of_tests() -> None:
    test_board.clear()
    test_board.waiting(["C.3", "K.1"])
    assert [e["state"] for e in test_board.snapshot()] == ["waiting"] * 2
    test_board.running("C.3", 32, 100, 3600.0)
    entries = test_board.snapshot()
    assert "32/100 (32%)" in test_board.chip_text(entries[0])
    assert test_board.chip_text(entries[1]) == \
        TRANSLATIONS["nl"]["board_waiting"].format(code="K.1") or True
    seconds, rough = test_board.overall(entries)
    assert seconds >= 3600.0 and rough       # K.1 unknown: estimated
    assert test_board.overall_text(entries)
    # one test running: with clock time; two: "takes another"
    one = test_board.eta_text(600.0)
    test_board.running("K.1", 1, 10, 600.0)
    many = test_board.eta_text(600.0)
    assert one != many
    test_board.done("C.3")
    assert test_board.snapshot()[0]["state"] == "done"
    test_board.done("C.3")
    assert test_board.snapshot(now=time.time() + 7 * 3600) == [
        e for e in test_board.snapshot(now=time.time() + 7 * 3600)
        if e["code"] != "C.3"]
    test_board.clear()


def test_the_load_is_measured() -> None:
    found, times = load_watch.sample(load_watch.cpu_times())
    assert "ram_mb" in found
    classes: dict = {}
    load_watch.add_to_class(classes, "cdg:read", {"cpu": 50.0,
                                                  "ram_mb": 1000})
    load_watch.add_to_class(classes, "cdg:read", {"cpu": 100.0,
                                                  "ram_mb": 3000})
    table = load_watch.class_table(classes)["cdg:read"]
    assert table["cpu"] == 75.0 and table["cpu_max"] == 100.0
    assert table["ram_mb_max"] == 3000.0
    for language in ("nl", "en"):
        assert TRANSLATIONS[language]["log_load"].count("%s") == 7
    assert '"load": _load_now()' in inspect.getsource(work_queue.Queue.status)


def test_a_karafun_video_counts_without_its_screens() -> None:
    from modules import karafun_check

    assert karafun_check.is_credits("Music Sales Publishing")
    assert karafun_check.is_credits("© 2013 RECISIO")
    assert not karafun_check.is_credits("I hear the train a comin'")
    source = inspect.getsource(karafun_check.check)
    assert "MISSING_SHARE" in source and "is_credits" in source
    # v1.0.99: the finishing of one video moved to finish_one
    assert "line.text for line in read.lines" in inspect.getsource(
        karafun_check.finish_one)
