"""v1.0.347: words in pieces are whole words; the letters mended; the words
of E.34 and E.35 written as their picture has them."""
from __future__ import annotations

import io
import json
import os
import zipfile
from pathlib import Path

import pytest

WORDS = frozenset({"light", "night", "daylight", "is", "its", "it", "im",
                   "half", "the", "las", "going", "instrumental", "isnt",
                   "need", "needed", "hello", "blind"})


def test_version():
    from modules import __version__

    assert __version__


@pytest.fixture()
def _known(monkeypatch):
    from modules import open_words

    monkeypatch.setattr(open_words, "_KNOWN", [WORDS])
    return open_words


def test_pieces_and_mended_letters(_known):
    from modules import whole_words as w

    assert w.joined("bl I n d") == "blind" and w.joined("LIG HT") == "LIGHT"
    assert w.repaired("nlslght") == ["night"]
    assert w.sure("nlslght", "n ig ht") == "night"
    assert w.sure("Nlslght", "Nig ht") == "Night"
    assert w.sure("NLSLGHT", "NIG HT") == "NIGHT"
    assert w.sure("Lsl'm", "I 'm") == "I'm"
    assert w.sure("lsn't", "isnt") == "isn't"


def test_what_was_settled_in_pieces_is_written_whole(_known):
    from modules import whole_words as w

    assert w.whole("nig ht") == "night" and w.whole("I t") == "It"
    for text in ("half the", "in it", "night", "La - -", "xq zz"):
        assert w.whole(text) == text
    assert w.whole("I m") == "I'm" and w.whole("I ll") == "I'll"
    assert w.sure("nlyoght", "nig ht") == "night"
    word = {"text": "I t", "confirmed": "learned", "start": 1.0, "end": 2.0}
    fine = {"text": "half the", "confirmed": "learned"}
    assert _known.cd_settle({"lines": [{"words": [word, fine]}]}, {}) == 1
    assert word["text"] == "It" and word["syllables"][0]["text"] == "It"
    assert fine["text"] == "half the"
    # and a rule writes it whole at once
    word = {"text": "xght", "x0": 1}
    assert _known._settle(word, "nig ht", ["xght", "nig ht"])
    assert word["text"] == "night"


def test_no_proof_when_it_can_be_another_word(_known):
    from modules import whole_words as w

    assert w.sure("light", "nig ht") == ""          # a word as it stands
    assert w.sure("nlslght", "lig ht") == ""        # they differ
    assert w.sure("nlslght", "n ght") == ""         # no word
    assert w.sure("Ias", "is") == ""                # may be "las"
    assert w.sure("nlslght", "nig ht", "nights") == ""


def _line(text, reader, **more):
    word = dict({"text": text, "x0": 10, "x1": 20}, **more)
    return {"start": 1.0, "words": [word],
            "ocr": [{"read": reader, "x0": 10, "x1": 20}]}, word


def test_the_gate_takes_the_whole_word(_known):
    line, word = _line("llslght", "lig ht")
    assert _known.reader_gate(line, word) == "light"
    # the model said the whole word, the second reader has it in pieces
    line, word = _line("dayltgh", "daylig ht")
    assert _known.reader_gate(line, word) == ""
    assert _known.reader_gate(line, word, {"choice": "Daylight"}) == \
        "Daylight"
    assert _known.reader_gate(line, word, {"choice": "night"}) == ""
    # letters and pieces alike; not against the lyrics
    line, word = _line("need", "n eed")
    assert _known.reader_gate(line, word) == "need"
    line, word = _line("need", "n eed", differs="needed")
    assert _known.reader_gate(line, word) == ""


def test_what_the_gate_settles_is_proven_without_lyrics(_known):
    line, word = _line("nlslght", "nig ht")
    assert _known.cd_settle({"lines": [line]}, {}) == 1
    assert word["text"] == "night" and _known.proven(word)


def test_a_site_with_nothing_there_proves_nothing():
    from modules import cdg_survey, text_check

    assert text_check.alike(["hold", "me", "tight"],
                            ["hold", "me", "tight"]) == {0, 1, 2}
    assert text_check.alike(["the", "whllte", "wheel"],
                            ["the", "wheel"]) == {0, 2}

    def word(text, x):
        return {"text": text, "x0": x, "x1": x + 40, "confirmed": "sound"}

    song = {"lines": [{"words": [word("the", 0), word("whllte", 50),
                                 word("wheel", 100)]}]}
    found = cdg_survey.mark_short_words(
        song, ["the white wheel"], None, [["the wheel"]])
    white = song["lines"][0]["words"][1]
    assert found["other_site"] == 0 and not white.get("confirmed")
    assert white["differs"] == "white"


