"""v1.0.331: Pav stays kept while C.16 runs, a run without an answer is an
error, 35B on the fastest disk, C.19 counts what one of three listeners
heard."""
from __future__ import annotations

import json
import time
from types import SimpleNamespace


def test_the_version() -> None:
    from modules import HELPER_VERSION, __version__

    assert __version__
    assert HELPER_VERSION


def test_one_listener_is_enough_with_lyrics_two_without() -> None:
    from modules import carnaval_listen as c

    lyric = "wij gaan samen naar carnaval".split()
    words, wrong = c.score(lyric, [["wij", 1.0]], [["gaan", 2.0]],
                           {"parakeet": [["samen", 3.0], ["naar", 4.0]]})
    assert not wrong
    assert [w[1] for w in words] == [1.0, 2.0, 3.0, 4.0, None]
    assert c.sure_share(words, True) == 0.8 and c.sure_share(words,
                                                             False) == 0.0
    words, _wrong = c.score([], [["wij", 1.0], ["gaan", 2.0]], None,
                            {"parakeet": [["wij", 1.1]]})
    assert c.sure_share(words, False) == 0.5


def test_lyrics_of_another_song_by_all_listeners() -> None:
    from modules import carnaval_listen as c

    lyric = [f"woord{chr(97 + n % 26)}{chr(97 + n // 26)}zz"
             for n in range(60)]
    strange = [[f"q{n}x", float(n)] for n in range(60)]
    assert c.score(lyric, strange, None)[1]
    assert not c.score(lyric, strange, None, {
        "parakeet": [[w, float(n)] for n, w in enumerate(lyric)]})[1]


def test_a_song_heard_before_goes_to_parakeet_once(tmp_path) -> None:
    from modules import carnaval_listen as c

    path = tmp_path / "A - B.json"

    def put(**more) -> None:
        path.write_text(json.dumps(dict(
            {"whisper": [["a", 1]], "heard": 40, "lyrics": True,
             "words": [["a", 1, True, False], ["b", None, False, False]]},
            **more)), encoding="utf-8")

    put()
    assert c._others_missing(path)
    put(others={"parakeet": [["b", 2]]})
    assert not c._others_missing(path)
    put(words=[["a", 1, True, False]])                  # sure already
    assert not c._others_missing(path)
    put(heard=3)
    assert not c._others_missing(path)
    put()
    for _ in range(c.MURMEL_TRIES):
        c._tried(path, "others_tries")
    assert not c._others_missing(path)
    job = c.others_round(tmp_path / "A - B.mp3", "v", "ram6")
    assert job["payload"]["others_only"] and job["class"] == "carn:others"


def test_the_same_words_are_compared_once(monkeypatch) -> None:
    from modules import lyric_align

    seen = []
    real = lyric_align.word_cost
    monkeypatch.setattr(lyric_align, "word_cost", lambda a, b, alike:
                        seen.append((a, b)) or real(a, b, alike))
    got = lyric_align.align(["la", "la", "hey"], ["la", "la", "hey", "la"])
    assert got == [0, 1, 2] and len(seen) == len(set(seen)) == 4


def _c16(tmp_path, monkeypatch, runs: bool):
    from modules import llm_trial, test_board, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    monkeypatch.setattr(llm_trial, "choose_host", lambda queue: "Pav")
    monkeypatch.setattr(test_board, "is_running", lambda code: runs)
    return queue, SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path))


def test_pav_is_kept_while_c16_runs(tmp_path, monkeypatch) -> None:
    from modules import llm_rounds

    (tmp_path / "c16_rounds.json").write_text('[{"left": 0}]')
    queue, context = _c16(tmp_path, monkeypatch, True)
    assert llm_rounds.keep_card_host(context)
    assert queue.reserved()["host"] == "Pav"


