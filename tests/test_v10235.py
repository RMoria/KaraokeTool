"""v1.0.235: C.11's block says all that is left, not only the portions
out now (the owner: "De 1000 komt van de rondes van 500")."""
from __future__ import annotations

import inspect


def test_the_block_says_what_is_left_in_all() -> None:
    from modules import test_board

    test_board.forget("X.9")
    test_board.running("X.9", 302, 1000)
    test_board.after("X.9", 23000)
    entry = [e for e in test_board.snapshot() if e["code"] == "X.9"][0]
    text = test_board.chip_text(entry)
    assert "302/1000" in text and "23698" in text
    test_board.done("X.9")
    entry = [e for e in test_board.snapshot() if e["code"] == "X.9"][0]
    assert not entry.get("after")
    test_board.forget("X.9")


def test_c11_tells_the_board_and_the_child_passes_it_on() -> None:
    from modules import cd_collection, test_child

    assert "after" in test_child.BOARD_CALLS
    source = inspect.getsource(cd_collection.run)
    assert source.count("test_board.after(CODE, len(rest))") == 2


def test_names_in_order() -> None:
    from modules.library import artist_norm, in_order

    assert in_order("Gaynor, Gloria") == "Gloria Gaynor"
    assert in_order("Beatles, The") == "The Beatles"
    assert in_order("Earth, Wind & Fire") == "Earth, Wind & Fire"
    assert in_order("Peter, Paul and Mary") == "Peter, Paul and Mary"
    assert in_order("Crosby, Stills, Nash") == "Crosby, Stills, Nash"
    assert artist_norm("The Beatles", {}) == artist_norm("Beatles, The", {}) \
        == artist_norm("Beatles", {}) == "beatles"
    assert artist_norm("Gaynor, Gloria", {}) == "gloria gaynor"
    assert artist_norm("Elivs Presley", {"elivs presley": "elvis presley"}) \
        == "elvis presley"


def test_m10_merges_the_names_and_the_songs(tmp_path, monkeypatch) -> None:
    from types import SimpleNamespace

    from modules import library

    monkeypatch.setattr(library, "load_aliases", lambda config_dir: {})
    path = tmp_path / "data" / "kt_songs.db"
    db = library.connect(path)
    now = 1.0
    with db:
        def song(artist_key, name, title, files):
            db.execute("INSERT OR IGNORE INTO artist (key, name, updated) "
                       "VALUES (?,?,?)", (artist_key, name, now))
            key = f"{artist_key} - {title}"
            db.execute("INSERT INTO song (key, artist_key, title) VALUES "
                       "(?,?,?)", (key, artist_key, title))
            for file in files:
                db.execute("INSERT INTO file (path, song_key, name, kind) "
                           "VALUES (?,?,?,'cdg')", (file, key, file))
            return key

        song("the beatles", "The Beatles", "help", ["/a.cdg"])
        song("beatles", "Beatles", "help", ["/b.cdg"])
        song("gaynor gloria", "Gaynor, Gloria", "i will survive",
             ["/c.cdg"])
        for n in range(25):
            song("elvis presley", "Elvis Presley", f"song{n}", [f"/e{n}"])
        song("elivs presley", "Elivs Presley", "song1", ["/x1"])
        song("elivs presley", "Elivs Presley", "other", ["/x2"])
        db.execute("INSERT INTO lyrics (cache_key, source, song_key, data) "
                   "VALUES ('c', 'x.txt', 'gaynor gloria - i will survive', "
                   "x'00')")
    db.close()
    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(library, "load_aliases",
                        lambda config_dir: library._read_aliases(config))
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=config))
    counts = library.merge_artists(context, db_path=path)
    db = library.connect(path)
    keys = {row[0] for row in db.execute("SELECT key FROM song")}
    assert "beatles - help" in keys and "the beatles - help" not in keys
    assert db.execute("SELECT COUNT(*) FROM file WHERE song_key="
                      "'beatles - help'").fetchone()[0] == 2
    assert "gloria gaynor - i will survive" in keys
    assert db.execute("SELECT song_key FROM lyrics").fetchone()[0] == \
        "gloria gaynor - i will survive"
    assert db.execute("SELECT name FROM artist WHERE key='gloria gaynor'"
                      ).fetchone()[0] == "Gloria Gaynor"
    assert counts["typos"] == 1
    assert "elvis presley - other" in keys and \
        not any(key.startswith("elivs") for key in keys)
    assert "Elivs Presley = Elvis Presley" in (
        config / library.ALIASES).read_text(encoding="utf-8")
    db.close()
    # once per rules
    assert library.merge_artists(context, db_path=path) == {}


def test_generic_names_are_no_artists_on_the_page() -> None:
    from modules import site_stats

    for name in ("Children", "Standards", "Traditional Nursery Rhymes",
                 "Christmas", "Singalong"):
        assert site_stats._maker(name), name
    for name in ("Elvis Presley", "Children of Bodom", "Glee"):
        assert not site_stats._maker(name), name


def test_names_in_order_for_lyrics_and_at_100() -> None:
    from pathlib import Path

    from modules import cdg_done, cdg_truth

    assert cdg_truth.search_names(Path("SF1-1 - Gaynor, Gloria - I Will "
                                       "Survive.cdg"))[0] == "Gloria Gaynor"
    assert cdg_done.twin_base("Gaynor, Gloria - I Will Survive (2)") == \
        "Gloria Gaynor - I Will Survive"


def test_the_site_shows_the_numbers_also_with_the_cookie() -> None:
    from pathlib import Path

    php = (Path(__file__).resolve().parents[1] / "parts" / "relay" /
           "web_relay" / "index.php")
    if not php.exists():
        return
    text = php.read_text(encoding="utf-8")
    door = text[text.index("$me = who();"):text.index("switch ($action)")]
    assert door.index("public_page(") < door.index("if ($me === null)")
    assert "case 'beheer':" in text and "?a=beheer" in text
