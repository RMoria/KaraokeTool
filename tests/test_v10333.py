"""v1.0.333: the listeners' models make room for 35B; E.25 finds a song
C.19 moved."""
from __future__ import annotations

import json
import os
from types import SimpleNamespace

GB = 1024 ** 3


def test_the_version() -> None:
    from modules import HELPER_VERSION, __version__

    assert __version__
    assert HELPER_VERSION


def test_the_listeners_models_make_room(tmp_path, monkeypatch) -> None:
    from modules import storage_disk as d

    monkeypatch.setenv("HF_HUB_CACHE", "before")
    monkeypatch.setattr(d, "models_home", lambda: tmp_path / "g")
    hub = tmp_path / "hub"
    model = hub / "models--org--big"
    (model / "blobs").mkdir(parents=True)
    (model / "blobs" / "x").write_bytes(b"weights")
    (model / "refs").mkdir()
    (model / "refs" / "main").write_text("r1")
    (model / "snapshots" / "r1").mkdir(parents=True)
    os.symlink(model / "blobs" / "x", model / "snapshots" / "r1" / "m.bin")
    d.use_hub()
    assert os.environ["HF_HUB_CACHE"] == "before"        # nothing moved
    assert d.make_room(20 * GB, hub, lambda drive: 48 * GB) == []
    assert d.make_room(20 * GB, hub, lambda drive: 32 * GB) == [
        "models--org--big"]
    new = tmp_path / "g" / d.HUB / "models--org--big"
    assert not (new / "snapshots" / "r1" / "m.bin").is_symlink()
    assert (new / "snapshots" / "r1" / "m.bin").read_bytes() == b"weights"
    assert (new / "refs" / "main").read_text() == "r1" and not model.exists()
    assert os.environ["HF_HUB_CACHE"] == str(tmp_path / "g" / d.HUB)


def test_a_model_that_cannot_be_copied_stays(tmp_path, monkeypatch) -> None:
    import shutil

    from modules import storage_disk as d

    folder = tmp_path / "models--a"
    (folder / "snapshots" / "r").mkdir(parents=True)
    (folder / "snapshots" / "r" / "m").write_bytes(b"x")

    def full(*a, **k):
        raise OSError("disk full")

    monkeypatch.setattr(shutil, "copytree", full)
    assert not d._move_model(folder, tmp_path / "new" / "models--a")
    assert (folder / "snapshots" / "r" / "m").is_file()


def test_e25_finds_a_song_that_moved(tmp_path, monkeypatch) -> None:
    from modules import carnaval_mp3, dutch_listeners as e
    from modules.library import READ_MP3

    media = tmp_path / "media"
    (media / READ_MP3).mkdir(parents=True)
    (media / READ_MP3 / "A - B.mp3").write_bytes(b"x")
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / e.SONGS_FILE).write_text(json.dumps(
        [{"name": "A - B", "lyric": ["la"]},
         {"name": "C - Gone", "lyric": ["la"]}]))
    monkeypatch.setattr(carnaval_mp3, "media_root", lambda context: media)
    context = SimpleNamespace(paths=SimpleNamespace(root=tmp_path))
    assert e.carnival_songs(context)[0][0] == media / READ_MP3 / "A - B.mp3"
    queue = SimpleNamespace(files=tmp_path / "files")
    places = e.carnival_places(context, queue)
    assert len(places) == 2 and (places[0][1] / "original.mp3").is_file()
