"""v1.0.287: K.14 - this season's carnival songs from YouTube as mp3."""
from __future__ import annotations

import time
from pathlib import Path

import pytest

ky = pytest.importorskip("private.karafun_download.carnaval_youtube")


def _at(text: str) -> float:
    return time.mktime(time.strptime(text, "%Y-%m-%d"))


def test_the_season() -> None:
    assert ky.season_year(_at("2026-12-15")) == 2027
    assert ky.season_year(_at("2027-02-10")) == 2027
    assert ky.season_year(_at("2027-05-01")) == 2028
    assert ky.season_year(_at("2027-11-10")) == 2028
    assert ky.season_year(_at("2027-11-11")) == 2028


def test_search_terms_with_the_year(tmp_path) -> None:
    assert ky.searches(tmp_path, 2027) == ["carnaval 2027"]
    (tmp_path / ky.SEARCHES).write_text("carnaval {year}\n# no\nalaaf {year}\n")
    assert ky.searches(tmp_path, 2027) == ["carnaval 2027", "alaaf 2027"]


def test_names() -> None:
    assert ky.name_of("De Deurzakkers - Hossen (Carnaval 2027)", "X") == \
        "De Deurzakkers - Hossen"
    assert ky.name_of("Hossen | De Deurzakkers | Official video", "X") == \
        "Hossen - De Deurzakkers"
    assert ky.name_of("Hossen", "Ome Joop - Topic") == "Ome Joop - Hossen"


def test_choose(tmp_path) -> None:
    items = [{"id": "a", "title": "Band - Lied", "channel": "c", "from": "v"},
             {"id": "a", "title": "Band - Lied", "channel": "c", "from": "v"},
             {"id": "b", "title": "Aftermovie carnaval 2027", "channel": "c",
              "from": "v"},
             {"id": "c", "title": "Band - Oud", "channel": "c", "from": "v"},
             {"id": "d", "title": "Ander - Nieuw", "channel": "c",
              "from": "v"},
             {"id": "e", "title": "Band - Lied (Official video)",
              "channel": "c", "from": "p"}]
    from collections import Counter

    from modules import carnaval_mp3

    why = Counter()
    have = {carnaval_mp3.song_key("Band", "Oud")}
    got = ky.choose(items, have, {"d"}, why)
    assert [item["id"] for item in got] == ["a"]
    assert why == {"twice": 1, "no_song": 1, "have": 2, "fetched": 1}


def test_the_command_takes_the_best_sound_as_mp3(tmp_path) -> None:
    order = ky.command("yt-dlp", "abc", tmp_path, tmp_path / "a.txt")
    assert order[order.index("--audio-format") + 1] == "mp3"
    assert order[order.index("--audio-quality") + 1] == "0"
    assert "bestaudio/best" in order and "--match-filter" in order


def test_once_a_week(tmp_path) -> None:
    queue = tmp_path / "kt_work"
    assert ky.due(tmp_path, queue, now=1000.0)
    import json

    order = json.loads((queue / "commands" / "start.json").read_text())
    assert order["tests"] == ["K.14"]
    assert not ky.due(tmp_path, queue, now=1000.0 + 86400)
    # v1.0.311: a week on, at 02:00
    later = ky.load_plan(tmp_path)["next"]
    assert time.localtime(later).tm_hour == 2
    assert not ky.due(tmp_path, queue, now=later - 60)
    assert ky.due(tmp_path, queue, now=later + 1)


def test_its_own_folder_not_the_listening_one() -> None:
    from modules import carnaval_mp3

    assert ky.FOLDER.format(year=2027) == "carnaval_2027" != \
        carnaval_mp3.FOLDER


def test_placed_never_over_another(tmp_path) -> None:
    made = tmp_path / "x.mp3"
    made.write_bytes(b"1")
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "A - B.mp3").write_bytes(b"0")
    target = ky.place(tmp_path / "out", made, "A - B")
    assert target.name == "A - B (2).mp3"
    assert ky.present(tmp_path / "out") == {
        __import__("modules.carnaval_mp3", fromlist=["x"]).song_key("A", "B")}
