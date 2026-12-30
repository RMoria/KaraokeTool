"""v1.0.344: WhisperX that did not load, a model that fell silent, words cut
out for new readers, the program's own reader, a word heard twice as
proof."""
from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_version():
    from modules import __version__

    assert __version__


# -- what a computer can ------------------------------------------------------

def test_the_hub_stays_one_whisperx_can_use():
    for name in ("KaraokeToolGUI.bat", "helper/install_helper.bat",
                 "helper/install_helper.sh"):
        text = (ROOT / name).read_text(encoding="utf-8")
        line = next(line for line in text.splitlines()
                    if "install" in line and '"onnxtr[cpu]"' in line)
        assert '"huggingface-hub<1.0"' in line


def test_songs_laid_by_one_aligner_go_once_more(tmp_path, monkeypatch):
    from modules import heard_timing as h

    mp3 = tmp_path / "Band - Lied.mp3"
    mp3.write_bytes(b"x")
    words = [["een", 1.0], ["twee", 2.0]]
    data = {"words": words, "lyrics": True,
            "laid": {"of": h.of_words(["een", "twee"]),
                     "mms": [[1.0, 0.9], [2.0, 0.9]]}}
    monkeypatch.setattr(h, "_read", lambda path: data)
    songs = [(tmp_path / "x.json", mp3)]
    assert h.to_lay(songs, lambda: False) == songs
    data["laid"]["whisperx"] = [[1.0, 0.9], [2.0, 0.9]]
    assert h.to_lay(songs, lambda: False) == []
    del data["laid"]["whisperx"]
    data["lay_tries"] = h.TRIES
    assert h.to_lay(songs, lambda: False) == []


def test_a_line_nobody_heard():
    from modules import heard_timing as h

    lines = [{"words": [1, 2, 3]}, {"words": [1, 2, 3]}, {"words": [1]}]
    heard = {"whisper": [1.0, None, 2.0, None, None, None, None],
             "murmel": [1.0, None, None, None, None, None, None]}
    assert h.unsung(lines, heard) == [1]
    assert h.unsung(lines, {"whisper": heard["whisper"]}) == []


def test_the_aligner_is_really_tried():
    from modules import helper_health

    assert helper_health._try("import no_such_part_xyz\n")
    source = (ROOT / "tools" / "helper.py").read_text(encoding="utf-8")
    assert "probe_aligner()" in source


def test_the_stacks_go_into_a_file_of_their_own(tmp_path, monkeypatch):
    from modules import run_code
    from modules.translations import t

    class Process:
        stdout = ["gewoon\n", t("log_round_stacks") + "\n",
                  "Thread 0x1:\n", "  File x\n"]

    monkeypatch.setattr(run_code, "_stacks_file",
                        lambda: tmp_path / "hung.log")
    said = []
    run_code._forward(Process(), said.append)
    assert said == ["gewoon"]
    kept = (tmp_path / "hung.log").read_text(encoding="utf-8")
    assert "Thread 0x1:" in kept and "File x" in kept


def test_a_silent_model_is_started_again(monkeypatch):
    import importlib

    host = importlib.import_module("tools.llm_host")
    assert host.WORD_WAIT_S * host.SILENT_MOST < 15 * 60
    asked = []
    monkeypatch.setattr(host, "ask", lambda messages, *a, **k: (
        asked.append(k), ("ja", 0.1))[1])
    host.neutral_choice({"id": "1", "line_marked": "[[ja]]",
                         "offered": ["ja", "nee"]})
    assert asked[0]["wait_s"] == host.WORD_WAIT_S


def test_a_model_left_half_fetched_goes(tmp_path, monkeypatch):
    import importlib
    import os

    host = importlib.import_module("tools.llm_host")
    monkeypatch.setattr(host, "CACHE", tmp_path)
    old, new, mine = (tmp_path / name for name in
                      ("a.part", "b.part", "c.part"))
    for path in (old, new, mine):
        path.write_bytes(b"x")
    for path in (old, mine):
        os.utime(path, (1, 1))
    host._half_fetched(tmp_path / "c.gguf")
    assert not old.exists() and new.exists() and mine.exists()


