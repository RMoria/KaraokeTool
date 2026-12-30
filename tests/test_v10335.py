"""v1.0.335: how sure a listener was of each word, and what can be made of
it (E.32); the title in what was heard; what is put aside lies in the root
of the storage; a song the owner put right goes home."""
from __future__ import annotations

import json
import os
import random
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PRIVATE = not os.environ.get("KT_NO_PRIVATE") and \
    (ROOT / "private" / "karafun_download").is_dir()


def test_version() -> None:
    from modules import __version__

    assert __version__


def said(text: str, sure=0.9, step=0.5):
    return [[word, round(at * step, 2), sure]
            for at, word in enumerate(text.split())]


# ------------------------------------------------------------------- words

def test_the_title_is_put_where_it_sounds_like_it() -> None:
    from modules import sure_words as s

    words = said("wij hebben klamp van de kanus vandaag")
    out = s.titled(words, "Kramp van de Kanis")
    assert [w[0] for w in out] == \
        "wij hebben kramp van de kanis vandaag".split()
    assert [w[1] for w in out] == [w[1] for w in words]
    # too short a title, and words that sound like nothing of it
    assert s.titled(said("lange dak"), "Lange Dag") == said("lange dak")
    assert s.titled(said("olifant van de tafel"), "Kramp van de Kanis") == \
        said("olifant van de tafel")


def test_lines_as_on_a_lyrics_sheet() -> None:
    from modules import sure_words as s

    lines = ["Wij gaan vandaag met zijn allen naar huis",
             "En morgen komen wij weer allemaal terug",
             "Want onze vader is er nu niet bij",
             "Dus zing dit mooie lied nog eens met mij"]
    words, at = [], 0.0
    for line in lines:
        for word in line.split():
            words.append([word, round(at, 2)])
            at += 0.4                   # no pause between the lines
    assert [" ".join(w[0] for w in line)
            for line in s.lines_of(words)] == lines
    # no capitals: by the pauses
    words, at = [], 0.0
    for line in lines:
        for word in line.lower().split():
            words.append([word, round(at, 2)])
            at += 0.4
        at += 3.0
    assert [len(line) for line in s.lines_of(words)] == \
        [len(line.split()) for line in lines]
    assert s.lines_of([]) == [] and s.lines_of([["", 0]]) == []


def test_votes_and_doubt() -> None:
    from modules import sure_words as s

    first = said("wij gaan naar buis toe")
    first[3][2] = 0.2
    others = {"parakeet": said("wij gaan naar huis toe"),
              "murmel": [w[:2] for w in said("wij gaan naar huis toe")]}
    text = "wij gaan naar huis toe".split()
    assert [w[0] for w in s.vote(first, others)] == text
    assert [w[0] for w in s.doubt_only(first, others, 0.5, 0.9)] == text
    # a word it was sure of stays
    first[3][2] = 0.95
    assert [w[0] for w in s.doubt_only(first, others, 0.5, 0.9)][3] == "buis"
    # what only two others heard comes in
    short = said("wij gaan naar toe")
    short[3][1] = 2.0
    assert [w[0] for w in s.vote(short, others)] == text


def test_a_model_changes_only_what_was_in_doubt() -> None:
    from modules import sure_words as s

    line = said("wij gaan naar buis toe")
    line[3][2] = 0.2
    assert s.guarded(line, "zij gaan naar huis toe", 0.6) == \
        "wij gaan naar huis toe".split()


def test_parakeet_says_how_sure_it_was(tmp_path, monkeypatch) -> None:
    import math

    from modules import dutch_listeners as dl

    part = types.SimpleNamespace(
        start=1.0, end=3.0, text="kramp van", tokens=[" kra", "mp", " van"],
        timestamps=[0.0, 0.2, 0.5], logprobs=[math.log(0.5), math.log(0.5),
                                              math.log(0.9)])
    model = types.SimpleNamespace(with_timestamps=lambda: model,
                                  with_vad=lambda vad: model,
                                  recognize=lambda audio, **k: [part])
    monkeypatch.setitem(sys.modules, "onnx_asr", types.SimpleNamespace(
        load_model=lambda name: model, load_vad=lambda name: None))
    out = tmp_path / "out.json"
    monkeypatch.setattr(sys, "argv", ["-", "deps", "parakeet", "a.wav",
                                      str(out)])
    space = {"sys": sys, "json": json, "time": __import__("time"),
             "peak_mb": lambda: 1}
    with pytest.raises(SystemExit) as ended:
        exec(dl.ONNX_RUNNER, space)  # noqa: S102 - our own runner
    assert ended.value.code == 0
    words = json.loads(out.read_text(encoding="utf-8"))["words"]
    assert words == [{"word": "kramp", "start": 1.0, "sure": 0.5},
                     {"word": "van", "start": 1.5, "sure": 0.9}]
    assert dl.heard_as_said(words) == [["kramp", 1.0, 0.5],
                                       ["van", 1.5, 0.9]]


