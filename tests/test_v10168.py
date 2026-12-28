"""v1.0.168: the KaraFun lines found by their colours (the owner: "Bekijk
wat verkleurd om de volgorde en positie van regels te bepalen. Dan
uitlezen") - K.10 against the lyrics, K.1 taking the times and the
missed lines over."""

import numpy as np

from modules import video_colour as kc

PINK = (240, 40, 180)


def _picture(rows):
    """rows: [(y, x0, x1, sung_until_x or None)] - letters with a dark
    outline on a blue background."""
    picture = np.zeros((360, 640, 3), np.uint8)
    picture[:] = (40, 40, 160)
    for y, x0, x1, sung in rows:
        picture[y - 2:y + 16, x0 - 2:x1 + 2] = (10, 10, 10)     # outline
        for x in range(x0, x1, 6):                               # letters
            colour = PINK if sung is not None and x < sung else (250,) * 3
            picture[y:y + 14, x:x + 2] = colour
    return picture


def _video():
    """Line A on the top row 1.0-5.0 s, sung 2.0-4.0; line B below
    2.0-7.0 s, sung 4.5-6.5; a frame each 0.2 s."""
    out = []
    for k in range(40):
        moment = k / 5
        rows = []
        if 1.0 <= moment < 5.0:
            sung = None if moment < 2.0 else 100 + int(
                400 * min(1, (moment - 2.0) / 2.0))
            rows.append((120, 100, 500, sung))
        if 2.0 <= moment < 7.0:
            sung = None if moment < 4.5 else 150 + int(
                300 * min(1, (moment - 4.5) / 2.0))
            rows.append((200, 150, 450, sung))
        out.append((moment, _picture(rows)))
    return out


def test_the_sung_colour_is_learned() -> None:
    colours = kc.sung_colours(_video())
    assert len(colours) == 1
    assert np.abs(colours[0] - np.array(PINK)).sum() < 30


def test_the_lines_come_in_the_order_they_are_sung() -> None:
    video = _video()
    tracker = kc.Tracker(kc.sung_colours(video))
    for moment, picture in video:
        tracker.feed(moment, picture)
    lines = tracker.lines()
    assert len(lines) == 2
    first, second = lines
    assert first["appear"] == 1.0 and second["appear"] == 2.0
    assert 2.0 <= first["start"] <= 2.4 and 4.5 <= second["start"] <= 4.9
    assert first["vanish"] == 5.0 and second["vanish"] == 7.0
    assert first["box"][1] < second["box"][1]
    assert first["best_t"] < first["start"]


def test_a_white_background_is_no_letter() -> None:
    picture = np.full((360, 640, 3), 255, np.uint8)
    white, sung = kc.masks(picture, [np.array(PINK)])
    assert not white.any() and not sung.any()


def test_the_measure_goes_line_by_line() -> None:
    lyrics = ["hold me now", "never let go of me", "hold me now"]
    # KaraFun put the second line on two rows
    assert kc.found_share(["hold me now", "never let", "go of me"],
                          lyrics) == 100.0
    assert kc.found_share([], lyrics) == 0.0
    assert kc.fit("let go of", lyrics) == 1.0
    assert kc.fit("xyz qqq", lyrics) < 0.5


def test_together_takes_the_text_the_lyrics_hold_and_keeps_k1() -> None:
    lyrics = ["hold me now", "never let go"]
    colour = [{"start": 1.0, "text": "hold me now"},
              {"start": 5.0, "text": "never let go"}]
    k1 = [{"start": 1.1, "text": "hold ne now"},
          {"start": 9.0, "text": "extra line"}]
    together = kc.combine(colour, k1, lyrics)
    assert [(line["text"], line["from"]) for line in together] == [
        ("hold me now", "colour"), ("never let go", "colour"),
        ("extra line", "k1")]


