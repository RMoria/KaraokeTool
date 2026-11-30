"""v1.0.181: K.1 adds the colour's lines only where the colour read the
video about as well as K.1 (K.10's conclusion); the K.1 report says what
the colour did."""


def _line(text, start):
    return {"text": text, "appear": start - 0.5, "vanish": start + 3,
            "words": [{"text": word, "start": start + n * 0.3}
                      for n, word in enumerate(text.split())]}


LYRICS = ["hold me now", "never let go", "far away from here",
          "come back to me"]


def test_a_colour_that_read_less_only_gives_times() -> None:
    from modules import karafun_colour as kc

    lines = [_line("hold me now", 10.0), _line("never let go", 20.0),
             _line("come back to me", 40.0)]
    colour = [{"appear": 9.6, "start": 10.1, "end": 11, "vanish": 12,
               "text": "hold me nov"},
              {"appear": 29.5, "start": 30.2, "end": 32, "vanish": 33,
               "text": "far away from here"}]
    counts = kc.apply(lines, colour, LYRICS)
    assert counts["colour_untrusted"] == 1
    assert counts["colour_added"] == 0 and counts["colour_timed"] == 1
    assert len(lines) == 3 and lines[0]["appear"] == 9.6


def test_a_colour_that_read_as_well_adds_lines() -> None:
    from modules import karafun_colour as kc

    lines = [_line("hold me now", 10.0), _line("never let go", 20.0),
             _line("come back to me", 40.0)]
    colour = [{"appear": 9.6, "start": 10.1, "end": 11, "vanish": 12,
               "text": "hold me now"},
              {"appear": 19.6, "start": 20.1, "end": 21, "vanish": 22,
               "text": "never let go"},
              {"appear": 29.5, "start": 30.2, "end": 32, "vanish": 33,
               "text": "far away from here"},
              {"appear": 39.6, "start": 40.1, "end": 41, "vanish": 42,
               "text": "come back to me"}]
    counts = kc.apply(lines, colour, LYRICS)
    assert counts["colour_untrusted"] == 0 and counts["colour_added"] == 1
    assert [line["text"] for line in lines][2] == "far away from here"


def test_the_k1_report_says_what_the_colour_did(tmp_path) -> None:
    from modules import karafun_check

    text = karafun_check.report_text(
        [{"words": 10, "confirmed": 9, "timed": 10, "colour_timed": 7,
          "colour_added": 2, "colour_open": 1, "colour_untrusted": 1}],
        0, 0, tmp_path)
    assert "7" in text and "Kleurlezer" in text or "Colour reader" in text
