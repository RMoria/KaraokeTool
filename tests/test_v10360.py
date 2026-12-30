"""v1.0.360: Kate's songs by kind - film and series, live, Christmas ..."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from test_v10339 import ROWS, FakeSite, _register
from test_v10341 import _php, base  # noqa: F401 - the database

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "parts" / "kate" / "web"
FILM, MUSICAL, LIVE, ACOUSTIC, XMAS, KIDS, CARNIVAL, DUET, MEDLEY, FOLK, \
    GOSPEL, TOP, NL = (1 << place for place in range(13))


def test_version() -> None:
    from modules import __version__

    assert __version__


@pytest.mark.parametrize("artist,title,names,expected", [
    ("Glee Cast", "Somebody To Love", (), FILM),
    ("The Lion King", "Circle Of Life", (), FILM),
    ("Disney's Peter Pan", "Vliegen", (), FILM),
    ("Grease", "Summer Nights", (), FILM | MUSICAL),
    ("Chicago", "Hard To Say I'm Sorry", (), 0),
    ("Chicago", "All That Jazz", ("Chicago (musical) - All That Jazz.cdg",),
     MUSICAL),
    ("The Cats", "Lea", (), 0),
    ("Bryan Adams", "Everything I Do", ("Bryan Adams - Everything I Do "
                                        "(film Robin Hood).mp4",), FILM),
    ("Wham!", "Last Christmas", (), XMAS),
    ("Noel Gallagher", "Everybody's On The Run", (), 0),
    ("Wim Kersten & De Viltjes", "Bloemetjesgordijn", (), CARNIVAL),
    ("Kinderen voor Kinderen 40", "Feest", (), KIDS),
    ("New Kids On The Block", "Step By Step", (), 0),
    ("Children of Bodom", "Hate Me", (), 0),
    ("Banda Carnaval", "Hombre", (), 0),
    ("Daft Punk Ft.Pharrell Williams", "Get Lucky", (), DUET),
    ("Bill Medley", "Brown Eyed Woman", (), 0),
    ("Irish Karaoke", "Molly Malone", (), FOLK),
    ("Christian Castro", "Azul", (), 0),
    ("Night Ranger", "Sister Christian", (), 0),
    ("Little Feat", "Dixie Chicken", (), 0),
    ("Traditional Nursery Rhymes", "Cock Robin", (), KIDS),
    ("De Deurzakkers", "Het Feest Kan Beginnen", (), CARNIVAL),
    ("George Strait", "All My Ex's Live In Texas", (), 0)])
def test_the_kinds_of_a_song(artist, title, names, expected) -> None:
    from parts.kate import categories

    assert categories.kinds(artist, title, names) == expected


def test_live_is_what_is_sung_from() -> None:
    from parts.kate import categories as c

    names = ("Queen - Song.cdg", "Queen - Song (Live at Wembley).mp4")
    assert c.kinds("Queen", "Song", names, first=names[0]) == 0
    assert c.kinds("Queen", "Song", names, first=names[1]) == LIVE
    assert c.kinds("X", "Y", (), first="X - Y (MTV Unplugged).cdg") == \
        LIVE | ACOUSTIC
    assert c.kinds("X", "Y", (), ("carnaval_2027",)) == CARNIVAL
    assert c.kinds("Maluma", "Carnaval", language="es") == 0


def test_the_lists_of_the_year(tmp_path) -> None:
    from parts.kate import categories

    assert categories.lists(tmp_path) == {}
    (tmp_path / categories.LISTS).write_text(
        "Top 2000;NL;artiest;titel;hebben we;bestand;YouTube\n"
        "1;;Queen;A;karaoke;Queen - A.cdg;\n5;9;B;C;karaoke;B - C.mp4;\n"
        ";3;D;E;niets;;\n", encoding="utf-8-sig")
    assert categories.lists(tmp_path) == {"queen - a.cdg": TOP,
                                          "b - c.mp4": TOP | NL}


def test_a_site_not_renewed_gets_no_kinds(tmp_path) -> None:
    from parts import kate

    db, site = _register(tmp_path, ROWS), FakeSite()
    known = kate._known(tmp_path / "data")
    tops = {str(row[0]).lower(): TOP for row in db.execute(
        "SELECT name FROM file")}
    kate.send_songs(db, known, site, rest_s=0, tops=tops)
    assert all("c" not in row for put in site.puts for row in put["songs"])
    ask = site.ask
    site.ask = lambda action, data=None, **values: {
        **ask(action, data, **values), "schema": 3}
    site.puts.clear()
    kate.send_songs(db, known, site, rest_s=0, tops=tops)
    sent = [row for put in site.puts for row in put["songs"]]
    assert sent and all(row["c"] & TOP for row in sent)


def test_every_kind_has_its_button() -> None:
    rules = json.loads((ROOT / "parts" / "kate" / "categories.json")
                       .read_text(encoding="utf-8"))
    text = (WEB / "texts.js").read_text(encoding="utf-8")
    for name, one in rules.items():
        assert f"[{one['bit']}, '{name}']" in text
        assert text.count(f"kind_{name}: ") == 2


def test_the_site_searches_within_a_kind(base) -> None:  # noqa: F811
    found = _php(base, """
