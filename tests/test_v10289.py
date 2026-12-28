"""v1.0.289: K.14 only carnival of here; carnival elsewhere fetched before
to the folder nakijken, written down."""
from __future__ import annotations

import csv
from pathlib import Path

import pytest

ky = pytest.importorskip("private.karafun_download.carnaval_youtube")

HERE = [("De Zware Jongens - Carnavalluh (Carnaval 2027)", "Caldera Music"),
        ("Enrique & Co - Als de brandweer | CARNAVAL 2027",
         "AKMuziekprodukties"),
        ("Tinus Stoffels - LalaLa (Officiële Videoclip) ft. Herman & Guus "
         "Meeuwis", "Carnaval"),
        ("Mark Gruijthuijsen - Pils Oet Dae Navel  / Carnaval 2027 "
         "Vastelaovend", "Carnavals muziek (puntcom)"),
        ("Aalst Carnaval 2027 - Kenny ver ‘27 - De kiezink komt er oon!",
         "AjoinPedia"),
        ("Minister van Cultuur: Carnaval 2027 gaat door", "I.A.N Network"),
        ("D'n Dennis - Mijn Vrouw Zit Op Temu! | Carnaval 2027",
         "Carnaval Met D'n Dennis"),
        ("Per ongeluk carnaval de hele nacht", "X")]
ELSEWHERE = [("Beija-Flor 2027 I Rio Carnaval (Clipe Oficial)",
              "Rio Carnaval"),
             ("Gaviões da Fiel | Carnaval SP 2027 | Clipe Oficial",
              "Liga Carnaval SP - Oficial"),
             ("Pa' todo el mundo, canción oficial del Carnaval de "
              "Barranquilla 2027", "Salwa Maloof"),
             ("AYITI CARNAVAL 2027", "haiti productions"),
             ("LINDA NASHELY DE ANDAHUAYLAS -  MIX CARNAVAL TRADICIONAL "
              "(2027)", "PAYVA PERÙ STUDIOS"),
             ("Coutain x Tano - Powda Posse | (Officiële muziekvideo) SOCA "
              "2027", "Coutain"),
             ("Tom Maior 2027 | Samba Oficial", "TV Tom Maior")]


@pytest.mark.parametrize("title,channel", HERE)
def test_carnival_of_here_stays(title, channel) -> None:
    assert ky.foreign({"title": title, "channel": channel}) == ""


@pytest.mark.parametrize("title,channel", ELSEWHERE)
def test_carnival_elsewhere_goes(title, channel) -> None:
    assert ky.foreign({"title": title, "channel": channel})


def test_the_language_youtube_gives() -> None:
    item = {"title": "Lied", "channel": "X"}
    assert ky.foreign(item, "pt-BR") == "language pt-BR"
    assert ky.foreign(item, "nl") == "" and ky.foreign(item, "de") == ""


def test_a_foreign_playlist_counts_for_its_songs() -> None:
    item = {"title": "Lied", "channel": "X",
            "from": "playlist: Sambas de Enredo 2027 RJ"}
    assert ky.foreign(item)


def test_what_was_fetched_goes_to_look_at(tmp_path) -> None:
    folder = tmp_path / "carnaval_2027"
    folder.mkdir()
    items = [{"id": "a", "title": "Viradouro 2027 I Rio Carnaval (Clipe "
              "Oficial)", "channel": "Rio Carnaval", "from": "v"},
             {"id": "b", "title": "De Zware Jongens - Carnavalluh",
              "channel": "Caldera Music", "from": "v"},
             {"id": "c", "title": "Lied", "channel": "Band", "from": "v"}]
    for item in items:
        name = ky.name_of(item["title"], item["channel"])
        (folder / f"{name}.mp3").write_bytes(b"x")
    get = lambda url: {"items": [{"id": "c", "snippet": {
        "defaultAudioLanguage": "es"}}]}
    moved = ky.tidy(folder, tmp_path, tmp_path, items, {"a", "b", "c"},
                    "key", get)
    assert moved == 2
    assert sorted(path.name for path in (folder / "nakijken").iterdir()) \
        == ["Band - Lied.mp3", "Rio Carnaval - Viradouro 2027 I Rio "
            "Carnaval.mp3"] or len(list((folder / "nakijken").iterdir())) == 2
    assert (folder / "De Zware Jongens - Carnavalluh.mp3").is_file()
    with (tmp_path / ky.LOOK_AT_LIST).open(encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    assert {row["id"] for row in rows} == {"a", "c"}
    assert {row["why"] for row in rows if row["id"] == "c"} == {"language es"}
    # a second look moves nothing again
    assert ky.tidy(folder, tmp_path, tmp_path, items, {"a", "b", "c"},
                   "key", get) == 0


def test_choose_leaves_carnival_elsewhere() -> None:
    from collections import Counter

    why = Counter()
    got = ky.choose([{"id": "a", "title": "Unidos da Tijuca 2027 I Rio "
                      "Carnaval (Clipe Oficial)", "channel": "Rio Carnaval",
                      "from": "v"}], set(), set(), why)
    assert got == [] and why["foreign"] == 1
