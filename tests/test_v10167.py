"""v1.0.167: a helper with "no sleep" stays awake through an update (the
owner: they still fell asleep) - a PowerShell script of its own, started
by the helper and by the installer itself (see tests/test_v10166.py)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_script_keeps_awake_until_the_signal() -> None:
    script = (ROOT / "helper" / "keep_awake.ps1").read_text(encoding="utf-8")
    assert "SetThreadExecutionState" in script
    assert "[uint32]2147483649" in script            # 0x80000001
    # v1.0.256: until the new helper gives the signal
    assert "$stop.WaitOne(30000)" in script
    assert b"\r\n" in (ROOT / "helper" / "keep_awake.ps1").read_bytes()


def test_the_helper_copies_and_starts_the_script(tmp_path, monkeypatch):
    from modules import keep_awake

    keep_awake.remember(tmp_path, True)
    started = []
    assert keep_awake.hold_during_update(tmp_path, start=started.append)
    command = started[0]
    assert (tmp_path / keep_awake.RUN_COPY).exists()
    assert command[command.index("-File") + 1] == str(
        tmp_path / keep_awake.RUN_COPY)
    assert command[command.index("-Minutes") + 1] == "240"


def test_the_installer_keeps_awake_itself() -> None:
    text = (ROOT / "helper" / "install_helper.bat").read_text(
        encoding="cp1252")
    lock = text.index('> "%HOME_DIR%\\installing.lock" echo')
    start = text.index("keep_awake_update.ps1")
    assert lock < start
    # v1.0.256: only with the tick, until the signal
    assert "keep_awake_update.ps1" in text
    assert "-Signal KaraokeToolHelperAwake" in text


# ---------------------------------------------------------------------------
# The letters of 24 November: the KaraFun videos read better (A-I)
# ---------------------------------------------------------------------------

import json

import numpy as np


def _wipe_frames(begin=1.0, end=3.0, fps=20, width=200):
    """A white strip of letters coloured pink from left to right."""
    frames = []
    for k in range(int(4.0 * fps)):
        moment = k / fps
        picture = np.zeros((20, width, 3), np.uint8)
        picture[5:15, 10:190] = 255
        share = min(1.0, max(0.0, (moment - begin) / (end - begin)))
        reach = 10 + int(180 * share)
        picture[5:15, 10:reach] = (230, 40, 160)
        frames.append((moment, picture))
    return frames


def test_d_the_colour_gives_the_words_their_time() -> None:
    from modules import video_wipe

    found = video_wipe.curve(_wipe_frames())
    times = video_wipe.word_times(found, ["aaaa", "bbbb", "cccc"])
    assert times is not None
    # a word is reached a little into its letters: 0.05, 0.38, 0.72
    assert all(abs(a - b) <= 0.1 for a, b in zip(times["starts"],
                                                 [1.1, 1.77, 2.43]))
    assert abs(times["end"] - 3.0) < 0.15
    assert video_wipe.close(times["starts"], [1.0, 1.7, 2.3]) == 3


def test_d_a_curve_that_does_not_hold_gives_nothing() -> None:
    from modules import video_wipe

    # already sung at the start, or never at the end
    assert video_wipe.word_times([(0, 0.5), (1, 1.0)], ["a", "b"]) is None
    assert video_wipe.word_times([(0, 0.0), (1, 0.5)], ["a", "b"]) is None
    assert video_wipe.curve(_wipe_frames()[:3]) is None
    still = [(k / 20, np.zeros((20, 50, 3), np.uint8)) for k in range(20)]
    assert video_wipe.curve(still) is None


def test_c_a_line_cut_in_its_letters_teaches_them(tmp_path) -> None:
    from modules import video_glyphs

    band = np.zeros((20, 60, 3), np.uint8)
    for x0 in (2, 14, 26):
        band[4:16, x0:x0 + 8] = 255
    band[1:4, 14:22] = 255         # v1.0.203: one taller, as on a line
    assert video_glyphs.segments(band) == [(2, 10), (14, 22), (26, 34)]
    assert video_glyphs.samples(band, "ab") is None
    cut = video_glyphs.samples(band, "abc")
    # v1.0.200: [font, letter, bits]
    assert [letter for _font, letter, *_rest in cut] == ["a", "b", "c"]
    assert video_glyphs.learn(tmp_path, cut) == 3
    table = video_glyphs.load(tmp_path)
    assert table[cut[0][0]]["a"]["n"] == 1
    assert video_glyphs.read(table, band) is None     # too few yet


def test_e_the_first_look_is_while_the_line_is_white() -> None:
    from modules import video_parseq_check as k6

    line = {"appear": 10.0, "vanish": 16.0,
            "words": [{"text": "hold", "start": 12.0, "end": 12.5},
                      {"text": "me", "start": 12.6, "end": 13.0},
                      {"text": "now", "start": 13.1, "end": 14.0}]}
    item = k6.moments([line], wipe=1)[0]
    assert item["at"][0] == 11.0                 # halfway to the first word
    assert item["at"][0] < 12.0
    assert item["sung"] == 14.3
    assert item["wipe"] == [11.5, 14.3]
    quick = dict(line, appear=11.9)
    assert k6.white_moment(quick) == 11.95
    timed = dict(line, timing="line")
    assert "wipe" in k6.moments([timed], wipe="line")[0]
    assert "wipe" not in k6.moments([line], wipe="line")[0]


def test_e_the_readings_vote_per_word() -> None:
    from modules import video_parseq_check as k6

    words = ["hold", "me", "now"]
    got = {"parseq": ["hold me how"], "parseq_2x": ["hold me now"],
           "parseq_sung": ["hold me now"], "rapid3": ["hold ne now"]}
    first, agree = k6.choices(words, got, "parseq")
    assert first == words and agree == [3, 3, 2]
    second, agree = k6.choices(words, got, "rapid3")
    assert second == ["hold", "ne", "now"] and agree == [1, 0, 1]


def test_e_d_the_readers_file_holds_two_readings_and_the_colour(
        tmp_path, monkeypatch) -> None:
    from modules import karafun_check, video_parseq_check as k6

    monkeypatch.setattr(karafun_check, "readers_dir",
                        lambda queue: tmp_path / "readers")
    lines = [{"appear": 10.0, "timing": "line",
              "words": [{"text": "hold"}, {"text": "me"}, {"text": "now"}]}]
    read = {"0": {"parseq": ["hold me now"], "rapid3": ["hold ne how"],
                  "parseq_2x": ["hold me how"],
                  "wipe": {"starts": [10.5, 11.0, 11.4], "end": 12.0}}}
    k6.keep_readers(None, "video.mp4", lines, read)
    # v1.0.220: in the register
    kept = karafun_check.kept_readers(None, "video.mp4")
    assert kept["10.0"] == ["hold", "me"]       # "now" read once only
    assert kept[k6.WIPE]["10.0"]["starts"] == [10.5, 11.0, 11.4]


def test_d_k1_times_a_line_by_its_colour() -> None:
    from modules import karafun_check, video_lyrics

    def line(text, appear, kind):
        words = [video_lyrics.WordTime(w, appear + k * 0.4,
                                       appear + k * 0.4 + 0.3)
                 for k, w in enumerate(text.split())] \
            if kind == "front" else []
        return video_lyrics.LyricLine(text, appear, appear + 3.0, kind,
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
        line("far away from here", 30.0, "line"),
        line("come back to me", 40.0, "front")])
    wipe = {"30.0": {"starts": [30.4, 30.9, 31.3, 31.8], "end": 32.5}}
    found = karafun_check.check(read, Ref(), vote=False,
                                readers={"wipe": wipe})
    third = found["lines"][2]
    assert "timing" not in third
    assert [w["start"] for w in third["words"]] == [30.4, 30.9, 31.3, 31.8]
    assert all(w["timing"] == "wipe" and not w.get("estimated")
               for w in third["words"])
    assert third["words"][-1]["end"] == 32.5
    assert found["numbers"]["wipe_timed"] == 1
    assert found["numbers"]["line_timed"] == 0


def test_f_stretches_without_a_line_and_what_was_missed() -> None:
    from modules import video_parseq_check as k6

    lines = [{"appear": 10.0, "vanish": 14.0, "words": [{"text": "a b"}]},
             {"appear": 25.0, "vanish": 28.0,
              "words": [{"text": "hold"}, {"text": "me"}]}]
    assert k6.gaps(lines) == [[14.5, 24.5]]
    extra = [{"at": 18.0, "text": "hold me"},
             {"at": 20.0, "text": "a new line here"}]
    assert k6.missed(lines, extra) == [{"at": 20.0,
                                        "text": "a new line here"}]


def test_i_the_review_per_video_fewest_first() -> None:
    from modules import karafun_check

    review = [["b.mp4", "-", "12.00", "x", "y", "differs"],
              ["b.mp4", 3, "15.00", "x", "x", "unconfirmed"],
              ["a.mp4", 1, "30.00", "x", "x", "unconfirmed"],
              ["a.mp4", "-", "", "", "", "lines_missing:2"],
              ["c.mp4", "-", "", "", "", "no_lyrics"]]
    rows = karafun_check.per_video(review)
    assert [r["video"] for r in rows] == ["a.mp4", "b.mp4", "c.mp4"]
    assert rows[0]["open"] == 1 and rows[0]["other"] == "lines_missing:2"
    assert rows[1]["differs"] == 1 and rows[1]["first"] == "12.0"


def test_a_the_golden_set_is_a_yardstick(tmp_path) -> None:
    from modules import golden_measure

    (tmp_path / "kijken").mkdir()
    (tmp_path / "regels").mkdir()
    (tmp_path / "regels" / "01.json").write_text(json.dumps({
        "n": 1, "soort": "cd", "name": "Song", "lines": [
            {"t": 10.0, "text": "hold me nou"},
            {"t": 20.0, "text": "never let go"},
            {"t": 30.0, "text": "not answered"}]}), encoding="utf-8")
    (tmp_path / "kijken" / "gouden_01.json").write_text(json.dumps({"1": {
        "name": "Song", "soort": "cd", "lines": {
            "0": {"ok": False, "old": "hold me nou", "text": "Hold me now"},
            "1": {"ok": True, "old": "never let go", "text": "x"}}}}),
        encoding="utf-8")
    wanted = golden_measure.yardstick(tmp_path)
    assert [line["text"] for line in wanted["1"]["lines"]] == [
        "Hold me now", "never let go"]
    row = golden_measure.measure(wanted["1"]["lines"], [
        (10.2, "hold me now"), (21.0, "never let it go")])
    assert row == {"lines": 2, "lines_right": 1, "words": 6,
                   "words_right": 6, "not_found": 0}
    assert golden_measure.measure(wanted["1"]["lines"], [])["not_found"] == 2


def test_a_g_the_new_tests_run_in_their_own_process() -> None:
    from modules import experiments, test_child

    assert {"K.8", "K.9"} <= set(test_child.CODES)
    assert "K.8" in [action.code for action in experiments.actions()]


def test_g_the_subtitles_of_youtube_are_read() -> None:
    import importlib

    kd = importlib.import_module("private.karafun_download")
    said = ("[info] Available automatic captions for x:\n"
            "Language Name Formats\nen English vtt\n"
            "[info] Available subtitles for x:\n"
            "Language Name Formats\nnl Dutch vtt\nen English vtt\n")
    assert kd.parse_subs(said) == {"manual": ["nl", "en"], "auto": True}
    assert kd.parse_subs("[info] x has no subtitles") == {"manual": [],
                                                          "auto": False}
    assert kd.sample_ids([f"{k:03d}" for k in range(100)], 4) == [
        "000", "025", "050", "075"]


def test_d_a_moving_background_is_no_colour_running() -> None:
    from modules import video_wipe

    frames = []
    rng = np.random.default_rng(1)
    for k in range(40):
        picture = rng.integers(0, 120, (20, 100, 3), dtype=np.uint8)
        frames.append((k / 20, picture))
    assert video_wipe.curve(frames) is None


def test_b_e_d_f_a_round_reads_strip_sung_colour_and_gaps(monkeypatch):
    import contextlib

    from modules import local_copy, video_lyrics
    from modules import video_parseq_check as k6

    class Rapid:
        def __call__(self, picture):
            return [video_lyrics.Reading("hold me now", (10, 5, 90, 15), 0.9)]

    class Parseq:
        def refine(self, picture, lines):
            return list(lines)

    monkeypatch.setattr(video_lyrics, "make_ocr", lambda name: Rapid()
                        if name == k6.SECOND else Parseq())
    monkeypatch.setattr(video_lyrics, "video_info",
                        lambda path: (60.0, 1280, 720))
    asked = []

    def frames(path, start, length, fps, size, crop=None):
        asked.append((round(start, 2), fps, size[0], crop is not None))
        if fps == 20:
            return _wipe_frames(begin=0.5, end=2.5)
        return [(start, np.full((20, 100, 3), 255, np.uint8))]

    monkeypatch.setattr(video_lyrics, "read_frames", frames)
    monkeypatch.setattr(local_copy, "fetched", lambda *a, **k:
                        contextlib.nullcontext(("video.mp4",)))
    job = {"id": "x", "payload": {"video": "v.mp4", "gaps": [[20.0, 22.0]],
                                  "moments": [{"n": 0, "words": ["hold", "me",
                                                                 "now"],
                                               "at": [11.0], "sung": 14.3,
                                               "wipe": [11.5, 14.3]}]}}
    import types

    result = k6.run_round(job, types.SimpleNamespace(root="."), None)
    got = result["read"]["0"]
    assert got["rapid3_2x"] == ["hold me now"]
    assert got["parseq_sung"] == ["hold me now"]
    assert got["wipe"] is not None
    assert (11.0, 10, 1280, True) in asked          # the strip at 2x
    assert (14.3, 10, 1280, True) in asked          # once sung
    assert (20.0, 1, 640, False) in asked           # the stretch
    assert result["extra"] == [{"at": 20.0, "text": "hold me now"}]
