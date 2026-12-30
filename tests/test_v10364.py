"""v1.0.364: C.23 - Qwen hears the loose songs on the storage; C.16 off the
card, C.16C on more computers; a disc finished while it was read."""
from __future__ import annotations

import ast
import json
from types import SimpleNamespace


def test_version() -> None:
    from modules import __version__

    assert __version__


def _data(**more):
    return {"whisper": [["een", 0.5]], "heard": 90, "lyrics": False,
            "words": [["een", 0.5, True, False]], **more}


def test_who_is_heard_by_qwen() -> None:
    from modules import qwen_listen as q

    assert q.missing(_data())
    assert not q.missing(None) and not q.missing(_data(heard=3))
    assert not q.missing(_data(others={"qwen3s": [["a", 1.0]]}))
    assert q.missing(_data(others={"parakeet": [["a", 1.0]]}))
    assert not q.missing(_data(qwen_tries=2))
    assert not q.missing(_data(lyrics=True))        # sure already
    assert q.language_of(_data()) == "Dutch"
    english = "you are the only one that i want and i will love you".split()
    assert q.language_of(_data(whisper=[[w, 1.0] for w in english])) == \
        "English"


def test_the_runners_are_whole() -> None:
    from modules import dutch_listeners as d, qwen_listen as q

    ast.parse(d.QWEN_RUNNER)
    ast.parse(d.QWEN_LISTENS + q.RUNNER_MAIN)


def test_the_task_on_the_storage(tmp_path, monkeypatch) -> None:
    from modules import disk, dutch_listeners, ffmpeg, proc, qwen_listen as q
    from modules import separation, side_install, storage_host

    voice = tmp_path / "stem" / "A - B.mp3"
    voice.parent.mkdir()
    voice.write_bytes(b"x")
    made = []
    monkeypatch.setattr(proc, "free_ram_mb", lambda: 9000.0)
    monkeypatch.setattr(disk, "check_model", lambda *_a: None)
    monkeypatch.setattr(ffmpeg, "convert_to_wav",
                        lambda _s, target, **_k: target)
    monkeypatch.setattr(separation, "separate_way", lambda *_a: made.append(
        1) or {"vocals": tmp_path / "v.wav",
              "instrumental": tmp_path / "i.wav"})
    monkeypatch.setattr(ffmpeg, "encode_mp3",
                        lambda _s, target, *_a, **_k: target.write_bytes(
                            b"v"))
    monkeypatch.setattr(dutch_listeners, "qwen_installed",
                        lambda: {"deps": "d"})
    seen = {}

    def runner(_n, body, _d, args, _o, _t, env):
        seen.update(json.loads(open(args[1], encoding="utf-8").read()))
        assert "CUDA_VISIBLE_DEVICES" not in env
        return {"heard": {name: [["een", 1.0]] for name in seen},
                "errors": {}, "device": "cuda:0", "seconds": 3}
    monkeypatch.setattr(side_install, "run_runner", runner)
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "-1")
    other = tmp_path / "stem" / "C - D.mp3"
    found = q.for_songs({"A - B": ["a.mp3", str(voice), "Dutch"],
                         "C - D": [str(tmp_path / "C - D.mp3"), str(other),
                                   "English"]})
    assert set(found["heard"]) == {"A - B", "C - D"} and len(made) == 1
    # (v1.0.367: the karaoke version it made is kept too)
    assert (tmp_path / "karaoke" / "C - D.mp3").is_file()
    assert other.is_file() and seen["C - D"][1] == "English"
    monkeypatch.setattr(proc, "free_ram_mb", lambda: 3000.0)
    assert q.for_songs({"A - B": ["a", str(voice), "Dutch"]})["no_room"]
    assert storage_host._tasks()["qwen_voices"] is q.for_songs
    assert "qwen_voices" in storage_host.TASKS


