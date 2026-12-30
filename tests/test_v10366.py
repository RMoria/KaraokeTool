"""v1.0.366: C.25 - the intro a producer sets before every song; Qwen
hears stretches together; MusicBrainz busy; K.14's lists and channels."""
from __future__ import annotations

import json
import wave as waves
from pathlib import Path
from types import SimpleNamespace

import pytest


def test_version() -> None:
    from modules import __version__

    assert __version__


def _music(seed: int, seconds: float):
    """Something like music: chords that change every half second."""
    import numpy as np

    from modules import intros as i

    rng = np.random.default_rng(seed)
    at = np.arange(int(0.5 * i.RATE)) / i.RATE
    parts = [sum(np.sin(2 * np.pi * f * at + p) for f, p in zip(
        rng.uniform(150, 2200, 7), rng.uniform(0, 6, 7))) +
        rng.normal(0, 0.4, len(at)) for _ in range(int(seconds * 2))]
    return (np.concatenate(parts) * 2500).astype("float32")


def _songs(intro: float = 4.0):
    import numpy as np

    from modules import intros as i

    jingle = _music(1, intro)
    rng = np.random.default_rng(9)
    out = []
    for n in range(5):
        # each a little later, louder and with noise of its own
        lead = np.zeros(int((0.1 + 0.13 * n) * i.RATE), "float32")
        sound = np.concatenate([lead, jingle * (0.7 + 0.1 * n),
                                _music(100 + n, 36)])
        sound = sound + rng.normal(0, 150, len(sound)).astype("float32")
        out.append((sound, f"titel{n}", (len(lead) + len(jingle)) / i.RATE))
    return out


def test_a_fixed_intro_is_found() -> None:
    from modules import intros as i

    songs = _songs()
    given = [(*i.prints(sound), title) for sound, title, _end in songs]
    others = [(*i.prints(_music(200 + n, 40)), f"los{n}") for n in range(4)]
    found = i.common(given + others)
    assert set(found) == set(range(5))
    assert len({group for _at, group in found.values()}) == 1
    for number, (at, _group) in found.items():
        assert at == pytest.approx(songs[number][2], abs=0.35)


def test_the_same_song_twice_is_no_intro() -> None:
    from modules import intros as i

    song = _music(5, 40)
    given = [(*i.prints(song * (1 - n / 10)), f"naam{n}") for n in range(4)]
    assert i.common(given) == {}
    # and two songs are too few
    assert i.common([(*i.prints(sound), title) for sound, title, _e in
                     _songs()[:2]]) == {}


def test_what_was_heard_moves_along() -> None:
    from modules import intros as i, voice_sound as v

    data = {"whisper": [["Berk", 1.0], ["een", 5.0]],
            "murmel_words": [["een", 5.1]],
            "others": {"parakeet": [["een", 5.2, 0.9]]},
            "words": [["een", 5.0, True, True], ["twee", None, False]],
            "laid": {"of": "x", "mms": [[5.03, 0.8], None]},
            "loud": v.packed(bytes(200) + bytes([9]) * 50),
            "scored": "2:x", "timed_as": "y"}
    new = i.earlier(data, 4.0)
    assert new["whisper"] == [["een", 1.0]]
    assert new["others"]["parakeet"] == [["een", 1.2, 0.9]]
    assert new["words"][0][1] == 1.0 and new["words"][1][1] is None
    assert new["laid"] == {"of": "x", "mms": [[1.03, 0.8], None]}
    assert v.unpacked(new["loud"]) == bytes([9]) * 50
    assert "scored" not in new and data["whisper"][1][1] == 5.0


