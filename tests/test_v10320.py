"""v1.0.320: what the builds of 24 December got wrong - a song of priority
that held up its own language model, the answers counted over and over, a
waiting test lost at an update, two key pairs on a helper; murmel's models
by name (v5 and v7)."""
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

from modules import open_words as ow  # noqa: E402
from modules import work_queue as wq  # noqa: E402

PRIVATE = not os.environ.get("KT_NO_PRIVATE") and \
    (ROOT / "private" / "karafun_download").is_dir()
needs_private = pytest.mark.skipif(not PRIVATE, reason="private part")


def _queue(tmp_path):
    return wq.Queue(tmp_path / "kt_work").ensure()


def _put(queue, jid, **more) -> None:
    (queue.jobs / f"{jid}.json").write_text(json.dumps(dict(
        {"id": jid, "kind": "k", "class": "x", "needs": [], "payload": {}},
        **more)))


ACCEPT = wq.accept_for(set(), {"k": None, "storage_task": None})


def test_the_songs_own_language_model_is_taken(tmp_path) -> None:
    queue = _queue(tmp_path)
    queue.priority(1)
    _put(queue, "c16", kind="storage_task", exclusive=True,
         label="#3 C.16 LLM 9B", **{"class": "storage:script", "for": "Pav"})
    assert queue.claim("Pav-mixed", "1.0", ACCEPT)[0] is None
    _put(queue, "k16", kind="storage_task", exclusive=True, urgent=True,
         **{"class": "storage:script", "for": "Pav"})
    assert queue.claim("Pav-mixed", "1.0", ACCEPT)[0]["id"] == "k16"


def test_a_computers_own_task_goes_on(tmp_path) -> None:
    queue = _queue(tmp_path)
    queue.priority(1)
    _put(queue, "key", kind="storage_task",
         **{"class": "storage:set_hf_token", "for": "Dell"})
    assert queue.claim("Dell-cpu", "1.0", ACCEPT)[0]["id"] == "key"


def test_an_urgent_round_alone_stops_nothing(tmp_path) -> None:
    queue = _queue(tmp_path)
    _put(queue, "a")
    _put(queue, "u", urgent=True, needs=["murmel_nobody_has"])
    assert queue.claim("Dell-cpu", "1.0", ACCEPT)[0]["id"] == "a"
    _put(queue, "b")
    _put(queue, "v", urgent=True)
    assert queue.claim("Dell-cpu", "1.0", ACCEPT)[0]["id"] == "v"


def test_no_twin_while_a_song_has_priority(tmp_path) -> None:
    queue = _queue(tmp_path)
    queue.priority(1)
    assert queue.claim_twin("X-cpu", "1.0", ACCEPT, lambda a, b: True) is None


@needs_private
def test_k16_sends_its_question_urgent(monkeypatch, tmp_path) -> None:
    from modules import llm_trial
    from private.karafun_download import priority_song as k16

    sent = {}

    class Queue:
        def ensure(self):
            return self

        def alone(self, *a):
            pass

    monkeypatch.setattr(wq, "queue_for", lambda context: Queue())
    monkeypatch.setattr(llm_trial, "choose_host", lambda queue: "Pav")

    def send(*args, **kwargs):
        sent.update(kwargs)
        return "no"

    monkeypatch.setattr(llm_trial, "send", send)
    k16._ask_model(None, lambda: False, k16.MODELS[1], "x", ["a"])
    assert sent["urgent"] is True


