"""v1.0.321: a song of priority: C.16 leaves the card to it, the other
helpers wait only while it is listened to, the language model sees what
every listener heard and knows the title is sung; the owner's own mended
text is never lost."""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PRIVATE = not os.environ.get("KT_NO_PRIVATE") and \
    (ROOT / "private" / "karafun_download").is_dir()
needs_private = pytest.mark.skipif(not PRIVATE, reason="private part")


def test_the_model_gets_the_title_and_all_that_was_heard(monkeypatch
                                                         ) -> None:
    from tools import llm_host

    asked = []
    monkeypatch.setattr(llm_host, "ask", lambda messages, *a, **k: (
        asked.append((messages, k)), ("x", 0.1))[1])
    llm_host.song_text({"name": "A - Kleine Kat", "title": "Kleine Kat",
                        "lines": ["klijne kat"],
                        "heard": {"murmel": "kleine kast", "buzz": " "}})
    (system, user), more = asked[0]
    assert '"Kleine Kat"' in system["content"]
    assert "Heard by murmel:\nkleine kast" in user["content"]
    assert "buzz" not in user["content"] and more["wait_s"] > 300
    llm_host.song_text({"name": "x", "lines": ["a"]})
    assert "title" not in asked[1][0][0]["content"]


def _open(base: Path, count: int) -> None:
    for number in range(count):
        path = base / "open" / f"cd_{number:02}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"name": str(number), "words": [
            {"id": "1", "line": "[[a]] b", "read": "a",
             "offered": ["a", "b"], "why": "differs"}]}))


def test_c16_ends_for_a_song(monkeypatch, tmp_path) -> None:
    from tools import llm_host

    monkeypatch.setattr(llm_host, "ask", lambda *a, **k: ("a", 0.1))
    monkeypatch.setattr(llm_host, "phase", lambda text: None)
    _open(tmp_path, 12)
    task = {"folder": str(tmp_path), "most": 100,
            "priority": "_voorrang.json"}
    (tmp_path / "_voorrang.json").write_text(json.dumps(
        {"until": time.time() + 60}))
    assert llm_host.priority_asks(task)
    counts = llm_host.open_words(task)
    assert counts["priority"] and 0 < counts["open_words"] < 12
    (tmp_path / "_voorrang.json").write_text(json.dumps(
        {"until": time.time() - 1}))
    counts = llm_host.open_words(task)
    assert not counts.get("priority")
    assert not llm_host.priority_asks({"folder": str(tmp_path)})


def test_a_run_ended_for_a_song_keeps_its_turn(tmp_path) -> None:
    from modules import llm_rounds

    llm_rounds.after_run(tmp_path, "q35-9b", ["same"],
                         {"open_words": 10, "priority": True}, most=1000)
    state = llm_rounds._cycle(tmp_path)
    assert int(state.get("n") or 0) == 0
    assert not state.get("collect") and not state.get("empty")


def test_the_mark(monkeypatch, tmp_path) -> None:
    from modules import llm_rounds

    monkeypatch.setattr(llm_rounds, "open_task",
                        lambda context: {"folder": str(tmp_path)})
    path = tmp_path / llm_rounds.PRIORITY_FILE
    llm_rounds.priority_mark(None, 1)
    assert json.loads(path.read_text())["until"] > time.time()
    llm_rounds.priority_mark(None, 0)
    assert not path.exists()


@needs_private
def test_the_card_is_asked_for_and_given_back(monkeypatch, tmp_path
                                              ) -> None:
    from modules import llm_rounds
    from private.karafun_download import priority_song as k16

    said = []
    monkeypatch.setattr(llm_rounds, "priority_mark",
                        lambda context, hours: said.append(hours))
    monkeypatch.setattr(k16, "_run", lambda *a: "done")
    context = type("C", (), {"paths": type("P", (), {
        "config_dir": tmp_path})()})()
    assert k16.run(context, None, lambda: False) == "done"
    assert said == []                                    # no wish
    (tmp_path / k16.INBOX).write_text("A - B\n", encoding="utf-8")
    assert k16.run(context, None, lambda: False) == "done"
    assert said == [llm_rounds.KEPT_H, 0]


