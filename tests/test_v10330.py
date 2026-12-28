"""v1.0.330: Parakeet listens in C.19, the voice is kept beside the song,
small measurements go before the long tests."""
from __future__ import annotations

from pathlib import Path


def test_the_version() -> None:
    from modules import HELPER_VERSION, __version__

    assert __version__
    assert HELPER_VERSION


def test_other_listeners_one_failing_is_left_out(tmp_path, monkeypatch
                                                 ) -> None:
    from modules import carnaval_listen as c, dutch_listeners

    monkeypatch.setattr(c, "OTHERS", ("parakeet", "x", "y"))

    def listen(system, voice, work, language):
        if system == "x":
            raise OSError("no")
        if system == "y":
            return {"failed": "no"}
        return {"words": [{"word": "alaaf", "start": 1.234}]}

    monkeypatch.setattr(dutch_listeners, "listen", listen)
    assert c.other_listeners(tmp_path / "v", tmp_path, "nl") == {
        "parakeet": [["alaaf", 1.23]]}


def test_the_voice_stays_beside_the_song(tmp_path) -> None:
    from modules import carnaval_listen as c, library, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    song = tmp_path / "carnaval_mp3" / "A - B.mp3"
    song.parent.mkdir()
    song.write_bytes(b"song")
    job = {"id": "j1", "payload": {"name": song.name, "mp3": str(song)}}
    made = queue.out_dir("j1") / c.VOICE_FILE
    made.parent.mkdir(parents=True, exist_ok=True)
    made.write_bytes(b"voice")
    c.keep_voice(queue, job, {"voice": c.VOICE_FILE, "murmel": [["a", 1]]})
    assert c.voice_place(song).read_bytes() == b"voice"
    assert library.kind_of(c.voice_place(song)) is None
    other = tmp_path / "carnaval_read"
    other.mkdir()
    c.follow_karaoke(song, other)
    assert (other / "stem" / "A - B.mp3").exists()


def _item(code: str, seq: int, number: int):
    return (0.0, float(number), f"{code}{number}", Path("x"),
            {"id": f"{code}-{number}", "label": f"#{seq} {code} song",
             "seq": seq, "class": "c", "run": str(seq)})


def test_a_small_measurement_goes_before_an_older_long_test() -> None:
    from modules import round_order

    found = [_item("C.19", 401, n) for n in range(150)] + \
        [_item("E.25", 521, n) for n in range(5)] + \
        [_item("E.99", 600, n) for n in range(101)]
    line = [round_order.code_of(item[4]) for item in
            round_order.order(found, {}, True, None)]
    assert line[:5] == ["E.25"] * 5 and line[5] == "C.19"
    assert line[-1] == "E.99"
