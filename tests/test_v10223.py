"""v1.0.223: the web site shows the songs in numbers to whoever opens it
without a code - counts only, no makers, no file or computer names."""
from __future__ import annotations

import json
import shutil
import subprocess
import time
import types
from pathlib import Path

import pytest

from modules import library as lib
from modules import site_stats

M = r"\\10.0.0.242\g\kt_media"
ROOT = Path(__file__).resolve().parents[1]
PHP = ROOT / "parts" / "relay" / "web_relay" / "index.php"


def _db(tmp_path):
    db = lib.connect(tmp_path / "kt_songs.db")
    with db:
        lib.settle(db, lib.put(db, [[M + path, 1, 1.0, "", ""] for path in (
            r"\karaokecd_read\ABBA - SOS.cdg",
            r"\karaokevideo\karaokecd\ABBA - Waterloo.cdg",
            r"\karaokevideo\karafun\Queen - Bohemian Rhapsody.mp4",
            r"\karaokevideo\karafun\KaraFun - About KaraFun !.mp4",
            r"\karaokevideo\other\Adele - Hello.mp4")]))
        lib.event(db, "x", "moved_100")
    return db


def test_counts_without_makers(tmp_path) -> None:
    data = site_stats.collect(_db(tmp_path), [
        {"worker": "Pav-cpu", "state": "working"},
        {"worker": "Pav-extra1", "state": "waiting"}],
        [{"code": "K.6", "state": "running", "done": 3, "total": 9}])
    assert data["songs"] == 5
    assert dict(data["songs_by_kind"]) == {"100%": 1, "CD+G": 1,
                                           "karaoke-video": 3}
    assert data["to_100_days"][-1][1] == 1
    assert (data["helpers"], data["lanes"], data["busy_lanes"]) == (1, 2, 1)
    assert data["tests"] == [{"code": "K.6", "done": 3, "total": 9}]
    text = json.dumps(data).lower()
    assert "karafun" not in text and "pav" not in text and ".mp4" not in text
    assert "kt_media" not in text


def test_the_program_puts_them_on_the_site(tmp_path, monkeypatch) -> None:
    relay = pytest.importorskip("parts.relay")
    put = {}

    class Storage:
        def __init__(self, folder):
            self.folder = folder

        def reachable(self):
            return True

        def put_bytes(self, path, data):
            put[path] = data

    monkeypatch.setattr(relay, "program_config",
                        lambda root: {"url": "https://x/", "key": "k"})
    monkeypatch.setattr(relay, "storage_folder", lambda config: tmp_path)
    monkeypatch.setattr(relay, "Storage", Storage)
    monkeypatch.setattr(relay, "away", lambda config: False)
    monkeypatch.setattr(site_stats, "gather", lambda context: {"songs": 5})
    from modules import plugins

    monkeypatch.setattr(plugins, "registry",
                        lambda: types.SimpleNamespace(relay=relay))
    assert site_stats.publish(object())
    assert json.loads(put[site_stats.FILE]) == {"songs": 5}
    # the helpers' relay code is not changed for it (no helper update)
    assert "site_stats" not in Path(relay.__file__).read_text(
        encoding="utf-8")


@pytest.mark.skipif(shutil.which("php") is None or not PHP.exists(),
                    reason="no php or no private part")
def test_the_page_without_a_code(tmp_path) -> None:
    site = tmp_path / "site"
    data = tmp_path / "data"
    (data / "kt_data").mkdir(parents=True)
    site.mkdir()
    shutil.copy(PHP, site / "index.php")
    (site / "config.php").write_text(
        f"<?php\nconst KT_DATA = '{data.as_posix()}';\n"
        "const KT_MAIN_KEY_SHA256 = 'x';\n")
    stats = site_stats.collect(_db(tmp_path), [], [])
    (data / site_stats.FILE).write_text(json.dumps(stats))

    def ask(query: str) -> tuple[str, str]:
        script = (f"$_GET = []; parse_str('{query}', $_GET); "
                  "$_SERVER['REQUEST_METHOD'] = 'GET'; "
                  "$_SERVER['HTTP_ACCEPT_LANGUAGE'] = 'nl'; "
                  f"chdir('{site.as_posix()}'); "
                  f"include '{(site / 'index.php').as_posix()}';")
        done = subprocess.run(["php", "-r", script], capture_output=True,
                              text=True, timeout=60)
        return done.stdout, done.stderr

    page, _err = ask("")
    assert "de liedjes in cijfers" in page and "CD+G" in page
    assert "karafun" not in page.lower()
    page, _err = ask("k=wrong")
    assert "Not Found" in page
    page, _err = ask("a=ping")
    assert "Not Found" in page