# -- the words ------------------------------------------------------------------

def test_a_word_is_as_the_picture_has_it():
    from modules import word_set as w

    assert w.as_seen("You", "YOU,", False) == "YOU,"
    assert w.as_seen("you", "yov", True) == "YOU"
    assert w.as_seen("je", "jc", False) == "je"
    assert w.as_seen("tellin'", "Tellin", False) == "Tellin'"
    assert w.as_seen("tellin'", "TELLIN", True) == "TELLIN'"


def test_the_words_of_a_disc():
    from modules import word_set as w

    song = {"lines": [{"start": 3.0, "words": [
        {"text": "Hallo", "x0": 10, "x1": 40, "confirmed": "lyrics"},
        {"text": "wereld", "x0": 50, "x1": 90, "confirmed": "task"},
        {"text": "nou", "x0": 95, "x1": 99, "confirmed": "lyrics"},
        {"text": "zee", "x0": 130, "x1": 140, "confirmed": "lyrics",
         "exact": True},
        {"text": "open", "x0": 100, "x1": 120}],
        "ocr": [{"text": "Hallo", "x0": 10}, {"text": "wcrcld", "x0": 50},
                {"text": "mou", "x0": 95}, {"text": "zcc", "x0": 130}]}]}
    found = w.disc_words(song)
    assert [(one["truth"], one["hard"]) for one in found] == [
        ("Hallo", False), ("wereld", True), ("zee", False)]
    assert [one["missed"] for one in found] == [False, False, True]


def test_the_words_of_a_video_from_the_white_line():
    from modules import word_set as w

    line = {"appear": 10.0, "box": [1, 2, 300, 40], "words": [
        {"text": "een", "start": 12.0, "confirmed": "both"},
        {"text": "twee", "start": 13.0, "confirmed": "task",
         "read": "tvvee"},
        {"text": "drie", "start": 14.0}]}
    found = w.video_words([line])
    assert [(one["index"], one["count"], one["hard"]) for one in found] == [
        (0, 3, False), (1, 3, True)]
    assert found[0]["at"] == 11.0


def test_one_font_never_in_both(monkeypatch):
    from modules import word_set as w

    apart = {w.held_out("cd", f"disc {n}", "font a") for n in range(50)}
    assert len(apart) == 1
    share = sum(w.held_out("video", f"v{n}") for n in range(1000))
    assert 150 < share < 250


def _words_zip(path, words):
    from PIL import Image, ImageDraw, ImageFont

    index = []
    with zipfile.ZipFile(path, "w") as box:
        for number, (text, hard) in enumerate(words):
            image = Image.new("RGB", (200, 50), "white")
            ImageDraw.Draw(image).text((5, 5), text, fill="black",
                                       font=ImageFont.load_default(30))
            out = io.BytesIO()
            image.save(out, "PNG")
            box.writestr(f"{number}.png", out.getvalue())
            index.append({"file": f"{number}.png", "truth": text,
                          "hard": hard, "kind": "cd"})
        box.writestr("index.json", json.dumps(index))
    return path


def test_the_parts_come_together_the_hard_ones_first(tmp_path):
    from modules import word_set as w

    one = _words_zip(tmp_path / "1.zip", [("een", False), ("twee", True)])
    two = _words_zip(tmp_path / "2.zip", [("drie", True)])
    broken = tmp_path / "3.zip"
    broken.write_bytes(b"no zip")
    target = tmp_path / "test.zip"
    assert w.together([one, two, broken], target) == 3
    found = w.pictures(target)
    assert {entry["truth"] for entry, _image in found[:2]} == {
        "twee", "drie"}
    assert found[2][0]["truth"] == "een"
    assert found[0][1].shape == (50, 200, 3)


