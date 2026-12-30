"""v1.0.351: downloads compared with the checksum of their source, C.16
without a model for a few words, the language over the whole song, the
lyrics as the truth in C.22."""
from __future__ import annotations

import hashlib
import json
from types import SimpleNamespace

import pytest


def test_version():
    from modules import __version__

    assert __version__


def _listed(sha):
    return lambda repo, revision, folder: [
        {"path": "a.gguf", "lfs": {"oid": sha}}, {"path": "small.json"}]


def test_the_checksum_of_the_source() -> None:
    from modules import checked_fetch as cf

    url = "https://huggingface.co/o/m/resolve/main/a.gguf"
    assert cf.hub_sha(url, _listed("a" * 64)) == "a" * 64
    assert cf.hub_sha(url, _listed("short")) == ""
    assert cf.hub_sha("https://elsewhere/a.gguf", _listed("a" * 64)) == ""

    def away(*_a):
        raise OSError

    assert cf.hub_sha(url, away) == ""


def test_the_models_of_the_listeners(tmp_path, monkeypatch) -> None:
    from modules import checked_fetch as cf

    monkeypatch.setattr(cf, "LEAST_BYTES", 3)
    place = tmp_path / "models--o--m" / "snapshots" / "r1"
    place.mkdir(parents=True)
    model = place / "a.gguf"
    model.write_bytes(b"whole")
    good = hashlib.sha256(b"whole").hexdigest()
    assert cf.look(tmp_path, lambda *a: []) == "unknown" and model.exists()
    assert cf.look(tmp_path, _listed(good)) == "whole"
    assert cf.look(tmp_path, _listed("b" * 64)) == ""       # looked at once
    model.write_bytes(b"other contents")
    assert cf.look(tmp_path, _listed(good)) == "damaged"
    assert not model.exists()
    assert cf.look(tmp_path / "none") == ""


def test_a_damaged_model_is_fetched_again(tmp_path, monkeypatch) -> None:
    import llm_host

    from modules import checked_fetch

    monkeypatch.setattr(llm_host, "CACHE", tmp_path)
    monkeypatch.setattr(llm_host, "DAMAGED", [])
    monkeypatch.setattr(checked_fetch, "hub_sha", lambda url:
                        hashlib.sha256(b"good").hexdigest())
    path = tmp_path / "m.gguf"
    path.write_bytes(b"evil")                   # the same size
    path.with_suffix(".json").write_text(json.dumps({"size": 4}))
    fetched = []

    def fetch(url, target):
        fetched.append(url)
        target.write_bytes(b"good" if len(fetched) > 1 else b"gone")

    monkeypatch.setattr(llm_host, "fetch", fetch)
    url = "https://huggingface.co/o/m/resolve/main/m.gguf"
    assert llm_host.cached_model(url) == (path, False)
    assert path.read_bytes() == b"good" and len(fetched) == 2
    assert llm_host.DAMAGED == ["m.gguf", "m.gguf"]
    monkeypatch.setattr(checked_fetch, "sha_of", None)      # not once more
    assert llm_host.cached_model(url) == (path, True)
    llm_host.look_again(path)
    assert "sha256" not in json.loads(path.with_suffix(".json").read_text())


def test_a_model_that_talks_nonsense(monkeypatch) -> None:
    import llm_host

    monkeypatch.setattr(llm_host, "ask", lambda *a, **k: ("karaoke", 0.1))
    assert llm_host.healthy()
    monkeypatch.setattr(llm_host, "ask", lambda *a, **k: ("olandstal", 0.1))
    assert not llm_host.healthy()
    assert llm_host.garbled("cidelesslyently", ["Wi?th", "with"])
    assert not llm_host.garbled("within", ["Wi?th", "with"])
    assert not llm_host.garbled("everything", ["evxthng"])