def test_what_such_a_site_proved_is_mended(_known, monkeypatch):
    monkeypatch.setattr(_known, "_KNOWN", [WORDS | {"white", "run", "ran"}])

    def one(text, reader, other):
        line, word = _line(text, reader, confirmed="lyrics",
                           other_site=other)
        return _known.cd_settle({"lines": [line]}, {}), word

    count, word = one("L'm", "I'm", "im")
    assert count == 1 and word["text"] == "I'm"
    count, word = one("Ll'm", "Im", "im")
    assert count == 1 and word["text"] == "I'm"
    count, word = one("i m", "i m", "im")
    assert count == 1 and word["text"] == "I'm"
    count, word = one("allá", "alla", "alla")
    assert not count and word["text"] == "allá"
    count, word = one("whllte", "wh", "white")
    assert count and "confirmed" not in word and word["differs"] == "white"
    count, word = one("run", "run", "ran")              # the screen says so
    assert not count and word["text"] == "run"


def test_a_list_of_discs_to_go_over_once_more(_known, tmp_path, monkeypatch):
    monkeypatch.setattr(_known, "rule_names", lambda _p: ["b"])
    monkeypatch.setattr(_known, "second_order_later", lambda _p: None)
    base = _known.home(tmp_path)
    (base / "open").mkdir(parents=True)
    (base / _known.ONCE_MORE).write_text('["a", "b"]')
    found = _known.scan(str(tmp_path))
    assert sorted(found["cd"]) == ["a", "b"] and found["by_rules"] == 2
    _known.mark_settled(tmp_path, _known.CD, ["a", "b"])
    ledger = _known.settled_ledger(tmp_path)
    ledger = {name: at + 5 for name, at in ledger.items()}
    _known.keep_settled(tmp_path, ledger)
    assert _known._once_more(tmp_path) == []
    assert not (base / _known.ONCE_MORE).exists()


def test_every_open_disc_is_looked_at_once_more(_known, tmp_path):
    base = _known.home(tmp_path)
    (base / "open").mkdir(parents=True)
    (base / _known.LLM_ANSWERS).mkdir()
    for name, offered in (("a", ["llslght", "lig ht"]),
                          ("b", ["dayltgh", "daylig ht"]),
                          ("c", ["dayltgh", "daylig ht"]),
                          ("d", ["xx", "yy"])):
        (base / "open" / f"cd_{name}.json").write_text(json.dumps({
            "name": name, "words": [{"id": "1", "offered": offered}]}))
    (base / _known.LLM_ANSWERS / "cd_b.json").write_text(json.dumps({
        "answers": {"1": {"choice": "daylight"}}}))
    import time

    (base / _known.RULES_DONE).write_text(json.dumps({
        "day": time.strftime("%Y-%m-%d"), "done": {
            f"cd_{name}.json": round(os.path.getmtime(
                base / "open" / f"cd_{name}.json")) for name in "abcd"}}))
    assert _known.rule_names(tmp_path) == ["a", "b"]
    assert _known.rule_names(tmp_path) == []        # once a day


def _png(text="x"):
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (20, 10), "white").save(out, "PNG")
    return out.getvalue()


def test_the_text_is_written_as_the_picture_has_it():
    from modules import word_set as w

    first = iter(["YOU,", "HERE", "yanished", "BABY,", "oops"])
    second = iter(["you", "hcrc", "VANISHED", "baby", ""])
    found = w.settled([({"truth": text, "hard": False}, _png()) for text in
                       ("you", "here", "vanished", "Babys", "easy")],
                      lambda _image: next(first),
                      lambda _image: next(second))
    assert [(word["truth"], word["missed"]) for word, _p in found] == [
        ("YOU,", False), ("HERE", False), ("VANISHED", True)]


def test_a_white_line_is_cut_in_its_words():
    import numpy as np

    from modules import word_set as w

    image = np.zeros((40, 100, 3), np.uint8)
    image[:, :] = (200, 180, 20)                    # yellow is not white
    for a, b in ((12, 20), (22, 30), (36, 50), (58, 60)):
        image[10:30, a:b] = 255
    assert w.cut_white(image, [10, 5, 90, 35], 3) == [
        (12, 30), (36, 50), (58, 60)]
    assert w.cut_white(image, [10, 5, 90, 35], 9) is None
    assert w.cut_white(image[:, :5], [0, 5, 5, 35], 1) is None