def test_the_readers_held_against_the_truth():
    from modules import word_set as w

    index = [{"truth": "ja", "hard": True, "kind": "cd"},
             {"truth": "Nee,", "hard": False, "kind": "video"}]
    rows = w.judge(index, {"parseq": {0: "jo", 1: "nee"},
                           "rapid3": {0: "ja", 1: "nee"},
                           "own": {0: "Ja", 1: "nee"}})
    assert rows["own"]["cd_hard"] == [1, 1]
    assert rows["own"]["video_easy"] == [1, 1]
    assert rows["own"]["differ"] == [1, 1]
    assert rows["own"]["voted"] == [2, 2]
    assert rows["own"]["all_three"] == [1, 1]
    assert rows["parseq"]["cd_hard"] == [0, 1]
    text = w.report_text(rows, {"own": 0.1}, {"glm_ocr": "weg"})
    assert "| own | - | 100.0% (1/1)" in text and "glm_ocr" in text


def test_a_disc_is_cut_in_its_words(monkeypatch):
    from modules import cdg, word_set as w

    class Line:
        start, background = 3.0, 0
        last_index = np.zeros((20, 100), np.uint8)

    Line.last_index[5:15, 10:30] = 1
    monkeypatch.setattr(cdg, "read", lambda data, **_k: type(
        "R", (), {"lines": [Line]})())
    monkeypatch.setattr(cdg, "fill", lambda index, _back: index > 0)
    found = w.cut_disc(b"", [
        {"start": 3.0, "x0": 10, "x1": 30, "truth": "x", "hard": False},
        {"start": 9.0, "x0": 10, "x1": 30, "truth": "y", "hard": False}])
    assert len(found) == 1 and found[0][1].startswith(b"\x89PNG")


# -- the own reader ----------------------------------------------------------------

class _Queue:
    def __init__(self, root):
        self.root = Path(root)

    def out_dir(self, job):
        return self.root / "out" / job


@pytest.fixture
def _own(tmp_path, monkeypatch):
    from modules import own_reader, test_board, word_set, work_queue

    queue = _Queue(tmp_path / "work")
    folder = tmp_path / "data" / "word_set"
    folder.mkdir(parents=True)
    monkeypatch.setattr(work_queue, "queue_for", lambda _c: type(
        "Q", (), {"ensure": lambda self: queue})())
    monkeypatch.setattr(work_queue, "run_version", lambda *a, **k: "1")
    monkeypatch.setattr(word_set, "ready", lambda *a: True)
    monkeypatch.setattr(word_set, "place", lambda _q: folder)
    monkeypatch.setattr(word_set, "relative", lambda _q, path: str(path))
    monkeypatch.setattr(test_board, "running", lambda *a, **k: None)
    context = type("C", (), {"paths": type("P", (), {"root": tmp_path})})
    return own_reader, queue, folder, context


def test_the_own_reader_goes_on_from_the_best(_own, monkeypatch):
    from modules import work_queue

    own_reader, queue, folder, context = _own
    scores = iter([(0.80, 0.85), (0.85, 0.90), (0.90, 0.89), (0.90, 0.90)])
    starts = []

    def jobs(_queue, given, _version, _kinds, on_answer, _stop, **_k):
        job = given[0]
        starts.append(job["payload"].get("start"))
        before, after = next(scores)
        out = queue.out_dir(job["id"])
        out.mkdir(parents=True)
        for name in (own_reader.BEST, "own_parseq.onnx"):
            (out / name).write_text(str(after))
        on_answer({"job": job, "result": {
            "before": before, "after": after, "steps": 3, "loss": 0.1}})

    monkeypatch.setattr(work_queue, "run_jobs", jobs)
    text = own_reader.run(context, None, lambda: False)
    state = json.loads((folder / own_reader.STATE).read_text())
    assert len(state["turns"]) == 4 and state["best"] == 0.90
    assert (folder / "own_parseq.onnx").read_text() == "0.9"
    assert starts[0] is None and starts[1:] == [
        str(folder / own_reader.BEST)] * 3
    assert "90.0%" in text


def test_a_turn_that_failed_is_said(_own, monkeypatch):
    from modules import work_queue

    own_reader, _queue, folder, context = _own
    monkeypatch.setattr(work_queue, "run_jobs", lambda _q, given, _v, _k,
                        on_answer, _s, **_kw: on_answer(
                            {"job": given[0], "result": {"failed": "vol"}}))
    assert "vol" in own_reader.run(context, None, lambda: False)
    assert not (folder / own_reader.STATE).exists()


