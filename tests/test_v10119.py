"""v1.0.119: a KaraFun video that leaves verses of the site out is
complete, unless it has room where they could have been."""
from types import SimpleNamespace

from modules import karafun_check


def _line(text, appear, vanish):
    return {"text": text, "appear": appear, "vanish": vanish}


REF = SimpleNamespace(lines=[
    "walking down the empty road tonight", "looking for a light",
    "an extra verse the video never sings", "and another line of it",
    "coming home again at last", "the final line goes here"])


def test_lines_left_out_where_the_video_goes_on() -> None:
    lines = [_line("walking down the empty road tonight", 10, 13),
             _line("looking for a light", 13.2, 16),
             _line("coming home again at last", 16.5, 19),
             _line("the final line goes here", 19.2, 22)]
    assert karafun_check.left_out_room(lines, REF) == 0


def test_lines_left_out_where_the_video_has_room() -> None:
    lines = [_line("walking down the empty road tonight", 10, 13),
             _line("looking for a light", 13.2, 16),
             _line("coming home again at last", 30, 33),
             _line("the final line goes here", 33.2, 36)]
    assert karafun_check.left_out_room(lines, REF) == 2