# -------------------------------------------------------------- statistics

def test_figures_become_chances() -> None:
    from modules import sure_stats as st

    draw = random.Random(1)
    # a listener that says 0.9 and is right 60 % of the time
    pairs = [(0.9, draw.random() < 0.6) for _ in range(2000)] + \
        [(0.3, draw.random() < 0.1) for _ in range(1000)]
    curve = st.fitted(pairs)
    assert [y for _x, y in curve] == sorted(y for _x, y in curve)
    assert abs(st.chance(curve, 0.9, 0.5) - 0.6) < 0.05
    assert abs(st.chance(curve, 0.3, 0.5) - 0.1) < 0.05
    assert st.chance(curve, None, 0.5) == 0.5
    found = st.quality(pairs)
    assert found["gap"] > 0.2 and found["parts"] > 0.7
    assert st.quality([(1.0, True), (0.0, False)])["brier"] == 0
    assert st.weight(0.9) > st.weight(0.5) > st.weight(0.05) > 0


def test_listeners_together_and_the_margin() -> None:
    from modules import sure_stats as st

    same = [(True, True)] * 50 + [(False, False)] * 50
    assert st.together(same)["link"] == pytest.approx(1.0)
    apart = [(a, b) for a in (True, False) for b in (True, False)] * 25
    assert st.together(apart)["link"] == pytest.approx(0.0)
    table = st.beliefs([(0.95, (True,), True)] * 50 +
                       [(0.2, (False,), False)] * 50)
    assert st.belief(table, 0.95, (True,)) > 0.9
    assert st.belief(table, 0.2, (False,)) < 0.1
    better = [({"right": 60, "words": 100, "heard": 100},
               {"right": 50, "words": 100, "heard": 100})] * 6
    low, high = st.margin(better)
    assert low == pytest.approx(0.1) and high == pytest.approx(0.1)
    assert st.margin(better[:2]) is None


def _trial_set(count=8):
    draw = random.Random(3)
    names = [f"Band {n} - Lange Dag Vandaag" for n in range(count)]
    vocabulary = [f"woord{chr(97 + n % 26)}{chr(97 + n // 26)}"
                  for n in range(200)]
    songs, kept = [], {}
    for at, name in enumerate(names):
        truth = draw.sample(vocabulary, 100)

        def hear(right, seed):
            own = random.Random(seed)
            out = []
            for n, word in enumerate(truth):
                good = own.random() < right
                out.append([word if good else f"xq{own.randrange(999)}",
                            n * 0.4, round(own.uniform(.7, 1) if good else
                                           own.uniform(0, .5), 2)])
            return out

        songs.append({"name": name, "mp3": f"{name}.mp3",
                      "truth": " ".join(truth),
                      "part": ("check", "tune")[at % 2]})
        kept[name] = {"whisper": hear(0.8, at), "parakeet": hear(0.7, at +
                                                                 50),
                      "murmel": [w[:2] for w in hear(0.6, at + 90)]}
    return songs, kept


def test_the_report_of_e32_with_statistics() -> None:
    from modules import sure_trial as tr, sure_words as s

    songs, kept = _trial_set()
    heard = kept[songs[0]["name"]]
    lines = [" ".join(w[0] for w in line)
             for line in s.lines_of(heard["whisper"], heard)]
    for song in songs[:6]:
        row = kept[song["name"]]
        row["llm"] = {"q35-9b": {way: [
            " ".join(w[0] for w in line)
            for line in s.lines_of(row["whisper"], row)] for way in tr.ASKED}}
    text = tr.report_text(songs, kept, ["q35-9b", "q35-35b"])
    assert "vote_chance" in text and "drop<" in text and "doubt<" in text
    assert "whisper + parakeet" in text and " .. " in text
    assert "q35-9b marked held+title" in text and "q35-35b: -" in text
    rows = [(song["name"], kept[song["name"]], song["truth"].split())
            for song in songs]
    found = tr.measured(rows, tr.Learned(rows))
    assert found["vote_chance"]["score"] > found["whisper"]["score"]
    asked = tr.question(songs[0]["name"], heard, "marked")
    assert "((" in " ".join(asked["lines"]) and asked["extra"]
    assert [tr.without_marks(line) for line in asked["lines"]] == lines
    asked = tr.question(songs[0]["name"], heard, "figures")
    assert [tr.without_marks(line) for line in asked["lines"]] == lines
    assert not tr.question(songs[0]["name"], heard, "text")["heard"]