def test_a_portion_comes_back(tmp_path, monkeypatch) -> None:
    from modules import heard_store, heard_timing, qwen_listen as q
    from modules import storage_host

    songs, store = [], {}
    for n in range(27):
        mp3 = tmp_path / f"A - {n}.mp3"
        mp3.write_bytes(b"x")
        songs.append((tmp_path / f"A - {n}.json", mp3))
        store[songs[-1][0]] = _data(lyrics=n == 0, words=[
            ["een", 0.5, False, False]])
    monkeypatch.setattr(heard_timing, "songs_of", lambda _c: songs)
    monkeypatch.setattr(heard_store, "read", lambda p: dict(store[p]))
    monkeypatch.setattr(heard_store, "write",
                        lambda p, d: store.__setitem__(p, d) or True)
    from modules import carnaval_listen
    monkeypatch.setattr(carnaval_listen, "lyrics_of",
                        lambda *_a: ([], None, [], False))
    monkeypatch.setattr(carnaval_listen, "rescore", lambda *_a: True)
    freed = []
    monkeypatch.setattr(q, "card_free", freed.append)
    asked = []

    def ask(_c, task, args, _x, code, **_k):
        asked.append(list(args["songs"]))
        if len(asked) == 1:
            return {"no_room": True, "free_mb": 100}
        return {"heard": {name: [["een", 1.0]] for name in args["songs"]
                          if name != "A - 5"}, "errors": {"A - 5": "x"}}
    monkeypatch.setattr(storage_host, "ask", ask)
    context = SimpleNamespace(paths=SimpleNamespace(root=tmp_path))
    text = q.run(context, None, lambda: False, pause=lambda _s: None)
    assert [len(x) for x in asked] == [10, 10, 10, 7] and freed
    assert asked[-1][-1] == "A - 0"         # the one with lyrics last
    assert "26" in text
    assert store[songs[5][0]]["qwen_tries"] == 1
    assert store[songs[6][0]]["others"]["qwen3s"] == [["een", 1.0]]
    # the storage away: it stops, and the card is not given back
    freed.clear()
    monkeypatch.setattr(storage_host, "ask", lambda *_a, **_k: None)
    q.run(context, None, lambda: False)
    assert not freed


def test_qwen_counts_as_text_and_not_for_the_times() -> None:
    from modules import carnaval_listen as c, heard_timing as h
    from modules import sure_words

    others = {"parakeet": [["een", 1.0]], "qwen3s": [["een", 9.0],
                                                     ["twee", 9.5]]}
    words = c.confirm(["een", "twee"], [["een", 1.1]], None, others)
    assert words == [["een", 1.1, True, False, True, True],
                     ["twee", 9.5, False, False, False, True]]
    assert set(h.heard_of({"whisper": [["een", 1.0]], "others": others})) \
        == {"whisper", "parakeet"}
    # a third of the lyrics: enough for three, not when Qwen listened
    lyric = [f"woord{n}" for n in range(90)]
    said = [[word, float(n)] for n, word in enumerate(lyric[:29])] + \
        [[f"anders{n}q", 40.0 + n] for n in range(40)]
    assert not c.score(lyric, said, None)[1]
    assert c.score(lyric, said, None, {"qwen3s": [["x", 1.0]]})[1]
    # two others of three heard what the first missed
    heard = {"a": [["nul", 1.0]], "b": [["een", 1.0]], "c": [["een", 1.0]]}
    assert [w[0] for w in sure_words._missed(heard)] == ["een"]


def test_c16_stays_off_the_card(tmp_path, monkeypatch) -> None:
    from modules import cdg_watch, llm_cpu, llm_rounds as r, qwen_listen as q
    from modules import test_hold

    context = SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path))
    assert not r.card_held(tmp_path)
    (tmp_path / test_hold.HELD).write_text(json.dumps(
        {r.CARD_HOLD: "C.23", "K.1": "why"}))
    assert "C.16C" in r.run(context, None, lambda: False)
    assert "C.16" not in test_hold.held(tmp_path)
    asked = []
    monkeypatch.setattr(cdg_watch, "ask", lambda code, **_k:
                        asked.append(code))
    q.card_free(context)
    q.card_free(context)
    assert asked == ["C.16"] and set(test_hold.held(tmp_path)) == {"K.1"}
    (tmp_path / llm_cpu.FORCED).write_text('{"hosts": ["A", "B"]}')
    assert llm_cpu.forced_hosts(tmp_path) == ["A", "B"]


def test_qwen_needs_memory_as_a_model() -> None:
    from modules import round_room as rr

    job = {"kind": "storage_task", "class": rr.QWEN_CLASS, "for": "Pav",
           "payload": {"args": {}}}
    assert not rr.small_task(job) and rr.need_mb(job, {}) == rr.QWEN_MB
    assert rr.small_task(dict(job, **{"class": "storage:lib_listing"}))


def test_a_disc_finished_meanwhile_is_let_go(tmp_path, monkeypatch) -> None:
    from modules import cdg_survey as s, library

    disc = tmp_path / "a.cdg"
    monkeypatch.setattr(library, "now", lambda path: tmp_path / "read.cdg")
    assert s.went_on(disc)
    disc.write_bytes(b"x")
    assert not s.went_on(disc)
    disc.unlink()
    monkeypatch.setattr(library, "now", lambda path: path)
    assert not s.went_on(disc)              # the storage is away
