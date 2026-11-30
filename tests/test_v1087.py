"""v1.0.87: the original's own word timing (kept apart, dragged in the
editor, used for a video of the original), K.1 keeps only the sound of a
video read completely and remembers the video, its rounds after the
CDs', and the CDs only first in line."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from modules import cdg_videos, karafun_check, timing

ROOT = Path(__file__).resolve().parents[1]


# -- the original's own word timing -------------------------------------------

def test_the_original_lane_shows_the_words_timed_by_hand() -> None:
    originals = [{"text": "een twee drie", "start": 10.0, "end": 13.0,
                  "rows": [0], "crowd": False,
                  "words": [{"text": "een", "start": 10.0, "end": 10.2},
                            {"text": "twee", "start": 11.5, "end": 12.0},
                            {"text": "drie", "start": 12.1, "end": 14.0}]}]
    cells = timing.original_view_cells(originals, "words")
    assert [(c["text"], c["start"], c["end"]) for c in cells] == [
        ("een", 10.0, 10.2), ("twee", 11.5, 12.0), ("drie", 12.1, 14.0)]
    assert [c["word"] for c in cells] == [0, 1, 2]
    syllables = timing.original_view_cells(originals, "syllables")
    assert syllables[0]["start"] == 10.0
    assert syllables[-1]["end"] == pytest.approx(14.0)
    # without kept words: spread evenly, as before
    del originals[0]["words"]
    even = timing.original_view_cells(originals, "words")
    assert [round(c["start"], 2) for c in even] == [10.0, 11.0, 12.0]


def test_a_word_of_the_original_is_dragged_on_its_own(qtbot=None) -> None:
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from modules.timing_editor import TimingCanvas

    lines = [{"index": 0, "text": "een twee", "start": 10.0, "end": 12.0,
              "syllables": [], "crowd": False}]
    originals = [{"text": "een twee", "start": 10.0, "end": 12.0,
                  "rows": [0], "crowd": False, "line_no": 1}]
    canvas = TimingCanvas(None, None, 30.0, lines, on_seek=lambda t: None,
                          originals=originals)
    words = canvas.original_words_of(0)
    assert [(w["start"], w["end"]) for w in words] == [(10.0, 11.0),
                                                      (11.0, 12.0)]
    canvas._orig_cells = timing.original_view_cells(originals, "words")
    canvas._move_original_word(1, "verplaats", 0.5)
    assert originals[0]["words"][1]["start"] == pytest.approx(11.5)
    assert originals[0]["words"][1]["end"] == pytest.approx(12.5)
    canvas._move_original_word(0, "rechts", 5.0)     # not past its neighbour
    assert originals[0]["words"][0]["end"] == pytest.approx(11.5)
    assert originals[0]["words_edited"] and canvas.original_words_changed
    # the karaoke line did not move
    assert lines[0]["start"] == 10.0 and lines[0]["end"] == 12.0


def test_the_original_word_timing_is_kept_apart(tmp_path) -> None:
    from modules import align, pipeline

    context = SimpleNamespace(paths=SimpleNamespace(
        settings_dir=tmp_path / "settings"))
    regions = [align.OffsetRegion(0.0, 100.0, 2.0, 1.0)] if hasattr(
        align, "OffsetRegion") else ()
    lines = [{"line_no": 3, "text": "een twee", "start": 10.0, "end": 12.0,
              "by_hand": True,
              "words": [{"text": "een", "start": 10.0, "end": 11.0},
                        {"text": "twee", "start": 11.2, "end": 12.0}]}]
    path = pipeline.save_original_word_timing(context, lines, regions)
    assert path.name == "timing_original.json"
    assert not (tmp_path / "settings" / "timing.json").exists()
    kept = pipeline.original_word_timing(context)
    assert kept[0]["words"][1]["start"] == 11.2
    if regions:
        assert kept[0]["words"][0]["o_start"] == pytest.approx(8.0)
    originals = [{"text": "een twee", "line_no": 3, "start": 0, "end": 1},
                 {"text": "anders", "line_no": 4, "start": 2, "end": 3}]
    assert pipeline.attach_original_words(originals, kept) == 1
    assert originals[0]["words"][0]["end"] == 11.0
    assert originals[0]["words_edited"] is True
    assert "words" not in originals[1]


def test_the_editor_has_the_button_and_the_render_uses_it() -> None:
    import inspect

    from modules import gui, pipeline, timing_editor

    assert "on_save_original_words" in inspect.signature(
        timing_editor.TimingEditorDialog.__init__).parameters
    assert "original_word_timing(context)" in inspect.getsource(
        pipeline._render_timed_lines)
    assert "pipeline.attach_original_words(" in inspect.getsource(gui)


# -- K.1: only the sound, the video remembered --------------------------------

def test_a_finished_video_is_remembered_and_kept(tmp_path,
                                                 monkeypatch) -> None:
    videos = tmp_path / "karaokevideo"
    (videos / "karafun").mkdir(parents=True)
    video = videos / "karafun" / "A - B.mp4"
    video.write_bytes(b"video" * 100)

    def fake_sound(source, folder, stem):
        (folder / f"{stem}.opus").write_bytes(b"opus")
        return folder / f"{stem}.opus"

    monkeypatch.setattr(karafun_check, "keep_sound", fake_sound)
    lines = [{"text": "la la", "appear": 1.0, "vanish": 3.0,
              "words": [{"text": "la", "start": 1.0, "end": 1.5},
                        {"text": "la", "start": 1.6, "end": 2.0}]}]
    assert karafun_check.move_complete(videos, video, lines)
    done = karafun_check.read_folder(videos)
    # v1.0.125: the video stays beside its text (no longer set aside)
    assert sorted(p.name for p in done.iterdir()) == [
        "A - B.mp4", "A - B.opus", "A - B.timing.json", "A - B.txt",
        "read.json"]
    assert not video.exists()
    aside = done / "A - B.mp4"
    ledger = karafun_check.read_ledger(videos)
    assert ledger["A - B"]["size"] == 500
    assert ledger["A - B"]["sha256"] == karafun_check.file_hash(aside)
    # the same file again is known; another file of the same size is not
    again = videos / "karafun" / "A - B (2).mp4"
    again.write_bytes(b"video" * 100)
    assert karafun_check.known_video(ledger, again)
    other = videos / "karafun" / "C - D.mp4"
    other.write_bytes(b"other" * 100)
    assert not karafun_check.known_video(ledger, other)


def test_c4_takes_the_sound_and_timing_of_karafun(tmp_path) -> None:
    discs = tmp_path / "karaokevideo" / "karaokecd"
    discs.mkdir(parents=True)
    done = tmp_path / "karafun_read"
    done.mkdir()
    (done / "A - B.mp3").write_bytes(b"a")
    (done / "A - B.timing.json").write_text('{"lines": []}')
    found = cdg_videos.karafun_read_discs(discs)
    assert [p.name for p in found] == ["A - B.mp3"]
    assert cdg_videos.source_of(found[0]) == "karafun"
    assert cdg_videos.audio_of(found[0]) == found[0]


