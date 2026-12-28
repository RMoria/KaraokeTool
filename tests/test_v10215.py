"""v1.0.215: the library (M.5), a script on a helper (E.17), the cards of
the helpers judged."""
from __future__ import annotations

import json
import types

from modules import helper_cards as hc
from modules import helper_script as hs
from modules import library as lib


M = r"\\10.0.0.242\g\kt_media"


def test_what_a_file_is() -> None:
    assert lib.kind_of(M + r"\karaokecd_read\ABBA - SOS.cdg") == "100"
    assert lib.kind_of(M + r"\karaokecd_read\ABBA - SOS.mp3") is None
    assert lib.kind_of(M + r"\karafun_read\ABBA - SOS.timing.json") == "100"
    assert lib.kind_of(M + r"\karaokevideo\karaokecd\A - B.cdg") == "cdg"
    assert lib.kind_of(M + r"\cd_collectie\SC8125-03 - A - B.cdg") == "cdg"
    assert lib.kind_of(M + r"\karaokevideo\karafun\A - B.mp4") == "karafun"
    assert lib.kind_of(M + r"\karaokevideo\nl\A - B.mp4") == "video"
    assert lib.kind_of(M + r"\_to_delete\karaokevideo\x\A - B.mp4") is None


def test_names_and_one_song_for_its_versions() -> None:
    assert lib.names_of(r"x\SC8125-03 - ABBA - SOS [SC Karaoke].cdg") == (
        "ABBA", "SOS")
    assert lib.names_of(r"x\Beatles, The - Help (2).mp4") == (
        "Beatles, The", "Help")
    assert lib.key_of("Beatles, The", "Help!") == \
        lib.key_of("The Beatles", "Help") == "beatles - help"


def rows(*paths):
    return [[path, 10, 1.0, "", ""] for path in paths]


def test_the_best_version_and_a_dutch_artist(tmp_path) -> None:
    db = lib.connect(tmp_path / "kt_songs.db")
    with db:
        db.execute("INSERT INTO discs (place, name, language) VALUES "
                   "('collection', 'andre hazes - zij gelooft in mij.cdg', "
                   "'nl'), ('collection', 'andre hazes - de vlieger.cdg', "
                   "'nl')")
        touched = lib.put(db, rows(
            M + r"\karaokevideo\karafun\Andre Hazes - Zij Gelooft In Mij.mp4",
            M + r"\cd_collectie\Andre Hazes - Zij Gelooft In Mij.cdg",
            # v1.0.337: one Dutch song makes no Dutch artist, most do
            M + r"\cd_collectie\Andre Hazes - De Vlieger.cdg",
            M + r"\karaokevideo\karafun\Andre Hazes - Ain't No Sunshine.mp4",
            M + r"\karaokecd_read\ABBA - SOS.cdg"))
        lib.settle(db, touched)
    songs = {row[0]: (row[1], row[2]) for row in db.execute(
        "SELECT key, best, language FROM song")}
    assert songs["andre hazes - zij gelooft in mij"] == ("cdg", "nl")
    # a Dutch artist: his English song is Dutch too
    assert songs["andre hazes - ain t no sunshine"][1] == "nl"
    assert songs["abba - sos"] == ("100", "")
    assert db.execute("SELECT background FROM file WHERE kind='cdg'"
                      ).fetchone()[0] == 1
    with db:
        lib.settle(db, lib.drop(db, [M + r"\karaokecd_read\ABBA - SOS.cdg"]))
    assert "abba - sos" not in {row[0] for row in db.execute(
        "SELECT key FROM song")}


def test_a_move_to_100_follows_at_once(tmp_path, monkeypatch) -> None:
    media = tmp_path / "kt_media"
    (media / "karaokevideo" / "karaokecd").mkdir(parents=True)
    (media / "karaokecd_read").mkdir()
    old = media / "karaokevideo" / "karaokecd" / "ABBA - SOS.cdg"
    old.write_bytes(b"c")
    db_path = tmp_path / "kt_songs.db"
    lib.connect(db_path).close()
    assert lib.touch(old, db_path=db_path) == 1
    new = media / "karaokecd_read" / "ABBA - SOS.cdg"
    old.replace(new)
    (media / "karaokecd_read" / "ABBA - SOS.mp3").write_bytes(b"m")
    (media / "karaokecd_read" / "ABBA - SOS.timing.json").write_text("{}")
    lib.touch(old, new, db_path=db_path)
    db = lib.connect(db_path)
    found = db.execute("SELECT kind, sound, timing FROM file WHERE "
                       "status='present'").fetchall()
    assert [tuple(row) for row in found] == [(
        "100", str(new.with_suffix(".mp3")),
        str(media / "karaokecd_read" / "ABBA - SOS.timing.json"))]
    assert db.execute("SELECT best FROM song").fetchone()[0] == "100"