@needs_private
def test_the_owners_text_is_kept(tmp_path) -> None:
    from private.karafun_download import priority_song as k16

    path = tmp_path / "A - B.txt"
    k16.write_own(path, "A - B", ["een"])
    path.write_text("mended by hand", encoding="utf-8")
    k16.write_own(path, "A - B", ["twee"])
    assert "twee" in path.read_text(encoding="utf-8-sig")
    kept = [p for p in tmp_path.iterdir() if " - vorige " in p.name]
    assert [p.read_text(encoding="utf-8") for p in kept] == \
        ["mended by hand"]
    k16.write_own(path, "A - B", ["twee"])
    assert len(list(tmp_path.iterdir())) == 2


@needs_private
def test_title_and_fit() -> None:
    from private.karafun_download import priority_song as k16

    from modules import sure_words

    assert sure_words.title_of("De Band - Lange Dag (Remix 2027)") == "Lange Dag"
    assert sure_words.title_of("Los") == "Los"
    ten = ["a b c d e"] * 10
    assert k16.fits(ten, ten) and not k16.fits(ten[:3], ten)
    assert not k16.fits(ten * 4, ten) and not k16.fits([], ten)
    assert k16.corrected(None, lambda: False, "A - B", ten,
                         lambda *a, **k: ten[:2]) == ([], "")


def _board(tmp_path, monkeypatch):
    from modules import test_board

    clock = [1000.0]
    monkeypatch.setattr(test_board.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(test_board, "PACE_FILE", tmp_path / "pace.json")
    test_board.clear()
    return test_board, clock


def test_the_time_of_a_test_that_says_none(tmp_path, monkeypatch) -> None:
    """The owner, 24 December: C.19's time was not realistic (three hours
    for what takes two days)."""
    board, clock = _board(tmp_path, monkeypatch)
    board.running("C.19", 0, 3000, phase="x")
    for number in range(100):              # of before the restart
        board.running("C.19", number + 1, 3000, phase="x")
        board.taken_over("C.19")
    for number in range(76):               # an hour of now
        clock[0] += 3600 / 76
        board.running("C.19", 101 + number, 3000, phase="x")
    left, rough = board.estimate(board.snapshot()[0])
    assert abs(left / 3600 - (3000 - 176) / 76) < 1 and not rough
    board.running("C.19", 176, 3000, left_s=60.0, phase="x")
    assert board.estimate(board.snapshot()[0])[0] == 60.0
    board.clear()                          # the program again
    board.running("C.19", 0, 2800, phase="x")
    left, rough = board.estimate(board.snapshot()[0])
    assert abs(left / 3600 - 2800 / 76) < 2 and rough
    board.clear()


def test_a_test_that_stands_still_takes_longer(tmp_path, monkeypatch
                                               ) -> None:
    board, clock = _board(tmp_path, monkeypatch)
    for number in range(11):
        board.running("X.1", number, 20, phase="")
        clock[0] += 100
    first = board.estimate(board.snapshot()[0])[0]
    clock[0] += 5000
    assert board.estimate(board.snapshot()[0])[0] > 3 * first
    board.done("X.1")
    assert not board._MARKS
    board.clear()


def test_the_status_file_has_the_time(tmp_path, monkeypatch) -> None:
    from modules import test_board
    from parts import remote_start

    test_board.clear()
    test_board.running("C.19", 1, 3, phase="x")
    remote_start.write_status(tmp_path, tmp_path, True)
    row = json.loads((tmp_path / remote_start.STATUS).read_text(
        encoding="utf-8"))["board"][0]
    assert row["code"] == "C.19" and row["left_s"] > 0
    test_board.clear()


def test_e23_only_for_its_own_code() -> None:
    from modules import llm_rules_trial

    source = (ROOT / "tools" / "llm_host.py").read_text(encoding="utf-8")
    used = llm_rules_trial.used_source(source, "rules_trial")
    assert "def rules_trial" in used and "def ask(" in used
    assert "def song_text" not in used and "def open_words" not in used


def test_the_voice_waits_for_murmel(tmp_path) -> None:
    from modules import carnaval_listen, work_queue

    class Q:
        files = tmp_path / "files"

        def out_dir(self, name):
            return tmp_path / "out"

    job = {"id": "j", "payload": {"name": "a.mp3"}}
    song = Q.files / "carnaval" / work_queue.job_id("a.mp3")
    song.mkdir(parents=True)
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / carnaval_listen.VOICE_FILE).write_bytes(b"x")
    carnaval_listen.keep_voice(Q(), job, {"voice": "voice.mp3"})
    assert (song / "voice.mp3").exists()
    carnaval_listen.keep_voice(Q(), job, {"murmel": None})
    assert (song / "voice.mp3").exists()
    carnaval_listen.keep_voice(Q(), job, {"murmel": []})
    assert not (song / "voice.mp3").exists()


