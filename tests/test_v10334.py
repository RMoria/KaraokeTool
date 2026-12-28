"""v1.0.334: a file that moves is followed in the register; Parakeet on
computers with memory for it; the loop of the tests never joins."""
from __future__ import annotations

import inspect
import json

import pytest


def test_the_version() -> None:
    from modules import HELPER_VERSION, __version__

    assert __version__
    assert HELPER_VERSION


@pytest.fixture
def register(tmp_path, monkeypatch):
    """A register of its own and the folders of the media."""
    from modules import case_rules, library, song_db

    base = tmp_path / "songs.db"
    monkeypatch.setattr(case_rules, "PROGRAM_CONFIG", tmp_path)
    monkeypatch.setattr(song_db, "path_of", lambda config: base)
    library.connect(base).close()
    media = tmp_path / "kt_media"
    for name in ("carnaval_mp3", "carnaval_read"):
        (media / name).mkdir(parents=True)
    song = media / "carnaval_mp3" / "A - B.mp3"
    song.write_bytes(b"song")
    library.touch(song)
    return library, base, media, song


def _row(library, base, path):
    db = library.connect(base)
    try:
        return tuple(db.execute("SELECT status, moved_to FROM file WHERE path=?",
                          (str(path),)).fetchone())
    finally:
        db.close()


def test_a_move_is_kept_with_the_song(register) -> None:
    library, base, media, song = register
    first = library.move(song, media / "carnaval_mp3" / "A - Better.mp3")
    second = library.move(first, media / "_to_delete" / "double" / first.name)
    assert _row(library, base, song) == ("gone", str(first))
    assert _row(library, base, first) == ("gone", str(second))
    assert library.now(song) == second and second.is_file()
    assert library.now(media / "unknown.mp3") == media / "unknown.mp3"
    # it comes back: present again, no other place
    library.move(second, song)
    assert _row(library, base, song) == ("present", "")
    assert library.now(song) == song


def test_what_was_heard_goes_with_the_name(register) -> None:
    library, base, media, song = register
    db = library.connect(base)
    with db:
        db.execute("INSERT INTO reading (place, name, data) VALUES "
                   "('carnaval_heard', 'A - B.json', x'00')")
    db.close()
    library.move(song, song.with_name("A - Better.mp3"))
    db = library.connect(base)
    assert [row[0] for row in db.execute("SELECT name FROM reading")] == [
        "A - Better.json"]
    db.close()


def test_a_song_moved_by_hand_is_found_by_the_listing() -> None:
    from modules import library

    known = {"x\\a\\S.mp3": (5, 1.0), "x\\a\\T.mp3": (6, 1.0),
             "x\\a\\U.mp3": (7, 1.0)}
    new = [["x\\b\\s.mp3", 5, 2.0, "", ""], ["x\\b\\T.mp3", 9, 2.0, "", ""],
           ["x\\b\\U.mp3", 7, 2.0, "", ""], ["x\\c\\U.mp3", 7, 2.0, "", ""]]
    assert library.went_where(known, new, known) == {
        "x\\a\\S.mp3": "x\\b\\s.mp3"}


def test_c19_follows_and_leaves_a_song_that_moved(register) -> None:
    from modules import carnaval_listen as c

    library, base, media, song = register
    kept = {"words": [["a", 1.0, True, True]], "lyrics": True}
    assert c.to_read(song, kept)
    there = media / "carnaval_read" / song.name
    assert library.now(song) == there and there.is_file()
    other = media / "carnaval_mp3" / "C - D.mp3"
    other.write_bytes(b"x")
    library.touch(other)
    library.move(other, media / "_to_delete" / "have" / other.name)
    assert c.to_read(other, kept) is False
    assert not (media / "carnaval_read" / "C - D.timing.json").exists()


def test_every_song_moves_through_the_library() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    for name in ("carnaval_mp3", "no_graphics", "listen_rest", "cdg_done"):
        text = (root / "modules" / f"{name}.py").read_text(encoding="utf-8")
        assert "shutil.move" not in text and "library.move" in text, name


def test_parakeet_only_where_there_is_memory(tmp_path) -> None:
    from modules import carnaval_listen as c

    assert "llm_cpu" in c.others_round(tmp_path / "a.mp3", "v",
                                       "ram6")["needs"]
    assert "OTHERS_GB" in inspect.getsource(c.run_round)


def test_the_loop_of_the_tests_never_joins() -> None:
    from modules import gui

    text = inspect.getsource(gui)
    part = text[text.index("def go_through()"):]
    assert ".join(timeout" not in part[:part.index("loop_watch.turns(")]


def test_a_known_pair_of_words_is_not_counted_again(monkeypatch) -> None:
    from modules import lyric_align as a

    a._known_cost.cache_clear()
    first = a.word_cost("carnaval", "karnaval")
    monkeypatch.setattr(a, "char_cost", None)
    assert a.word_cost("carnaval", "karnaval") == first
