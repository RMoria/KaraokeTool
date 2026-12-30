"""v1.0.337: the times of the songs heard - per line, word and syllable."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from modules import __version__, heard_timing, song_timing as st


def test_version() -> None:
    assert __version__


# -- modules.song_timing -------------------------------------------------

def test_every_listener_has_its_own_lag() -> None:
    true = [10.0, 10.5, 11.0]
    firsts = [True, False, False]
    rows = {name: [x + pair[int(first)] for x, first in zip(true, firsts)]
            for name, pair in st.LAGS.items()}
    assert st.by_listeners(rows, firsts) == pytest.approx(true)
    # one of them alone is as good
    assert st.by_listeners({"murmel": rows["murmel"]}, firsts
                           ) == pytest.approx(true)


def test_the_heaviest_group_decides() -> None:
    assert st.agreed([(1.0, 1.0), (1.1, 1.0), (5.0, 1.5)]
                     ) == pytest.approx(1.05)
    assert st.agreed([]) is None


def test_aligners_are_believed_together_not_alone() -> None:
    nobody = {"whisper": [None, None]}
    both = {"mms": [[3.0, 0.9], [4.0, 0.1]],
            "whisperx": [[3.1, 0.9], [9.0, 0.9]]}
    placed = st.by_listeners(nobody, [False, False], aligned=both)
    assert placed[0] == pytest.approx(3.04)
    assert placed[1] is None


def test_a_time_that_jumps_is_no_time() -> None:
    assert st.in_order([1.0, 2.0, 90.0, 3.0, None, 4.0]
                       ) == [1.0, 2.0, None, 3.0, None, 4.0]


def test_anothers_times_shifted_faster_and_with_a_part_cut_out() -> None:
    theirs = [i * 0.5 for i in range(200)]
    ours = [x * 1.02 + 7.0 if x < 50 else x * 1.02 - 5.0 for x in theirs]
    # a few words the listeners placed wrong
    told = [y + (3.0 if n % 17 == 0 else 0.0) for n, y in enumerate(ours)]
    fitted = st.fit(list(zip(theirs, told)))
    assert st.trusted(fitted)
    assert fitted["speed"] == pytest.approx(1.02, abs=0.006)
    for x, y in list(zip(theirs, ours))[::9]:
        assert st.moved(fitted, x) == pytest.approx(y, abs=0.12)


def test_another_recording_is_not_believed() -> None:
    import random

    rng = random.Random(4)
    theirs = [i * 0.5 for i in range(100)]
    ours = sorted(rng.uniform(0, 200) for _ in theirs)
    assert not st.trusted(st.fit(list(zip(theirs, ours))))
    assert st.fit([(1.0, 2.0)] * 5) is None


def test_words_nobody_placed_lie_by_their_syllables() -> None:
    words = ["ik", "kampioen", "ben", "dus"]
    full = st.filled(words, [1.0, None, None, 2.0])
    assert full[0] == 1.0 and full[3] == 2.0
    assert full[1] < full[2]
    # three syllables last longer than one
    assert full[2] - full[1] > 2 * (full[1] - full[0])
    assert st.filled(words, [None] * 4) == []
    before = st.filled(words, [None, None, 5.0, None])
    assert before[0] < before[1] < 5.0 < before[3]


def test_syllables_make_the_word_and_fill_it() -> None:
    parts = st.syllables("kampioen", 2.0, 2.9)
    assert "".join(p["text"] for p in parts) == "kampioen"
    assert parts[0]["start"] == 2.0 and parts[-1]["end"] == 2.9
    assert all(a["end"] == b["start"] for a, b in zip(parts, parts[1:]))
    assert len(st.syllables("ja", 1.0, 1.2)) == 1


def test_the_syllables_somebody_timed_are_taken() -> None:
    parts = [("lek", 1.0), ("ker", 1.7)]
    found = st.sung(parts, "Lekker", 1.0, 2.0)
    assert [p["text"] for p in found] == ["Lek", "ker"]
    assert found[1]["start"] == 1.7
    assert st.sung(parts, "anders", 1.0, 2.0) == []
    assert st.sung([("lek", 1.0), ("ker", 9.0)], "lekker", 1.0, 2.0) == []


def _song(count: int = 60) -> tuple[list, list]:
    words = [f"woord{chr(97 + i % 26)}{chr(97 + i // 26)}"
             for i in range(count)]
    lines = [words[i:i + 6] for i in range(0, count, 6)]
    starts = [2.0 + i * 0.5 + (i // 6) * 1.5 for i in range(count)]
    return lines, starts


def test_a_song_gets_lines_words_and_syllables() -> None:
    lines, true = _song()
    heard = {"parakeet": [None if i % 7 == 3 else x + st.LAGS["parakeet"][
        int(i % 6 == 0)] for i, x in enumerate(true)]}
    other = {"name": "lrclib", "words": [(i, x - 4.0) for i, x in
                                         enumerate(true)]}
    alone = st.timed(lines, heard)
    assert [len(line["words"]) for line in alone["lines"]] == [6] * 10
    assert alone["placed"] < 1.0 and alone["from"] == {}
    made = st.timed(lines, heard, [other])
    got = [word["start"] for line in made["lines"] for word in line["words"]]
    assert got == pytest.approx(true, abs=0.03)
    assert made["from"]["lrclib"] == 1.0
    for line in made["lines"]:
        assert line["start"] == line["words"][0]["start"]
        assert line["end"] == line["words"][-1]["end"]
        for word in line["words"]:
            assert word["syllables"][0]["start"] == word["start"]
            assert word["end"] > word["start"]


def test_times_per_line_help_the_lines() -> None:
    lines, true = _song(120)
    heard = {"whisper": [x + st.LAGS["whisper"][int(i % 6 == 0)]
                         for i, x in enumerate(true)]}
    heard["whisper"][30:36] = [None] * 6
    other = {"name": "lrclib_lines",
             "lines": [(i, true[i] + 11.0) for i in range(0, 120, 6)]}
    made = st.timed(lines, heard, [other])
    assert made["lines"][5]["start"] == pytest.approx(true[30], abs=0.1)
    assert "lrclib_lines" in made["from"]


def test_the_render_takes_the_lines() -> None:
    from modules import cdg_videos

    lines, true = _song()
    made = st.timed(lines, {"parakeet": true})
    timed, singers = cdg_videos.timed_lines(made)
    assert len(timed) == 10 and singers is None
    assert timed[0].text == " ".join(lines[0])


def test_compare() -> None:
    row = st.compare([1.0, 2.0, 3.0], [1.05, 2.25, 9.0])
    assert row["n"] == 3 and row["0.1"] == pytest.approx(1 / 3)
    assert row["far"] == pytest.approx(1 / 3)
    assert st.compare([], []) == {"n": 0}


# -- modules.heard_timing ------------------------------------------------

def _heard(lines, true) -> dict:
    words = [w for line in lines for w in line]
    first = [n == 0 for line in lines for n in range(len(line))]
    rows = {name: [[w, round(x + st.LAGS[name][int(f)], 2)]
                   for w, x, f in zip(words, true, first)]
            for name in st.LAGS}
    return {"words": [[w, x, True, True, True] for w, x in zip(words, true)],
            "lyrics": True, "whisper": rows["whisper"],
            "murmel_words": rows["murmel"],
            "others": {"parakeet": rows["parakeet"]}, "scored": "2:x"}


def _lrclib(lines, true, shift: float):
    from modules.synced_lyrics import Synced, SyncedLine

    at, out = 0, []
    for line in lines:
        rows = [(w, true[at + n] + shift) for n, w in enumerate(line)]
        out.append(SyncedLine(" ".join(line), rows[0][1], rows))
        at += len(line)
    return Synced(out, 100.0)


def test_a_heard_song_is_timed_once(monkeypatch, tmp_path) -> None:
    from modules import synced_lyrics

    lines, true = _song()
    monkeypatch.setattr(synced_lyrics, "load",
                        lambda *a, **k: _lrclib(lines, true, 3.0))
    data = _heard(lines, true)
    mp3 = tmp_path / "Artiest - Liedje.mp3"
    learned = heard_timing.lags(tmp_path)
    assert learned == st.LAGS
    assert heard_timing.give(mp3, data, learned)
    assert not heard_timing.give(mp3, data, learned)
    assert data["timed_from"] == {"lrclib": 1.0}
    assert [line["text"] for line in data["lines"]] == [
        " ".join(line) for line in lines]
    # another lag: anew
    assert heard_timing.give(mp3, data, {**learned, "murmel": (0.5, 0.5)})


def test_lines_come_from_the_times_when_nobody_has_them() -> None:
    lines, true = _song()
    data = _heard(lines, true)
    made = heard_timing.time_song(data, [], st.LAGS)
    assert sum(len(line["words"]) for line in made["lines"]) == 60
    assert 5 <= len(made["lines"]) <= 20


def test_usdb_gives_its_own_syllables(tmp_path) -> None:
    lines = [["lekker", "dansen", "gaan", "we", "nu"]] * 6
    at, usdb, true = 1.0, [], []
    for line in lines:
        rows = []
        for word in line:
            half = len(word) // 2
            rows.append({"text": word, "start": at, "end": at + 0.5,
                         "syllables": [
                             {"text": word[:half], "start": at,
                              "end": at + 0.1},
                             {"text": word[half:], "start": at + 0.1,
                              "end": at + 0.5}]})
            true.append(at)
            at += 0.6
        usdb.append({"words": rows})
        at += 1.0
    mp3 = tmp_path / "A - B.mp3"
    mp3.with_suffix(".usdb.json").write_text(json.dumps({"lines": usdb}),
                                             encoding="utf-8")
    before = heard_timing.timed_before(mp3)
    assert [item["name"] for item in before] == ["usdb"]
    made = heard_timing.time_song(_heard(lines, true), before, st.LAGS)
    first = made["lines"][0]["words"][0]["syllables"]
    assert [p["text"] for p in first] == ["lek", "ker"]
    assert first[1]["start"] == pytest.approx(1.1, abs=0.03)


def test_the_lags_are_learned_from_timed_songs() -> None:
    songs = []
    wrong = {"whisper": (-0.22, -0.40), "murmel": (0.30, 0.25),
             "parakeet": (0.04, 0.01)}
    lines, true = _song()
    for shift in range(12):
        data = _heard(lines, true)
        for name, key in (("whisper", "whisper"),
                          ("murmel", "murmel_words")):
            first = [n == 0 for line in lines for n in range(len(line))]
            data[key] = [[row[0], x + wrong[name][int(f)]] for row, x, f in
                         zip(data[key], true, first)]
        synced = _lrclib(lines, true, float(shift))
        songs.append((data, [{"name": "lrclib", "whole": True, "lines": [
            {"start": line.start, "words": [(w, s, []) for w, s in
                                            line.words]}
            for line in synced.lines]}]))
    found = heard_timing.learn(songs, st.LAGS)
    for name, pair in wrong.items():
        assert found[name][:2] == pytest.approx(pair, abs=0.03)
        assert found[name][3] == 12
    totals, count = heard_timing._totals(songs, {
        name: row[:2] for name, row in found.items()})
    assert count == 12
    now = st.compare(*totals[("now", "word")])
    before = st.compare(*totals[("before", "word")])
    assert now["0.1"] == 1.0 and before["0.1"] < 0.1


def test_what_the_aligners_laid_belongs_to_these_words() -> None:
    lines, true = _song()
    data = _heard(lines, true)
    words = [row[0] for row in data["words"]]
    data["laid"] = {"mms": [[x, 0.9] for x in true],
                    "of": heard_timing.of_words(words)}
    assert set(heard_timing.aligned_of(data)) == {"mms"}
    before = heard_timing.stamp(data, st.LAGS)
    data["words"] = data["words"][:-1]
    assert heard_timing.aligned_of(data) == {}
    assert heard_timing.stamp(data, st.LAGS) != before


def test_found_words_go_to_their_place() -> None:
    assert heard_timing.in_place(
        ["Ja,", "wij", "gaan", "nog"],
        [("ja", 1.0, 0.9), ("gaan", 2.0, 0.5), ("xx", 3.0, 0.5)]) == [
            [1.0, 0.9], None, [2.0, 0.5], None]


def test_the_lyrics_laid_on_the_voice(monkeypatch, tmp_path) -> None:
    from modules import mms_align, word_alignment
    from modules.whisper import Segment, Word

    monkeypatch.setattr(word_alignment, "_load_mono_16k",
                        lambda path: [0.0] * 16000 * 10)
    monkeypatch.setattr(word_alignment, "is_available", lambda: True)
    monkeypatch.setattr(mms_align, "is_available", lambda: True)
    monkeypatch.setattr(mms_align, "align", lambda audio, spans: [
        [[w, low + n, low + n + 0.5, 0.8] for n, w in enumerate(line)]
        for low, high, line in spans])
    monkeypatch.setattr(word_alignment, "refine", lambda path, segments, lang:
                        tuple(Segment(index=s.index, text=s.text,
                                      start=s.start, end=s.end, words=tuple(
                                          Word(w, s.start + n + 0.1,
                                               s.start + n + 0.4, 0.7)
                                          for n, w in enumerate(
                                              s.text.split())))
                              for s in segments))
    found = heard_timing.lay(tmp_path / "v.wav", [["een", "twee"], ["drie"]],
                             [[1.0, 4.0], [5.0, 20.0]], "nl")
    assert found["mms"] == [[1.0, 0.8], [2.0, 0.8], [5.0, 0.8]]
    assert found["whisperx"] == [[1.1, 0.7], [2.1, 0.7], [5.1, 0.7]]


def test_e33_from_the_songs_to_the_report(monkeypatch, tmp_path) -> None:
    from types import SimpleNamespace

    from modules import heard_store, synced_lyrics

    lines, true = _song()
    monkeypatch.setattr(synced_lyrics, "load",
                        lambda *a, **k: _lrclib(lines, true, 3.0))
    (tmp_path / "config").mkdir()
    folder = tmp_path / "carnaval_read"
    folder.mkdir()
    songs = []
    for n in range(12):
        mp3 = folder / f"Artiest - Liedje {n}.mp3"
        mp3.write_bytes(b"x")
        path = tmp_path / f"Artiest - Liedje {n}.json"
        data = _heard(lines, true)
        heard_store.write(path, data)
        (folder / f"{mp3.stem}.timing.json").write_text("{}",
                                                         encoding="utf-8")
        songs.append((path, mp3))
    asked = []
    monkeypatch.setattr(heard_timing, "songs_of", lambda context: songs)
    monkeypatch.setattr(heard_timing, "_lay_all",
                        lambda context, found, learned, cancelled, *_rule:
                        asked.extend(heard_timing.to_lay(found, cancelled)))
    text = heard_timing.run(SimpleNamespace(paths=SimpleNamespace(
        root=tmp_path, config_dir=tmp_path / "config")), None,
        lambda: False)
    assert "12" in text and "100%" in text
    assert len(asked) == 12
    beside = json.loads((folder / "Artiest - Liedje 3.timing.json"
                         ).read_text(encoding="utf-8"))
    assert len(beside["lines"]) == 10
    assert (tmp_path / "config" / heard_timing.LAGS_FILE).is_file()
    payload = heard_timing.asked(songs[0][1], heard_store.read(songs[0][0]),
                                 st.LAGS)
    assert payload["lines"] == lines and len(payload["near"]) == 10
    assert Path(payload["mp3"]) == songs[0][1]


def test_c19_gives_the_times(monkeypatch, tmp_path) -> None:
    from modules import carnaval_listen, heard_store, synced_lyrics

    monkeypatch.setattr(synced_lyrics, "load", lambda *a, **k: None)
    lines, true = _song()
    data = _heard(lines, true)
    path = tmp_path / "Artiest - Liedje.json"
    heard_store.write(path, data)
    lyric = [w for line in lines for w in line]
    assert carnaval_listen.rescore(path, lyric, tmp_path /
                                   "Artiest - Liedje.mp3")
    assert heard_store.read(path)["lines"]


# -- modules.library: two under one name, and Dutch by most of his songs ---

SPLITS = """# two under one name
Cats | Memory; Mister Mistoffelees = Cats (musical)
Cats | * = The Cats
Anastacia | Once Upon A December = Anastasia (film)
"""


def test_two_under_one_name_are_told_apart(tmp_path, monkeypatch) -> None:
    from modules import library as lib

    (tmp_path / lib.SPLIT).write_text(SPLITS, encoding="utf-8")
    monkeypatch.setattr(lib, "_config_dir", lambda: tmp_path)
    assert lib.key_of("Cats", "Memory") == "cats musical - memory"
    assert lib.key_of("The Cats", "One Way Wind") == "cats - one way wind"
    db = lib.connect(tmp_path / "kt_songs.db")
    rows = [["\\\\s\\g\\kt_media\\karaokevideo\\karafun\\" + name, 10, 1.0,
             "", ""] for name in (
                 "Cats - Memory.mp4", "Cats - One Way Wind.mp4",
                 "Anastacia - Once Upon a December.mp4",
                 "Anastacia - Boom.mp4")]
    with db:
        lib.settle(db, lib.put(db, rows))
    lib.best_names(db)
    found = dict(db.execute("SELECT s.key, a.name FROM song s JOIN artist a "
                            "ON a.key = s.artist_key"))
    assert found == {
        "cats musical - memory": "Cats (musical)",
        "cats - one way wind": "The Cats",
        "anastasia film - once upon a december": "Anastasia (film)",
        "anastacia - boom": "Anastacia"}
    # songs of before go to their own name, and stay there
    with db:
        db.execute("UPDATE song SET key='cats - memory', artist_key='cats' "
                   "WHERE key='cats musical - memory'")
        db.execute("UPDATE file SET song_key='cats - memory' WHERE "
                   "song_key='cats musical - memory'")
    assert lib.rekey(db)["moved"] == 1
    assert lib.rekey(db)["moved"] == 0
    assert db.execute("SELECT artist_key FROM song WHERE title='Memory'"
                      ).fetchone()[0] == "cats musical"


def test_one_dutch_disc_makes_no_dutch_artist(tmp_path) -> None:
    from modules import library as lib

    db = lib.connect(tmp_path / "kt_songs.db")
    names = ["Desperado", "Hotel California", "Tequila Sunrise", "Take It"]
    with db:
        for n, name in enumerate(names[:3]):
            db.execute("INSERT INTO discs (place, name, language) VALUES "
                       "('collection', ?, ?)", (f"Eagles - {name}.cdg",
                                                "nl" if n == 0 else "en"))
        lib.settle(db, lib.put(db, [
            [f"\\\\s\\g\\kt_media\\cd_collectie\\Eagles - {name}.cdg", 10,
             1.0, "", ""] for name in names]))
        # a language of the old rule goes
        db.execute("UPDATE song SET language='nl', language_from='artist' "
                   "WHERE title='Take It'")
        lib.settle(db, [])
    found = dict(db.execute("SELECT title, language FROM song"))
    assert found["Take It"] == "" and found["Hotel California"] == "en"
    assert db.execute("SELECT dutch FROM artist").fetchone()[0] == 0


# -- counting right words, and the language model in smaller portions ------

def test_words_right_are_counted_by_the_best_way() -> None:
    from modules import sure_words

    truth = "a b c x a b c d e f".split()
    heard = "a b c d e f x".split()
    assert len(sure_words.paired(truth, heard)) == 6
    assert sure_words.paired(["a", "b"], ["b", "a"]) in ([(0, 1)], [(1, 0)])
    assert sure_words.paired([], ["a"]) == []


def test_what_the_model_had_no_time_for_is_asked_again(monkeypatch) -> None:
    from modules import llm_rounds, sure_trial

    calls = []

    def ask(context, cancelled, model, items):
        calls.append([item["id"] for item in items])
        # every time only the first two get an answer
        return {item["id"]: ["regel"] for item in items[:2]}, ""

    class Kept:
        def __init__(self, *_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

    monkeypatch.setattr(sure_trial, "_ask", ask)
    monkeypatch.setattr(llm_rounds, "Kept", Kept)
    kept = {"A - B": {"whisper": [["een", 1.0, 0.9], ["twee", 2.0, 0.5]]}}
    assert sure_trial._asked_all(None, [{"name": "A - B"}], kept,
                                 ["q35-9b"], lambda: None,
                                 lambda: False) == []
    assert [len(call) for call in calls] == [4, 2]
    assert set(kept["A - B"]["llm"]["q35-9b"]) == set(sure_trial.ASKED)


def test_the_language_model_stops_in_time(monkeypatch) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "llm_host_337", Path(__file__).resolve().parents[1] / "tools" /
        "llm_host.py")
    host = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(host)
    clock = iter([0.0, 10.0, host.TEXTS_S + 1, host.TEXTS_S + 2])
    monkeypatch.setattr(host.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(host, "song_text", lambda item: "x")
    monkeypatch.setattr(host, "phase", lambda text: None)
    assert host.song_texts([{"id": n} for n in range(3)]) == {
        "songs": [{"id": 0, "text": "x"}]}


# -- the videos ------------------------------------------------------------

def test_a_video_of_another_maker_read_completely(tmp_path, monkeypatch
                                                  ) -> None:
    from modules import library, video_check

    monkeypatch.setattr(library, "touch", lambda *paths, **k: 0)
    video = tmp_path / "Adele - All I Ask.mp4"
    video.write_bytes(b"x")
    lines = [{"text": "een twee", "appear": 0.0, "vanish": 3.0, "words": [
        {"text": "een", "start": 1.0, "end": 1.4},
        {"text": "twee", "start": 1.5, "end": 2.0}]}]
    found = {"lines": lines, "numbers": {"complete": "yes",
                                         "coverage": 80.0}}
    assert not video_check.keep_beside(video, found)
    found["numbers"]["coverage"] = 95.1
    assert video_check.keep_beside(video, found)
    assert not video_check.keep_beside(video, found)      # once
    kept = json.loads((tmp_path / "Adele - All I Ask.timing.json"
                       ).read_text(encoding="utf-8"))
    assert kept["lines"][0]["words"][1]["start"] == 1.5
    assert video.is_file()


def test_its_timing_makes_it_a_hundred(tmp_path) -> None:
    from modules import library as lib

    db = lib.connect(tmp_path / "kt_songs.db")
    base = r"\\s\g\kt_media\karaokevideo\Adele - "
    with db:
        lib.settle(db, lib.put(db, [
            [base + "All I Ask.mp4", 10, 1.0, "",
             base + "All I Ask.timing.json"],
            [base + "Hello.mp4", 10, 1.0, "", ""]]))
    assert dict(db.execute("SELECT title, best FROM song")) == {
        "All I Ask": "100", "Hello": "video"}


def test_a_finish_waiting_for_lyrics_is_done_again(monkeypatch) -> None:
    from types import SimpleNamespace

    from modules import lyrics_fetch, video_check

    have = {"lines": None}
    monkeypatch.setattr(lyrics_fetch, "load_cached", lambda *a, **k:
                        SimpleNamespace(**have) if have["lines"] else None)
    waits = {"numbers": {"reference_lines": 0, "covered_enough": True}}
    assert not video_check.new_lyrics("A - B.mp4", waits)
    have["lines"] = ["een", "twee"]
    assert video_check.new_lyrics("A - B.mp4", waits)
    waits["lyrics_mark"] = video_check.lyrics_mark("A - B.mp4")
    assert not video_check.new_lyrics("A - B.mp4", waits)
    have["lines"] = ["een", "twee", "drie"]
    waits["numbers"] = {"reference_lines": 9, "covered_enough": False}
    assert video_check.new_lyrics("A - B.mp4", waits)
    waits["numbers"]["covered_enough"] = True
    assert not video_check.new_lyrics("A - B.mp4", waits)
    waits["numbers"] = {"complete": "yes"}
    assert not video_check.new_lyrics("A - B.mp4", waits)


# -- C.18: no song twice in a week ----------------------------------------

def test_c18_knows_what_it_asked(tmp_path) -> None:
    from modules import carnaval_mp3 as cm

    assert cm.asked_lately(tmp_path) == {}
    day = 86400.0
    cm.keep_asked(tmp_path, {"a": 100 * day, "b": 90 * day})
    assert cm.asked_lately(tmp_path, now=101 * day) == {"a": 100 * day}
