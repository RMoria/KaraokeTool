"""v1.0.291: work handed out again - C.19 lays a song again only when
something changed, the tests of the carnival songs in their own process,
C.20 finds M.15's discs, C.16 on the processors gives way to other work,
the helper's copy tried again."""
from __future__ import annotations

import json
from pathlib import Path


def test_the_listening_tests_run_apart() -> None:
    from modules import test_child

    for code in ("C.18", "C.19", "C.20", "V.1", "K.14", "E.24"):
        assert code in test_child.CODES


def test_a_song_is_laid_again_only_when_something_changed(tmp_path,
                                                         monkeypatch):
    from modules import carnaval_listen

    calls = []
    real = carnaval_listen.score
    monkeypatch.setattr(carnaval_listen, "score", lambda *a: calls.append(1)
                        or real(*a))
    path = tmp_path / "a.json"
    path.write_text(json.dumps({"whisper": [["hallo", 1.0]],
                                "murmel_words": None}))
    mp3 = tmp_path / "a.mp3"
    assert carnaval_listen.rescore(path, ["hallo"], mp3)
    assert not carnaval_listen.rescore(path, ["hallo"], mp3)
    assert carnaval_listen.rescore(path, ["hallo", "daar"], mp3)
    assert len(calls) == 2


def test_c20_looks_where_m15_put_the_discs(tmp_path) -> None:
    from modules import listen_rest

    videos = tmp_path / "karaokevideo"
    disc = videos / "_to_delete" / "no_graphics_20261215" / "karaokecd"
    disc.mkdir(parents=True)
    (disc / "A - B (No Graphics).mp3").write_bytes(b"x")
    assert listen_rest.unseen_discs(tmp_path) == []
    assert [path.name for path in listen_rest.unseen_discs(
        tmp_path, [videos])] == ["A - B (No Graphics).mp3"]


def test_the_processor_batches_give_way(tmp_path) -> None:
    from modules import llm_cpu

    task = {"folder": str(tmp_path)}
    llm_cpu.give_way(task, 3)
    assert (tmp_path / llm_cpu.YIELD).exists()
    llm_cpu.give_way(task, 0)
    assert not (tmp_path / llm_cpu.YIELD).exists()
    job = llm_cpu.batch_job(Path(__file__).resolve().parents[1], task,
                            "Dell", 100)
    words = job["payload"]["args"]["data"]["rounds"]["open_words"]
    assert words["give_way"] == llm_cpu.YIELD


def test_a_round_for_one_computer_is_no_work_for_others(tmp_path) -> None:
    from modules import llm_cpu, work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    (queue.jobs / "a.json").write_text(json.dumps({"id": "a", "for": "Dell",
                                                   "label": "E.17 x"}))
    assert llm_cpu.waiting_jobs(queue)[0] == 0
    (queue.jobs / "b.json").write_text(json.dumps({"id": "b",
                                                   "label": "C.19 x"}))
    assert llm_cpu.waiting_jobs(queue)[0] == 1


def test_a_batch_stops_when_others_wait(tmp_path, monkeypatch) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "llm_host_v10291",
        Path(__file__).resolve().parents[1] / "tools" / "llm_host.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    monkeypatch.setattr(script, "ask", lambda messages, most=4, lower=True:
                        ("man", 0.1))
    (tmp_path / "open").mkdir()
    for n in range(45):
        (tmp_path / "open" / f"cd_{n:02}.json").write_text(json.dumps(
            {"words": [{"id": "1", "line": "[[x]]", "read": "x",
                        "offered": ["x", "y"]}]}), encoding="utf-8")
    (tmp_path / "_give_way.json").write_text("{}")
    counts = script.open_words({"folder": str(tmp_path),
                                "give_way": "_give_way.json"})
    assert counts["gave_way"] and counts["open_files"] < 45


def test_the_helper_copy_is_tried_again() -> None:
    text = (Path(__file__).resolve().parents[1] / "helper" /
            "install_helper.bat").read_text()
    assert ":copy_program" in text and "if %TRIES% LSS 3" in text