def test_a_word_without_an_answer_is_asked_twice(tmp_path,
                                                 monkeypatch) -> None:
    import llm_host

    (tmp_path / "open").mkdir()
    (tmp_path / "open" / "cd_a.json").write_text(json.dumps({"words": [
        {"id": "1", "offered": ["nlght", "night"], "lyrics": "night",
         "line": "x"}]}))
    monkeypatch.setattr(llm_host, "phase", lambda text: None)
    monkeypatch.setattr(llm_host, "GARBLED", {"row": 0, "all": 0,
                                              "again": 0})
    monkeypatch.setattr(llm_host, "neutral_choice",
                        lambda item: "戭放矢")
    task = {"folder": str(tmp_path), "most": 100}
    asked = [llm_host.open_words(task)["open_words"] for _ in range(3)]
    assert asked == [1, 1, 0]


def test_no_model_for_a_few_words(tmp_path) -> None:
    from modules import llm_rounds as r

    now = 1_000_000.0
    r.after_run(tmp_path, "q35-9b", ["same"], {"open_words": 15}, now=now,
                most=2000)
    assert r.next_run(tmp_path, now=now) == ("q35-35b", ["none", "same"])
    # past the hours of collecting, the same day
    assert r.next_run(tmp_path, now=now + 8 * 3600)[0] == "q35-35b"
    assert r.next_run(tmp_path, now=now + 25 * 3600)[0] == "q35-9b"
    assert not r.nothing_now(tmp_path, now=now)
    r.after_run(tmp_path, "q35-35b", ["none", "same"], {"open_words": 20},
                now=now, most=2000)
    r.after_run(tmp_path, "7b", ["differ"], {"open_words": 0}, now=now,
                most=2000)
    assert r.nothing_now(tmp_path, now=now)
    r.rest(tmp_path, now=now)
    assert not r.rested(tmp_path, now=now + 60)
    assert r.rested(tmp_path, now=now + 7 * 3600)
    assert not r.rested(tmp_path, now=now + 7 * 3600)       # said once
    assert not r.nothing_now(tmp_path, now=now + 7 * 3600)


def test_a_model_without_words_lets_the_next_one_go(tmp_path) -> None:
    from modules import llm_rounds as r

    now = 1_000_000.0
    gone = {"open_words": 15, "model_gone": True}
    r.after_run(tmp_path, "q35-9b", ["same"], gone, now=now, most=2000)
    assert r.next_run(tmp_path, now=now)[0] == "q35-9b"
    r.after_run(tmp_path, "q35-9b", ["same"], gone, now=now, most=2000)
    assert r.next_run(tmp_path, now=now) == ("q35-35b", ["none"])


def test_only_a_language_there_is(tmp_path) -> None:
    from modules import library, llm_rounds, song_language

    assert song_language.code_of("NL ") == "nl"
    assert song_language.code_of("olandstal") == ""
    assert song_language.code_of("ol") == ""
    db = library.connect(tmp_path / "kt_songs.db")
    with db:
        for key in ("a - x", "a - y"):
            db.execute("INSERT INTO song (key, artist_key, title, "
                       "language_from) VALUES (?, 'a', 'x', 'unsure')",
                       (key,))
    counts = llm_rounds.apply(db, tmp_path, {
        "language_answers": {"a - x": "nl", "a - y": "exusationale"},
        "artists_answers": {"p|q": "no"}},
        {"artists": [{"id": "p|q", "a": "p", "b": "q"}]})
    assert counts["languages"] == 1
    assert [tuple(row) for row in db.execute(
        "SELECT language, language_from FROM song ORDER BY key")] == [
        ("nl", "llm"), ("", song_language.NOT_TOLD)]
    assert llm_rounds._asked(tmp_path) == ["p|q"]
    db.close()


