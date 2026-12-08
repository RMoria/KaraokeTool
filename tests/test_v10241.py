"""v1.0.241: misspelt artists looked over and carried out ("Elivs
Presley"), wrong ones taken apart again, new names checked as they come in;
E.18's reservation renewed whatever happens."""
from __future__ import annotations

from types import SimpleNamespace


def test_swapped_letters_are_one() -> None:
    from modules.library import osa

    assert osa("elivs presley", "elvis presley", 2) == 1
    assert osa("nickleback", "nickelback", 1) == 1
    assert osa("johnny nash", "johnny cash", 2) == 1
    assert osa("abc", "xyzuvw", 1) == 2


def test_the_review_is_read(tmp_path) -> None:
    from modules import library

    (tmp_path / library.ALIASES).write_text(
        "Johnny Nash = Johnny Cash\nAlicia Keyes = Alicia Keys\n",
        encoding="utf-8")
    (tmp_path / library.TYPOS_REVIEWED).write_text(
        "# looked over\nja | Elivs Presley = Elvis Presley\n"
        "ja | Mindy Mccreedy = Mindy Mc Cready\n"
        "ja | Mindy Mc Cready = Mindy McCready\n"
        "nee | Johnny Nash = Johnny Cash\n", encoding="utf-8")
    library._ALIASES.clear()
    found = library.load_aliases(tmp_path)
    assert found["elivs presley"] == "elvis presley"
    assert found["alicia keyes"] == "alicia keys"
    assert "johnny nash" not in found
    assert found["mindy mccreedy"] == "mindy mccready"
    assert frozenset(("johnny nash", "johnny cash")) in \
        library.never_one(tmp_path)
    library._ALIASES.clear()


def _db(tmp_path):
    from modules import library

    path = tmp_path / "data" / "kt_songs.db"
    db = library.connect(path)
    return path, db


def _song(db, artist_key, name, title, files):
    db.execute("INSERT OR IGNORE INTO artist (key, name, updated) VALUES "
               "(?,?,1)", (artist_key, name))
    key = f"{artist_key} - {title}"
    db.execute("INSERT OR IGNORE INTO song (key, artist_key, title) VALUES "
               "(?,?,?)", (key, artist_key, title))
    for file in files:
        db.execute("INSERT INTO file (path, song_key, name, kind, status) "
                   "VALUES (?,?,?,'cdg','present')", (file, key,
                                                       file.split("/")[-1]))
    return key


def test_m10_carries_out_the_review_and_takes_wrong_ones_apart(
        tmp_path, monkeypatch) -> None:
    from modules import library

    path, db = _db(tmp_path)
    with db:
        for n in range(30):
            _song(db, "johnny cash", "Johnny Cash", f"song{n}",
                  [f"/m/Johnny Cash - Song{n}.cdg"])
        # put together wrongly before: Johnny Nash under Johnny Cash
        _song(db, "johnny cash", "Johnny Cash", "i can see clearly now",
              ["/m/Johnny Nash - I Can See Clearly Now.cdg"])
        _song(db, "johnny cash", "Johnny Cash", "song1",
              ["/m/Johnny Nash - Song1.cdg"])
        for n in range(8):
            _song(db, "elvis presley", "Elvis Presley", f"s{n}",
                  [f"/m/Elvis Presley - S{n}.cdg"])
        for n in range(5):
            _song(db, "elivs presley", "Elivs Presley", f"s{n}",
                  [f"/m/Elivs Presley - S{n}.cdg"])
        for n in range(6):
            _song(db, "mark wills", "Mark Wills", f"t{n}",
                  [f"/m/Mark Wills - T{n}.cdg"])
        for n in range(3):
            _song(db, "mary wells", "Mary Wells", f"u{n}",
                  [f"/m/Mary Wells - U{n}.cdg"])
        for n in range(6):
            _song(db, "tammy wynette", "Tammy Wynette", f"w{n}",
                  [f"/m/Tammy Wynette - W{n}.cdg"])
        _song(db, "tammy wynett", "Tammy Wynett", "w9",
              ["/m/Tammy Wynett - W9.cdg"])
    db.close()
    config = tmp_path / "config"
    config.mkdir()
    (config / library.ALIASES).write_text("Johnny Nash = Johnny Cash\n",
                                          encoding="utf-8")
    (config / library.TYPOS_REVIEWED).write_text(
        "ja | Elivs Presley = Elvis Presley\n"
        "nee | Mary Wells = Mark Wills\n"
        "nee | Johnny Nash = Johnny Cash\n", encoding="utf-8")
    library._ALIASES.clear()
    monkeypatch.setattr(library, "_config_dir", lambda: config)
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=config,
                                                    root=tmp_path))
    counts = library.merge_artists(context, db_path=path, force=True)
    db = library.connect(path)
    keys = {row[0] for row in db.execute("SELECT key FROM song")}
    assert "johnny nash - i can see clearly now" in keys
    assert "johnny cash - i can see clearly now" not in keys
    assert "johnny nash - song1" in keys and "johnny cash - song1" in keys
    assert counts["split"] == 2
    assert not any(key.startswith("elivs") for key in keys)
    assert "mary wells - u0" in keys            # looked over: two artists
    # not looked over: listed, not put together
    assert "tammy wynett - w9" in keys
    listed = (tmp_path / "nakijken" / "namen" / "typos_new.txt"
              ).read_text(encoding="utf-8")
    assert "Tammy Wynett = Tammy Wynette" in listed
    assert "Mary Wells" not in listed
    db.close()
    library._ALIASES.clear()


def test_a_new_misspelt_artist_goes_to_the_big_one(tmp_path,
                                                   monkeypatch) -> None:
    from modules import library

    path, db = _db(tmp_path)
    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(library, "_config_dir", lambda: config)
    monkeypatch.setattr(library, "load_aliases", lambda config_dir: {})
    library._BIG.clear()
    with db:
        for n in range(25):
            _song(db, "elvis costello", "Elvis Costello", f"s{n}",
                  [f"/m/Elvis Costello - S{n}.cdg"])
        library.put(db, [[f"/m/{library.CDS}/Elvis Costelo - Alison.cdg",
                          1, 1.0, "", ""]])
    keys = {row[0] for row in db.execute("SELECT key FROM song")}
    assert "elvis costello - alison" in keys
    assert not db.execute("SELECT 1 FROM artist WHERE key='elvis costelo'"
                          ).fetchone()
    db.close()
    library._BIG.clear()


def test_e18_keeps_renewing_when_writing_fails(tmp_path, monkeypatch) -> None:
    import json

    from modules import llm_trial, work_queue

    class Queue:
        root = tmp_path

        def reserve(self, host, code, hours):
            raise PermissionError("access denied")

    monkeypatch.setattr(llm_trial.time, "sleep", lambda s: None)
    llm_trial._hold(Queue(), 0.5, host="Pav")
    found = json.loads((tmp_path / work_queue.RESERVED).read_text())
    assert found["host"] == "Pav" and found["until"] > 0
    llm_trial._hold(Queue(), 0, host="Pav")
    found = json.loads((tmp_path / work_queue.RESERVED).read_text())
    assert found["until"] == 0                   # lapsed