def test_c16_waits_while_the_card_is_asked_for(tmp_path, monkeypatch
                                               ) -> None:
    from modules import llm_rounds

    monkeypatch.setattr(llm_rounds, "open_task",
                        lambda context: {"folder": str(tmp_path)})
    assert not llm_rounds.card_asked(None)
    with llm_rounds.Kept(lambda h: llm_rounds.priority_mark(None, h)):
        assert llm_rounds.card_asked(None)
    assert not llm_rounds.card_asked(None)


# -------------------------------------------------------------------- C.19

def test_the_title_counts_in_a_song_without_lyrics() -> None:
    from modules import carnaval_listen as c

    whisper = said("wij hebben klamp van de kanus", 0.4)
    words, wrong = c.score([], whisper, None, {}, "Kramp van de Kanis")
    assert not wrong and [w[0] for w in words][2:] == \
        ["kramp", "van", "de", "kanis"]
    assert all(w[1] is not None for w in words)
    assert c.scored_stamp([], {}) != c.scored_stamp(["a"], {})


def test_a_song_that_would_not_move_is_tried_again(tmp_path, monkeypatch
                                                   ) -> None:
    from modules import carnaval_listen as c, library

    source = tmp_path / "carnaval_mp3" / "A - B.mp3"
    source.parent.mkdir()
    source.write_bytes(b"x")
    source.with_suffix(".txt").write_text("A - B\n\neen twee\n",
                                          encoding="utf-8")
    assert c.own_lyric(source) == ["een", "twee"]
    assert c.texts_in(source.parent) == {"a - b.txt"}
    real, tries = library.move, []

    def move(a, b):
        tries.append(a)
        if len(tries) < 3:
            raise FileNotFoundError(2, "not there")
        return real(a, b)

    monkeypatch.setattr(library, "move", move)
    monkeypatch.setattr(c, "MOVE_PAUSE_S", 0)
    data = {"whisper": said("een twee"), "murmel_words": None, "others": {}}
    path = tmp_path / "A - B.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    lyric = ["een", "twee"]
    monkeypatch.setattr(c, "to_read", lambda *a: False)
    assert c.rescore(path, lyric, source)       # laid, could not move
    monkeypatch.undo()
    monkeypatch.setattr(library, "move", move)
    monkeypatch.setattr(c, "MOVE_PAUSE_S", 0)
    assert not c.rescore(path, lyric, source)   # nothing new, but moved
    assert (tmp_path / library.READ_MP3 / "A - B.mp3").is_file()
    assert (tmp_path / library.READ_MP3 / "A - B.txt").is_file()
    assert len(tries) == 3


# ------------------------------------------------------------- put aside

def test_put_aside_lies_in_the_root_of_the_storage(tmp_path) -> None:
    from modules import aside_home, library

    media = tmp_path / "kt_media"
    assert library.aside_of(media / "karaokevideo") == \
        tmp_path / "_to_delete"
    assert library.aside_of(tmp_path / "Tools") == \
        tmp_path / "Tools" / "_to_delete"
    old = media / "_to_delete" / "twins"
    deep = media / "karaokevideo" / "_to_delete" / "twins"
    for folder in (old, deep):
        folder.mkdir(parents=True)
        (folder / "a.mp3").write_bytes(b"1" * (len(folder.parts)))
    got = aside_home.gather(str(media))
    there = tmp_path / "_to_delete" / "twins"
    assert sorted(p.name for p in there.iterdir()) == ["a (2).mp3", "a.mp3"]
    assert not (media / "_to_delete").exists() and not got["failed"]
    assert len(got["files"]) == 2


