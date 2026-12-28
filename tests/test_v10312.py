"""v1.0.312: the language models on the storage's own disk on Pav; the
backup of the originals to F: every day at 04:00; a busy supervision is
no sleep; after the Haiku review a word still open is the lyrics'
word."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


# -- the models on the storage's disk -------------------------------------------

def test_no_storage_disk_here() -> None:
    from modules import storage_disk

    assert storage_disk.models_home() is None
    assert not storage_disk.backup_here()


def test_models_moved_once(tmp_path, monkeypatch) -> None:
    from modules import storage_disk
    from tools import llm_host

    old = tmp_path / "c" / "llm_cache"
    (old / "llama").mkdir(parents=True)
    (old / "model.gguf").write_text("m", encoding="utf-8")
    monkeypatch.setattr(llm_host, "CACHE", old)
    monkeypatch.setattr(storage_disk, "models_home",
                        lambda: tmp_path / "g" / "kt_models")
    monkeypatch.setattr(llm_host, "phase", lambda text: None)
    new = llm_host.models_on_storage()
    assert new == tmp_path / "g" / "kt_models" / "llm_cache"
    assert (new / "model.gguf").read_text(encoding="utf-8") == "m"
    assert (new / "llama").is_dir() and not old.exists()
    assert llm_host.CACHE == new
    assert llm_host.models_on_storage() == new


def test_models_stay_elsewhere(tmp_path, monkeypatch) -> None:
    from modules import storage_disk
    from tools import llm_host

    monkeypatch.setattr(llm_host, "CACHE", tmp_path / "llm_cache")
    monkeypatch.setattr(storage_disk, "models_home", lambda: None)
    assert llm_host.models_on_storage() == tmp_path / "llm_cache"


def test_move_keeps_what_is_there(tmp_path) -> None:
    from modules import storage_disk

    (tmp_path / "old").mkdir()
    (tmp_path / "old" / "a").write_text("old", encoding="utf-8")
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "a").write_text("new", encoding="utf-8")
    assert storage_disk.move_into(tmp_path / "old", tmp_path / "new") == []
    assert (tmp_path / "new" / "a").read_text(encoding="utf-8") == "new"


# -- the daily backup -----------------------------------------------------------

def test_backup_command_never_mirrors(tmp_path) -> None:
    from modules import storage_disk

    args = storage_disk.command("cd_collectie", tmp_path / "b.log")
    assert args[0] == "robocopy"
    assert "/MIR" not in args and "/PURGE" not in args
    assert "_to_delete" in args and "*.part" in args
    assert args[1].endswith("cd_collectie") and \
        "kt_backup" in args[2]


def test_backup_once(tmp_path, monkeypatch) -> None:
    from modules import storage_disk

    monkeypatch.setattr(storage_disk, "STORAGE", str(tmp_path / "g"))
    monkeypatch.setattr(storage_disk, "BACKUP", str(tmp_path / "f"))
    for name in ("cd_collectie", "video_clips"):
        (tmp_path / "g" / "kt_media" / name).mkdir(parents=True)
    (tmp_path / "f" / "kt_backup").mkdir(parents=True)
    seen = []

    def run(args):
        seen.append(args[1])
        return 8 if args[1].endswith("video_clips") else 1

    done = storage_disk.backup_once(now=0.0, run=run)
    assert len(seen) == 2
    assert done["failed"] == ["video_clips"]
    state = json.loads((tmp_path / "f" / "kt_backup" /
                        storage_disk.STATE).read_text(encoding="utf-8"))
    assert state["codes"] == {"cd_collectie": 1, "video_clips": 8}


def test_backup_at_four(monkeypatch) -> None:
    from modules import storage_disk

    monkeypatch.setattr(storage_disk, "backup_here", lambda: True)
    monkeypatch.setattr(storage_disk, "backup_once",
                        lambda now: {"codes": {"a": 1}, "failed": [],
                                     "log": "x"})
    start = time.mktime((2026, 12, 23, 13, 0, 0, 0, 0, -1))
    waited, said = [], []
    assert storage_disk.keep_backup(said.append, wait=waited.append,
                                    now=lambda: start, once=True)
    four = time.mktime((2026, 12, 24, 4, 0, 0, 0, 0, -1))
    assert abs(waited[0] - (four - start)) < 1.0
    assert len(said) == 1


# -- a busy supervision is no sleep ---------------------------------------------

def test_busy_is_no_sleep(monkeypatch) -> None:
    from tools import helper

    said = []
    monkeypatch.setattr(helper, "_tell", said.append)
    seen = [1000.0, 50.0]
    assert not helper._noticed_sleep(seen, now=1000.0 + 600,
                                     awake=50.0 + 600)
    assert not said
    assert helper._noticed_sleep(seen, now=1600.0 + 900, awake=660.0)
    assert "15" in said[0]


# -- the lyrics win after the Haiku review --------------------------------------

def _disc():
    return {"lines": [{"start": 1.0, "words": [
        {"text": "lonely", "x0": 10, "x1": 40, "differs": "only",
         "start": 1.0, "end": 1.5}]}]}


def test_cd_lyrics_after_review(tmp_path) -> None:
    from modules import open_words

    song = _disc()
    assert open_words.cd_settle(song, {"answers": {}}) == 0
    assert song["lines"][0]["words"][0]["text"] == "lonely"
    assert open_words.cd_settle(song, {"answers": {}, "reviewed": True}) == 1
    word = song["lines"][0]["words"][0]
    assert word["text"] == "only" and word["read"] == "lonely"
    assert word["confirmed"] == "lyrics_after_review"
    assert "differs" not in word


def test_reviewed_by_haiku(tmp_path) -> None:
    from modules import open_words

    base = open_words.home(tmp_path)
    name = open_words._file_name(open_words.CD, "x")
    for folder in ("answers_llm", "answers_haiku"):
        (base / folder).mkdir(parents=True)
    (base / "answers_llm" / name).write_text(
        json.dumps({"answers": {"1.00:10": {"choice": "lonely"}}}),
        encoding="utf-8")
    assert not open_words.answers(tmp_path, open_words.CD, "x")["reviewed"]
    (base / "answers_haiku" / name).write_text(
        json.dumps({"answers": {}}), encoding="utf-8")
    assert open_words.answers(tmp_path, open_words.CD, "x")["reviewed"]


def test_video_lyrics_after_review() -> None:
    from modules import open_words

    lines = [{"appear": 2.0, "words": [
        {"text": "fire", "differs": "life"},
        {"text": "night", "confirmed": "lyrics"},
        {"text": "zon"}]}]
    assert open_words.video_settle(lines, {}, None, reviewed=True) == 1
    words = lines[0]["words"]
    assert words[0]["text"] == "life" and \
        words[0]["confirmed"] == "lyrics_after_review"
    assert not words[2].get("confirmed")
