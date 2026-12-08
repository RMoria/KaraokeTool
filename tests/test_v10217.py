"""v1.0.217: no scan at the start of a test - K.6 plans a run once and
keeps what came back; the video and disc lists come from the library."""
from __future__ import annotations

import json
import types
from pathlib import Path

from modules import library as lib
from modules import video_parseq_check as k6


def _context(tmp_path):
    config = tmp_path / "config"
    config.mkdir(exist_ok=True)
    return types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=config, root=tmp_path))


def test_k6_plans_once_and_again_only_after_k1(tmp_path, monkeypatch):
    from modules import song_db

    queue = types.SimpleNamespace(files=tmp_path / "files")
    context = _context(tmp_path)
    made = []
    lines = [{"appear": 1.0, "vanish": 3.0, "words": [{"text": "a"}]},
             {"appear": 5.0, "vanish": 7.0, "words": [
                 {"text": "b", "differs": True}]}]

    def rest(queue, folder, cancelled, context):
        made.append(1)
        return {"karafun/x.mp4": {"video": Path(folder) / "karafun/x.mp4",
                                  "lines": lines, "wanted": {1}}}

    monkeypatch.setattr(k6, "rest_videos", rest)
    first = k6.plan(queue, "1.0.155", tmp_path / "videos", context)
    again = k6.plan(queue, "1.0.155", tmp_path / "videos", context)
    assert made == [1]                         # read once
    assert again["karafun/x.mp4"]["wanted"] == {1}
    assert again["karafun/x.mp4"]["lines"][0] == {}      # only the wanted
    assert again["karafun/x.mp4"]["known"] == [["a"], ["b"]]
    assert first["karafun/x.mp4"]["gaps"] == again["karafun/x.mp4"]["gaps"]
    # K.1 put its finishes in the register: planned anew
    db = song_db.connect(song_db.path_of(context.paths.config_dir))
    song_db.set_meta(db, "k1_registered", 123)
    db.close()
    k6.plan(queue, "1.0.155", tmp_path / "videos", context)
    assert made == [1, 1]


def test_what_came_back_is_kept_per_video(tmp_path) -> None:
    queue = types.SimpleNamespace(files=tmp_path / "files")
    k6.keep_row(queue, "v1", {"name": "a.mp4", "row": {"lines": 3}})
    k6.keep_row(queue, "v1", {"name": "b", "rest": True, "row": {}})
    found = k6.kept_rows(queue, "v1")
    assert found["a.mp4"]["row"] == {"lines": 3} and found["b"]["rest"]
    assert k6.kept_rows(queue, "v2") == {}


def test_a_start_of_k6_lists_nothing_and_reads_nothing_over() -> None:
    source = Path(k6.__file__).read_text(encoding="utf-8")
    block = source[source.index("def run(context"):]
    assert "rest = plan(queue, version, videos_folder, context" in block
    assert "done_before = kept_rows(queue, version)" in block
    assert 'if answer.get("replayed") and before is not None:' in block
    assert "os.scandir(folder)" in block


def test_the_lists_come_from_the_library(tmp_path, monkeypatch) -> None:
    from modules import cdg_truth, karafun_check, case_rules

    config = tmp_path / "KaraokeTool" / "config"
    config.mkdir(parents=True)
    monkeypatch.setattr(case_rules, "PROGRAM_CONFIG", config)
    from modules import song_db

    path = song_db.path_of(config)
    db = lib.connect(path)
    media = tmp_path / "kt_media"
    with db:
        lib.put(db, [[str(media / "karaokevideo" / "karafun" / "A - B.mp4"),
                      1, 1.0, "", ""],
                     [str(media / "karaokevideo" / "karaokecd" / "C - D.cdg"),
                      1, 1.0, "", ""]])
    db.close()
    videos = karafun_check.karafun_videos(media / "karaokevideo")
    assert videos == [media / "karaokevideo" / "karafun" / "A - B.mp4"]
    assert cdg_truth.cd_files(media / "karaokevideo") == [
        media / "karaokevideo" / "karaokecd" / "C - D.cdg"]
    # nothing known there: listed, as before
    assert lib.paths_under(tmp_path / "elsewhere", ("cdg",)) is None


def test_the_look_for_new_files_brings_the_library_in_step() -> None:
    from modules import cdg_watch

    source = Path(cdg_watch.__file__).read_text(encoding="utf-8")
    assert "library.sync(context)" in source
    json.dumps({})


def test_the_version_of_the_last_reading_is_kept(tmp_path) -> None:
    from modules import song_db

    path = tmp_path / "kt_songs.db"
    song_db.tick(path, song_db.KARAFUN, "karafun/x.mp4", version="1.0.200")
    song_db.tick(path, song_db.KARAFUN, "karafun/x.mp4", version="1.0.217")
    db = song_db.connect(path)
    assert db.execute("SELECT version FROM discs").fetchall()[0][0] == \
        "1.0.217"                                   # only the last
    root = Path(song_db.__file__).resolve().parents[1] / "modules"
    assert "version=__version__" in (root / "cd_collection.py").read_text(
        encoding="utf-8")
    assert '"version": __version__' in (root / "karafun_check.py").read_text(
        encoding="utf-8")