def test_cut_on_the_disk(tmp_path) -> None:
    import numpy as np

    from modules import ffmpeg, intros as i

    if ffmpeg.find_executable("ffmpeg") is None:
        pytest.skip("no ffmpeg here")
    media = tmp_path / "kt_media"
    folder = media / "carnaval_mp3"
    (folder / "stem").mkdir(parents=True)
    for number, (sound, title, _end) in enumerate(_songs()):
        wav = tmp_path / "x.wav"
        with waves.open(str(wav), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(22050)
            out.writeframes(np.repeat(sound, 4).astype("<i2").tobytes())
        ffmpeg.encode_mp3(wav, folder / f"A - {title}.mp3", 22050, 1,
                          bitrate=96000)
        if not number:
            ffmpeg.encode_mp3(wav, folder / "stem" / f"A - {title}.mp3",
                              22050, 1, bitrate=96000)
    found = i.find_on_disk(str(media))
    assert found["looked"] == 5 and len(found["found"]) == 5
    row = found["found"][0]
    assert {row["group"] for row in found["found"]} == {"intro 1"}
    before = ffmpeg.probe(media / row["file"]).duration
    done = i.cut_on_disk([[row["file"], row["at"], 0]], str(media), "20261230")
    assert done["done"] == [row["file"]] and not done["left"]
    assert before - ffmpeg.probe(media / row["file"]).duration == \
        pytest.approx(row["at"], abs=0.3)
    aside = tmp_path / "_to_delete" / "intros_20261230"
    assert (aside / row["file"]).is_file()
    assert (aside / "carnaval_mp3" / "stem" / Path(row["file"]).name
            ).is_file()
    assert not list(media.rglob("*kt_cut*"))
    # what was cut has it no more
    assert len(i.find_on_disk(str(media))["found"]) == 4
    assert i.cut_on_disk([[row["file"], 1.0, 0]], str(media), "20261230")[
        "left"] == {row["file"]: "cut before"}


def test_only_what_is_allowed_is_cut(tmp_path, monkeypatch) -> None:
    from modules import intros as i, library, storage_host, work_queue

    (tmp_path / "config").mkdir()
    queue = SimpleNamespace(jobs=tmp_path, claimed=tmp_path)
    queue.ensure = lambda: queue
    monkeypatch.setattr(work_queue, "queue_for", lambda _c: queue)
    monkeypatch.setattr(library, "media_of", lambda _c: tmp_path / "m")
    followed, cut = [], []
    monkeypatch.setattr(i, "_follow", lambda _c, mp3, by, _long:
                        followed.append((mp3.name, by)))

    def ask(_c, task, args, *_a, **_k):
        if task == i.FIND:
            return {"looked": 9, "found": [
                {"file": f"carnaval_mp3/A - {n}.mp3", "at": 3.0 + n,
                 "group": 1 + n // 3, "tail": False} for n in range(6)]}
        cut.extend(args["songs"])
        return {"done": [row[0] for row in args["songs"]], "left": {},
                "long": {row[0]: 200 for row in args["songs"]}}
    monkeypatch.setattr(storage_host, "ask", ask)
    context = SimpleNamespace(paths=SimpleNamespace(
        root=tmp_path, config_dir=tmp_path / "config"))
    i.run(context, None, lambda: False)
    assert not cut
    (tmp_path / "config" / i.CONFIG).write_text('{"cut": 2, "not": [1]}')
    i.run(context, None, lambda: False)
    assert [row[0] for row in cut] == ["carnaval_mp3/A - 3.mp3",
                                           "carnaval_mp3/A - 4.mp3"]
    assert followed == [("A - 3.mp3", 6.0), ("A - 4.mp3", 7.0)]
    assert i.allowed(tmp_path / "config") == {"cut": 0, "not": [1]}


def test_musicbrainz_busy_is_no_refusal(monkeypatch) -> None:
    import io
    import urllib.error
    import urllib.request

    from modules import site_pace, song_names as n

    answers = [urllib.error.HTTPError("u", 503, "busy",
                                      {"Retry-After": "1"}, None)] * 3
    noted, slept = [], []
    monkeypatch.setattr(site_pace, "turn", lambda _s: 0.0)
    monkeypatch.setattr(site_pace, "note", lambda _s, ok, *_a:
                        noted.append(ok))

    def urlopen(*_a, **_k):
        if answers:
            raise answers.pop()
        return io.BytesIO(b"{}")
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert n._polite_fetch("http://u", sleep=slept.append) == "{}"
    assert noted == [True] and sum(slept) == 12.0


def test_qwen_gets_the_stretches_together(tmp_path, monkeypatch) -> None:
    import numpy as np

    pytest.importorskip("soundfile")
    from modules import dutch_listeners as d

    space: dict = {}
    exec("import json, os, sys, time\n" + d.QWEN_LISTENS, space)
    path = tmp_path / "v.wav"
    with waves.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(16000)
        out.writeframes((np.sin(np.arange(16000 * 60) * 0.2) * 9000).astype(
            "<i2").tobytes())
    asked = []

    class Model:
        def transcribe(self, audio, language):
            asked.append(len(audio))
            return [SimpleNamespace(text="een twee") for _ in audio]
    words = space["words_of"](Model(), str(path), "Dutch")
    assert len(asked) == 1 and asked[0] >= 3
    assert len(words) == 2 * asked[0]
    assert words == sorted(words, key=lambda word: word["start"])


def test_k14_lists_and_channels(tmp_path, monkeypatch) -> None:
    pytest.importorskip("private.karafun_download.carnaval_youtube")
    from private.karafun_download import carnaval_youtube as k, nl_karaoke

    (tmp_path / k.LISTS).write_text(
        "https://music.youtube.com/playlist?list=PLuvVI17_kjLb = Berk Music\n")
    (tmp_path / k.NEVER).write_text("ericdikeb\n")
    (tmp_path / k.SEARCHES).write_text("John Tana L'amour\n")
    assert k.lists(tmp_path) == [("PLuvVI17_kjLb", "Berk Music")]

    def song(name, title, channel="Berk Music"):
        return {"id": name, "title": title, "channel": channel}
    monkeypatch.setattr(nl_karaoke, "playlist_items", lambda *_a, **_k: [
        song("1", "A - Feest"), song("2", "A - Kerstmedley 2020"),
        song("3", "A - Kerst met jou"), song("4", "A - De Mixer")])
    monkeypatch.setattr(k, "_search", lambda term, key, kind, pages: [
        song("5", "John Tana - L'amour", "John Tana"),
        song("6", "John Tana - Iets anders", "Tana TV")]
        if kind == "video" else pytest.fail("no playlists of a singer"))
    items, asked, _quota = k.collect(tmp_path, "key", 2027, lambda: False)
    assert [item["id"] for item in items] == ["1", "4", "5"]
    chosen = k.choose([song("7", "Eric Dikeb - Lied", "Iemand"),
                       song("8", "Lied", "ericdikeb"),
                       song("9", "B - Lied Drie")], set(), set(),
                      shut=k.never(tmp_path))
    assert [item["id"] for item in chosen] == ["9"]
    assert k.is_wanted(song("x", "wat dan ook"), "carnaval 2027")