def test_the_lessons_are_python():
    from modules import own_reader, side_install, word_set

    for body in (own_reader.RUNNER, word_set.OPEN_RUNNER):
        compile(side_install.PREAMBLE + body, "runner", "exec")


# -- heard twice ----------------------------------------------------------------

def test_a_word_two_listeners_heard():
    from modules import heard_proof as p

    heard = [["ik", "zie", "je", "graag"], ["ik", "zie", "je", "vaag"]]
    assert p.said(heard, "zie", "graag", ["jij", "je"]) == "je"
    assert p.said(heard[:1], "zie", "graag", ["jij", "je"]) == ""
    assert p.said(heard, "x", "y", ["je"]) == ""
    apart = heard + [["ik", "zie", "jij", "graag"]]
    assert p.said(apart, "zie", "graag", ["jij", "je"]) == ""


def test_an_open_word_settled_by_what_was_heard(monkeypatch):
    from modules import heard_proof as p, open_words

    monkeypatch.setattr(p, "heard", lambda _name: [
        ["ik", "zie", "je", "graag"]] * 2)
    lines = [{"words": [
        {"text": "ik", "confirmed": "both"},
        {"text": "zie", "confirmed": "both"},
        {"text": "jc", "differs": "je", "syllables": [{"text": "jc"}]},
        {"text": "graag", "confirmed": "both"}]}]
    count = p.settle("x.mp4", lines, lambda word: not word.get("confirmed"),
                     lambda _line, word: open_words.video_offered(word))
    word = lines[0]["words"][2]
    assert count == 1 and word["text"] == "je" and word["read"] == "jc"
    assert word["confirmed"] == "heard" and "differs" not in word
    assert word["syllables"][0]["text"] == "je"
    assert open_words.proven(word)


def test_the_songs_heard_since(tmp_path, monkeypatch):
    from modules import heard_proof as p, library, song_store

    path = tmp_path / "data" / "kt_songs.db"
    path.parent.mkdir()
    library.connect(path).close()
    song_store.use(path)
    try:
        db = song_store.connect()
        with db:
            for name, kind in (("Band - Lied.mp3", "mp3"),
                               ("Band - Lied.cdg", "cdg"),
                               ("Band - Ander.cdg", "cdg")):
                db.execute("INSERT INTO file (path, song_key, name, place, "
                           "kind) VALUES (?,?,?,?,?)", (
                               name, name.rsplit(".", 1)[0].lower(), name,
                               "x", kind))
        row = [[f"w{n}", float(n), 0.9] for n in range(25)]
        song_store.put("carnaval_heard", "Band - Lied.json", {
            "whisper": row, "murmel_words": row}, "c19")
        names = {"Band - Lied.cdg", "Band - Ander.cdg"}
        assert p.more(tmp_path, ("cdg",), names) == ["Band - Lied"]
        assert p.more(tmp_path, ("cdg",), names) == []
        assert len(p.heard("Band - Lied.cdg")) == 2
        assert p.heard("Band - Ander.cdg") == []
    finally:
        song_store.use(None)


# -- Kate -------------------------------------------------------------------------

def test_kate_says_the_same_in_both_languages():
    import re

    text = (ROOT / "parts/kate/web/texts.js").read_text(encoding="utf-8")
    dutch, english = text.split("const EN", 1)
    names = [set(re.findall(r"(?:^|[ {])([a-z_]+): '", part, re.M))
             for part in (dutch, english)]
    assert names[0] - names[1] == set() == names[1] - names[0]
    assert {"output", "late", "beat", "look_now"} <= names[0]


def test_kate_fetches_a_new_version_as_no_program():
    text = (ROOT / "parts/kate/app/main.js").read_text(encoding="utf-8")
    assert text.index("Kate-Setup.ex_") < text.index("!== newer.sha256") < \
        text.index("fs.rename(file, program)") < text.index("spawn(program")