def test_murmel_alone_uses_the_voice(tmp_path, monkeypatch) -> None:
    from contextlib import contextmanager

    from modules import (carnaval_listen, ffmpeg, local_copy, murmel_trial,
                         separation)

    (tmp_path / "voice.mp3").write_bytes(b"x")
    (tmp_path / "original.mp3").write_bytes(b"x")

    @contextmanager
    def fetched(root, name, places):
        yield (tmp_path,)

    monkeypatch.setattr(local_copy, "fetched", fetched)
    monkeypatch.setattr(ffmpeg, "convert_to_wav",
                        lambda source, target: Path(source))
    monkeypatch.setattr(murmel_trial, "may_try", lambda: True)
    monkeypatch.setattr("modules.disk.check_model", lambda *a: None)
    monkeypatch.setattr(murmel_trial, "run_murmel", lambda voice, work: {
        "words": [{"word": voice.name, "start": 1.0}]})
    monkeypatch.setattr(separation, "separate_way", lambda *a: pytest.fail(
        "separated again"))
    out = carnaval_listen.run_round(
        {"id": "j", "payload": {"folder": "x", "murmel_only": True}},
        type("Q", (), {"root": tmp_path})(), None)
    assert out["murmel"] == [["voice.mp3", 1.0]] and out["murmel_only"]


@needs_private
def test_k14_leaves_out_what_is_no_song() -> None:
    from private.karafun_download import carnaval_youtube as k14

    said = k14.looked_up(["a", "b"], "k", lambda url: {"items": [
        {"id": "a", "snippet": {"defaultAudioLanguage": "nl"},
         "contentDetails": {"duration": "PT1H2M3S"}},
        {"id": "b", "snippet": {"liveBroadcastContent": "live"},
         "contentDetails": {"duration": "P0D"}}]})
    assert said["a"]["seconds"] == 3723
    assert k14.no_song(said["a"]) == "length"
    assert k14.no_song(said["b"]) == "live"
    assert not k14.no_song({"seconds": 200}) and not k14.no_song({})
    assert k14.why_failed("x\nERROR: [youtube] abc: gone away\n") == \
        "other: [youtube] abc: gone away"
    assert k14.why_failed("nothing") == "other"


