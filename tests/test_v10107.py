"""v1.0.107: words read run together split (I2), a line put right against
the lyrics in steps (I3), the sites voting per word (I4), E.11 (I1) and
E.12 (I5), 1.5.21 without the KaraFun videos, a reading shared by what a
video is, and a program that ends when it closes."""
import inspect
import json
import os
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

from modules import karafun_check, lyrics_fetch, text_check, video_lyrics


# -- I2 -------------------------------------------------------------------

def test_a_word_read_run_together_splits_into_the_likeliest_words() -> None:
    counts = Counter({"need": 3, "you": 10, "to": 5, "night": 2,
                      "tonight": 3})
    assert text_check.split_by_counts("needyoutonight", counts) == \
        ["need", "you", "tonight"]
    assert text_check.split_by_counts("NEEDYOU", counts) == ["NEED", "YOU"]
    # a word itself, too short, or not made of known words: no split
    assert text_check.split_by_counts("tonight", counts) is None
    assert text_check.split_by_counts("you", counts) is None
    assert text_check.split_by_counts("xqzvwpl", counts) is None


def test_the_word_list_helps_when_the_lyrics_lack_a_part() -> None:
    counts = Counter({"ik": 4, "jou": 2})
    assert text_check.split_by_counts("ikhoujou", counts) is None
    assert text_check.split_by_counts("ikhoujou", counts, {"hou"}) == \
        ["ik", "hou", "jou"]


def test_the_karaoke_cds_split_by_the_word_list_too() -> None:
    from modules import cdg_glyphs

    source = inspect.getsource(cdg_glyphs)
    assert "split_by_counts(" in source


# -- I3 -------------------------------------------------------------------

LYRICS = ["ik hou van jou", "jij bent de zon in mijn leven",
          "oh oh wat ben je mooi"]


def _new(groups):
    return [word for _a, _b, words, _how in groups for word in words]


def test_a_line_is_put_right_in_steps() -> None:
    memory: dict = {}
    groups = text_check.correct_words(["ikhouvanjou"], LYRICS, set(), memory)
    assert _new(groups) == ["ik", "hou", "van", "jou"]
    assert groups[0][3] == "split"
    groups = text_check.correct_words(
        "jij bemt de zon in mijn leeven".split(), LYRICS, set(), memory)
    assert _new(groups) == "jij bent de zon in mijn leven".split()
    assert {g[3] for g in groups} >= {"letter", ""}
    # the same misreading later in the song: the same right word at once
    groups = text_check.correct_words(["bemt"], LYRICS, set(), memory)
    assert _new(groups) == ["bent"] and groups[0][3] == "repeat"


def test_a_word_that_sounds_like_one_word_of_the_lyrics() -> None:
    groups = text_check.correct_words("jij bent de zon in mein leven"
                                      .split(), LYRICS, set(), {})
    assert _new(groups)[5] == "mijn"
    assert groups[5][3] in ("sound", "letter")


def test_a_gap_between_words_that_agree_takes_the_lyrics_words() -> None:
    lyrics = ["the river runs into the deep blue sea"]
    # as many words in the gap
    groups = text_check.correct_words(
        "the rlvxr rnns into the deep blue sea".split(), lyrics, set(), {})
    assert _new(groups) == lyrics[0].split()
    assert "count" in {g[3] for g in groups} or \
        "letter" in {g[3] for g in groups}
    # as many syllables, another number of words
    groups = text_check.correct_words(
        "the river runs in tooth deep blue sea".split(),
        ["the river runs into the deep blue sea"], set(), {})
    assert "deep" in _new(groups)


def test_a_confirmed_word_is_never_changed() -> None:
    groups = text_check.correct_words("jij bent de maan".split(), LYRICS,
                                      {"maan"}, {})
    assert _new(groups) == ["jij", "bent", "de", "maan"]
    assert all(how == "" for *_x, how in groups)


def test_every_word_of_the_line_is_in_a_group_in_order() -> None:
    words = "oh oh watben je mooi".split()
    groups = text_check.correct_words(words, LYRICS, set(), {})
    covered = [k for first, last, _w, _h in groups
               for k in range(first, last + 1)]
    assert covered == list(range(len(words)))


def test_syllables_are_counted_from_the_vowels() -> None:
    assert text_check.syllables("leven") == 2
    assert text_check.syllables("make") == 1
    assert text_check.syllables("x") == 1


def _read(lines):
    return video_lyrics.VideoLyrics("v.mp4", 100.0, [
        video_lyrics.LyricLine(text, float(n), float(n) + 2, "line")
        for n, text in enumerate(lines)])


def test_k1_uses_the_steps_and_says_by_what() -> None:
    reference = lyrics_fetch.Reference("A", "B", list(LYRICS), ["x"])
    found = karafun_check.check(_read(["ikhouvanjou", "jij bemt de zon"]),
                                reference)
    texts = [line["text"] for line in found["lines"]]
    assert texts[0] == "ik hou van jou"
    assert texts[1] == "jij bent de zon"
    assert found["numbers"]["put_right_by"].get("split") == 1
    assert found["numbers"]["put_right_by"].get("letter") == 1


def test_a_split_word_shares_the_time_it_had() -> None:
    word = video_lyrics.WordTime("ikhouvanjou", 10.0, 12.0)
    line = video_lyrics.LyricLine("ikhouvanjou", 9.0, 13.0, "front",
                                  words=[word])
    read = video_lyrics.VideoLyrics("v.mp4", 100.0, [line])
    reference = lyrics_fetch.Reference("A", "B", list(LYRICS), ["x"])
    found = karafun_check.check(read, reference)
    words = found["lines"][0]["words"]
    assert [w["text"] for w in words] == ["ik", "hou", "van", "jou"]
    assert words[0]["start"] == 10.0 and words[-1]["end"] == 12.0
    assert all(w.get("estimated") for w in words)