foreach ([['Frozen', 'Let It Go', 1, 5], ['Idina', 'Let It Be', 0, 9],
          ['Glee', 'Halo', 5, 7]] as $n => [$a, $t, $cats, $pop]) {
    kate_run('INSERT INTO song (song_key, artist, title, also, versions, nart, ntit, own, pop, cats) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?, ?)',
        ["$n", $a, $t, '', '[]', kate_plain($a), kate_plain($t), $pop, $cats]);
    kate_index_song(kate_new_id(), $a, $t, '');
}
$who = ['id' => 1, 'bought' => 1, 'loose' => 1];
$say = fn($r) => array_map(fn($list) => array_column($list, 'title'), $r);
echo json_encode([$say(kate_search('let it', '', $who)), $say(kate_search('let it', '', $who, 40, 1)),
    $say(kate_search('', '', $who, 40, 1)), $say(kate_search('', '', $who, 40, 4)), $say(kate_search('lett', '', $who, 40, 1))]);
""")
    assert found[0]["hits"] == ["Let It Be", "Let It Go"]
    assert found[1]["hits"] == ["Let It Go"]
    assert found[2]["popular"] == ["Halo", "Let It Go"]
    assert found[3]["popular"] == ["Halo"]
    assert "Let It Be" not in found[4]["maybe"]


def test_an_older_database_gets_the_column(base) -> None:  # noqa: F811
    found = _php(base, """
kate_db();
kate_run('ALTER TABLE song DROP COLUMN cats');
kate_schema(kate_db(), 2);
echo json_encode([count(kate_rows("SHOW COLUMNS FROM song LIKE 'cats'")), kate_meta('schema')]);
""")
    assert found[0] == 1 and int(found[1]) == 4


def test_the_player_searches_within_a_kind(tmp_path) -> None:
    node = shutil.which("node")
    if not node:
        pytest.skip("no node here")
    page = tmp_path / "t.mjs"
    page.write_text(f"""
import {{Search}} from {json.dumps((ROOT / 'parts/kate/app/screens/search.js').as_uri())};
const search = new Search([[1, 'Frozen', 'Let It Go', 'en', 5, '', 0, 1], [2, 'Idina', 'Let It Be', 'en', 9, '', 0], [3, 'Glee', 'Halo', 'en', 7, '', 0, 5]]);
const say = (found) => Object.fromEntries(Object.entries(found).map(([name, list]) => [name, list.map((song) => song.title)]));
console.log(JSON.stringify([say(search.find('let it')), say(search.find('let it', '', 1)), say(search.find('', '', 1)), say(search.find('', 'nl', 1))]));
""", encoding="utf-8")
    done = subprocess.run([node, str(page)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    found = json.loads(done.stdout)
    assert found[0]["hits"] == ["Let It Be", "Let It Go"]
    assert found[1]["hits"] == ["Let It Go"]
    assert found[2]["popular"] == ["Halo", "Let It Go"]
    assert found[3]["popular"] == []