@needs_private
def test_the_mended_text_measures_the_listeners(tmp_path, monkeypatch
                                                ) -> None:
    from private.karafun_download import priority_song as k16

    monkeypatch.setattr(k16, "folder_of", lambda context: tmp_path)
    context = type("C", (), {"paths": type("P", (), {
        "config_dir": tmp_path})()})()
    name = "A - B"
    k16.write_text(tmp_path / f"{name} - whisper.txt", name,
                   ["de kat zit", "op het dek"])
    k16.write_text(tmp_path / f"{name}.txt", name, ["de kat zat "])
    k16.remember_text(tmp_path, name, "q35-35b", ["de kat zat "])
    assert k16.measure_mended(context) == []         # not touched
    (tmp_path / f"{name}.txt").write_text(
        f"{name}\n\nDe kat zat\nop het dak", encoding="cp1252")
    rows = {row["who"]: row for row in k16.measure_mended(context)}
    assert rows["whisper"]["right"] == 4 and rows["whisper"]["words"] == 6
    assert rows["q35-35b"]["right"] == 3
    assert (tmp_path / k16.MEASURED).exists()
    assert k16.measure_mended(context) == []         # once per change


def test_the_storage_gone_is_no_disc_not_found(tmp_path, monkeypatch
                                               ) -> None:
    """24 December: out of reach for five minutes, and some 6000 discs
    were passed as not found."""
    from modules import cdg_survey, cdg_text, open_words

    discs, collection = tmp_path / "cd", tmp_path / "coll"
    discs.mkdir()
    collection.mkdir()
    taken = []
    monkeypatch.setattr(open_words, "settled_ledger", lambda tools: {})
    monkeypatch.setattr(open_words, "mark_settled",
                        lambda tools, kind, names, ledger=None:
                        taken.extend(names) or {})
    monkeypatch.setattr(cdg_survey, "readers_seen", lambda f: ({}, 0))
    asked = []

    def raw(folder, path):
        asked.append(path)
        if len(asked) == 2:
            collection.rename(tmp_path / "gone")
        return {"file": path.name}

    monkeypatch.setattr(cdg_text, "raw", raw)
    waited = []
    monkeypatch.setattr(cdg_survey, "storage_back",
                        lambda *a, **k: waited.append(1))
    out = cdg_survey.settle_answers(discs, elsewhere=[collection],
                                    waiting=["a", "b", "c", "d"])
    assert out["no_disc"] == 1 and out["storage_gone"] == 3
    assert taken == [] and len(asked) == 2 and waited == [1]
    # back in time: the same disc once more, none passed
    (tmp_path / "gone").rename(collection)
    asked.clear()
    monkeypatch.setattr(cdg_survey, "storage_back", lambda *a, **k: bool(
        (tmp_path / "gone").rename(collection)))
    out = cdg_survey.settle_answers(discs, elsewhere=[collection],
                                    waiting=["a", "b", "c", "d"])
    assert "storage_gone" not in out and out["no_disc"] == 4


def test_four_looks_five_minutes_apart(tmp_path, monkeypatch) -> None:
    from modules import cdg_survey

    clock, home = [0.0], tmp_path / "g"
    monkeypatch.setattr(cdg_survey.time, "monotonic", lambda: clock[0])

    def sleep(seconds):
        clock[0] += seconds
        if clock[0] == 700:
            home.mkdir()

    assert cdg_survey.storage_back([home], sleep=sleep)
    assert clock[0] == 900.0
    home.rmdir()
    clock[0] = 1000.0
    assert not cdg_survey.storage_back([home], sleep=sleep)
    assert clock[0] == 1000 + 4 * 300
    assert not cdg_survey.storage_back([home], lambda: True, sleep)


def _song(folder: Path, name: str, sure: bool = True, **more) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "karaoke").mkdir(exist_ok=True)
    for path in (folder / f"{name}.mp3", folder / "karaoke" /
                 f"{name}.mp3"):
        path.write_bytes(name.encode() + b"x" * 300_000)
    (folder / f"{name}.timing.json").write_text(json.dumps(dict(
        {"words": [["a", 1.0, True, True], ["b", 2.0, True, sure]],
         "lyrics": True}, **more)))


def _stems(store: Path, audio_sum: str, name: str = "w",
           meta_sum: str = "") -> Path:
    folder = store / "separations" / audio_sum[:16] / name
    folder.mkdir(parents=True)
    (folder / "vocals.flac").write_bytes(b"y" * 1000)
    (folder / "meta.json").write_text(json.dumps(
        {"recipe": {"audio": meta_sum or audio_sum}}))
    for path in folder.iterdir():
        os.utime(path, (1000, 1000))
    return folder