def test_the_whole_song_tells_its_language() -> None:
    from modules import song_language as sl

    def detect(part):
        return [("nl", 1.0)] if "huis" in part else \
            [("es", 1.0)] if "casa" in part else []

    song = ["la la " * 15] + ["huis " * 30] * 2 + \
        [f"huis {n} aa bb " * 10 for n in "cdef"] + ["casa " * 30]
    words = sl.words_of(song)
    language, share, _count = sl.judge(words, detect)
    assert language == "nl" and 0.6 <= share < 0.9
    assert len(sl.spread(words, 60)) == 60
    assert sl.spread(words, 60)[-1] == "casa"


def test_the_makers_advertising_goes() -> None:
    from modules import song_language as sl

    songs = {f"a - t{n}": ["buy this track below here now",
                           f"song{n}x own{n}y words{n}z here", "la la la la"]
             for n in "abcdefg"}
    adverts = sl.adverts_in(songs)
    assert ("buy", "this", "track", "below") in adverts
    assert ("la", "la", "la", "la") not in adverts
    left = sl.words_of(songs["a - ta"], adverts)
    assert "track" not in left and "songax" not in left[:0] and "la" in left


def test_the_models_languages_are_told_again(tmp_path) -> None:
    from modules import library, song_language

    config = tmp_path / "config"
    path = tmp_path / "kt_songs.db"
    db = library.connect(path)
    with db:
        db.execute("INSERT INTO song (key, artist_key, title, language, "
                   "language_from) VALUES ('a - x', 'a', 'x', 'ol', 'llm')")
        db.execute("INSERT INTO song (key, artist_key, title, language, "
                   "language_from) VALUES ('a - z', 'a', 'z', 'en', 'disc')")
    db.close()
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=config,
                                                    root=tmp_path))
    song_language.run(context, detect=lambda s: [], db_path=path)
    db = library.connect(path)
    assert [row[0] for row in db.execute(
        "SELECT language FROM song ORDER BY key")] == ["", "en"]
    with db:
        db.execute("UPDATE song SET language='nl', language_from='llm' "
                   "WHERE key='a - x'")
    db.close()
    song_language.run(context, detect=lambda s: [], db_path=path)
    db = library.connect(path)
    assert db.execute("SELECT language FROM song WHERE key='a - x'"
                      ).fetchone()[0] == "nl"               # once
    db.close()


@pytest.fixture()
def _c22(monkeypatch, tmp_path):
    from modules import open_words, two_readers

    monkeypatch.setattr(open_words, "_KNOWN", [frozenset({
        "knowing", "chauffeur", "where", "that", "than", "title",
        "night"})])
    monkeypatch.setattr(two_readers, "_config", lambda: tmp_path)
    return two_readers


def test_the_lyrics_are_the_truth(_c22) -> None:
    said = _c22.said
    assert said("KNOWlN'", "Knowing", "KNOWIN'", "Knowin'") == "Knowing"
    assert said("x", "haha", "HA-HA", "ha-ha") == "haha"
    assert said("x", "Where", "WHE-E-ERE", "whe-e-ere") == "Where"
    assert said("x", "chauffeur", "CHAUFFER", "chauffer") == "chauffeur"
    assert said("x", "chaufeur", "chauffeur", "chauffeur") == "chauffeur"
    assert said("x", "that", "than", "than") == ""


def test_what_counts_as_right(_c22) -> None:
    state = {"alike": 8099, "right": 7917}              # counted before
    words = [{"id": n, "truth": truth, "hard": False, "first": first}
             for n, truth, first in (
                 ("1", "Knowing", ""), ("2", "that", ""),
                 ("3", "title", "that"), ("4", "that", ""))]
    _c22.tally(state, words, {"1": ["KNOWIN'"] * 2, "2": ["than"] * 2,
                              "3": ["That"] * 2, "4": ["xqzz"] * 2})
    assert state["alike"] == 2 and state["right"] == 1
    assert state["aside"] == 2
    assert not _c22.trusted()


def test_a_script_of_e17_is_a_kind_of_its_own() -> None:
    import inspect

    from modules import helper_script

    assert '"storage:e17"' in inspect.getsource(helper_script.run)

