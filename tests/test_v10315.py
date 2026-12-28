"""v1.0.315: K.16 - every listener of E.25 hears the song, each its own
text beside it; E.25's round can hear a song without its words."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PRIVATE = not os.environ.get("KT_NO_PRIVATE") and \
    (ROOT / "private" / "karafun_download").is_dir()
needs_private = pytest.mark.skipif(not PRIVATE, reason="private part")


def test_heard_as_said() -> None:
    from modules import dutch_listeners as dl

    assert dl.heard_as_said([{"word": " Kramp", "start": 1.234},
                             {"text": "kanis", "start": 2},
                             {"word": "", "start": 3}]) == \
        [["Kramp", 1.23], ["kanis", 2.0]]


def test_round_without_words(tmp_path, monkeypatch) -> None:
    from contextlib import contextmanager

    from modules import dutch_listeners as dl
    from modules import ffmpeg, local_copy, separation

    song = tmp_path / "song"
    song.mkdir()
    (song / "original.mp3").write_bytes(b"x")

    @contextmanager
    def fetched(root, job_id, folders):
        yield [str(song)]

    monkeypatch.setattr(local_copy, "fetched", fetched)
    monkeypatch.setattr(ffmpeg, "convert_to_wav", lambda src, dst, **k: dst)
    monkeypatch.setattr(separation, "separate_way",
                        lambda audio, out, way: {"vocals": str(audio)})
    monkeypatch.setattr(dl, "listen", lambda system, voice, work, language:
                        {"words": [{"word": "Kramp", "start": 1.0}]})
    out = dl.run_round({"id": "j", "payload": {"system": "parakeet",
                                               "truth": "none",
                                               "folder": "x"}},
                       type("Q", (), {"root": tmp_path})(), None)
    assert out["heard"] == [["Kramp", 1.0]]


@needs_private
def test_combined_and_files(tmp_path) -> None:
    from private.karafun_download import priority_song as k16

    heard = {"whisper": [["een", 1.0], ["twee", 1.2]],
             "murmel": [["een", 1.0]],
             "canary": [["eén", 1.0]]}
    assert k16.combined(heard) == ["een twee"]
    assert k16.combined({"canary": [["eén", 1.0]]}) == ["eén"]
    mp3 = tmp_path / "A - B.mp3"
    assert not k16.listened_before(tmp_path, mp3)
    names = sorted(Path(p).name for p in
                   k16.write_listeners(tmp_path, mp3, heard))
    assert names == ["A - B - canary.txt", "A - B - murmel.txt",
                     "A - B - whisper.txt"]
    # v1.0.321: by every listener, else those that failed hear it now
    assert not k16.listened_before(tmp_path, mp3)
    assert set(k16.heard_texts(tmp_path, mp3)) == {"whisper", "murmel",
                                                   "canary"}
