"""v1.0.35: separations and transcriptions kept in one store, used again
by the program, the tests and the helpers; a list of what is there; a
word when the laptop's disk is nearly full."""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pytest
import soundfile

from modules import result_store as rs
from modules import separation, whisper

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.delenv(rs.ENV, raising=False)
    rs.configure(tmp_path / "store")
    yield tmp_path / "store"
    rs.configure(None)


def _wav(path: Path, value: float = 0.1, seconds: float = 0.5) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = np.full((int(8000 * seconds), 2), value, dtype=np.float32)
    soundfile.write(str(path), data, 8000, subtype="FLOAT")
    return path


def _stems(folder: Path) -> dict:
    return {"vocals": _wav(folder / "vocals.wav", 0.2),
            "instrumental": _wav(folder / "instrumental.wav", 0.3)}


def test_without_a_store_nothing_is_kept_or_looked_up(tmp_path,
                                                      monkeypatch) -> None:
    monkeypatch.delenv(rs.ENV, raising=False)
    audio = _wav(tmp_path / "song.wav")
    assert rs.root() is None
    assert rs.get_stems(audio, separation.Way(), tmp_path / "x") is None
    assert not rs.put_stems(audio, separation.Way(), _stems(tmp_path / "s"))
    assert rs.transcript_recipe(audio, whisper.WhisperSettings(), "nl",
                                "") is None


def test_a_separation_is_kept_and_given_back(store, tmp_path) -> None:
    audio = _wav(tmp_path / "song.wav")
    way = separation.Way("roformer", "model_a.ckpt")
    assert rs.put_stems(audio, way, _stems(tmp_path / "made"),
                        {"song": "Song One"})
    back = rs.get_stems(audio, way, tmp_path / "back")
    assert set(back) >= {"vocals", "instrumental"}
    data, _rate = soundfile.read(str(back["vocals"]))
    assert data[0][0] == pytest.approx(0.2, abs=1e-5)
    # another way, or other audio: not the same result
    assert rs.get_stems(audio, separation.Way("roformer", "model_b.ckpt"),
                        tmp_path / "x") is None
    other = _wav(tmp_path / "other.wav", 0.05)
    assert rs.get_stems(other, way, tmp_path / "y") is None


def test_demucs_results_carry_the_demucs_version(store, tmp_path,
                                                 monkeypatch) -> None:
    audio = _wav(tmp_path / "song.wav")
    monkeypatch.setattr(separation, "_demucs_version", lambda: "4.1.0")
    recipe = rs.separation_recipe(audio, separation.Way())
    assert recipe["demucs"] == "4.1.0"
    rs.put_stems(audio, separation.Way(), _stems(tmp_path / "made"))
    monkeypatch.setattr(separation, "_demucs_version", lambda: "4.2.0")
    assert rs.get_stems(audio, separation.Way(), tmp_path / "x") is None, \
        "another Demucs makes other stems"


def test_separate_way_makes_a_separation_once(store, tmp_path,
                                              monkeypatch) -> None:
    audio = _wav(tmp_path / "song.wav")
    way = separation.Way("roformer", "model_a.ckpt")
    made = []

    def separate_one(audio_path, work_dir, way_):
        made.append(way_.tag)
        return _stems(Path(work_dir))

    monkeypatch.setattr(separation, "_separate_one", separate_one)
    first = separation.separate_way(audio, tmp_path / "w1", way)
    second = separation.separate_way(audio, tmp_path / "w2", way)
    assert made == [way.tag]
    assert set(second) >= {"vocals", "instrumental"} and first


def test_a_project_takes_its_stems_from_the_store(store, tmp_path,
                                                  monkeypatch) -> None:
    from modules import shared_work

    audio = _wav(tmp_path / "song.wav")
    way = separation.Way("roformer", "model_a.ckpt")
    rs.put_stems(audio, way, _stems(tmp_path / "made"))
    monkeypatch.setattr(shared_work, "separate",
                        lambda *a, **k: pytest.fail("separated again"))
    stems = separation.separate_cached(audio, tmp_path / "cache", "original",
                                       way=way)
    assert stems["vocals"].exists() and stems["instrumental"].exists()


def _segments() -> tuple:
    word = whisper.Word("hello", 1.0, 1.4, 0.9)
    return (whisper.Segment(0, "hello", 1.0, 1.4, (word,)),)


