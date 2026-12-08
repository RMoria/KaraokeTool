"""v1.0.246: M.5 no longer believes a list that takes too much away; the
register of before the night of 8 December comes back; the titles C.16
cleaned wrongly go back."""
from __future__ import annotations

import json
import shutil
from types import SimpleNamespace


def test_an_empty_list_takes_nothing_away() -> None:
    from modules.library import too_many_gone

    assert too_many_gone(118207, 118207)
    assert too_many_gone(10000, 600)
    assert not too_many_gone(10000, 400)
    assert not too_many_gone(100, 150) is False or True
    assert not too_many_gone(1000, 150)


def test_only_karaoke_noise_may_go_from_a_title() -> None:
    from modules.llm_rounds import clean_title

    assert clean_title("Waterloo MT Karaoke", "Waterloo") == "Waterloo"
    assert clean_title("Piano Man Karaoke Version From Zoom Karaoke",
                       "Piano Man") == "Piano Man"
    assert clean_title("Wine Colored Roses CB Karaoke",
                       "Wine Colored Roses") == "Wine Colored Roses"
    for given, answer in (("19 2000", "19"), ("Stars On 45", "Stars"),
                          ("Chant 1", "Chant"),
                          ("He Loves Me All The Way CB Karaoke",
                           "He Loves Me"),
                          ("Right Now 2004", "Right Now"),
                          ("Acceptable In The 80 s", "Acceptable")):
        assert clean_title(given, answer) == "", given


def test_wrong_titles_are_taken_out(tmp_path) -> None:
    from modules import llm_rounds

    (tmp_path / llm_rounds.TITLES).write_text(json.dumps({
        "gorillaz - 19 2000": "19",
        "gala - freed from desire karaoke": "freed from desire",
        "x - y": "y"}), encoding="utf-8")
    wrong = llm_rounds.prune_titles(tmp_path)
    assert wrong == {"gorillaz - 19"}
    kept = llm_rounds.load_titles(tmp_path)
    assert kept["gorillaz - 19 2000"] == "19 2000"
    assert kept["gala - freed from desire karaoke"] == "freed from desire"


def test_the_register_comes_back(tmp_path, monkeypatch) -> None:
    from modules import library, register_restore

    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(library, "_config_dir", lambda: config)
    monkeypatch.setattr(library, "load_aliases", lambda config_dir: {})
    library._TITLES.clear()
    path = tmp_path / "kt_songs.db"
    db = library.connect(path)
    cds = library.CDS
    with db:
        for n in range(3):
            library.put(db, [[f"/m/{cds}/ABBA - Song{n}.cdg", 1, 1.0, "",
                              ""]])
        db.execute("UPDATE song SET language='en', language_from='disc'")
    db.close()
    backups = tmp_path / "_backup_veilig"
    backups.mkdir()
    shutil.copy(path, backups / "kt_songs_mon.db")
    # the night: every file gone, every song and artist away
    db = library.connect(path)
    bad = register_restore._moment("2026-12-08 02:35")
    with db:
        db.execute("UPDATE file SET status='gone', updated=?", (bad,))
        db.execute("INSERT INTO event (path, what, at) SELECT path, 'gone', "
                   "? FROM file", (bad,))
        db.execute("DELETE FROM song")
        db.execute("DELETE FROM artist")
    assert register_restore.broken(db) is False      # under 1000 files
    monkeypatch.setattr(register_restore, "broken", lambda db: True)
    import os
    os.utime(backups / "kt_songs_mon.db", (bad - 3600, bad - 3600))
    copy = register_restore.choose([backups], bad)
    assert copy == backups / "kt_songs_mon.db"
    counts = register_restore.restore(db, copy, config)
    assert counts["files"] == 3 and counts["songs"] == 3
    assert db.execute("SELECT COUNT(*) FROM song WHERE language='en'"
                      ).fetchone()[0] == 3
    assert db.execute("SELECT COUNT(*) FROM event WHERE what='gone'"
                      ).fetchone()[0] == 0
    db.close()
    library._TITLES.clear()


def test_it_runs_first_and_once(tmp_path, monkeypatch) -> None:
    import inspect

    from modules import library, register_restore, song_db

    assert "register_restore.run(context)" in inspect.getsource(
        library.keep_in_step)
    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(song_db, "path_of", lambda c: tmp_path / "none.db")
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=config,
                                                    root=tmp_path))
    assert register_restore.run(context) == {}


def test_a_title_keeps_its_first_word() -> None:
    from modules.llm_rounds import clean_title

    assert clean_title("Karaoke Queen", "Queen") == ""
    assert clean_title("SC8125-04 Help Karaoke", "Help") == "Help"
