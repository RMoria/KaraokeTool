"""v1.0.367: C.26 - the versions to sing along with, kept and made; three
of them in Kate; outros; real names by LRCLIB."""
from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
import wave as waves
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_v10341 import _php, base  # noqa: F401 - the database
from test_v10366 import _music, _songs

ROOT = Path(__file__).resolve().parents[1]


def test_version() -> None:
    from modules import __version__

    assert __version__ == "1.0.367"


def _tone(path: Path, hertz: float, loud: float, seconds: float = 4.0,
          rate: int = 44100, channels: int = 1) -> Path:
    import numpy as np

    at = np.arange(int(seconds * rate)) / rate
    sound = (np.sin(2 * np.pi * hertz * at) * loud * 32767).astype("<i2")
    path.parent.mkdir(parents=True, exist_ok=True)
    with waves.open(str(path), "wb") as out:
        out.setnchannels(channels)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(np.repeat(sound, channels).tobytes())
    return path


def _strength(path: Path, hertz: float) -> float:
    import numpy as np

    from modules import ffmpeg, proc

    raw = proc.run([ffmpeg.find_executable("ffmpeg"), "-v", "error", "-i",
                    str(path), "-ac", "1", "-ar", "44100", "-f", "s16le",
                    "-"], text=False).stdout
    sound = np.frombuffer(raw, "<i2")[22050:22050 + 88200] / 32767
    at = np.arange(len(sound)) / 44100
    return 2 * abs(np.mean(sound * np.exp(-2j * np.pi * hertz * at)))


def test_the_three_versions(tmp_path, monkeypatch) -> None:
    from modules import carnaval_listen as c, ffmpeg, result_store
    from modules import separation, sing_along as s

    if ffmpeg.find_executable("ffmpeg") is None:
        pytest.skip("no ffmpeg here")
    monkeypatch.setattr(result_store, "get_stems", lambda *_a: None)
    monkeypatch.setattr(s, "LEAVE_BYTES", 0)
    monkeypatch.setattr(s, "ROOM_MB", 0)
    song = tmp_path / "carnaval_read" / "A - B.mp3"
    ffmpeg.encode_mp3(_tone(tmp_path / "x.wav", 440, 0.3), song, 44100, 2,
                      bitrate=128000)
    times = []

    def separate(_wav, work, _way):
        times.append(1)
        return {"vocals": _tone(Path(work) / "v.wav", 700, 0.5, channels=2),
                "instrumental": _tone(Path(work) / "i.wav", 300, 0.4,
                                      channels=2)}
    monkeypatch.setattr(separation, "separate_way", separate)
    ask = [[str(song), True], [str(tmp_path / "away.mp3"), True]]
    assert s.on_disk(ask, make=False) == {"lacks": ask[:1]}
    assert s.lacks(song, True) == ["voice", "karaoke", "soft"]
    made = s.on_disk(ask)
    assert made == {"done": [str(song)], "failed": {}, "looked": 2}
    assert c.voice_place(song).is_file() and c.karaoke_place(song).is_file()
    soft = s.soft_place(song)
    assert _strength(soft, 300) == pytest.approx(0.4, abs=0.03)
    assert _strength(soft, 700) == pytest.approx(0.5 * s.SOFT, abs=0.015)
    assert not list(tmp_path.rglob("*.part.mp3"))
    # all there: nothing is made again; the karaoke version anew: only soft
    assert s.lacks(song, True) == []
    import os

    later = soft.stat().st_mtime + 60
    os.utime(c.karaoke_place(song), (later, later))
    assert s.lacks(song, True) == ["soft"] and s.lacks(song, False) == []
    s.on_disk(ask)
    assert len(times) == 1
    # and they go where the song goes
    c.follow_karaoke(song, tmp_path / "elsewhere")
    assert (tmp_path / "elsewhere" / "soft" / song.name).is_file()


def test_the_disk_stays_free(tmp_path, monkeypatch) -> None:
    from modules import sing_along as s

    song = tmp_path / "A - B.mp3"
    song.write_bytes(b"x")
    monkeypatch.setattr(s, "LEAVE_BYTES", 10 ** 18)
    assert s.on_disk([[str(song), True]])["full"]
    monkeypatch.setattr(s, "LEAVE_BYTES", 0)
    monkeypatch.setattr(s, "ROOM_MB", 10 ** 9)
    assert s.on_disk([[str(song), True]])["no_room"]


def test_discs_with_their_singer() -> None:
    from modules import sing_along as s

    for name in ("A - B (with vocals) [X].cdg", "A - B (Vocals).cdg",
                 "A - B (wvocal).cdg"):
        assert s.with_singer(name), name
    for name in ("A - B (With Backing Vocals).cdg", "A - B (no vocals "
                 "version).cdg", "A - B (Without Backing Vocals).cdg",
                 "A - Vocals.cdg"):
        assert not s.with_singer(name), name


