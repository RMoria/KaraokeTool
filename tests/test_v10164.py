"""v1.0.164: the KaraFun videos first (the owner) - a line without colour
gets the timing of the line, the rule of the room for lines of the lyrics
a video leaves out applies always, K.6 does not fall over an answer of
another form; and a disc's word one of the readers of C.10 read as the
disc has it is read (see tests/test_v10163.py)."""
import csv
import json

from modules import karafun_check, video_lyrics


def _line(text, appear, kind):
    words = [video_lyrics.WordTime(w, appear + k * 0.4, appear + k * 0.4
                                   + 0.3) for k, w in
             enumerate(text.split())] if kind == "front" else []
    return video_lyrics.LyricLine(text, appear, appear + 3.0, kind,
                                  words=words, box=(10, 100, 300, 120))


class _Ref:
    lines = ["hold me now", "never let go", "far away from here",
             "come back to me"]
    versions: dict = {}

    def words(self):
        return " ".join(self.lines).split()


def test_a_line_without_colour_is_timed_by_the_line() -> None:
    read = video_lyrics.VideoLyrics("v", 120, [
        _line("hold me now", 10.0, "front"),
        _line("never let go", 20.0, "front"),
        _line("far away from here", 30.0, "line"),
        _line("come back to me", 40.0, "front")])
    found = karafun_check.check(read, _Ref(), vote=False)
    third = found["lines"][2]
    assert third["timing"] == "line"
    assert all(w["timing"] == "line" and w["estimated"] and "start" in w
               for w in third["words"])
    assert found["numbers"]["line_timed"] == 1
    assert found["numbers"]["timed"] == found["numbers"]["words"]
    assert not [row for row in found["review"] if row[-1] == "no_front"]
    assert karafun_check.FINISH_VERSION == "9"      # v1.0.199


def test_the_room_rule_counts_also_with_words_open() -> None:
    import inspect

    source = inspect.getsource(karafun_check.check)
    assert "if not covered_enough and reference_lines and words_total:" \
        in source


def test_k6_takes_an_answer_of_another_form_as_failed() -> None:
    import inspect

    from modules import video_parseq_check

    assert 'not isinstance(result.get("read"), dict)' in \
        inspect.getsource(video_parseq_check.run)


def test_a_word_the_readers_read_as_the_disc_is_read(tmp_path) -> None:
    from modules import cdg_done, cdg_glyphs, cdg_survey, open_words

    main = tmp_path / "karaokevideo" / "karaokecd"
    main.mkdir(parents=True)
    read = cdg_done.read_folder(main)
    read.mkdir(parents=True)
    line = {"start": 1.0, "words": [
        {"text": "wonder", "exact": True, "x0": 0, "x1": 50,
         "differs": "wander"},
        {"text": "fo", "exact": True, "x0": 60, "x1": 80,
         "differs": "for"}]}
    song = {"lines": [line]}
    with (read / "parseq_c10.csv").open("w", encoding="utf-8-sig",
                                        newline="") as handle:
        writer = csv.writer(handle, delimiter=";")
        writer.writerow(["file"])
        writer.writerow(["a.cdg"])
    (read / "parseq_c10_doubts.json").write_text(json.dumps({"a.cdg": [
        {"id": open_words.cd_word_id(line, line["words"][1])}]}))
    assert cdg_survey.readers_confirm(main, "a.cdg", song) == 1
    assert cdg_glyphs.is_read(line["words"][0])
    assert "differs" not in line["words"][0]
    assert not cdg_glyphs.is_read(line["words"][1])     # a doubt of C.10
    assert cdg_survey.readers_confirm(main, "b.cdg", song) == 0