def test_only_what_two_vouch_for():
    from modules import word_set as w

    words = [
        {"text": "vanished", "confirmed": "lyrics", "exact": True},
        {"text": "WTH", "confirmed": "readers", "exact": True},
        {"text": "helllll", "confirmed": "lexicon", "exact": True},
        {"text": "Cause", "confirmed": "task", "read": "'Cos"},
        {"text": "night", "confirmed": "task", "read": "night"}]
    line = {"start": 1.0, "ocr": [], "words": []}
    for n, (word, seen) in enumerate(zip(words, (
            "yanished", "with", "hell", "cos", "nigbt"))):
        line["words"].append(dict(word, x0=n * 10, x1=n * 10 + 8))
        line["ocr"].append({"text": seen, "x0": n * 10})
    found = w.disc_words({"lines": [line]})
    assert [(one["truth"], one["missed"]) for one in found] == [
        ("vanished", True), ("night", False)]


def test_a_video_that_is_gone_is_not_the_computers_fault(
        tmp_path, monkeypatch):
    from modules import word_set as w

    monkeypatch.setattr(w, "_here_reader", lambda *_a: None)

    class Queue:
        root = tmp_path

        @staticmethod
        def out_dir(name):
            return tmp_path / name

    def cut(*_a):
        raise FileNotFoundError("gone.mp4")

    monkeypatch.setattr(w, "cut_video", cut)
    job = {"id": "1", "payload": {"items": [{
        "kind": "video", "name": "a", "path": "gone.mp4", "words": []}]}}
    found = w.make_round(job, Queue, None)
    assert "failed" not in found and found["words"] == 0
    monkeypatch.setattr(w, "cut_video", lambda *_a: 1 / 0)
    assert "ZeroDivisionError" in w.make_round(job, Queue, None)["failed"]


def test_the_videos_come_from_the_register(tmp_path, monkeypatch):
    import sqlite3
    from types import SimpleNamespace

    from modules import library, song_db, song_store, word_set as w

    db = sqlite3.connect(tmp_path / "x.db")
    db.execute("CREATE TABLE reading (place, name, data)")
    db.execute("CREATE TABLE file (name, path, kind, status)")
    lines = [{"appear": 1.0, "box": [0, 0, 9, 9], "words": [
        {"text": "Hoi", "start": 2.0, "confirmed": "both"}]}]
    for n in range(40):
        db.execute("INSERT INTO reading VALUES ('karafun', ?, ?)",
                   (f"V{n}.mp4", json.dumps({"lines": lines})))
    db.execute("INSERT INTO file VALUES ('v3.mp4', 'S:/top/v3.mp4', "
               "'video', 'present')")
    db.execute("INSERT INTO file VALUES ('V4.mp4', 'S:/V4.mp4', "
               "'karafun', 'gone')")
    monkeypatch.setattr(library, "connect", lambda _p: db)
    monkeypatch.setattr(song_db, "path_of", lambda _p: None)
    monkeypatch.setattr(song_store, "unpack", json.loads)
    found = w.choose(SimpleNamespace(paths=SimpleNamespace(
        config_dir=tmp_path)), lambda: False)
    assert [one["path"] for one in found] == ["S:/top/v3.mp4"]


def test_the_own_reader_begins_anew_with_new_words(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from modules import own_reader as o, test_board, word_set, work_queue

    folder = tmp_path / "data"
    folder.mkdir()
    (folder / o.STATE).write_text(json.dumps({"set": 1, "turns": [1]}))
    (folder / o.BEST).write_bytes(b"old")

    class Queue:
        def ensure(self):
            return self

    monkeypatch.setattr(work_queue, "queue_for", lambda _c: Queue())
    monkeypatch.setattr(work_queue, "run_version", lambda *a, **k: "1")
    monkeypatch.setattr(word_set, "ready", lambda *a: True)
    monkeypatch.setattr(word_set, "place", lambda _q: folder)
    monkeypatch.setattr(word_set, "relative", lambda _q, p: str(p))
    monkeypatch.setattr(test_board, "running", lambda *a, **k: None)
    given = []

    def rounds(_queue, jobs, *_a, **_k):
        given.append(jobs[0]["payload"])

    monkeypatch.setattr(work_queue, "run_jobs", rounds)
    o.run(SimpleNamespace(paths=SimpleNamespace(root=tmp_path)), None,
          lambda: False)
    assert "start" not in given[0] and not (folder / o.BEST).exists()