def _register(rows) -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.executescript(
        "CREATE TABLE artist (key TEXT, name TEXT, updated REAL);"
        "CREATE TABLE song (key TEXT, artist_key TEXT, title TEXT, language "
        "TEXT, updated REAL);"
        "CREATE TABLE file (path TEXT, song_key TEXT, name TEXT, place TEXT,"
        "kind TEXT, sound TEXT, timing TEXT, status TEXT, double_of TEXT, "
        "updated REAL);")
    for key, place, kind, path, sound, timing in rows:
        db.execute("INSERT OR IGNORE INTO song VALUES (?, 'a', ?, 'nl', 1)",
                   (key, key))
        db.execute("INSERT INTO file VALUES (?,?,?,?,?,?,?,'present','',1)",
                   (path, key, Path(path).name, place, kind, sound, timing))
    return db


def test_what_is_made_first(tmp_path) -> None:
    from modules import sing_along as s

    db = _register([
        ("1", "carnaval_mp3", "mp3", "m/A - 1.mp3", "", ""),
        ("2", "carnaval_read", "mp3", "r/A - 2.timing.json", "r/A - 2.mp3",
         "r/A - 2.timing.json"),
        ("3", "usdb", "mp3", "u/A - 3.mp3", "", "u/A - 3.timing.json"),
        ("4", "carnaval_2027", "mp3", "n/A - 4.mp3", "", ""),
        ("5", "karaokecd_read", "100", "c/A - 5 (with vocals).cdg",
         "c/A - 5 (with vocals).mp3", "c/x.timing.json"),
        ("6", "karaokecd_read", "100", "c/A - 6 (with backing vocals).cdg",
         "c/A - 6 (with backing vocals).mp3", "c/y.timing.json")])
    assert s.wanted(db) == [["c/A - 5 (with vocals).mp3", True],
                            ["r/A - 2.mp3", True], ["u/A - 3.mp3", True],
                            ["m/A - 1.mp3", False]]


def test_kate_gets_three_versions(tmp_path) -> None:
    from parts import kate

    folder = tmp_path / "kt_media" / "carnaval_read"
    for name in ("", "karaoke", "soft"):
        (folder / name).mkdir(parents=True, exist_ok=True)
        (folder / name / "A - B.mp3").write_bytes(b"x")
    discs = str(tmp_path / "kt_media" / "karaokecd_read")
    db = _register([
        ("b", "carnaval_read", "mp3", f"{folder}/A - B.timing.json",
         f"{folder}/A - B.mp3", f"{folder}/A - B.timing.json"),
        ("c", "karaokecd_read", "100", f"{discs}/A - C.cdg",
         f"{discs}/A - C.mp3", f"{discs}/A - C.timing.json"),
        ("c", "karaokecd_read", "100", f"{discs}/A - C (with vocals).cdg",
         f"{discs}/A - C (with vocals).mp3",
         f"{discs}/A - C (with vocals).timing.json")])
    one, two = kate.songs(db)
    assert [(made["kind"], made.get("voice", 0), made["parts"]["sound"])
            for made in one["v"]] == [
        ("made", 0, "carnaval_read/karaoke/A - B.mp3"),
        ("mp3", 1, "carnaval_read/A - B.mp3"),
        ("soft", 2, "carnaval_read/soft/A - B.mp3")]
    assert sorted(made.get("voice", 0) for made in two["v"]) == [0, 1]
    # a site not renewed yet does not know it
    assert len(next(kate.songs(db, soft=False))["v"]) == 2


def test_the_site_tells_the_ways(base) -> None:  # noqa: F811
    found = _php(base, """
foreach ([0, 1, 2] as $n => $clear) {
    kate_run('INSERT INTO song (song_key, artist, title, also, versions, nart, ntit, own, sung, clear) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 1, ?)',
        ["$n", 'A', "Lied $n", '', '[]', 'a', "lied $n", $clear]);
    kate_index_song(kate_new_id(), 'A', "Lied $n", '');
}
$ways = array_column(kate_search('lied', '', ['id' => 1, 'bought' => 0, 'loose' => 0])['hits'], 'way', 'title');
ksort($ways);
echo json_encode([$ways, KATE_SCHEMA]);
""")
    assert found == [{"Lied 0": 2, "Lied 1": 1, "Lied 2": 3}, 4]