@needs_private
def test_a_listener_nobody_can_run_is_left_out(monkeypatch, tmp_path
                                               ) -> None:
    from modules import carnaval_listen, dutch_listeners as dl
    from private.karafun_download import priority_song as k16

    queue = _queue(tmp_path)
    place = queue.files / "carnaval" / "x"
    place.mkdir(parents=True)
    monkeypatch.setattr(wq, "queue_for", lambda context: queue)
    monkeypatch.setattr(wq, "run_version", lambda *a, **k: "1")
    monkeypatch.setattr(carnaval_listen, "song_folder", lambda q, m: place)
    clock = [0.0]
    monkeypatch.setattr(k16.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(wq, "_helper_for", lambda q, job:
                        "murmel" not in job["needs"])

    def run_jobs(q, jobs, version, handlers, on_answer, stop, **more):
        for job in jobs:
            system = job["payload"]["system"]
            if system in dl.MURMELS:
                (q.jobs / f"{job['id']}.json").write_text("{}")
            else:
                on_answer({"job": job, "result": {"heard": [["a", 1.0]]}})
        assert not stop()
        clock[0] = k16.NOBODY_S + 1
        assert stop()

    monkeypatch.setattr(wq, "run_jobs", run_jobs)
    heard = k16.listen_all(None, tmp_path / "A - B.mp3", lambda: False)
    assert set(heard) == set(dl.SYSTEMS) - set(dl.MURMELS)


def _answer(base: Path, folder: str, name: str, choice: str) -> None:
    for place, data in ((ow.OPEN, {"name": name, "words": [
            {"id": "1", "offered": ["a", "b"]}]}),
            (folder, {"answers": {"1": {"choice": choice}}})):
        path = base / place / f"cd_{name}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))


def test_answers_counted_once_from_one_listing(tmp_path, monkeypatch
                                               ) -> None:
    base = ow.home(tmp_path)
    _answer(base, "answers_haiku", "A", "a")
    _answer(base, "answers_haiku", "Gone", "a")
    (base / ow.OPEN / "cd_Gone.json").unlink()
    assert ow.count_answers(tmp_path)["pairs"] == {"a|b": {"a": 1}}
    read = []
    real = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: (
        read.append(self.name), real(self, *a, **k))[1])
    assert ow.count_answers(tmp_path)["pairs"] == {"a|b": {"a": 1}}
    assert [name for name in read if name.startswith("cd_")] == []


def test_the_look_waits_no_longer_than_said() -> None:
    import inspect

    from modules import cdg_watch, storage_host

    source = inspect.getsource(cdg_watch.scan_on_storage)
    assert "busy_wait_s=SCAN_WAIT_S" in source and "keep_free=False" in source
    given = inspect.signature(storage_host.ask).parameters
    assert given["busy_wait_s"].default == storage_host.BUSY_WAIT_S
    assert given["keep_free"].default is True


def test_a_test_put_in_line_survives_a_restart(tmp_path) -> None:
    from modules import test_panel
    from parts import remote_start

    test_panel.remember_running(tmp_path, ["C.3"], "all")
    window = type("W", (), {"_context": type("C", (), {"paths": type(
        "P", (), {"logs_dir": tmp_path})()})()})()
    remote_start.remember(window, ["C.16"])
    assert test_panel.running_codes(tmp_path) == ["C.3", "C.16"]


def test_one_key_place(tmp_path, monkeypatch) -> None:
    from modules import secret_box

    monkeypatch.delenv("KT_HELPER_HOME", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    home = tmp_path / secret_box.HELPER_FOLDER
    code = home / "app" / "modules" / "secret_box.py"
    code.parent.mkdir(parents=True)
    code.write_text("")
    assert secret_box.helper_home(code) == str(home.resolve())
    assert secret_box.helper_home(tmp_path / "Tools" / "x.py") == ""
    beside = tmp_path / "KaraokeTool"
    beside.mkdir()
    (beside / secret_box.PAIR_FILE).write_text("old")
    (home / secret_box.PAIR_FILE).write_text("own")
    secret_box.one_key_place(home)
    assert (home / secret_box.PAIR_FILE).read_text() == "own"
    assert (home / "seal_key_old.json").read_text() == "old"
    assert not beside.exists()


def test_murmels_models_by_name(tmp_path, monkeypatch) -> None:
    from modules import dutch_listeners as dl
    from modules import ffmpeg, murmel_trial, proc
    from modules import disk

    monkeypatch.setattr(disk, "check_model", lambda *a: None)
    asked = []
    monkeypatch.setattr(murmel_trial, "install_root", lambda: tmp_path)
    monkeypatch.setattr(murmel_trial, "ensure_installed",
                        lambda: {"deps": "d", "size_mb": 1})
    done = type("R", (), {"returncode": 2, "stdout": "",
                          "stderr": "no_access: gated"})()
    monkeypatch.setattr(proc, "run", lambda args, **k: (
        asked.append(args[-2]), done)[1])
    monkeypatch.setattr(ffmpeg, "convert_to_wav", lambda *a, **k: "")
    (tmp_path / murmel_trial.ACCESS_FLAG).write_text("1")
    assert "failed" in dl.listen("murmel7", tmp_path, tmp_path, "nl")
    assert murmel_trial.has_access()         # v7 refused: v5 stays
    assert "failed" in dl.listen("murmel", tmp_path, tmp_path, "nl")
    assert not murmel_trial.has_access()
    assert asked == [murmel_trial.MODEL_7, murmel_trial.MODEL]
    compile(murmel_trial.RUNNER, "runner", "exec")