def test_k1_takes_the_times_and_the_missed_lines() -> None:
    from modules import video_check, video_lyrics

    def line(text, appear, kind):
        words = [video_lyrics.WordTime(w, appear + 1 + k * 0.4,
                                       appear + 1 + k * 0.4 + 0.3)
                 for k, w in enumerate(text.split())]
        return video_lyrics.LyricLine(text, appear, appear + 4.0, kind,
                                      words=words, box=(10, 100, 300, 120))

    class Ref:
        lines = ["hold me now", "never let go", "far away from here",
                 "come back to me"]
        versions: dict = {}

        def words(self):
            return " ".join(self.lines).split()

    read = video_lyrics.VideoLyrics("v", 120, [
        line("hold me now", 10.0, "front"),
        line("never let go", 20.0, "front"),
        line("come back to me", 40.0, "front")])
    colour = [{"appear": 10.6, "start": 11.0, "end": 12.0, "vanish": 13.5,
               "box": [1, 2, 3, 4], "text": "hold me now"},
              # v1.0.180: the colour reads the video as well as K.1
              {"appear": 20.0, "start": 21.0, "end": 22.0, "vanish": 23.0,
               "box": [1, 2, 3, 4], "text": "never let go"},
              {"appear": 29.5, "start": 30.2, "end": 32.0, "vanish": 33.0,
               "box": [1, 2, 3, 4], "text": "far away from here"},
              {"appear": 40.0, "start": 41.0, "end": 42.0, "vanish": 43.0,
               "box": [1, 2, 3, 4], "text": "come back to me"},
              {"appear": 50.0, "start": 51.0, "end": 52.0, "vanish": 53.0,
               "box": [1, 2, 3, 4], "text": "zzz qqq xxx"}]
    found = video_check.check(read, Ref(), vote=False,
                                readers={"colour": colour})
    texts = [entry["text"] for entry in found["lines"]]
    assert texts == ["hold me now", "never let go", "far away from here",
                     "come back to me"]
    first = found["lines"][0]
    assert first["appear"] == 10.6 and first["read_appear"] == 10.0
    assert first["vanish"] == 13.5
    added = found["lines"][2]
    assert added["kind"] == "colour"
    assert added["words"][0]["start"] == 30.2
    assert all(word.get("confirmed") for word in added["words"])
    numbers = found["numbers"]
    assert numbers["colour_added"] == 1 and numbers["colour_timed"] == 3
    assert numbers["colour_open"] == 1
    assert numbers["words"] == 14 and numbers["confirmed"] == 14


def test_k6_keeps_what_k10_put_in_the_readers_file(tmp_path,
                                                   monkeypatch) -> None:
    from modules import video_check, karafun_colour_check as k10
    from modules import video_parseq_check as k6

    monkeypatch.setattr(video_check, "readers_dir",
                        lambda queue: tmp_path / "readers")
    k10.keep_colour(None, "video.mp4", [{"appear": 1.0, "start": 1.5,
                                         "end": 2.0, "vanish": 3.0,
                                         "box": [1, 2, 3, 4], "text": "a b"}])
    lines = [{"appear": 1.0, "words": [{"text": "a"}, {"text": "b"}]}]
    k6.keep_readers(None, "video.mp4", lines,
                    {"0": {"parseq": ["a b"], "rapid3": ["a b"]}})
    kept = video_check.kept_readers(None, "video.mp4")
    assert kept["1.0"] == ["a", "b"]
    assert kept["colour"][0]["start"] == 1.5


def test_k10_is_a_test_with_its_rounds() -> None:
    import os as _os

    import pytest as _pytest

    if _os.environ.get("KT_NO_PRIVATE"):
        _pytest.skip("v1.0.271: the KaraFun tests are private")
    from modules import experiments, karafun_colour_check as k10
    from modules import queue_jobs, test_child

    assert "K.10" in [action.code for action in experiments.actions()]
    assert "K.10" in test_child.CODES
    assert queue_jobs.handlers()[k10.JOB_KIND] is k10.run_round
