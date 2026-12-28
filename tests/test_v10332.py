"""v1.0.332: a computer never runs full, no extra lanes beside the
language model, no model without room on the disk, the model in the name
of its round."""
from __future__ import annotations

import json
import time

import pytest


def test_the_version() -> None:
    from modules import HELPER_VERSION, __version__

    assert __version__ and HELPER_VERSION


@pytest.fixture
def room(tmp_path, monkeypatch):
    from modules import round_room

    monkeypatch.setattr(round_room, "folder", lambda: tmp_path / "now")
    monkeypatch.setattr(round_room, "_MINE", {"path": None})
    return round_room


def _other(room, name: str = "x", **more) -> None:
    room._write(room.folder() / f"lane_{name}.json", dict(
        {"need": 7000, "held": 7000, "began": 10.0, "at": time.time()},
        **more))


MIXED = {"label": "#521 E.25 a (mixednl)", "class": "e25:mixednl",
         "needs": ["ram16"]}
PEAKS = {"e25:mixednl": 11242}


def test_pav_with_the_model_takes_no_big_listener(room) -> None:
    _other(room, held=0)                    # 9B, still loading
    assert not room.fits(MIXED, PEAKS, lambda: 11000)
    assert room.fits({"class": "cdg:read"}, {"cdg:read": 200},
                     lambda: 11000)
    assert room.fits({"for": "Pav", "kind": "storage_task",
                      "class": "storage:settle_scan"}, {}, lambda: 100)


def test_two_lanes_do_not_take_the_same_room(room) -> None:
    job = {"class": "a", "label": "a"}
    assert room.enter(job, {"a": 5000}, lambda: 9000)
    room._MINE["path"].rename(room.folder() / "lane_other.json")
    room._MINE["path"] = None
    assert not room.enter(job, {"a": 5000}, lambda: 9000)
    assert not list(room.folder().glob("lock"))


def test_what_the_model_needs(room) -> None:
    assert room.need_mb({"label": "#1 C.16 LLM 35B"}, {}) == \
        room.BIG_MODEL_MB
    assert room.need_mb({"label": "#1 C.16 LLM 9B"}, {}) == room.MODEL_MB
    assert room.need_mb({"needs": ["ram8"], "class": "q"}, {}) == \
        room.SONG_MB


def _watch(room, job, frees):
    now = [0.0]
    watch = room.Watch(job, free=lambda: frees[0], clock=lambda: now[0])

    def step(seconds: float) -> bool:
        now[0] += seconds
        return watch.look(lambda: 9000)

    return step


def test_a_full_computer_lets_the_newest_round_go(room) -> None:
    assert room.enter(MIXED, PEAKS, lambda: 12000)
    frees = [5000]
    step = _watch(room, MIXED, frees)
    assert not step(5)
    frees[0] = 500
    assert not step(5) and not step(10) and step(11)
    frees[0] = 5000
    assert not step(5)
    frees[0] = 100
    assert not step(5) and step(5)              # nearly nothing: at once
    _other(room, began=time.time() + 60)        # a newer one goes first
    assert not step(5)
    _other(room, began=time.time() + 60, model=True)
    assert step(5)


def test_the_model_itself_is_never_stopped(room) -> None:
    job = {"label": "#356 C.16 LLM 35B", "class": "storage:script"}
    assert room.enter(job, {}, lambda: 11000)
    step = _watch(room, job, [50])
    assert not any(step(10) for _ in range(10))


def test_a_kind_without_room_is_left_alone_and_told(room, tmp_path) -> None:
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    room.leave("e25:buzz", "full", queue, "Probook")
    assert not room.fits({"class": "e25:buzz"}, {}, lambda: 30000)
    assert room.tell(queue.root) == [("Probook", "e25:buzz", "full")]
    assert room.tell(queue.root) == []


