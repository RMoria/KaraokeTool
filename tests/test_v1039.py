"""v1.0.39: videos in subfolders, and words learned from the text of the
sites."""
from __future__ import annotations

import json
from pathlib import Path

from modules import lyrics_fetch
from modules import video_experiment as vx
from modules import video_learning as vlearn
from modules import video_lyrics as vl
from modules import video_trial
from modules import work_queue as wq
from tests.test_v1036 import _front, _truth_from


def test_videos_in_subfolders_are_found(tmp_path: Path) -> None:
    (tmp_path / "load2" / "deeper").mkdir(parents=True)
    (tmp_path / "_to_delete").mkdir()
    for name in ("a.mp4", "load2/b.mkv", "load2/deeper/c.webm",
                 "load2/notes.txt", "_to_delete/d.mp4", "e.part.mp4"):
        (tmp_path / name).write_bytes(b"x")
    found = video_trial.list_videos(tmp_path)
    keys = [video_trial.video_key(tmp_path, v) for v in found]
    assert keys == ["a.mp4", "load2/b.mkv", "load2/deeper/c.webm"]
    assert video_trial.list_videos(tmp_path / "missing") == []


def test_one_song_twice_is_not_enough_to_learn() -> None:
    state = {"corrections": [], "ignore": []}
    vlearn.learn_words([
        {"song": "x", "pairs": [("0ne", "one")], "noise": ["www.example.com"]},
        {"song": "x", "pairs": [("0ne", "one")],
         "noise": ["www.example.com"]}], state)
    assert state == {"corrections": [], "ignore": []}


def _text_found(song, noise, read=3, matched=2):
    return {"song": song, "kind": "text", "pairs": [("0ne", "one")],
            "noise": noise, "words": ["one", "two", "three", "baby"],
            "lines_read": read, "lines_matched": matched}


def test_the_text_of_the_sites_is_used_with_care() -> None:
    state = {"corrections": [], "ignore": []}
    vlearn.learn_words([
        _text_found("a", ["www.example.com", "oh baby baby"]),
        _text_found("b", ["www.example.com", "oh baby baby"])], state)
    # a line of lyrics the sites lack is no noise; the credits are
    assert state["ignore"] == ["wwwexamplecom"]
    assert state["corrections"] == [["0ne", "one"]]
    # a text that hardly fits the video (another song) teaches nothing
    state = {"corrections": [], "ignore": []}
    vlearn.learn_words([
        _text_found("a", ["www.example.com"], read=5, matched=1),
        _text_found("b", ["www.example.com"])], state)
    assert state == {"corrections": [], "ignore": []}


def test_the_truth_of_a_video_from_the_sites() -> None:
    reference = lyrics_fetch.Reference("Someone", "A Song",
                                       ["one two", "", "three"])
    assert vlearn.text_truth(reference) == {
        "kind": "text", "source": "sites",
        "lines": [{"text": "one two"}, {"text": "three"}]}
    assert vlearn.text_truth(None)["skip"] == "no_reference"


def test_the_experiment_learns_words_from_videos_without_timing(
        tmp_path, monkeypatch) -> None:
    from modules import separation_trial
    from tests.test_v0149 import _project

    context = _project(tmp_path / "Tools" / "KaraokeTool", "One")
    queue = wq.queue_for(context).ensure()
    jam = vx.data_dir(queue) / "videos"
    jam.mkdir(parents=True)
    for number in range(4):
        name = f"song{number}__abc.mp4"
        (jam / name).write_bytes(b"x")
        tracks = [_front("one two three", 5.0 + number),
                  _front("four five six", 15.0 + number)]
        vl.save_tracks(vlearn.tracks_file(queue, name), tracks, 40.0)
        (jam / (name + ".truth.json")).write_text(json.dumps(
            {"kind": "words", "source": "jamendo",
             "lines": [_truth_from(tr) for tr in tracks]}))
    own = tmp_path / "Tools" / "karaokevideo" / "load2"
    own.mkdir(parents=True)
    for title in ("First Song", "Second Song"):
        video = own / f"Someone - {title} (Karaoke).mp4"
        video.write_bytes(b"x")
        key = f"load2/{video.name}"
        vl.save_tracks(vlearn.tracks_file(queue, key),
                       [_front("0ne two three", 5.0),
                        _front("four five six", 15.0),
                        _front("www.example.com", 25.0)], 40.0)
    fetched = []

    def fake_fetch(artist, title, **kw):
        fetched.append(title)
        return lyrics_fetch.Reference(artist, title,
                                      ["one two three", "four five six"])

    monkeypatch.setattr(lyrics_fetch, "fetch_reference", fake_fetch)
    monkeypatch.setattr(video_trial, "prepare", lambda video, q: "clip.mp4")
    monkeypatch.setattr(separation_trial, "local_capabilities",
                        lambda: {"ffmpeg", "processor", "ocr"})
    tried_on = []

    def local_run_jobs(q, jobs, version, handlers, on_answer, cancelled,
                       **kw):
        for job in jobs:
            tried_on.extend(job["payload"].get("videos") or [])
            result = handlers[job["kind"]](job, q, lambda: False)
            on_answer({"job": job, "result": result, "worker": "here"})

    monkeypatch.setattr(wq, "run_jobs", local_run_jobs)
    text = vlearn.run(context, lambda *a: None, lambda: False)
    assert len(fetched) == 2
    # the settings are judged on the videos with times only
    assert tried_on and not any(n.startswith("load2/") for n in tried_on)
    state = vlearn.load_state(queue)
    assert ["0ne", "one"] in state["corrections"]
    assert "wwwexamplecom" in state["ignore"]
    assert "2" in text
    # the text is fetched once
    vlearn.run(context, lambda *a: None, lambda: False)
    assert len(fetched) == 2
