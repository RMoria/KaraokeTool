"""v1.0.248: one module to lay a text on words read or heard; E.21 - the
problem words by the text around them."""
from __future__ import annotations


def test_letters_a_reader_confuses_cost_less() -> None:
    from modules import lyric_align as la

    assert la.char_cost("modern", "rnodern") < 1
    assert la.char_cost("Iove", "love") < 1
    assert la.char_cost("he?lo", "hello") == 0
    assert la.char_cost("hart", "hard", la.HEARD) < 1
    assert la.char_cost("cat", "xyz") == 3


def test_a_line_is_laid_on_the_lyrics() -> None:
    from modules import lyric_align as la

    text = la.words("oh oh hold me close tonight and never let me go "
                    "baby hold me close")
    line = ["and", "[?]", "let", "me", "go"]
    assert la.word_at(line, 1, text, readings=["nevcr", "ncver"]) == \
        "never"
    placed = la.align(["hold", "me", "close"], text)
    assert [text[j] for j in placed] == ["hold", "me", "close"]


def test_e21_uses_repeats_and_counterparts() -> None:
    from modules import problem_words

    item = {"key": "a - b", "truth": "love", "readings": ["Iove", "lave"],
            "line": ["all", "my", "[?]", "for", "you"], "at": 0,
            "lyric": "", "song": ["all my lave for you", "something else",
                                  "all my love for you",
                                  "all my love for you"]}
    assert problem_words.repeats(item) == ["love", "love"]
    found = problem_words.judge([item])
    assert found["repeat_right"] == 1 and found["combo_blind_right"] == 1
    assert found["near_right"] == 0


def test_e21_is_a_test_beside_the_others() -> None:
    from modules import experiments, gui

    assert "E.21" in [action.code for action in experiments.actions()]
    assert "E.21" in gui.ASIDE_HERE
