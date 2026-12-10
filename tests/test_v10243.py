"""v1.0.243: C.16 - the language model's rounds for the program (titles,
language, artists, a vote on open words); the lines a site puts around a
text go."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace


def test_a_sites_own_lines_go() -> None:
    from modules import lyrics_fetch

    lines = ["17 jaar geleden toegevoegd", "door Europeetje", "",
             "Door de nacht loop ik", "alleen naar huis", "door de regen",
             "", "3 jaar geleden voor het laatst gewijzigd"]
    assert lyrics_fetch.site_lines(lines) == [
        "", "Door de nacht loop ik", "alleen naar huis", "door de regen",
        ""]
    plain = ["Door de nacht loop ik", "alleen naar huis"]
    assert lyrics_fetch.site_lines(plain) == plain


def test_m9_takes_them_out_of_the_register() -> None:
    from modules import lyrics_whole

    assert lyrics_whole.RULES == 2
    new, left = lyrics_whole.whole(
        "songteksten.txt", "2 jaar geleden toegevoegd\ndoor onbekend\n"
        "la la la\nhey hey\n")
    assert new == "la la la\nhey hey\n" and left == 0
    data = json.dumps({"lines": ["5 jaar geleden toegevoegd", "na na"]})
    new, _left = lyrics_whole.whole("reference.json", data)
    assert json.loads(new)["lines"] == ["na na"]
    assert lyrics_whole.whole("x.txt", "just a song\nno more\n") == \
        (None, 0)


def test_a_clean_title_is_only_words_that_were_there() -> None:
    from modules.llm_rounds import clean_title

    assert clean_title("Waterloo [MT Karaoke]", "Waterloo") == "Waterloo"
    assert clean_title("Heart Of House [Atoy Karaoke]",
                       "Heart of Glass") == ""
    assert clean_title("Year 3000", "Year 3000") == ""
    assert clean_title("SC8125-04 - Help", "") == ""


def test_the_models_vote_teaches_no_rule(tmp_path) -> None:
    from modules import open_words

    assert open_words.LLM_ANSWERS in open_words.ANSWER_FOLDERS
    base = open_words.home(tmp_path)
    (base / open_words.LLM_ANSWERS).mkdir(parents=True)
    for n in range(30):
        (base / open_words.LLM_ANSWERS / f"cd_{n}.json").write_text(
            json.dumps({"answers": {"1": {"choice": "love"}}}),
            encoding="utf-8")
    found = open_words.count_answers(tmp_path)
    assert not found.get("pairs")
    # alone it is one vote: not agreed
    one = open_words.answers(tmp_path, "cd", "0")["answers"]["1"]
    assert not open_words.agreed(one, {}, ["lave", "love"])


def test_c16_carries_out_what_came_back(tmp_path, monkeypatch) -> None:
    from modules import library, llm_rounds

    path = tmp_path / "kt_songs.db"
    db = library.connect(path)
    config = tmp_path / "config"
    config.mkdir()
    monkeypatch.setattr(library, "_config_dir", lambda: config)
    with db:
        db.execute("INSERT INTO artist (key, name) VALUES ('abba', 'ABBA')")
        db.execute("INSERT INTO song (key, artist_key, title) VALUES "
                   "('abba - waterloo mt karaoke', 'abba', "
                   "'Waterloo MT Karaoke')")
        db.execute("INSERT INTO song (key, artist_key, title) VALUES "
                   "('abba - heart of house karaoke', 'abba', "
                   "'Heart Of House Karaoke')")
        db.execute("INSERT INTO song (key, artist_key, title, "
                   "language_from) VALUES ('abba - sos', 'abba', 'SOS', "
                   "'unsure')")
    items = {"titles": llm_rounds.title_items(db, {}),
             "artists": [{"id": "x", "a": "Abab", "b": "ABBA"}]}
    assert {i["id"] for i in items["titles"]} == {
        "abba - waterloo mt karaoke", "abba - heart of house karaoke"}
    counts = llm_rounds.apply(db, config, {
        "titles_answers": {"abba - waterloo mt karaoke": "Waterloo",
                           "abba - heart of house karaoke":
                           "Heart of Glass"},
        "language_answers": {"abba - sos": "en"},
        "artists_answers": {"x": "Yes"}}, items)
    keys = {row[0] for row in db.execute("SELECT key FROM song")}
    assert "abba - waterloo" in keys
    assert "abba - heart of house karaoke" in keys
    assert counts["titles"] == 1 and counts["languages"] == 1
    assert db.execute("SELECT language_from FROM song WHERE key="
                      "'abba - sos'").fetchone()[0] == "llm"
    assert "ja | Abab = ABBA" in (config / library.TYPOS_REVIEWED
                                  ).read_text(encoding="utf-8")
    # asked once: not again; a new file of that name follows
    titles = llm_rounds.load_titles(config)
    assert set(titles) == {"abba - waterloo mt karaoke",
                           "abba - heart of house karaoke"}
    assert llm_rounds.title_items(db, titles) == []
    library._TITLES.clear()
    monkeypatch.setattr(library, "load_aliases", lambda config_dir: {})
    with db:
        library.put(db, [[f"/m/{library.CDS}/ABBA - Waterloo MT Karaoke"
                          ".cdg", 1, 1.0, "", ""]])
    assert db.execute("SELECT song_key FROM file").fetchone()[0] == \
        "abba - waterloo"
    db.close()
    library._TITLES.clear()
    library._ALIASES.clear()


def _script():
    path = Path(__file__).resolve().parents[1] / "tools" / "llm_host.py"
    spec = importlib.util.spec_from_file_location("llm_host", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pav_votes_on_the_open_words(tmp_path, monkeypatch) -> None:
    script = _script()
    base = tmp_path / "nakijken_taak"
    (base / "open").mkdir(parents=True)
    (base / "open" / "cd_a.json").write_text(json.dumps({"words": [
        {"id": "1", "line": "i [[lave]] you", "offered": ["lave", "love"]},
        {"id": "2", "line": "[[only]] one", "offered": ["only"]}]}),
        encoding="utf-8")
    monkeypatch.setattr(script, "ask", lambda messages, most=4, **kw:
                        ("love", 0.1))
    out = script.program_rounds({"open_words": {"folder": str(base)},
                                 "titles": [{"id": "t", "artist": "A",
                                             "given": "X (Karaoke)"}]})
    assert out["open_words"] == 1 and out["open_chosen"] == 1
    answer = json.loads((base / "answers_llm" / "cd_a.json").read_text(
        encoding="utf-8"))
    assert answer["answers"]["1"]["choice"] == "love"
    assert out["titles_answers"] == {"t": "love"}
    # answered since: not again
    again = script.program_rounds({"open_words": {"folder": str(base)}})
    assert again["open_words"] == 0


def test_c16_is_a_test_beside_the_others() -> None:
    from modules import experiments, gui

    assert "C.16" in [action.code for action in experiments.actions()]
    assert "C.16" in gui.ASIDE_HERE
    assert SimpleNamespace
