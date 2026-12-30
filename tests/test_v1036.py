"""v1.0.36: the video reader learns - settings, measured lines kept and
judged again, a truth for every video it can get one for, rounds of
trying through the queue, and messier JamendoLyrics videos."""
from __future__ import annotations

import json
import random
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from modules import video_experiment as vx
from modules import video_learning as vlearn
from modules import video_lyrics as vl
from modules import work_queue as wq

ROOT = Path(__file__).resolve().parents[1]
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None,
                                  reason="ffmpeg is not installed here")


def _front(text: str, start: float, frames: int = 60,
           width: int = 100) -> vl.Track:
    """A measured line with a colour front running from left to right."""
    shares = np.zeros((frames, width), np.uint8)
    letters = np.zeros(width, np.int16)
    words = text.split()
    span = 80 // max(1, len(words))
    for number in range(len(words)):
        left = 10 + number * span
        letters[left:left + span - 3] = 5       # a gap between the words
    for column in range(10, 90):
        shares[10 + (column - 10) // 2, column] = 220
    return vl.Track(text, (0, 0, width, 30),
                    start + np.arange(frames) / vl.TRACK_FPS,
                    np.ones(frames, np.float32), shares, letters, 20, 3, 0.9)


def _old_arrival(found, jump=vl.JUMP_PRICE, late=vl.LATE_REWARD):
    """The arrival of v1.0.30, one picture at a time."""
    count, width = found.shape
    columns = np.full(width, np.nan)
    if not found.any():
        return columns
    frames = np.arange(count, dtype=float)
    best = np.zeros(count)
    choice = np.full((width, count), -1, dtype=np.int32)
    for column in range(width):
        pictures = np.nonzero(found[:, column])[0]
        if pictures.size == 0:
            continue
        carried = best + jump * frames
        prefix = np.maximum.accumulate(carried)
        origin = np.zeros(count, dtype=np.int32)
        at = 0
        for number in range(count):
            if carried[number] >= carried[at]:
                at = number
            origin[number] = at
        updated = best.copy()
        for number in pictures:
            score = 1.0 + prefix[number] - jump * number + late * number
            if score > updated[number]:
                updated[number] = score
                choice[column, number] = origin[number]
        best = updated
    end = int(np.argmax(best))
    column = width - 1
    while column >= 0 and end >= 0:
        if choice[column, end] >= 0 and found[end, column]:
            columns[column] = end
            end = int(choice[column, end])
        column -= 1
    return columns


# -- the reader's settings and the measured lines ---------------------------------------

def test_the_settings_go_to_plain_data_and_back() -> None:
    settings = vl.ReaderSettings(event_share=0.2, median_columns=11,
                                 ignore=("karafun",))
    again = vl.ReaderSettings.from_dict(dict(settings.as_dict(),
                                             unknown=1))
    assert again == settings
    assert vl.ReaderSettings.from_dict(None) == vl.DEFAULT


def test_the_faster_arrival_finds_what_the_old_one_found() -> None:
    rng = np.random.default_rng(7)
    for _trial in range(200):
        found = rng.random((rng.integers(3, 50), rng.integers(5, 90))) < \
            rng.uniform(0.01, 0.3)
        old = np.nan_to_num(_old_arrival(found), nan=-1)
        new = np.nan_to_num(vl.arrival_from(found), nan=-1)
        assert np.array_equal(old, new)


def test_a_measured_line_is_judged_into_word_times() -> None:
    line = vl.judge(_front("one two three four", 10.0))
    assert line is not None and line.kind == "front"
    starts = [word.start for word in line.words]
    assert starts == sorted(starts) and len(starts) == 4
    assert 10.0 < starts[0] < starts[-1] < 16.0


def test_the_settings_change_the_word_times() -> None:
    track = _front("one two three four", 10.0)
    early = vl.judge(track, vl.ReaderSettings(word_start=0.0))
    late = vl.judge(track, vl.ReaderSettings(word_start=0.4))
    assert late.words[1].start > early.words[1].start


def test_measured_lines_are_kept_and_read_back(tmp_path: Path) -> None:
    tracks = [_front("one two", 1.0), _front("three four", 8.0)]
    vl.save_tracks(tmp_path / "v.npz", tracks, 30.0)
    back, duration = vl.load_tracks(tmp_path / "v.npz")
    assert duration == 30.0 and [tr.text for tr in back] == ["one two",
                                                             "three four"]
    assert np.array_equal(back[0].shares, tracks[0].shares)
    assert vl.load_tracks(tmp_path / "missing.npz") is None


def test_a_measured_video_is_not_read_again(tmp_path: Path) -> None:
    vl.save_tracks(tmp_path / "v.npz", [_front("one two", 1.0)], 30.0)
    # the video itself is not even there: only the measured lines are used
    found = vl.read_video(tmp_path / "gone.mp4", lambda image: 1 / 0,
                          tracks=tmp_path / "v.npz")
    assert [line.text for line in found.lines] == ["one two"]


def test_learned_texts_are_used() -> None:
    # v1.0.130: only the texts that are no lyrics (no corrections of words)
    settings = vl.ReaderSettings(ignore=("wwwkarafuncom",))
    video = vl.judge_tracks([_front("www.karafun.com", 1.0),
                             _front("0ne two", 9.0)], 30.0, "", settings)
    assert [line.text for line in video.lines] == ["0ne two"]


# -- held against the truth ----------------------------------------------------------------

def _truth_from(track: vl.Track) -> dict:
    line = vl.judge(track)
    return {"text": line.text, "syllables": [
        {"text": word.text, "start": word.start, "end": word.end}
        for word in line.words]}


def test_words_read_on_time_score_full_and_noise_costs() -> None:
    track = _front("one two three", 5.0)
    truth = [_truth_from(track)]
    read = vl.judge_tracks([track], 20.0).as_dict()
    assert vlearn.compare_words(read, truth)["score"] == 1.0
    noisy = vl.judge_tracks([track, _front("www example com", 12.0)],
                            20.0).as_dict()
    found = vlearn.compare_words(noisy, truth, collect=True)
    assert found["score"] == pytest.approx(1.0 - vlearn.NOISE_PRICE / 2)
    assert found["noise"] == ["www example com"]


def test_lines_are_held_against_true_line_starts() -> None:
    read = {"lines": [{"appear": 1.1, "words": []},
                      {"appear": 0, "words": [{"start": 5.0}]},
                      {"appear": 30.0, "words": []}]}
    found = vlearn.compare_lines(read, [1.0, 5.2, 9.0])
    assert found["lines_found"] == 2 and found["on_time"] == 1.0
    assert 0 < found["score"] < 1.0


def test_the_kind_of_a_video_is_told_from_its_lines() -> None:
    from dataclasses import replace

    one = [_front("one two", 0.0), _front("three four", 10.0)]
    assert vlearn.style_of(one) == "1-large"
    two = [replace(one[0], box=(0, 100, 100, 130)),
           replace(one[1], box=(0, 160, 100, 190))]
    assert vlearn.style_of(two) == "2-large"
    assert vlearn.style_of([]) == "none"


# -- where the song sits in a video ---------------------------------------------------------

def _clicks(path: Path, moments: list[float], seconds: float) -> None:
    import soundfile

    rate = 8000
    data = np.zeros(int(seconds * rate), np.float32)
    for moment in moments:
        at = int(moment * rate)
        data[at:at + 200] = 0.8
    soundfile.write(str(path), data, rate)


@needs_ffmpeg
def test_the_song_is_found_in_a_video_that_starts_later(tmp_path) -> None:
    rng = random.Random(3)
    moments = sorted(rng.uniform(1, 118) for _n in range(220))
    _clicks(tmp_path / "original.wav", moments, 120)
    _clicks(tmp_path / "video.wav", [m * 1.02 + 6.5 for m in moments], 135)
    found = vlearn.time_map(tmp_path / "original.wav", tmp_path / "video.wav")
    assert found["ok"]
    assert found["a"] == pytest.approx(1.02, abs=0.005)
    assert found["b"] == pytest.approx(6.5, abs=0.1)


def test_the_truths_of_both_kinds_of_video() -> None:
    hand = [{"text": "a b", "syllables": [{"text": "a", "start": 1.0,
                                           "end": 1.5},
                                          {"text": " b", "start": 2.0,
                                           "end": 2.5}]}]
    jam = vlearn.jamendo_truth(None, "x", hand, 7.0)
    assert jam["lines"][0]["syllables"][1]["start"] == 9.0
    own = vlearn.project_truth(hand, {"ok": True, "a": 1.0, "b": 3.0})
    assert own == {"kind": "lines", "source": "project", "starts": [4.0],
                   "map": {"ok": True, "a": 1.0, "b": 3.0}}
    assert vlearn.project_truth(hand, {"ok": False, "why": "drift"})[
        "skip"] == "drift"


# -- learning -----------------------------------------------------------------------------------

def test_the_candidates_stay_within_bounds_and_start_from_now() -> None:
    tried = vlearn.candidates({"event_share": 0.25}, random.Random(1))
    assert len(tried) == vlearn.CANDIDATES
    assert tried[0]["event_share"] == 0.25
    for candidate in tried:
        for name, (low, high, kind) in vlearn.TUNABLE.items():
            assert low <= candidate[name] <= high
            assert isinstance(candidate[name], kind)
        assert candidate["median_columns"] % 2 == 1


def _names(count: int) -> tuple[list[str], list[str], list[str]]:
    names = [f"video{n}" for n in range(count)]
    train = [n for n in names if vlearn._half(n) == "train"]
    test = [n for n in names if vlearn._half(n) == "test"]
    return names, train, test


def test_a_setting_is_taken_only_when_it_holds_on_unseen_videos() -> None:
    names, train, test = _names(12)
    tried = {"0": {"event_share": 0.3}, "1": {"event_share": 0.2}}
    better = {"0": {n: 0.5 for n in names}, "1": {n: 0.7 for n in names}}
    state = {"global": {}, "styles": {}}
    summary = vlearn.choose(better, names, {}, state, tried)
    assert summary["adopted"] and state["global"] == {"event_share": 0.2}
    overfit = {"0": {n: 0.5 for n in names},
               "1": {n: 0.9 if n in train else 0.3 for n in names}}
    state = {"global": {}, "styles": {}}
    assert not vlearn.choose(overfit, names, {}, state, tried)["adopted"]
    assert state["global"] == {}


def test_a_kind_of_video_gets_its_own_settings() -> None:
    names, _train, _test = _names(16)
    styles = {n: ("a" if i % 2 else "b") for i, n in enumerate(names)}
    tried = {"0": {"x": 0}, "1": {"x": 1}}
    scores = {"0": {n: 0.5 for n in names},
              "1": {n: 0.8 if styles[n] == "a" else 0.2 for n in names}}
    state = {"global": {}, "styles": {}}
    summary = vlearn.choose(scores, names, styles, state, tried)
    assert not summary["adopted"], "worse for all videos together"
    assert state["styles"] == {"a": {"x": 1}}


def test_texts_seen_twice_are_remembered() -> None:
    state = {"corrections": [], "ignore": []}
    learned = vlearn.learn_words([
        {"pairs": [("0ne", "one")], "noise": ["www.karafun.com"],
         "words": ["one"]},
        {"pairs": [("0ne", "one"), ("two", "too")], "noise":
            ["www.karafun.com", "once"], "words": ["two"]}], state)
    assert "corrections" not in state                  # v1.0.130
    assert state["ignore"] == ["wwwkarafuncom"]
    assert learned == {"ignore": 1}


def _setup_learning(tmp_path: Path):
    queue = wq.Queue(tmp_path / "helper" / "kt_work").ensure()
    names = []
    for number in range(4):
        name = f"song{number}__abc.mp4"
        tracks = [_front("one two three", 5.0 + number),
                  _front("four five six", 15.0 + number)]
        vl.save_tracks(vlearn.tracks_file(queue, name), tracks, 40.0)
        vlearn.write_truth(queue, name, {"kind": "words", "source": "jamendo",
                                         "lines": [_truth_from(tr)
                                                   for tr in tracks]})
        names.append(name)
    return queue, names


def test_a_round_of_trying_scores_every_candidate_on_every_video(tmp_path):
    queue, names = _setup_learning(tmp_path)
    job = {"id": "j", "payload": {
        "candidates": {"0": {}, "1": {"word_start": 0.4}},
        "videos": names}}
    answer = vlearn.run_round(job, queue, lambda: False)
    assert set(answer["scores"]) == {"0", "1"}
    assert all(answer["scores"]["0"][n] == 1.0 for n in names)
    assert all(answer["scores"]["1"][n] <= 1.0 for n in names)


def test_the_experiment_learns_and_keeps_what_it_learned(tmp_path,
                                                         monkeypatch):
    from modules import separation_trial
    from tests.test_v0149 import _project

    context = _project(tmp_path / "Tools" / "KaraokeTool", "One")
    queue = wq.queue_for(context).ensure()
    videos = vx.data_dir(queue) / "videos"
    videos.mkdir(parents=True)
    for number in range(4):
        name = f"song{number}__abc.mp4"
        (videos / name).write_bytes(b"x")
        tracks = [_front("one two three", 5.0 + number),
                  _front("four five six", 15.0 + number)]
        vl.save_tracks(vlearn.tracks_file(queue, name), tracks, 40.0)
        (videos / (name + ".truth.json")).write_text(json.dumps(
            {"kind": "words", "source": "jamendo",
             "lines": [_truth_from(tr) for tr in tracks]}))
    monkeypatch.setattr(separation_trial, "local_capabilities",
                        lambda: {"ffmpeg", "processor", "ocr"})

    def local_run_jobs(q, jobs, version, handlers, on_answer, cancelled,
                       **kw):
        for job in jobs:
            result = handlers[job["kind"]](job, q, lambda: False)
            on_answer({"job": job, "result": result, "worker": "here"})

    monkeypatch.setattr(wq, "run_jobs", local_run_jobs)
    text = vlearn.run(context, lambda *a: None, lambda: False)
    state = vlearn.load_state(queue)
    assert len(state["history"]) == vlearn.ROUNDS
    assert "4" in text and vlearn.CODE not in ("",)
    # learning goes on from where it was the next time
    vlearn.run(context, lambda *a: None, lambda: False)
    assert len(vlearn.load_state(queue)["history"]) == 2 * vlearn.ROUNDS


def test_the_reader_uses_what_was_learned(tmp_path) -> None:
    queue = wq.Queue(tmp_path / "helper" / "kt_work").ensure()
    vlearn.save_state(queue, {"global": {"word_start": 0.3}, "styles": {},
                              "ignore": ["abc"], "corrections": [],
                              "history": []})
    settings = vlearn.settings_for(queue)
    assert settings.word_start == 0.3 and settings.ignore == ("abc",)


def test_a_round_judges_a_measured_video_without_fetching_it(tmp_path,
                                                             monkeypatch):
    from modules import local_copy, video_trial

    queue = wq.Queue(tmp_path / "helper" / "kt_work").ensure()
    vl.save_tracks(vlearn.tracks_file(queue, "x.mp4"),
                   [_front("one two", 1.0)], 30.0)
    monkeypatch.setattr(local_copy, "fetched",
                        lambda *a, **k: pytest.fail("fetched"))
    answer = video_trial.run_round(
        {"id": "j", "payload": {"video": "../nowhere.mp4", "name": "x.mp4"}},
        queue, lambda: False)
    assert answer["read"]["lines"][0]["text"] == "one two"
    assert answer["style"]


# -- messier JamendoLyrics videos -------------------------------------------------------------

def test_the_looks_have_intros_and_moving_backgrounds() -> None:
    fonts = [Path("A.ttf")]
    looks = [vx.style_for(f"song{n}", fonts) for n in range(60)]
    assert {look["intro"] for look in looks} == {True, False}
    assert {look["moving"] for look in looks} == set(vx.MOVING)
    assert all(vx.readable(look) for look in looks)


def test_an_intro_moves_the_song() -> None:
    lines = vx.timed_lines([{"text": "a", "syllables": [
        {"text": "a", "start": 2.0, "end": 2.5}]}])
    assert vx.intro_shift(lines) == pytest.approx(8.0)
    late = vx.timed_lines([{"text": "a", "syllables": [
        {"text": "a", "start": 30.0, "end": 30.5}]}])
    assert vx.intro_shift(late) == 0.0


@needs_ffmpeg
def test_a_messy_video_is_made_with_its_truth(tmp_path: Path) -> None:
    queue = wq.Queue(tmp_path / "helper" / "kt_work").ensure()
    song = tmp_path / "helper" / "kt_data" / "song"
    song.mkdir(parents=True)
    hand = [{"text": "one two", "syllables": [
        {"text": "one", "start": 1.0, "end": 1.5},
        {"text": " two", "start": 1.6, "end": 2.0}]}]
    (song / "hand.json").write_text(json.dumps(hand), encoding="utf-8")
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=4",
                    str(song / "original.mp3")], check=True)
    style = dict(vx.style_for("x"), width=320, height=180, intro=True,
                 moving="noise")
    job = {"id": "r", "payload": {"song": "../kt_data/song",
                                  "video": "../kt_data/out/x.mp4",
                                  "style": style, "title": "x"}}
    answer = vx.render_round(job, queue, lambda: False)
    made = tmp_path / "helper" / "kt_data" / "out" / "x.mp4"
    assert made.stat().st_size > 0 and answer["shift"] > 0
    truth = json.loads((made.parent / "x.mp4.truth.json").read_text())
    assert truth["lines"][0]["syllables"][0]["start"] == pytest.approx(
        1.0 + answer["shift"])