def test_a_round_that_fills_the_memory_goes_back(tmp_path, monkeypatch,
                                                  room) -> None:
    from modules import run_code

    monkeypatch.setattr(room.Watch, "look", lambda self, held: True)
    code = tmp_path / "app"
    (code / "tools").mkdir(parents=True)
    (code / "tools" / run_code.RUNNER).write_text(
        "import time\ntime.sleep(60)\n")
    began = time.monotonic()
    answer = run_code.run_round({"id": "a", "label": "x"}, tmp_path,
                                lambda: False, tmp_path / "local", code)
    assert answer["no_room"] and answer["release"]
    assert time.monotonic() - began < 40


def _queue(tmp_path, jobs):
    from modules import work_queue

    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    for job in jobs:
        (queue.jobs / f"{job['id']}.json").write_text(json.dumps(job))
    return queue


def test_a_kept_computer_opens_lanes_for_the_storage_alone(tmp_path
                                                            ) -> None:
    jobs = [{"id": "l1", "kind": "x", "class": "lyrics"},
            {"id": "s1", "kind": "storage_task", "for": "Pav",
             "class": "storage:settle_scan"}]
    queue = _queue(tmp_path, jobs)
    queue.reserve("Pav", "C.16", 1)
    job, _ = queue.claim("Pav-extra1", "1")
    assert job["id"] == "s1"
    assert queue.claim("Pav-extra1", "1")[0] is None
    assert queue.claim("Pav-mixed", "1")[0] is None
    assert queue.claim("Dell-extra1", "1")[0]["id"] == "l1"


def test_the_claim_asks_for_room(tmp_path) -> None:
    queue = _queue(tmp_path, [{"id": "a", "kind": "x", "class": "big"},
                              {"id": "b", "kind": "x", "class": "small"}])
    queue.room = lambda job: job["class"] == "small"
    assert queue.claim("A-cpu", "1")[0]["id"] == "b"
    assert queue.claim("A-cpu", "1")[0] is None


def test_a_model_that_does_not_fit_is_refused(tmp_path, monkeypatch) -> None:
    from modules import disk

    monkeypatch.setenv("HF_HUB_CACHE", str(tmp_path))
    monkeypatch.setattr(disk, "free_gb", lambda path: 12.0)
    disk.check_model("org/little", 1.5)
    with pytest.raises(disk.NotEnoughRoom):
        disk.check_model("org/big", 6.5)
    (tmp_path / "models--org--big" / "snapshots" / "a").mkdir(parents=True)
    (tmp_path / "models--org--big" / "snapshots" / "a" / "m").touch()
    disk.check_model("org/big", 6.5)                    # it is here


def test_the_download_of_the_language_model_looks_first(tmp_path,
                                                         monkeypatch) -> None:
    import io

    import llm_host

    from modules import disk

    class Answer(io.BytesIO):
        headers = {"Content-Length": str(21 * 1024 ** 3)}

    monkeypatch.setattr(llm_host.urllib.request, "urlopen",
                        lambda *a, **k: Answer(b"x"))
    monkeypatch.setattr(disk, "free_gb", lambda path: 25.0)
    with pytest.raises(disk.NotEnoughRoom):
        llm_host.fetch("https://x/m.gguf", tmp_path / "m.part")
    assert not (tmp_path / "m.part").exists()
    monkeypatch.setattr(disk, "free_gb", lambda path: 60.0)
    llm_host.fetch("https://x/m.gguf", tmp_path / "m.part")
    assert (tmp_path / "m.part").read_bytes() == b"x"


def test_the_round_says_its_model(tmp_path) -> None:
    from modules import llm_trial, work_queue

    assert llm_trial.model_name({"model": "q35-35b"}) == "35B"
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    for label, there in (("#3 C.16 LLM 9B", True), ("#3 C.16 LLM", True),
                         ("#3 C.16C C.16 LLM-CPU", False)):
        (queue.jobs / "a.json").write_text(json.dumps(
            {"id": "a", "label": label}))
        assert bool(llm_trial.open_job(queue, "C.16")) is there