def test_a_transcription_is_kept_and_not_heard_again(store, tmp_path,
                                                     monkeypatch) -> None:
    audio = _wav(tmp_path / "voice.wav")
    settings = whisper.WhisperSettings()
    recipe = rs.transcript_recipe(audio, settings, "en", "some words")
    assert rs.put_transcript(recipe, _segments(), {"file": "voice.wav"},
                             {"language": "en"})
    monkeypatch.setattr(whisper, "_load_model",
                        lambda settings: pytest.fail("heard again"))
    segments = whisper.transcribe(audio, settings, tmp_path / "out",
                                  language_override="en",
                                  initial_prompt="some words")
    assert segments[0].words[0].text == "hello"
    assert (tmp_path / "out" / "segments.json").exists()
    # another prompt, model or language is another question
    assert rs.get_transcript(rs.transcript_recipe(
        audio, settings, "en", "other words")) is None
    assert rs.get_transcript(rs.transcript_recipe(
        audio, settings, "nl", "some words")) is None


def test_a_piece_of_a_song_is_kept_by_its_part(store, tmp_path,
                                               monkeypatch) -> None:
    audio = _wav(tmp_path / "voice.wav", seconds=2.0)
    settings = whisper.WhisperSettings()
    recipe = rs.transcript_recipe(audio, settings, "en", "", 0.5, 1.5)
    rs.put_transcript(recipe, _segments(), {"file": "voice.wav"})
    monkeypatch.setattr(whisper, "_load_model",
                        lambda settings: pytest.fail("heard again"))
    got = whisper.transcribe_slice(audio, settings, 0.5, 1.5,
                                   language_override="en")
    assert got[0].text == "hello"
    assert rs.get_transcript(rs.transcript_recipe(
        audio, settings, "en", "", 0.0, 1.5)) is None


def test_the_list_says_what_is_kept_with_what(store, tmp_path,
                                              monkeypatch) -> None:
    audio = _wav(tmp_path / "song.wav")
    rs.put_stems(audio, separation.Way("roformer", "model_a.ckpt"),
                 _stems(tmp_path / "made"))
    rs.put_transcript(rs.transcript_recipe(
        audio, whisper.WhisperSettings(), "en", ""), _segments(),
        {"file": "song.wav"})
    found = rs.entries()
    assert {entry["kind"] for entry in found} == {rs.SEPARATIONS,
                                                 rs.TRANSCRIPTIONS}
    entry = next(e for e in found if e["kind"] == rs.SEPARATIONS)
    assert entry["program_version"] and entry["computer"] and \
        entry["bytes"] > 0 and entry["describe"]["file"] == "song.wav"
    # v1.0.75: the index is written beside the work, not at once
    while rs._INDEX["busy"]:
        time.sleep(0.01)
    rs.index_if_due(force=True, wait=True)
    index = (store / rs.INDEX_MD).read_text(encoding="utf-8")
    assert "model_a.ckpt" in index and "song.wav" in index
    assert json.loads((store / rs.INDEX_JSON).read_text(encoding="utf-8"))


def test_a_nearly_full_disk_is_said(store, monkeypatch) -> None:
    import shutil
    from collections import namedtuple

    usage = namedtuple("usage", "total used free")
    monkeypatch.setattr(shutil, "disk_usage",
                        lambda path: usage(10**12, 10**12, 300 * 10**6))
    text = rs.say_if_low(force=True)
    assert text and "300" in text and "500" in text
    monkeypatch.setattr(shutil, "disk_usage",
                        lambda path: usage(10**12, 0, 900 * 10**6))
    assert rs.say_if_low(force=True) is None


def test_the_program_and_the_helpers_use_the_store_next_to_the_queue():
    program = (ROOT / "KaraokeTool.py").read_text(encoding="utf-8")
    assert "result_store.configure(" in program
    helper = (ROOT / "tools" / "helper.py").read_text(encoding="utf-8")
    # v1.0.44 (B728): beside the data, or where the owner put it
    assert "result_store.configure(result_store.location(" in helper
    assert "result_store.configure(result_store.location(" in program
    gui = (ROOT / "modules" / "gui.py").read_text(encoding="utf-8")
    assert "_check_store_room" in gui