# -- I4 -------------------------------------------------------------------

def test_the_sites_vote_per_word() -> None:
    reference = lyrics_fetch.Reference(
        "A", "B", ["i was made for loving you baby"], ["one", "two", "three"],
        versions={"one": ["i was made for loving you baby"],
                  "two": ["i was made for lovin you baby"],
                  "three": ["i was made for lovin you baby"]})
    voted = lyrics_fetch.voted(reference)
    assert voted.lines == ["i was made for lovin you baby"]
    assert voted.scores["voted_words"] == 1


def test_one_site_against_one_does_not_win() -> None:
    reference = lyrics_fetch.Reference(
        "A", "B", ["i was made for loving you"], ["one", "two"],
        versions={"one": ["i was made for loving you"],
                  "two": ["i was made for lovin you"]})
    assert lyrics_fetch.voted(reference) is reference
    assert lyrics_fetch.voted(None) is None


def test_k1_lets_the_sites_vote_and_counts_words_two_sites_have() -> None:
    source = inspect.getsource(karafun_check.check)
    assert "lyrics_fetch.voted(reference)" in source
    assert "many >= 2" in source


# -- 1.5.21 ----------------------------------------------------------------

def test_1521_leaves_the_karafun_videos_to_k1() -> None:
    from modules import video_trial

    assert karafun_check.is_karafun("karafun/A - B.mp4")
    assert karafun_check.is_karafun("top/A - B.mp4",
                                    {"top/A - B.mp4": "karafun/recisio"})
    assert not karafun_check.is_karafun("A - B.mp4", {"A - B.mp4": "zoom"})
    source = inspect.getsource(video_trial.run)
    assert "karafun_check.is_karafun(" in source


def test_1521_reports_what_putting_right_adds() -> None:
    from modules import video_trial

    reference = lyrics_fetch.Reference("A", "B", list(LYRICS), ["x"])
    found = video_trial.corrected_coverage(_read(["ikhouvanjou"]), reference)
    # v1.0.112: per variant (each step left out once)
    assert found["all"] == pytest.approx(1 / 3, abs=0.01)
    assert set(found) == set(video_trial.VARIANTS)
    assert "corrected" in video_trial.VideoResult("v", None, "a", "b"
                                                  ).as_dict()


# -- a reading shared by what a video is -------------------------------------

def test_a_moved_video_takes_over_what_was_measured(tmp_path) -> None:
    from modules import video_learning, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    old = video_learning.tracks_file(queue, "top/A - B.mp4")
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_bytes(b"measured")
    video_learning.remember_content(queue, "top/A - B.mp4", "123-456")
    assert video_learning.adopt_tracks(queue, "karafun/A - B.mp4", "123-456")
    assert video_learning.tracks_file(
        queue, "karafun/A - B.mp4").read_bytes() == b"measured"
    assert not video_learning.adopt_tracks(queue, "x.mp4", "999-1")
    assert not video_learning.adopt_tracks(queue, "y.mp4", "")


def test_the_rounds_say_what_their_video_is() -> None:
    from modules import video_trial

    assert '"content": _content(match.video)' in inspect.getsource(
        video_trial.run)
    assert '"content": video_trial._content(video)' in inspect.getsource(
        karafun_check)
    round_source = inspect.getsource(video_trial.run_round)
    assert "adopt_tracks" in round_source and "remember_content" in \
        round_source and '@{width}' in round_source


# -- I1: reading only what changed ---------------------------------------------------------------

class _Counter:
    def __init__(self):
        self.calls = 0

    def __call__(self, image):
        self.calls += 1
        lit = image.max(axis=(1, 2)) > 0
        out, start = [], None
        for row, on in enumerate(list(lit) + [False]):
            if on and start is None:
                start = row
            elif not on and start is not None:
                out.append(video_lyrics.Reading(
                    "some lyrics", (10, start, 200, row - 1), 0.95))
                start = None
        return out


def _frames(count=8, change_at=(0, 4)):
    still = np.zeros((90, 320, 3), dtype=np.uint8)
    still[40:50, 20:200] = 255
    other = still.copy()
    other[60:70, 20:200] = 255
    for n in range(count):
        yield float(n), (other if n >= change_at[1] else still).copy()


def test_reading_only_what_changed_gives_the_same_sightings() -> None:
    every, fewer = _Counter(), _Counter()
    stats: dict = {}
    all_of_them = video_lyrics.sight(_frames(), every)
    changed = video_lyrics.sight_changed(_frames(), fewer, stats=stats)
    assert every.calls == 8 and fewer.calls == 2
    assert stats == {"looks": 2, "pictures": 8}
    assert [s.time for s in changed] == [s.time for s in all_of_them]
    assert [s.box for s in changed] == [s.box for s in all_of_them]


# -- closing -----------------------------------------------------------------

def test_the_program_ends_when_it_closes() -> None:
    root = Path(__file__).resolve().parents[1]
    text = (root / "KaraokeTool.py").read_text(encoding="utf-8")
    assert "leave(main())" in text and "os._exit(" in text
    assert "atexit._run_exitfuncs()" in text


def test_the_update_ends_a_program_that_does_not_close() -> None:
    import tools.self_update as su

    source = inspect.getsource(su.main)
    assert "end_process(args.pid)" in source
    assert su.end_process(2 ** 22 + 12345) is True     # no such process


def test_the_modules_of_this_version_are_there() -> None:
    root = Path(__file__).resolve().parents[1]
    # v1.0.134: reader_tricks.py (E.11) went
    assert not (root / "modules" / "reader_tricks.py").exists()
    assert json  # noqa: B018 - used by the other tests of this version
    assert os
