"""v1.0.165: K.6 over the videos K.1 has not at 100 % too - what PARSeq or
rapid read as it stands decides a word other than the lyrics; K.7 fetches
originals (see tests/test_v10164.py)."""
import json

import pytest

from modules import video_check, video_lyrics, video_parseq_check as k6
from modules import work_queue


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


def test_the_readers_decide_a_word_other_than_the_lyrics() -> None:
    read = video_lyrics.VideoLyrics("v", 60, [
        _line("hold me now", 10.0), _line("never let it go", 20.0),
        _line("far away from home", 30.0)])
    words = {"hold", "me", "now", "never", "let", "it", "go", "far", "away",
             "from", "home", "here"}
    plain = video_check.check(read, _Ref(), words, vote=False)
    assert plain["numbers"]["differs"] >= 1
    seen = video_check.check(read, _Ref(), words, vote=False,
                               readers={"30.0": ["home"]})
    assert seen["numbers"]["differs"] == plain["numbers"]["differs"] - 1
    assert video_check.fingerprint({}, "a", "b") != \
        video_check.fingerprint({}, "a", "b", {"30.0": ["there"]})


def test_k6_keeps_what_the_readers_read(tmp_path) -> None:
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    lines = [{"appear": 30.0, "words": [{"text": "far"}, {"text": "away"},
                                        {"text": "there"}]}]
    k6.keep_readers(queue, "karafun/x.mp4", lines, {"0": {
        k6.FIRST: ["far away there"], k6.SECOND: ["far awey there"]}})
    found = video_check.kept_readers(queue, "karafun/x.mp4")
    assert found == {"30.0": ["away", "far", "there"]}


def test_k6_takes_only_lines_with_a_word_other_than_the_lyrics(tmp_path):
    videos = tmp_path / "karaokevideo"
    (videos / "karafun").mkdir(parents=True)
    (videos / "karafun" / "x.mp4").write_bytes(b"v")
    (videos / "karafun" / "y.mp4").write_bytes(b"v")
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    for name, complete, differs in (("x", "", True), ("y", "yes", True)):
        path = video_check._kept_path(queue, f"karafun/{name}.mp4")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"numbers": {"complete": complete},
                                    "lines": [
            {"appear": 1.0, "words": [{"text": "a"}]},
            {"appear": 5.0, "words": [{"text": "b", "differs": "c"}
                                      if differs else {"text": "b"}]}]}))
    rest = k6.rest_videos(queue, videos)
    assert list(rest) == ["karafun/x.mp4"]
    assert rest["karafun/x.mp4"]["wanted"] == {1}


def test_k7_chooses_the_original_and_reads_its_list(tmp_path) -> None:
    kd = pytest.importorskip("private.karafun_download.wanted_songs")
    videos = [
        {"id": "a", "title": "Hold Me Now (Karaoke Version)", "channel": "X"},
        {"id": "b", "title": "Thompson Twins - Hold Me Now (Live)",
         "channel": "Y"},
        {"id": "c", "title": "Hold Me Now", "channel": "Thompson Twins - Topic"},
        {"id": "d", "title": "Hold Me Now (Official Video)",
         "channel": "ThompsonTwinsVEVO"}]
    assert kd.choose_original(videos, "Thompson Twins", "Hold Me Now")["id"] \
        == "c"
    (tmp_path / kd.WANTED).write_text(
        "# a list\nThompson Twins - Hold Me Now\nnothing here\n"
        "Band - Song | abc\n",
        encoding="utf-8")
    assert kd.wanted(tmp_path) == [("Thompson Twins", "Hold Me Now", ""),
                                   ("Band", "Song", "abc")]
    made = []

    def run(command, timeout=0):
        made.append(command)
        (tmp_path / "out" / "Song.mp3").parent.mkdir(exist_ok=True)
        (tmp_path / "out" / "Song.mp3").write_bytes(b"a")

    found = kd.fetch_audio("yt-dlp", "c", tmp_path / "out", "Song",
                           tmp_path / "archive.txt", run=run)
    assert found == (tmp_path / "out" / "Song.mp3", False, 0)
    assert "--download-archive" in made[0] and \
        str(tmp_path / "archive.txt") in made[0]