def test_the_register_follows_and_fills_in(tmp_path) -> None:
    from modules import aside_home, library

    db = library.connect(tmp_path / "s.db")
    rows = [(r"\\s\g\kt_media\carnaval_mp3\A - B.mp3", 5, "gone",
             r"\\s\g\kt_media\_to_delete\x\A - B.mp3"),
            (r"\\s\g\kt_media\carnaval_mp3\C - D.mp3", 6, "gone", ""),
            (r"\\s\g\kt_media\carnaval_mp3\E - F.mp3", 7, "gone", ""),
            (r"\\s\g\kt_media\usdb\G - H.mp3", 9, "gone", "")]
    with db:
        for path, size, status, went in rows:
            db.execute("INSERT INTO file (path, song_key, kind, size, "
                       "status, moved_to) VALUES (?,?,?,?,?,?)",
                       (path, "k", "mp3", size, status, went))
        db.execute("INSERT INTO file (path, song_key, kind, place, size, "
                   "status) VALUES (?,?,?,?,?,?)",
                   (r"\\s\g\kt_media\carnaval_read\E - F.timing.json", "k",
                    "mp3", "carnaval_read", 1, "present"))
        assert aside_home.follow(db, [[r"\\s\g\kt_media\_to_delete\x",
                                       r"\\s\g\_to_delete\x"]]) == 1
        assert aside_home.fill_in(db, [
            [r"\\s\g\_to_delete\y\C - D.mp3", 6],
            [r"\\s\g\_to_delete\y\G - H.mp3", 8]]) == 2
    went = dict(db.execute("SELECT path, moved_to FROM file"))
    db.close()
    assert went[rows[0][0]] == r"\\s\g\_to_delete\x\A - B.mp3"
    assert went[rows[1][0]] == r"\\s\g\_to_delete\y\C - D.mp3"
    assert went[rows[2][0]] == r"\\s\g\kt_media\carnaval_read\E - F.mp3"
    assert went[rows[3][0]] == ""               # another size: not it


def test_a_helper_keeps_nothing_to_throw_away(tmp_path, monkeypatch) -> None:
    from modules import plugins

    base = tmp_path / "code" / "private"
    (base / "part").mkdir(parents=True)
    (base / "part" / "__init__.py").write_text("", encoding="utf-8")
    (base / "part.py").write_text("", encoding="utf-8")
    old = tmp_path / "_to_delete" / "private_old_layout_1"
    old.mkdir(parents=True)
    monkeypatch.setenv("KT_HELPER_HOME", str(tmp_path))
    assert plugins.tidy_old_layout(base) == [base / "part.py"]
    assert not (tmp_path / "_to_delete").exists()
    assert not (base / "part.py").exists()


# -------------------------------------------------------------------- K.16

@pytest.mark.skipif(not PRIVATE, reason="no private parts")
def test_a_song_put_right_goes_home(tmp_path, monkeypatch) -> None:
    from private.karafun_download import priority_song as k16

    media = tmp_path / "kt_media"
    folder = media / k16.FOLDER
    folder.mkdir(parents=True)
    name = "A - Een Lied Van Ons"
    (folder / f"{name}.mp3").write_bytes(b"x")
    text = folder / f"{name}.txt"
    k16.write_text(text, name, ["een twee"])
    k16.write_text(folder / f"{name} - whisper.txt", name, ["een drie"])
    config = tmp_path / "config"
    config.mkdir()
    k16.remember_text(config, name, "m", ["een drie"])
    monkeypatch.setattr(k16, "folder_of", lambda context: folder)
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=config))
    now = text.stat().st_mtime
    assert k16.own_text(config, folder, name)
    assert k16.send_home(context, now + k16.DONE_S + 1) == []  # not measured
    assert k16.measure_mended(context)
    assert k16.send_home(context, now + 60) == []              # just mended
    assert k16.send_home(context, now + k16.DONE_S + 1) == [name]
    home = media / "carnaval_mp3"
    assert (home / f"{name}.mp3").is_file() and \
        (home / f"{name}.txt").is_file()
    assert list((tmp_path / "_to_delete").rglob("*whisper.txt"))
    assert not list(folder.glob(f"{name}*"))


