"""v1.0.166: a karaoke CD of the same song confirms the words of a KaraFun
video it has at their place (the owner: the CD versions of the KaraFun
songs as a comparison; see tests/test_v10165.py)."""
import json

from modules import karafun_check, video_lyrics


def _line(text, appear):
    words = [video_lyrics.WordTime(w, appear + k * 0.4, appear + k * 0.4
                                   + 0.3) for k, w in
             enumerate(text.split())]
    return video_lyrics.LyricLine(text, appear, appear + 3.0, "front",
                                  words=words, box=(10, 100, 300, 120))


class _Ref:
    lines = ["hold me now", "never let go", "far away from here"]
    versions: dict = {}

    def words(self):
        return " ".join(self.lines).split()


def test_a_cd_of_the_song_confirms_and_settles_a_word() -> None:
    read = video_lyrics.VideoLyrics("v", 60, [
        _line("hold me now", 10.0), _line("never let go", 20.0),
        _line("far away from home", 30.0)])
    words = {"hold", "me", "now", "never", "let", "go", "far", "away",
             "from", "home", "here"}
    plain = karafun_check.check(read, _Ref(), words, vote=False)
    cd = [[["far", True], ["away", True], ["from", True], ["home", True]],
          [["never", True], ["let", False], ["go", True]]]
    seen = karafun_check.check(read, _Ref(), words, vote=False, cd=cd)
    assert seen["numbers"]["differs"] == plain["numbers"]["differs"] - 1
    third = seen["lines"][2]["words"]
    assert all(word.get("cd") for word in third)
    second = seen["lines"][1]["words"]
    assert "cd" not in second[1]                    # not read on the CD


def test_the_cds_are_found_by_song(tmp_path) -> None:
    tools = tmp_path
    videos = tools / "karaokevideo"
    (videos / "karaokecd" / "cdg_text").mkdir(parents=True)
    (tools / "karaokecd_read").mkdir()
    (tools / "karaokecd_read" / "Thompson Twins - Hold Me Now.timing.json"
     ).write_text(json.dumps({"lines": [{"words": [{"text": "Hold"},
                                                   {"text": "me"}]}]}))
    (videos / "karaokecd" / "cdg_text" /
     "Thompson Twins - Hold Me Now [SC Karaoke].json").write_text(
        json.dumps({"song": {"lines": [{"words": [
            {"text": "now", "exact": True, "confirmed": "lyrics"},
            {"text": "x?y"}]}]}}))
    found = karafun_check.cd_index(videos)
    assert len(found) == 1
    lines = next(iter(found.values()))
    assert lines[0] == [["hold", True], ["me", True]]
    assert lines[1][0] == ["now", True] and lines[1][1][1] is False
    assert karafun_check.fingerprint({}, "a", "b") != \
        karafun_check.fingerprint({}, "a", "b", None, lines)
