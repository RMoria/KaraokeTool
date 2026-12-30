"""v1.0.339: Kate, the karaoke player, and K.1's rounds in portions."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "parts" / "kate" / "web"
MEDIA = "\\\\10.0.0.1\\g\\kt_media\\"


def test_version():
    from modules import __version__

    assert __version__


def _register(tmp_path, rows):
    from modules import library

    path = tmp_path / "data" / "kt_songs.db"
    db = library.connect(path)
    for number, (artist, title, kind, place, name, sound, timing) in \
            enumerate(rows):
        key = library.key_of(artist, title)
        db.execute("INSERT OR IGNORE INTO artist (key, name) VALUES (?, ?)",
                   (library.artist_norm(artist), artist))
        db.execute("INSERT OR IGNORE INTO song (key, artist_key, title, "
                   "language, updated) VALUES (?, ?, ?, 'nl', 1)",
                   (key, library.artist_norm(artist), title))
        base = MEDIA + place + "\\"
        db.execute("INSERT INTO file (path, song_key, name, place, kind, "
                   "sound, timing, updated) VALUES (?,?,?,?,?,?,?,?)",
                   (base + name, key, name, place, kind,
                    base + sound if sound else "",
                    base + timing if timing else "", number))
    db.commit()
    return db


ROWS = [
    ("André Hazes", "De Vlieger", "karafun", "karafun", "v.mp4", "", ""),
    ("André Hazes", "De Vlieger", "100", "karaokecd_read", "v.cdg", "v.mp3",
     "v.timing.json"),
    ("André Hazes", "De Vlieger", "cdg", "cd_collectie", "v2.cdg", "v2.mp3",
     ""),
    ("Queen", "Bohemian Rhapsody", "karafun", "karafun", "q.mp4", "", ""),
    ("Normaal", "Alleen mp3", "mp3", "carnaval_mp3", "n.mp3", "", ""),
    ("Normaal", "Teruggezet", "100", "_teruggezet_20261109",
     "t.timing.json", "t.mp3", "t.timing.json"),
]


def test_the_songs_that_can_be_sung(tmp_path):
    from parts import kate

    db = _register(tmp_path, ROWS)
    found = {row["t"]: row for row in kate.songs(
        db, {"andré hazes": ["Andre Haazes"]})}
    assert set(found) == {"De Vlieger", "Bohemian Rhapsody"}
    song = found["De Vlieger"]
    assert [version["kind"] for version in song["v"]] == ["100", "cdg",
                                                          "bought"]
    assert song["v"][0]["parts"] == {
        "sound": "karaokecd_read/v.mp3",
        "timing": "karaokecd_read/v.timing.json"}
    assert song["x"] == "Andre Haazes" and song["n"] == 3


class FakeSite:
    def __init__(self):
        self.epoch, self.puts, self.answers = "a", [], []
        self.back = {"at": 100, "asked": [], "missed": [], "fixes": [],
                     "requests": []}

    def ask(self, action, data=None, **values):
        if action == "sync_state":
            return {"epoch": self.epoch}
        if action == "sync_put":
            self.puts.append(data)
        elif action == "sync_get":
            return self.back
        elif action == "sync_requests":
            self.answers += data["requests"]
        return {"ok": True}


def test_only_what_changed_is_sent(tmp_path):
    from parts import kate

    db, site = _register(tmp_path, ROWS), FakeSite()
    known = kate._known(tmp_path / "data")
    assert kate.send_songs(db, known, site, rest_s=0) == {"sent": 2,
                                                          "gone": 0}
    assert kate.send_songs(db, known, site, rest_s=0)["sent"] == 0
    db.execute("UPDATE song SET title='Vlieger', updated=2 WHERE title="
               "'De Vlieger'")
    db.execute("UPDATE file SET status='gone', updated=99 WHERE name="
               "'q.mp4'")
    assert kate.send_songs(db, known, site, rest_s=0) == {"sent": 1,
                                                          "gone": 1}
    # another database on the site: all of it again
    site.epoch = "b"
    assert kate.send_songs(db, known, site, rest_s=0)["sent"] == 1


def test_what_comes_back(tmp_path):
    from parts import kate

    db, site = _register(tmp_path, ROWS), FakeSite()
    known = kate._known(tmp_path / "data")
    config = tmp_path / "config"
    config.mkdir()
    (config / "voorrang.txt").write_text("# uitleg\n", encoding="utf-8")
    request = {"customer": "De Zangers", "link": "", "lyrics": "la la",
               "state": "approved", "votes": 2, "at": 5}
    site.back = {"at": 100, "missed": [{"text": "hazes", "day": "2026-12-27",
                                       "times": 3}], "fixes": [],
                 "asked": [{"customer": "De Zangers", "song_key": "x",
                            "day": "2026-12-27", "asked": 2, "sung": 1}],
                 "requests": [
                     dict(request, id=1, artist="Queen",
                          title="Bohemian Rhapsody"),
                     dict(request, id=2, artist="Normaal", title="Nieuw")]}
    kate.take_back(db, known, site, config, tmp_path / "keep")
    assert db.execute("SELECT asked, sung FROM kate_asked").fetchone()[:] \
        == (2, 1)
    assert [(row["id"], row["state"]) for row in site.answers] == [
        (1, "done"), (2, "making")]
    assert (config / "voorrang.txt").read_text(encoding="utf-8") == \
        "# uitleg\nNormaal - Nieuw\n"
    assert (tmp_path / "keep" / "Normaal - Nieuw.txt").exists()
    # no names of singers anywhere in the register
    schema = " ".join(row[0] or "" for row in db.execute(
        "SELECT sql FROM sqlite_master WHERE name LIKE 'kate%'"))
    assert "singer" not in schema


def test_a_wish_is_put_in_line_once(tmp_path):
    from parts import kate

    assert kate.put_in_line(tmp_path, "A - B")
    assert not kate.put_in_line(tmp_path, "A - B")
    assert kate._wish({"artist": "#x", "title": "y\nz"}) == "x - y z"


def test_the_files_for_the_server(tmp_path):
    from modules import plugins
    from parts import kate, relay

    plugins.registry()
    raw = {"url": "https://x/", "key": "geheim", "server": {}}
    known = kate._known(tmp_path)
    target = kate.put_ready(raw, relay, tmp_path, known, tmp_path)
    assert (target / "kt_server_setup.sh").exists()
    assert (target / "kate" / "index.php").exists()
    names = json.loads((target / "kate" / "names.json").read_text(
        encoding="utf-8"))
    assert "TitanOne-Regular" in names["fonts"] and names[kate.BOUGHT]
    assert "geheim" not in (target / "config.php").read_text()
    script = (target / "kt_server_setup.sh").read_text(encoding="utf-8")
    assert "@" + "relay_sh" not in script
    if shutil.which("bash"):
        assert subprocess.run(["bash", "-n", str(
            target / "kt_server_setup.sh")]).returncode == 0
    assert kate.put_ready(raw, relay, tmp_path, known, tmp_path) is None


def test_every_text_of_the_pages_in_both_languages():
    import re

    text = (WEB / "texts.js").read_text(encoding="utf-8")
    dutch, english = text.split("const EN = {")
    find = re.compile(r"(\w+): '")
    dutch, english = set(find.findall(dutch)), set(find.findall(
        english.split("const TEXTS")[0]))
    assert dutch == english
    for path in [*WEB.glob("*.js"),
                 *(WEB.parent / "app" / "screens").glob("*.js")]:
        used = re.findall(r"\bt\('(\w+)'\)", path.read_text(
            encoding="utf-8"))
        assert set(used) <= dutch, path.name


# -- K.1's finishing rounds ---------------------------------------------------

def test_the_finishing_rounds_go_out_in_portions(tmp_path, monkeypatch):
    from modules import video_check, work_queue

    queue = work_queue.Queue(tmp_path / "q").ensure()
    items = [{"key": f"{n}.mp4", "read": {"lines": []}, "artist": "A",
              "title": str(n), "readers": {"big": "x" * 5000},
              "lyrics": None, "cd": None}
             for n in range(video_check.FINISH_BATCH *
                            (video_check.FINISH_READY + 5))]
    seen = {}

    def run_jobs(_queue, jobs, _version, _handlers, on_answer, _cancelled,
                 feed=None, **_more):
        seen["first"] = len(jobs)
        assert len(json.dumps(jobs[0])) < 5000
        video = jobs[0]["payload"]["videos"][0]
        along = json.loads((queue.root / video["along"]).read_text(
            encoding="utf-8"))
        assert along["readers"] and along["lyrics"] is None
        assert "readers" not in video
        assert feed() == []                 # enough is out
        waiting = list(jobs)
        seen["all"] = len(jobs)
        while waiting:
            on_answer({"job": waiting.pop(0), "result": {}})
            more = feed()
            seen["all"] += len(more or ())
            waiting += more or ()
        assert feed() is None

    monkeypatch.setattr(work_queue, "run_jobs", run_jobs)
    video_check.finish_on_helpers(queue, "v", items, lambda *_a: None,
                                  lambda: False, lambda *_a: None)
    assert seen["first"] == video_check.FINISH_READY
    assert seen["all"] == video_check.FINISH_READY + 5


def test_the_pages_of_a_sheet_without_listing_the_folder(tmp_path):
    from modules import video_check

    for name in ("A [SF]_1.png", "A [SF]_2.png", "A [SF]_x.png"):
        (tmp_path / name).touch()
    assert [path.name for path in video_check.sheet_pages(
        tmp_path / "A [SF].png")] == ["A [SF]_1.png", "A [SF]_2.png"]


def test_a_waiting_round_is_read_once(tmp_path, monkeypatch):
    from modules import llm_cpu, work_queue

    queue = work_queue.Queue(tmp_path / "q").ensure()
    for number in range(3):
        (queue.jobs / f"{number}.json").write_text(json.dumps(
            {"id": str(number), "label": "C.19", "needs": ["ffmpeg"],
             "for": "PC1" if number == 2 else ""}), encoding="utf-8")
    assert llm_cpu.waiting_jobs(queue)[0] == 2
    monkeypatch.setattr(json, "loads", lambda *_a, **_k: 1 / 0)
    assert llm_cpu.waiting_needs(queue) == [{"ffmpeg"}, {"ffmpeg"}]
    (queue.jobs / "1.json").unlink()
    assert len(llm_cpu.waiting_needs(queue)) == 1