def test_the_player_knows_the_ways(tmp_path) -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("no node here")
    shutil.copy(ROOT / "parts/kate/web/tools.js", tmp_path / "tools.js")
    shutil.copy(ROOT / "parts/kate/app/names.js", tmp_path / "names.js")
    shutil.copy(ROOT / "parts/kate/app/screens/output.js",
                tmp_path / "output.js")
    (tmp_path / "package.json").write_text('{"type": "module"}')
    (tmp_path / "page.js").write_text(
        "globalThis.location = {search: '', href: 'http://x/'};")
    (tmp_path / "t.js").write_text("""
import './page.js';
import {voicesOf} from './tools.js';
import {versionKey} from './names.js';
import {loudness} from './output.js';
const song = {artist: 'A', title: 'B'};
const even = new Array(100).fill(0.01);
console.log(JSON.stringify([[0, 1, 2, 3].map((way) => voicesOf({way})), [0, 1, 2, true, undefined].map((voice) => versionKey({...song, voice})),
    [loudness(even), loudness([...even, ...new Array(300).fill(1e-9)]), loudness([...even, ...new Array(100).fill(1e-4)])]]));
""", encoding="utf-8")
    said = json.loads(subprocess.run([node, "t.js"], cwd=tmp_path, check=True,
                                     capture_output=True, text=True).stdout)
    assert said[0] == [[0], [0, 1], [1], [0, 2, 1]]
    assert said[1] == ["a|b", "a|b|sung", "a|b|soft", "a|b|sung", "a|b"]
    # silence and what is far softer does not count
    assert said[2] == pytest.approx([-20.69] * 3, abs=0.1)


def test_a_fixed_outro_is_found_and_cut(tmp_path) -> None:
    import numpy as np

    from modules import ffmpeg, intros as i

    if ffmpeg.find_executable("ffmpeg") is None:
        pytest.skip("no ffmpeg here")
    folder = tmp_path / "kt_media" / "carnaval_mp3"
    rng = np.random.default_rng(4)
    for number, (sound, title, _end) in enumerate(_songs()):
        parts = [_music(300 + number, 50), _music(2, 5.0) * 0.8] \
            if number < 4 else [_music(400, 52)]
        sound = np.concatenate(parts) + rng.normal(
            0, 100, sum(map(len, parts))).astype("float32")
        wav = tmp_path / "x.wav"
        with waves.open(str(wav), "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(22050)
            out.writeframes(np.repeat(sound, 4).astype("<i2").tobytes())
        ffmpeg.encode_mp3(wav, folder / f"A - {title}.mp3", 22050, 1,
                          bitrate=96000)
    found = i.find_on_disk(str(tmp_path / "kt_media"))["found"]
    assert len(found) == 4 and {row["group"] for row in found} == {"outro 1"}
    for row in found:
        assert row["tail"] and row["at"] == pytest.approx(5.0, abs=0.4)
    name = found[0]["file"]
    done = i.cut_on_disk([[name, 0.0, found[0]["at"]]],
                         str(tmp_path / "kt_media"), "20261230")
    assert done["done"] == [name]
    assert done["long"][name] == pytest.approx(50, abs=0.6)
    new = i.earlier({"whisper": [["een", 5.0], ["reclame", 52.0]]}, 0.0,
                    done["long"][name])
    assert new["whisper"] == [["een", 5.0]]


def test_real_names_by_lrclib(monkeypatch) -> None:
    from modules import site_pace, song_names as n

    asked = []

    def fetch(url):
        asked.append(url)
        return json.dumps([
            {"artistName": "Margaret Durante", "trackName":
             "Mississippi's Cryin'"}] * 3 + [
            {"artistName": "Somebody", "trackName": "Mississippi's Cryin'"},
            {"artistName": "Margaret Durante", "trackName": "Other"}])
    names = [["Margaret Durante", "Mississippi cryin'"],
             ["Margaret Durante", "Mississippi's cryin'"]]
    assert n.ask_lrclib(names, fetch) == [
        ["Margaret Durante", "Mississippi's Cryin'", 6]]
    assert len(asked) == 2

    def polite(url, stop=None, site=n.SITE, waits=True):
        if site == n.SITE:
            assert not waits
            raise OSError("at rest")
        return fetch(url)
    monkeypatch.setattr(n, "_polite_fetch", polite)
    monkeypatch.setattr(site_pace, "use", lambda _root: None)
    got = n.run_round({"payload": {"songs": [["g", names]]}},
                      SimpleNamespace(root=None), None)
    assert got["names"]["g"] == {"lrclib": [
        ["Margaret Durante", "Mississippi's Cryin'", 6]]}
    said = SimpleNamespace(spellings=lambda _k: names, karafun=lambda _k: [],
                           toplists=lambda _s: [], lrclib=lambda _s: [],
                           ours=lambda _k: [])
    votes = n.Said.votes(said, ["k"], got["names"]["g"])
    assert votes == {"lrclib": [("Margaret Durante", "Mississippi's Cryin'",
                                 6)]}
