"""v1.0.363: E.36, the aligner of Qwen3 beside the two; why a script of
E.17 failed."""
from __future__ import annotations

import ast
import json
from types import SimpleNamespace


def test_version() -> None:
    from modules import __version__

    assert __version__


def _song(name="Jamendo: a", language="en"):
    return {"name": name, "language": language, "lines": [
        [["one", 10.0], ["two", 10.5]], [["three", 14.0], ["four", 14.4]]]}


def test_a_line_is_looked_for_where_a_listener_would_say() -> None:
    from modules import aligner_trial as a

    ast.parse(a.RUNNER)
    pieces = a.windows("x", _song()["lines"])
    assert pieces == a.windows("x", _song()["lines"])
    assert [words for _l, _h, words in pieces] == [["one", "two"],
                                                   ["three", "four"]]
    for (low, high, _w), (first, last) in zip(pieces, ((10, 10.5),
                                                       (14, 14.4))):
        assert low < first and high > last
    (whole,) = a.at_once(pieces)
    assert whole == [pieces[0][0], pieces[1][1],
                     ["one", "two", "three", "four"]]
    assert len(a.at_once([[0, 5, ["a"]], [300, 305, ["b"]]])) == 2


def test_the_report_per_language() -> None:
    from modules import aligner_trial as a

    true = [10.0, 10.5, 14.0, 14.4]
    late = [x + 0.15 for x in true]
    good = {"starts": {"mms": late, "whisperx": late, "qwen": true,
                       "qwen_whole": true}, "seconds":
            {"qwen": 5, "others": 9}}
    found = a.measured(_song(), good["starts"])
    assert found["with_qwen"]["line"][0] == [10.15, 14.15]
    assert found["qwen"]["word"] == ([10.5, 14.4], [10.5, 14.4])
    # none near it: another recording
    far = {name: [x + 9 for x in true] for name in good["starts"]}
    assert a.measured(_song(), far) == {}
    songs = [_song(), _song("b", "nl"), _song("c", "nl"), _song("d", "de")]
    text = a.report_text(songs, {"Jamendo: a": good, "b": good,
                                 "c": {"starts": far}, "d":
                                 {"failed": "no room"}})
    assert text.count("## ") == 2 and "d: no room" in text
    assert "WhisperX" in text


def test_songs_are_chosen_per_language(tmp_path, monkeypatch) -> None:
    from modules import aligner_trial as a, carnaval_listen, cdg_vocals
    from modules import heard_timing, jamendo_trial

    songs = []
    for n in range(12):
        place = tmp_path / f"s{n}"
        place.mkdir()
        (place / "hand.json").write_text(json.dumps([{"syllables": [
            {"text": "one", "start": 1.0}, {"text": " two", "start": 2.0}]}]))
        songs.append({"name": f"s{n}", "language": "en" if n else "xx",
                      "folder": f"s{n}"})
    monkeypatch.setattr(jamendo_trial, "data_dir", lambda _q: tmp_path)
    monkeypatch.setattr(jamendo_trial, "prepare", lambda _q, _r: songs)
    found = a.jamendo_songs(None, None)
    assert len(found) == a.JAMENDO
    assert found[0]["lines"] == [[["one", 1.0], ["two", 2.0]]]

    mp3s = []
    for n in range(10):
        mp3 = tmp_path / f"A{n} - B.mp3"
        voice = carnaval_listen.voice_place(mp3)
        voice.parent.mkdir(exist_ok=True)
        if n:
            voice.write_bytes(b"x")
        mp3s.append((None, mp3))
    monkeypatch.setattr(heard_timing, "songs_of", lambda _c: mp3s)
    monkeypatch.setattr(heard_timing, "timed_before", lambda _m: [
        {"whole": True, "lines": [{"words": [("ik", 1.0, []),
                                             ("ben", 1.4, [])]}]}])
    monkeypatch.setattr(cdg_vocals, "lyrics_language", lambda _l: "nl")
    own = a.own_songs(None, lambda: False)
    assert len(own) == a.OWN and "A0 - B" not in {s["name"] for s in own}
    assert own[0]["voice"]


def test_a_script_that_failed_says_why(tmp_path, monkeypatch) -> None:
    from modules import download_route, helper_script as h

    (tmp_path / "x.py").write_text("print(1)")
    (tmp_path / h.CONFIG).write_text(json.dumps(
        {"host": "Pav", "script": "x.py"}))
    monkeypatch.setattr(download_route, "_run",
                        lambda _c, _j, _s, got, *_a, **_k: got(
                            {"result": {"failed": "hung"}}))
    h.run(SimpleNamespace(paths=SimpleNamespace(
        root=tmp_path, config_dir=tmp_path)), None, lambda: False)
    out = json.loads((tmp_path / "nakijken" / "scripts" /
                      "x.out.json").read_text())
    assert out["failed"] == "hung" and out["code"] == -1
