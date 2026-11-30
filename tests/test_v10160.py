"""v1.0.160: golden set 31 - lines missing in videos (a chorus line shown
again later was taken for an echo), words split at a letter with an
accent; KaraFun's blocks of lines at the top and in the middle; one pool
for helpers and web helpers (see tests/test_v10159.py)."""
from types import SimpleNamespace

from modules import karafun_check, text_check, video_lyrics


def _line(text, appear, kind, y=100):
    words = [video_lyrics.WordTime(w, appear + k * 0.4, appear + k * 0.4
                                   + 0.3) for k, w in
             enumerate(text.split())] if kind == "front" else []
    return video_lyrics.LyricLine(text, appear, appear + 4.0, kind,
                                  words=words, box=(10, y, 300, y + 20))


class _Ref:
    lines = ["hold me now", "never let go", "far away from here",
             "hold me now"]
    versions: dict = {}

    def words(self):
        return " ".join(self.lines).split()


def test_a_line_sung_again_later_is_no_echo() -> None:
    read = video_lyrics.VideoLyrics("v", 120, [
        _line("hold me now", 10.0, "front"),
        _line("hold me now", 12.0, "line"),        # its echo: beside it
        _line("never let go", 20.0, "front"),
        _line("far away from here", 30.0, "front"),
        _line("hold me now", 80.0, "line"),        # sung again, no front
        _line("never let go", 90.0, "front")])
    found = karafun_check.check(read, _Ref(), vote=False)
    texts = [line["text"] for line in found["lines"]]
    assert texts.count("hold me now") == 2 and len(texts) == 5
    assert found["numbers"]["echoes"] == 1


def test_a_word_split_at_an_accent_is_joined() -> None:
    groups = text_check.correct_words(
        "ta sensu alite".split(), ["ta sensualité"], set())
    assert groups[-1][2] == ["sensualité"] and groups[-1][3] == "joined"


def test_a_small_block_of_lines_at_the_top_counts() -> None:
    sung = [SimpleNamespace(text="two words", box=(10, 300 + (k % 2) * 30,
                                                   300, 320 + (k % 2) * 30))
            for k in range(200)]
    sung += [SimpleNamespace(text="at the top", box=(10, 40, 300, 60))
             for _k in range(3)]
    region = karafun_check.lyric_region(sung)
    assert region[1] <= 40 and region[3] >= 350
    assert not karafun_check.outside((10, 40, 300, 60), region)


def test_web_helpers_draw_from_the_same_line() -> None:
    from pathlib import Path

    source = (Path(karafun_check.__file__).resolve().parents[1] / "private"
              / "relay" / "__init__.py")
    if not source.exists():
        return
    text = source.read_text(encoding="utf-8")
    assert "_seq(item[2])" in text and "PER_HELPER = 10" in text
