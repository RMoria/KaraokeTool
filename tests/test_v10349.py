"""v1.0.349: E.34 and E.35 with words of videos while they are sung."""
from __future__ import annotations

import io
import json
import zipfile

import numpy as np


def test_version():
    from modules import __version__

    assert __version__


def test_the_moments_a_word_is_sung():
    from modules import word_set as w

    line = {"appear": 1.0, "vanish": 6.0, "box": [0, 0, 90, 30], "words": [
        {"text": "een", "start": 3.0, "end": 4.0, "confirmed": "both"},
        {"text": "twee", "start": 5.0, "end": 5.9, "confirmed": "both"},
        {"text": "drie", "start": 5.95, "confirmed": "both"}]}
    found = w.video_words([line])
    assert [(one.get("half"), one.get("sung")) for one in found] == [
        (3.5, 4.15), (5.45, None), (None, None)]


def _line(fill, words=((12, 30), (36, 50), (58, 64)), back=(200, 60, 160)):
    """A line of karaoke: letters in ``fill`` with a dark rim."""
    image = np.zeros((40, 100, 3), np.uint8)
    image[:, :] = back
    for a, b in words:
        image[8:32, a - 2:b + 2] = 0
        image[10:30, a:b] = fill
    return image


def test_a_line_is_cut_whatever_its_colour():
    from modules import word_set as w

    want = [(12, 30), (36, 50), (58, 64)]
    for fill in ((255, 255, 255), (250, 80, 20), (40, 90, 220)):
        assert w.cut_rim(_line(fill), [5, 5, 90, 35], 3) == want
    assert w.cut_rim(_line((255, 255, 255)), [5, 5, 90, 35], 9) is None
    assert w.cut_rim(np.full((40, 100, 3), 200, np.uint8),
                     [5, 5, 90, 35], 2) is None


def test_the_same_place_only_while_the_word_is_there():
    from modules import word_set as w

    white, place = _line((255, 255, 255)), (34, 5, 52, 35)
    assert w.still_there(white, _line((250, 80, 20)), place)
    assert not w.still_there(white, _line((250, 80, 20), ((12, 20),)), place)
    assert not w.still_there(white, np.full_like(white, 200), place)


def test_a_word_goes_into_the_set_with_its_sung_pictures(
        tmp_path, monkeypatch):
    from modules import video_lyrics, word_set as w

    pictures = {1.0: _line((255, 255, 255)), 2.0: _line((250, 80, 20)),
                3.0: np.full((40, 100, 3), 200, np.uint8)}
    monkeypatch.setattr(video_lyrics, "video_info", lambda _p: (9, 100, 40))
    monkeypatch.setattr(video_lyrics, "read_frames",
                        lambda _p, at, *_a: [(at, pictures[at])])
    monkeypatch.setattr(w, "_here_reader", lambda name, _m: (
        lambda _image: "twee" if name == "rapid3" else "tvee"))

    class Queue:
        root = tmp_path

        @staticmethod
        def out_dir(name):
            return tmp_path / name

    video = tmp_path / "a.mp4"
    video.write_bytes(b"x")
    found = w.make_round({"id": "1", "payload": {"items": [{
        "kind": "video", "name": "a", "path": str(video), "words": [{
            "at": 1.0, "half": 2.0, "sung": 3.0, "box": [5, 5, 90, 35],
            "count": 3, "index": 1, "truth": "Twee", "hard": False}]}]}},
        Queue, None)
    assert found["words"] == 2
    with zipfile.ZipFile(tmp_path / "1" / "words.zip") as box:
        index = json.loads(box.read("index.json"))
        assert [(one["stage"], one["truth"], one["missed"])
                for one in index] == [("", "twee", True),
                                      ("half", "twee", False)]
        from PIL import Image

        sizes = {Image.open(io.BytesIO(box.read(one["file"]))).size
                 for one in index}
        assert sizes == {(22, 34)}
    rows = w.judge(index, {"parseq": {0: "tvee", 1: "tvee"},
                           "rapid3": {0: "twee", 1: "Twee"}})
    assert rows["rapid3"]["video_half"] == [1, 1]
    assert rows["parseq"]["video_easy"] == [0, 1]