def test_the_songs_of_e32_and_their_rounds(tmp_path, monkeypatch) -> None:
    from modules import (carnaval_listen, carnaval_mp3, heard_store, library,
                         lyrics_fetch, sure_trial as tr, work_queue)

    media = tmp_path / "kt_media"
    folder = media / carnaval_mp3.FOLDER
    folder.mkdir(parents=True)
    lines = [" ".join(f"woord{n}{chr(97 + k)}" for k in range(5))
             for n in range(20)]
    names = ["Goed - Lied", "Een site - Lied", "Alles gehoord - Lied"]
    for name in names + ["Eigen - Lied"]:
        (folder / f"{name}.mp3").write_bytes(b"x")
    (folder / "Eigen - Lied.txt").write_text("\n".join(lines),
                                             encoding="utf-8")
    config = tmp_path / "config"
    config.mkdir()
    context = types.SimpleNamespace(paths=types.SimpleNamespace(
        config_dir=config, root=tmp_path))
    monkeypatch.setattr(carnaval_mp3, "media_root", lambda context: media)
    monkeypatch.setattr(library, "paths_under", lambda *a, **k: None)
    monkeypatch.setattr(library, "now", lambda path: Path(path))
    timing = tmp_path / "nakijken" / "carnaval" / "timing"
    timing.mkdir(parents=True)
    for name in names:
        good = 100 if name.startswith("Alles") else 70
        heard_store.write(timing / f"{name}.json", {
            "lyrics": True, "whisper": said("a"), "murmel_words": [["a", 1]],
            "words": [["w", 1.0, n < good, False] for n in range(100)]})

    def cached(artist, title):
        count = 1 if artist == "Een site" else 2
        return lyrics_fetch.Reference(
            artist, title, lines, sources=["a", "b"][:count],
            versions={name: lines for name in ["a", "b"][:count]})

    monkeypatch.setattr(lyrics_fetch, "load_cached", cached)
    songs = tr.songs_of(context, language=lambda text: "nl")
    assert [song["name"] for song in songs] == ["Eigen - Lied",
                                                "Goed - Lied"]
    assert tr.songs_of(context) == songs        # fixed

    queue = work_queue.Queue(tmp_path / "work").ensure()
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    given = []

    def run_jobs(queue, jobs, version, kinds, on_answer, cancelled, **k):
        given.extend(jobs)
        on_answer({"job": jobs[0], "result": {"heard": {
            "whisper": said("a b"), "parakeet": said("a c")}}})
        on_answer({"job": jobs[1], "result": {"failed": "no room"}})

    monkeypatch.setattr(work_queue, "run_jobs", run_jobs)
    kept: dict = {}
    tr._listened(context, songs, kept, lambda: None, lambda: False)
    assert len(given) == 2 and "llm_cpu" in given[0]["needs"]
    assert kept["Eigen - Lied"]["whisper"] and \
        kept["Goed - Lied"]["murmel"] == [["a", 1]]
    # what was asked before is not asked again
    asked = []

    def ask(context, cancelled, model, items):
        asked.append((model, len(items)))
        return {item["id"]: item["lines"] for item in items}, ""

    monkeypatch.setattr(tr, "_ask", ask)
    from modules import llm_rounds

    monkeypatch.setattr(llm_rounds, "priority_mark", lambda *a: None)
    for _ in range(2):
        assert tr._asked_all(context, songs[:1], kept, ["q35-9b"],
                             lambda: None, lambda: False) == []
    assert asked == [("q35-9b", len(tr.ASKED))]
    assert carnaval_listen.own_lyric(folder / "Eigen - Lied.mp3")


def test_a_book_is_no_song_and_align_is_the_same_as_before() -> None:
    from modules import carnaval_listen as c, carnaval_lyrics_heard as h
    from modules import lyric_align as a

    words, wrong = c.score(["x"] * (c.LYRICS_MOST + 1), said("een twee"),
                           None)
    assert wrong and [w[0] for w in words] == ["een", "twee"]
    heard = [f"w{n}" for n in range(30)]
    book = " ".join(heard + ["la"] * c.LYRICS_MOST)
    assert h.own_texts({"s": heard}, [("k", "genius.txt", book)]) == {}
    assert h.own_texts({"s": heard}, [("k", "a.txt", " ".join(heard))])

    def before(line, text, gap=a.GAP):
        """The align of v1.0.334, that kept every score."""
        n, m = len(line), len(text)
        score = [[0.0] * (m + 1)] + [[9e9] * (m + 1) for _ in range(n)]
        back = [[None] * (m + 1) for _ in range(n + 1)]
        for i in range(1, n + 1):
            for j in range(m + 1):
                best, step = score[i - 1][j] + gap, (i - 1, j, False)
                if j:
                    value = score[i - 1][j - 1] + a.word_cost(
                        line[i - 1], text[j - 1])
                    if value < best:
                        best, step = value, (i - 1, j - 1, True)
                    value = score[i][j - 1] + gap
                    if value < best:
                        best, step = value, (i, j - 1, False)
                score[i][j], back[i][j] = best, step
        out = [None] * n
        i, j = n, min(range(m + 1), key=lambda j: score[n][j])
        while i > 0:
            pi, pj, matched = back[i][j]
            if matched:
                out[i - 1] = j - 1
            i, j = pi, pj
        return out

    draw = random.Random(5)
    some = ["een", "twee", "drie", "dries", "tweede", "kramp", "klamp"]
    for _ in range(60):
        line = draw.choices(some, k=draw.randrange(1, 12))
        text = draw.choices(some, k=draw.randrange(1, 20))
        assert a.align(line, text) == before(line, text)