def test_the_listing_and_the_sync(tmp_path, monkeypatch) -> None:
    from modules import storage_host

    media = tmp_path / "kt_media"
    (media / "karaokevideo" / "karafun").mkdir(parents=True)
    (media / "karaokevideo" / "karafun" / "A - B.mp4").write_bytes(b"v")
    (media / "karaokevideo" / "karafun" / "notes.txt").write_text("x")
    listed = lib.lib_listing(str(media))["files"]
    assert [row[0] for row in listed] == [
        str(media / "karaokevideo" / "karafun" / "A - B.mp4")]
    assert "lib_listing" in storage_host.TASKS
    root = tmp_path / "KaraokeTool"
    (root / "config").mkdir(parents=True)
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        root=root, config_dir=root / "config"))
    monkeypatch.setattr(lib, "media_of", lambda context: media)
    monkeypatch.setattr(storage_host, "ask", lambda *a, **k: None)
    lib._SYNCED["at"] = 0.0
    found = lib.sync(context)
    assert found["files"] == 1 and found["new"] == 1 and found["songs"] == 1
    # v1.0.218: no list beside the register any more
    assert not (root / "nakijken" / "library" / "library.csv").exists()
    assert lib.sync(context) == {}                 # just done: not again
    assert lib.sync(context, fresh_s=0)["new"] == 0   # only what changed


def test_the_program_tells_the_library() -> None:
    from pathlib import Path

    root = Path(lib.__file__).resolve().parents[1]
    for name in ("modules/cdg_done.py", "modules/video_check.py",
                 "private/karafun_download/__init__.py"):
        path = root / name
        if path.exists():
            assert "library.move(" in path.read_text(encoding="utf-8")
    assert "_library.keep_in_step(context)" in (
        root / "modules" / "gui.py").read_text(encoding="utf-8")


def test_a_script_runs_on_a_helper(monkeypatch) -> None:
    from modules import experiments, proc, storage_host

    seen = {}

    def run(command, **kwargs):
        seen.update(kwargs)
        return types.SimpleNamespace(
            stdout='work\nRESULT{"gain": 1.5}\n', stderr="", returncode=0)

    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "-1")
    monkeypatch.setattr(proc, "run", run)
    found = hs.script("print(1)", card=True)
    assert found["result"] == {"gain": 1.5} and found["code"] == 0
    assert "CUDA_VISIBLE_DEVICES" not in seen["env"]
    assert "script" in storage_host.TASKS
    assert "E.17" in [action.code for action in experiments.actions()]


def test_the_cards_judged() -> None:
    pav = hc.judge({"name": "NVIDIA GeForce GTX 1650", "driver": "621.01",
                    "memory_mb": "4096", "compute": "7.5"})
    assert pav["works"] and not pav["better"]
    assert "no tensor cores" in pav["why"]
    rtx = hc.judge({"name": "NVIDIA GeForce RTX 3060", "driver": "560.70",
                    "memory_mb": "12288", "compute": "8.6"})
    assert rtx["works"] and rtx["better"]
    old = hc.judge({"name": "GeForce GT 730", "driver": "475.14",
                    "memory_mb": "2048", "compute": "3.5"})
    assert not old["works"]
    assert "card_facts" in __import__("modules.storage_host").storage_host \
        .TASKS


def test_the_cards_of_helpers_not_known_are_asked(tmp_path, monkeypatch):
    from modules import download_route

    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=tmp_path))
    monkeypatch.setattr(hc, "with_card", lambda context: ["Pav", "New"])
    (tmp_path / hc.FILE).write_text(json.dumps({"Pav": {"cards": []}}))
    asked = []

    def run(context, jobs, cancelled, on_answer, wait_s, code=""):
        asked.extend(job["for"] for job in jobs)
        for job in jobs:
            on_answer({"job": job, "result": {"result": {"cards": [
                {"name": "RTX 4070", "driver": "560.1",
                 "memory_mb": "12282", "compute": "8.9"}]}}})

    monkeypatch.setattr(download_route, "_run", run)
    known = hc.check(context)
    assert asked == ["New"]
    assert known["New"]["cards"][0]["better"]