def test_a_waiting_task_is_asked_anew_a_running_one_says_its_model(
        tmp_path, monkeypatch) -> None:
    from modules import llm_rounds

    queue, _context = _c16(tmp_path, monkeypatch, True)
    job = {"id": "t1", "label": "#356 C.16 LLM", "run": "r", "payload": {
        "args": {"data": {"model": "q35-35b", "rounds": {
            "titles": [1], "open_words": {"groups": ["none"]}}}}}}
    (queue.claimed / "t1.json").write_text(json.dumps(job))
    assert llm_rounds.task_before(queue) == (
        "q35-35b", ["none"], {"titles": [1], "language": [], "artists": []})
    (queue.claimed / "t1.json").unlink()
    (queue.jobs / "t1.json").write_text(json.dumps(job))
    assert llm_rounds.task_before(queue) is None
    assert not (queue.jobs / "t1.json").exists()


def test_too_slow_lets_the_next_model_go_on(tmp_path) -> None:
    from modules import llm_rounds as r

    r.after_run(tmp_path, "q35-35b", ["none"],
                {"too_slow": True, "open_words": 20}, now=1e9)
    state = json.loads((tmp_path / r.CYCLE).read_text())
    assert state["no_35b"] == 1e9 and state["n"] == 1
    assert "none" not in (state.get("empty") or {})


def test_words_left_looks_at_every_kind(tmp_path) -> None:
    from modules import llm_cpu

    rows = [{"groups": ["differ"], "left": 5}, {"groups": ["same"],
                                                "left": 0}]
    (tmp_path / "c16_rounds.json").write_text(json.dumps(rows))
    assert llm_cpu.words_left(tmp_path)
    rows.append({"groups": ["differ"], "left": 0})
    (tmp_path / "c16_rounds.json").write_text(json.dumps(rows))
    assert not llm_cpu.words_left(tmp_path)


def _open_words(tmp_path, count: int = 3):
    folder = tmp_path / "open"
    folder.mkdir()
    for n in range(count):
        (folder / f"cd_{n}.json").write_text(json.dumps({"words": [
            {"id": "1", "offered": ["a", "b"], "line": "x", "read": "a"}]}))


def test_the_limit_counts_from_the_script_and_slow_stops(tmp_path,
                                                         monkeypatch) -> None:
    import llm_host

    _open_words(tmp_path)
    monkeypatch.setattr(llm_host, "neutral_choice", lambda word: "a")
    monkeypatch.setattr(llm_host, "SLOW_AFTER_S", -1.0)
    task = {"folder": str(tmp_path), "whole": True, "seconds": 3600,
            "most": 100}
    found = llm_host.open_words(task)
    assert found["too_slow"] and found["open_words"] < 3
    monkeypatch.setattr(llm_host, "SLOW_AFTER_S", 1800.0)
    monkeypatch.setattr(llm_host, "BEGAN", time.monotonic() - 4000)
    assert llm_host.open_words(task)["open_words"] == 0
    assert llm_host.open_words(dict(task, whole=False))["open_words"] > 0


def test_the_model_stands_on_c_first(tmp_path, monkeypatch) -> None:
    from modules import storage_disk as d

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(d, "storage_here", lambda: True)
    monkeypatch.setattr(d, "fixed", lambda drive: True)
    gb = 1024 ** 3
    first, second = d.fast_homes()
    assert d.fast_home(20 * gb, lambda drive: 48 * gb) == first
    room = iter((39 * gb, 800 * gb))                    # C is too full
    assert d.fast_home(20 * gb, lambda drive: next(room)) == second


def test_a_card_that_answers_late_once_is_not_gone(monkeypatch) -> None:
    from modules import load_watch, proc

    monkeypatch.setattr(load_watch, "_GPU", {"absent": False, "missed": 0})

    def late(*a, **k):
        raise TimeoutError

    monkeypatch.setattr(proc, "run", late)
    assert load_watch.gpu() is None and not load_watch._GPU["absent"]
    for _ in range(load_watch.GPU_MISSES):
        load_watch.gpu()
    assert load_watch._GPU["absent"]