def test_the_experiments_and_their_rounds_are_known() -> None:
    from modules import experiments, queue_jobs

    codes = [a.code for a in experiments.actions()]
    assert codes[:5] == ["E.1", "E.2", "E.3", "E.6", "E.7"]
    # v1.0.50: E.4 when the private parts are there
    # v1.0.66: C.1 (karaoke CDs as the truth) beside them
    # v1.0.75: and C.5 (one disc per font)
    # v1.0.77: and C.6 (five discs per font)
    # v1.0.79: K.1 (the KaraFun videos), and K.2 among the private ones
    # v1.0.83: C.4 is a button on the video tab, no longer a test here
    # v1.0.84: C.7 (the song tags) after K.1
    # v1.0.91: C.8 (listening against the discs with vocals) after C.7
    # v1.0.92: E.8 (the voice as original minus karaoke) after E.7
    # v1.0.96: E.9 (other singing aligners) after E.8
    # v1.0.99: E.10 after E.9
    # v1.0.107: E.11 and E.12 after E.10
    # v1.0.130: E.12 and C.2 went; K.5 (the finished videos checked
    # again) after C.9
    # v1.0.134: E.11 went (its way is in the video reader)
    assert codes[5:8] == ["E.8", "E.9", "E.10"]
    codes = codes[:7] + codes[8:]
    # v1.0.125: C.9 (the finished discs checked again) after C.8
    # v1.0.148: E.13 (the text readers together) after K.5
    # v1.0.149: E.14 and E.15 after E.13; v1.0.152: C.10 after C.9;
    # v1.0.153: K.6 after K.5; v1.0.167: K.8 (the golden yardstick)
    # after K.6; v1.0.168: K.10 (the colour reader) after K.8;
    # v1.0.169: C.11 (the CD collection) after C.6; v1.0.182: C.12 (the
    # CDs at 100 % read again) after C.11; v1.0.196: C.13 (the fixed
    # yardstick of CDs) after C.12; v1.0.199: K.13 (of KaraFun) after K.8
    # v1.0.206: C.14 (the capitals) after C.13
    # v1.0.215: E.17 (a script on a helper) after E.15; v1.0.230: E.18
    # v1.0.271: K.1, K.5, K.13 and K.10 among the private ones
    # v1.0.284: C.20 (songs without text on the screen) before E.24
    # v1.0.293: C.21 (carnival lyrics by what was heard) before C.20
    # v1.0.295: E.25-E.28 (the trials of the update check) after E.23
    # v1.0.310: E.31 (the newer Qwen models) after E.29
    assert codes[7:56] == ["C.1", "C.3", "C.5", "C.6", "C.11", "C.12",
                           "C.13", "C.14", "C.7", "C.8", "C.9",
                           "C.10", "K.6", "K.8",
                           "E.13", "E.14", "E.15", "E.17", "E.18", "C.15",
                           "E.19", "E.20", "C.16", "E.21",
                           "E.22", "C.17", "V.1", "C.18",
                           "C.19", "C.21", "C.23", "C.20", "C.22", "E.24", "E.23",
                           "E.25", "E.26", "E.27", "E.28", "E.29", "E.31",
                           "E.32",                 # v1.0.335
                           "E.33",                 # v1.0.337
                               "E.34", "E.35",         # v1.0.344
                           "C.24",                 # v1.0.365
                           "C.25",                 # v1.0.366
                           "C.26",                 # v1.0.367
                           "E.36"]                 # v1.0.363
    # v1.0.143: W.1 went
    # v1.0.165: and K.7 (the originals) among the private ones;
    # v1.0.167: K.9 (the subtitles); v1.0.171: K.11 (film subtitles) and
    # K.12 (Dutch karaoke from YouTube)
    # v1.0.287: K.14 (carnival from YouTube)
    # v1.0.303: E.30 (UltraStar); v1.0.307: K.15 (USDB download);
    # v1.0.313: K.16 (a song with priority)
    assert sorted(codes[56:]) in ([], ["E.30", "E.4", "K.1", "K.10", "K.11", "K.12",
                                       "K.13", "K.14", "K.15", "K.16", "K.3", "K.4", "K.5",
                                       "K.7", "K.9"])
    from modules import experiments as ex

    assert [a.code for a in ex.background_actions()] == ["C.4"]
    assert queue_jobs.handlers()[vlearn.JOB_KIND] is vlearn.run_round
