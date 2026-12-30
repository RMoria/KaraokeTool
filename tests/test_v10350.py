"""v1.0.350: C.22 - every word still open read by the own reader and
OpenOCR 2; a test goes on after a network failure."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

WORDS = frozenset({"night", "light", "love", "you", "are", "hello"})


def test_version():
    from modules import __version__

    assert __version__


@pytest.fixture()
def _c22(monkeypatch, tmp_path):
    from modules import open_words, song_store, two_readers

    kept: dict = {}
    monkeypatch.setattr(open_words, "_KNOWN", [WORDS])
    monkeypatch.setattr(two_readers, "_config", lambda: tmp_path)
    monkeypatch.setattr(song_store, "get",
                        lambda place, name: kept.get((place, name)))
    monkeypatch.setattr(
        song_store, "put", lambda place, name, data, *_a, **_k:
        kept.__setitem__((place, name), data) or True)
    monkeypatch.setattr(song_store, "names", lambda place: {
        name for at, name in kept if at == place})
    two_readers.kept = kept
    return two_readers


def _trust(c22, alike=2000, right=1999):
    (c22._config() / c22.STATE).write_text(json.dumps(
        {"alike": alike, "right": right, "counted": c22.COUNTED}))


def test_when_the_two_are_proof(_c22):
    said = _c22.said
    assert said("nlght", "", "Night", "night") == "Night"
    assert said("lsl've", "", "IVE", "I'VE") == "I'VE"
    assert said("nlght", "", "Night", "light") == ""        # not alike
    assert said("nlght", "light", "Night", "night") == ""   # the lyrics
    assert said("xqz", "", "xqz!", "XQZ") == "xqz"          # as the disc
    assert said("abc", "", "blorp", "blorp") == ""          # no word
    assert said("abc", "blorp", "Blorp", "blorp") == "Blorp"
    assert said("abc", "", "", "") == ""


def test_not_before_enough_known_words_were_right(_c22):
    assert not _c22.trusted()
    _trust(_c22, 900, 900)
    assert not _c22.trusted()
    _trust(_c22, 1000, 980)
    assert not _c22.trusted()
    _trust(_c22, 1000, 990)
    assert _c22.trusted()


def _disc():
    return {"compare": {}, "song": {"lines": [{"start": 3.0, "words": [
        {"text": "nlght", "x0": 10, "x1": 40, "start": 3.0, "end": 3.5,
         "exact": True},
        {"text": "?ov", "x0": 50, "x1": 90, "differs": "live"},
        {"text": "are", "x0": 100, "x1": 120, "confirmed": "task",
         "exact": True},
        {"text": "you", "x0": 130, "x1": 150, "confirmed": "lyrics",
         "exact": True}]}]}}


def test_the_words_of_a_disc(_c22):
    still, known = _c22.disc_words(_disc())
    assert [word["x0"] for word in still] == [10, 50]
    assert [(word["truth"], word["hard"]) for word in known] == [
        ("are", True), ("you", False)]
    data = _disc()
    del data["song"]["lines"][0]["words"][2:]
    assert _c22.disc_words(data) == ([], [])        # all of it open


def test_the_words_of_a_video(_c22):
    line = {"appear": 10.0, "box": [1, 2, 300, 40], "words": [
        {"text": "nlght", "start": 12.0},
        {"text": "are", "start": 13.0, "confirmed": "both"},
        {"text": "you", "start": 14.0, "confirmed": "lyrics"}]}
    still, known = _c22.video_words({"lines": [line, {"words": [{}]}]})
    assert [(one["at"], one["index"], one["count"]) for one in still] == [
        (11.0, 0, 3)]
    assert [one["truth"] for one in known] == ["you"]


def test_a_word_of_a_video_only_where_it_lies(_c22):
    texts = ["silent", "nlght", "holy", "night"]
    data = {"lines": [{"appear": 1.0, "box": [0, 0, 9, 9], "words": [
        {"text": text, "start": 3.0 + n, **(
            {} if text == "nlght" else {"confirmed": "both"})}
        for n, text in enumerate(texts)]}]}
    rows = _c22.with_lines(data, _c22.video_words(data)[0])
    assert [row["index"] for row in rows] == [1, 0, 2, 3]
    assert [bool(row.get("beside")) for row in rows] == [
        False, True, True, True]

    def read(*said):
        return {rows[at]["id"]: [word, word]
                for at, word in zip((1, 0, 2, 3), said)}
    right = read("Silent", "night", "holy", "night")
    assert _c22.in_place(rows, right) == {rows[0]["id"]: ["night"] * 2}
    # the gap at another place: all of them one further
    assert _c22.in_place(rows, read("silent night", "holy", "nig", "ht")) \
        == {}
    alone = [dict(rows[0], count=1)]
    assert _c22.in_place(alone, right)


def test_a_disc_settled_and_the_rest_offered(_c22):
    from modules import open_words
    from modules.cdg_glyphs import counts_as_read

    lines = _disc()["song"]["lines"]
    first, second = lines[0]["words"][:2]
    ids = [[open_words.cd_word_id(lines[0], word)
            for word in lines[0]["words"]]]
    _c22.kept[_c22.PLACE, "a.cdg"] = {"words": {
        ids[0][0]: ["NIGHT", "night"],
        ids[0][1]: ["love", "lave"]}}

    def settle():
        return _c22.settle("a.cdg", lines, lambda word:
                           not counts_as_read(word), ids)
    assert settle() == 0 and first["text"] == "nlght"       # not trusted yet
    _trust(_c22)
    assert settle() == 1
    assert first["text"] == "night" and counts_as_read(first)
    assert open_words.proven(first)
    assert second["readers"] == ["love", "lave"]
    open_ = open_words.cd_open({"lines": lines}, True)
    assert open_[0]["offered"] == ["?ov", "live"]
    assert open_[0]["more"] == ["love", "lave"]
    # one reviewer who says the same as one of the two
    answers = {ids[0][1]: {"choice": "love", "votes": 1}}
    assert open_words.cd_settle({"lines": lines}, {"answers": answers}) == 1
    assert second["text"] == "love"


def test_a_video_settled_by_one_reviewer_and_a_reader(_c22):
    from modules import open_words

    lines = [{"appear": 1.0, "words": [
        {"text": "nlght", "readers": ["night", "nicht"]}]}]
    ident = open_words.video_ids(lines)[0][0]
    assert open_words.video_settle(
        lines, {ident: {"choice": "light", "votes": 1}}) == 0
    assert open_words.video_settle(
        lines, {ident: {"choice": "night", "votes": 1}}) == 1
    assert lines[0]["words"][0]["text"] == "night"


def test_lines_that_come_together_have_ids_of_their_own(_c22):
    from modules import open_words

    lines = [{"appear": 1.0, "box": [0, top, 9, 9], "words": [
        {"text": text}]} for top, text in ((10, "nlght"), (50, "llght"))]
    assert open_words.video_ids(lines) == [["1.00:0"], ["1.00:0@50"]]
    assert [word["id"] for word in open_words.video_open(lines)] == [
        "1.00:0", "1.00:0@50"]
    assert open_words.video_settle(lines, {
        "1.00:0": {"choice": "night", "votes": 2},
        "1.00:0@50": {"choice": "light", "votes": 2}}) == 2
    assert [line["words"][0]["text"] for line in lines] == ["night", "light"]


def test_a_round_reads_with_both(_c22, tmp_path, monkeypatch):
    from modules import word_set

    from PIL import Image
    import io

    out = io.BytesIO()
    Image.new("RGB", (20, 10)).save(out, "PNG")
    monkeypatch.setattr(word_set, "cut_disc", lambda _data, words: [
        (word, out.getvalue()) for word in words])
    monkeypatch.setattr(word_set, "_here_reader",
                        lambda name, model: lambda _image: "Night")
    monkeypatch.setattr(word_set, "_open_reader", lambda kind, images, _w: {
        "texts": ["night"] * len(images)})
    disc = tmp_path / "a.cdg"
    disc.write_bytes(b"x")
    queue = SimpleNamespace(root=tmp_path)
    item = {"kind": "cd", "name": "a.cdg", "path": str(disc),
            "words": [{"id": "1"}, {"id": "2"}]}
    job = {"id": "1", "payload": {"model": "m.onnx", "stamp": "1", "items": [
        item, dict(item, path=str(tmp_path / "gone.cdg"))]}}
    assert _c22.run_round(job, queue, None) == {"songs": [
        {"1": ["Night", "night"], "2": ["Night", "night"]}, None]}
    monkeypatch.setattr(word_set, "_open_reader",
                        lambda *_a: {"failed": "stuk"})
    assert _c22.run_round(job, queue, None) == {"failed": "stuk"}


def test_the_model_is_copied_once(_c22, tmp_path, monkeypatch):
    from modules import local_copy

    monkeypatch.setattr(local_copy, "is_remote", lambda _p: True)
    monkeypatch.setattr(local_copy, "base", lambda: tmp_path / "here")
    source = tmp_path / "own.onnx"
    source.write_bytes(b"1")
    first = _c22._model_here(source, "1")
    source.unlink()
    assert _c22._model_here(source, "1") == first
    source.write_bytes(b"2")
    second = _c22._model_here(source, "2")
    assert second.read_bytes() == b"2" and not first.exists()


def test_the_test_from_end_to_end(_c22, tmp_path, monkeypatch):
    import sqlite3

    from modules import library, song_db, test_board, word_set, work_queue

    for number in range(3):
        _c22.kept["karaokecd", f"d{number}.cdg"] = _disc()
    _c22.kept[_c22.PLACE, "d2.cdg"] = {"words": {}}        # read before
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE file (name, path, kind, status)")
    db.executemany("INSERT INTO file VALUES (?, ?, 'cdg', 'present')",
                   [(f"d{n}.cdg", f"S:/d{n}.cdg") for n in range(3)])
    monkeypatch.setattr(library, "connect", lambda _p: db)
    monkeypatch.setattr(song_db, "path_of", lambda _p: None)
    queue = SimpleNamespace(root=tmp_path)
    monkeypatch.setattr(work_queue, "queue_for", lambda _c: SimpleNamespace(
        ensure=lambda: queue))
    monkeypatch.setattr(work_queue, "run_version", lambda *a, **k: "1")
    monkeypatch.setattr(word_set, "place", lambda _q: tmp_path)
    monkeypatch.setattr(word_set, "relative", lambda _q, p: str(p))
    monkeypatch.setattr(test_board, "running", lambda *a, **k: None)
    context = SimpleNamespace(paths=SimpleNamespace(root=tmp_path,
                                                    config_dir=tmp_path))
    assert "E.35" in _c22.run(context, None, lambda: False)
    (tmp_path / word_set.OWN_MODEL).write_bytes(b"m")
    given = []

    def rounds(_q, jobs, _v, _h, on_answer, *_a, **_k):
        for job in jobs:
            given.append(job)
            on_answer({"job": job, "result": {"songs": [
                {word["id"]: [word.get("truth", "night")] * 2
                 for word in item["words"]}
                for item in job["payload"]["items"]]}})

    monkeypatch.setattr(work_queue, "run_jobs", rounds)
    text = _c22.run(context, None, lambda: False)
    assert [len(job["payload"]["items"]) for job in given] == [2]
    assert (_c22.PLACE, "d0.cdg") in _c22.kept
    state = json.loads((tmp_path / _c22.STATE).read_text())
    assert (state["open"], state["known"], state["alike"],
            state["right"], state["hard_right"]) == (4, 4, 4, 4, 2)
    assert "3 van 3" in text
    assert (tmp_path / "nakijken" / "ocr" / "c22.md").is_file()


def test_the_songs_read_since_the_last_look(_c22, tmp_path, monkeypatch):
    import sqlite3

    from modules import song_store

    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE reading (place, name, at)")
    db.executemany("INSERT INTO reading VALUES ('two_readers', ?, ?)",
                   [("a.cdg", 1.0), ("b.mp4", 2.0), ("c.cdg", 3.0)])
    monkeypatch.setattr(song_store, "connect", lambda: db)
    assert _c22.more("cd") == []                            # not trusted
    _trust(_c22)
    assert _c22.more("cd", ["c"]) == ["a"]
    assert _c22.more("cd") == [] and _c22.more("video") == ["b"]


def test_a_test_goes_on_after_a_network_failure():
    from modules import test_child as c

    calls = []

    def run():
        calls.append(1)
        if len(calls) < 3:
            raise RuntimeError("[WinError 10060] Een verbindingspoging")
        return "klaar"

    never = c.time.monotonic
    ticks = iter(range(0, 10 ** 6, 400))
    c.time.monotonic, slept = (lambda: next(ticks)), []
    try:
        assert c._again_when_the_net_was_gone(
            run, lambda: False, "E.35", slept.append) == "klaar"
    finally:
        c.time.monotonic = never
    assert len(calls) == 3
    with pytest.raises(ValueError):
        c._again_when_the_net_was_gone(lambda: int("x"), lambda: False, "x")