def test_the_stems_of_a_song_at_hundred_go(tmp_path, monkeypatch) -> None:
    import hashlib
    import shutil

    from modules import ffmpeg, stems_done

    monkeypatch.setattr(ffmpeg, "convert_to_wav", lambda source, target:
                        Path(shutil.copy(source, target)))
    songs, store = tmp_path / "read", tmp_path / "store"

    def sum_of(name):
        return hashlib.sha1(name.encode() + b"x" * 300_000).hexdigest()

    for name, sure in (("full", True), ("ninety", False),
                       ("no_karaoke", True), ("other", True)):
        _song(songs, name, sure)
    (songs / "karaoke" / "no_karaoke.mp3").unlink()
    _song(songs, "kept_sum", audio_sum="e" * 40)
    gone = [_stems(store, sum_of("full")), _stems(store, sum_of("full"),
                                                  "w2"),
            _stems(store, "e" * 40)]
    stay = [_stems(store, sum_of("ninety")),
            _stems(store, sum_of("no_karaoke")),
            _stems(store, sum_of("other"), meta_sum="f" * 40)]
    out = stems_done.clear(str(songs), str(store))
    assert not any(path.exists() for path in gone)
    assert all((path / "vocals.flac").exists() for path in stay)
    assert out["songs"] == 3 and out["removed"] == 3 and out["bytes"] > 3000
    assert out["sums"]["full"] == sum_of("full")
    for name in ("full", "kept_sum", "other", "ninety"):
        assert (songs / f"{name}.mp3").exists()
        assert (songs / "karaoke" / f"{name}.mp3").exists()
    # one just used stays a while
    fresh = _stems(store, sum_of("full"))
    os.utime(fresh / "vocals.flac")
    assert stems_done.clear(str(songs), str(store))["removed"] == 0
    assert fresh.exists()


def test_the_stems_only_by_the_storages_computer(tmp_path, monkeypatch
                                                 ) -> None:
    from modules import carnaval_mp3, result_store, stems_done, storage_host

    monkeypatch.setattr(carnaval_mp3, "media_root", lambda c: tmp_path)
    monkeypatch.setattr(result_store, "root", lambda: tmp_path / "store")
    monkeypatch.setattr(stems_done, "clear", lambda *a, **k: pytest.fail(
        "over the network"))
    context = type("C", (), {"paths": type("P", (), {
        "config_dir": tmp_path})()})()
    monkeypatch.setattr(storage_host, "ask", lambda *a, **k: None)
    assert stems_done.run_once(context) is None
    assert not (tmp_path / stems_done.STATE).exists()    # asked again
    monkeypatch.setattr(storage_host, "ask", lambda *a, **k: {
        "songs": 1, "removed": 1, "bytes": 5, "no_stems": 0, "later": 0,
        "sums": {"a": "b"}})
    assert stems_done.run_once(context)["removed"] == 1
    assert stems_done.run_once(context) is None          # once a day
    assert "stems_done" in storage_host.TASKS


def test_a_runner_that_dies_says_how(tmp_path, monkeypatch) -> None:
    from modules import proc, side_install

    said = {"text": "a mere warning"}
    monkeypatch.setattr(side_install, "write_runner", lambda *a: "x.py")
    monkeypatch.setattr(proc, "run", lambda *a, **k: type("R", (), {
        "returncode": 137, "stderr": said["text"], "stdout": ""})())

    def failed():
        return side_install.run_runner("n", "b", "d", [], tmp_path / "o",
                                       1.0)["failed"]

    assert failed() == "exit 137: a mere warning"
    said["text"] = "x\nValueError: bad"
    assert failed() == "ValueError: bad"
    said["text"] = ""
    assert failed() == "exit 137"
