"""v1.0.105: a computer on which a round crashed or failed does no more
rounds of that kind in the same test; with nobody left, the test stops."""
import json
import os as _os

import pytest as _pytest

from modules import work_queue


@_pytest.fixture(autouse=True)
def _one_fault_shuts_out(monkeypatch):
    # v1.0.129: shut out after SHUT_OUT_AFTER faults; these tests are of
    # what a shut-out does, so one fault is enough here
    monkeypatch.setattr(work_queue.Queue, "SHUT_OUT_AFTER", 1)


def _queue(tmp_path):
    return work_queue.Queue(tmp_path / "kt_work").ensure()


def _job(queue, jid, run="r1", **fields):
    data = {"id": jid, "kind": "x", "run": run, "class": "sep:a"}
    data.update(fields)
    (queue.jobs / f"{jid}.json").write_text(json.dumps(data))


def _status(queue, worker, state="waiting"):
    work_queue._write_json(queue.workers / f"{worker}.json",
                           {"worker": worker, "state": state,
                            "host": work_queue.host_of(worker)})


def test_exclusion_is_per_test_computer_and_kind(tmp_path) -> None:
    queue = _queue(tmp_path)
    job = {"id": "j", "run": "r1", "class": "sep:a", "kind": "x"}
    assert not queue.is_excluded("A-cpu", job)
    queue.exclude("r1", "A-cpu", work_queue.job_class(job), "too_long")
    assert queue.is_excluded("A-cpu", job)
    assert queue.is_excluded("A-extra2", job)          # every lane of A
    assert not queue.is_excluded("B-cpu", job)
    assert not queue.is_excluded("A-cpu", dict(job, run="r2"))
    assert not queue.is_excluded("A-cpu", dict(job, **{"class": "sep:b"}))
    queue.clear_excluded("r1")
    assert not queue.is_excluded("A-cpu", job)


def test_a_failed_round_shuts_the_helper_out_for_that_test(
        tmp_path) -> None:
    queue = _queue(tmp_path)
    _job(queue, "j1")
    _job(queue, "j2")
    said = []
    work_queue.work(
        queue, "A-cpu", "cpu", "1.0",
        {"x": lambda *a: {"failed": "model error"}},
        stop=lambda: False, say=lambda key, values: said.append(key),
        idle_s=0, sleep=lambda s: None, once=True)
    assert "helper_excluded" in said
    assert queue.excluded("r1")
    # the second round of the same kind is not taken by it any more ...
    job, _newer = queue.claim("A-cpu", "1.0", lambda j: not
                              queue.is_excluded("A-cpu", j))
    assert job is None
    # ... another computer takes it
    job, _newer = queue.claim("B-cpu", "1.0", lambda j: not
                              queue.is_excluded("B-cpu", j))
    assert job is not None


def test_a_slow_round_does_not_shut_anyone_out(tmp_path) -> None:
    queue = _queue(tmp_path)
    _job(queue, "j")
    work_queue.work(
        queue, "A-cpu", "cpu", "1.0",
        {"x": lambda *a: {"failed": "hung", "release": True,
                          "too_long": True}},
        stop=lambda: False, say=lambda key, values: None,
        idle_s=0, sleep=lambda s: None, once=True)
    assert not queue.excluded("r1")


def test_a_crash_shuts_out_too(tmp_path) -> None:
    queue = _queue(tmp_path)
    _job(queue, "j")
    work_queue.work(
        queue, "A-cpu", "cpu", "1.0",
        {"x": lambda *a: {"failed": "died", "crashed": True}},
        stop=lambda: False, say=lambda key, values: None,
        idle_s=0, sleep=lambda s: None, once=True)
    assert ("a", "sep:a") in queue.excluded("r1")


def test_a_silent_holder_is_not_shut_out(tmp_path) -> None:
    queue = _queue(tmp_path)
    _job(queue, "j")
    job, _newer = queue.claim("A-cpu", "1.0")
    queue.heartbeat(job["id"], "A-cpu", 1, job.get("token", ""))
    seen = {}
    moment = 0.0
    while not queue.requeue_stale(seen, now=moment):
        moment += 30.0
        assert moment < 3 * work_queue.STALE_S
    assert (queue.jobs / "j.json").exists()
    assert not queue.excluded("r1")


def test_nobody_left_for_a_kind_strands_it(tmp_path) -> None:
    queue = _queue(tmp_path)
    _job(queue, "j")
    assert work_queue.stranded(queue, "r1") == []      # nobody shut out
    _status(queue, "A-cpu")
    queue.exclude("r1", "A-cpu", "sep:a")
    assert work_queue.stranded(queue, "r1") == ["sep:a"]
    _status(queue, "B-cpu")                    # a free one: not stranded
    assert work_queue.stranded(queue, "r1") == []
    queue.exclude("r1", "B-cpu", "sep:a")
    assert work_queue.stranded(queue, "r1") == ["sep:a"]


def test_a_helper_that_left_does_not_count_as_free(tmp_path) -> None:
    queue = _queue(tmp_path)
    _job(queue, "j")
    _status(queue, "A-cpu")
    _status(queue, "B-cpu", state="stopped")
    queue.exclude("r1", "A-cpu", "sep:a")
    assert work_queue.stranded(queue, "r1") == ["sep:a"]


def test_the_own_lane_counts_unless_this_computer_does_none(
        tmp_path) -> None:
    queue = _queue(tmp_path)
    _job(queue, "j")
    _status(queue, "A-cpu")
    _status(queue, "Me-program")
    queue.exclude("r1", "A-cpu", "sep:a")
    assert work_queue.stranded(queue, "r1") == []
    assert work_queue.stranded(queue, "r1", own_ok=False) == ["sep:a"]


def test_the_stop_text_exists_in_both_languages() -> None:
    from modules import translations

    for language in ("nl", "en"):
        assert "{kind}" in translations.TRANSLATIONS[language][
            "queue_stopped_no_helper"]


# ---- models one after another on a computer with little memory ----------

def _fake_roformer(monkeypatch, tmp_path, ram_gb):
    from modules import load_watch, separation, stem_blend

    models = tmp_path / "models"
    models.mkdir()
    for name in ("m1", "m2"):
        (models / name).write_text("x")
    monkeypatch.setattr(separation, "roformer_python", lambda: "py")
    monkeypatch.setattr(separation, "roformer_models_dir", lambda: models)
    monkeypatch.setattr(separation, "_windowless", lambda p: p)
    monkeypatch.setattr(load_watch, "memory",
                        lambda: (1000.0, ram_gb * 1024.0))
    commands = []

    def run(command):
        commands.append(list(command))
        out = tmp_path / command[3]
        out = __import__("pathlib").Path(command[3])
        out.mkdir(parents=True, exist_ok=True)
        for stem in ("vocals", "instrumental"):
            (out / f"{stem}.wav").write_bytes(b"w")

    monkeypatch.setattr(separation, "_run_separation", run)
    joined = []
    monkeypatch.setattr(
        stem_blend, "blend_files",
        lambda sets, out, algorithm="avg_wave", weights=None:
        joined.append((len(sets), algorithm)) or
        {"vocals": out / "vocals.wav", "instrumental": out / "i.wav"})
    return commands, joined


def test_an_ensemble_runs_model_by_model_with_little_memory(
        tmp_path, monkeypatch) -> None:
    from modules import separation

    commands, joined = _fake_roformer(monkeypatch, tmp_path, 8)
    separation.separate_roformer(tmp_path / "a.wav", tmp_path / "w",
                                 "m1+m2", "uvr_max_spec")
    assert [c[-1] for c in commands] == ["m1", "m2"]       # one each
    assert joined == [(2, "max_spec")]


def test_an_ensemble_stays_in_one_process_with_plenty_of_memory(
        tmp_path, monkeypatch) -> None:
    from modules import separation

    commands, joined = _fake_roformer(monkeypatch, tmp_path, 32)
    separation.separate_roformer(tmp_path / "a.wav", tmp_path / "w",
                                 "m1+m2", "avg_wave")
    assert len(commands) == 1 and commands[0][-3:] == [
        "m1", "m2", "--algorithm"] or "m1" in commands[0]
    assert joined == []


# ---- a helper that stopped for an update and did not come back ----------

def test_a_helper_stopped_for_an_update_is_listed_after_five_minutes(
        tmp_path) -> None:
    import time

    queue = _queue(tmp_path)
    now = time.time()
    for worker, why, ago in (("Bar-cpu", "update", 1500),
                             ("New-cpu", "update", 60),
                             ("Idle-cpu", "idle", 1500),
                             ("Back-cpu", "update", 1500)):
        work_queue._write_json(
            queue.workers / f"{worker}.json",
            {"worker": worker, "state": "stopped", "why": why,
             "stopped_at": now - ago})
    work_queue._write_json(queue.workers / "Back-extra1.json",
                           {"worker": "Back-extra1", "state": "waiting"})
    found = queue.stopped_after_update()
    assert [item["worker"] for item in found] == ["Bar-cpu"]
    assert found[0]["minutes"] in (24, 25)       # v1.0.156
    assert queue.stopped_after_update(min_s=7200) == []


def test_a_cut_off_installation_no_longer_holds_the_helper(
        tmp_path) -> None:
    import os
    import time

    from tools import helper

    lock = tmp_path / "installing.lock"
    lock.write_text("now")
    assert helper._installing(tmp_path)                 # just begun
    old = time.time() - 3600
    os.utime(lock, (old, old))
    assert not helper._installing(tmp_path)             # quiet for an hour
    (tmp_path / "logs").mkdir()
    log = tmp_path / "logs" / "install_helper.log"
    log.write_text("pip is still going")
    assert helper._installing(tmp_path)                 # the log moved
    os.utime(lock, (time.time() - 4 * 3600,) * 2)
    assert not helper._installing(tmp_path)             # over three hours


def test_the_installer_skips_an_update_for_lack_of_room() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent / "helper"
    text = (root / "install_helper.bat").read_bytes().decode("cp1252")
    assert b"\r\n" in (root / "install_helper.bat").read_bytes()
    assert 'set "MIN_FREE_GB=1"' in text and "goto :skip_update" in text
    assert text.index("goto :skip_update") < text.index(":skip_update\r")
    start = (root / "helper_start.bat").read_bytes().decode("cp1252")
    assert "AddMinutes(-20)" in start and "AddMinutes(-20)" in text


# ---- the helper's block: the progress of the round, not the processor ---

def test_the_helper_block_shows_progress_and_time_left() -> None:
    from modules import helper_window

    now = 1000.0
    running = {"state": "working", "since": now - 600, "left_s": 1800.0,
               "until": now + 1800}
    text = helper_window.lane_chip_text("cpu", running, now=now)
    assert text.startswith("25%") and "30 min" in text
    assert "cpu" not in text                  # the lane is the tooltip


def test_a_round_past_its_estimate_says_how_far() -> None:
    from modules import helper_window

    now = 10000.0
    late = {"state": "working", "since": now - 9000, "left_s": 0.0,
            "until": now - 7200}
    text = helper_window.lane_chip_text("cpu", late, now=now)
    assert text.startswith("99%") and "(+" in text
    # never more than 99 % while it runs
    assert not helper_window.lane_chip_text(
        "cpu", {"state": "working", "since": now - 5000, "left_s": 1.0},
        now=now).startswith("100")


def test_without_an_estimate_only_the_time_busy() -> None:
    from modules import helper_window

    text = helper_window.lane_chip_text(
        "cpu", {"state": "working", "since": 100.0}, now=700.0)
    assert "%" not in text and "10 min" in text
    assert helper_window.lane_chip_text("cpu", {"state": "waiting"}) == ""


# ---- an installation planned: after tests, from a moment, when idle -----

def _order(**when):
    return {"zip": "x.zip", "version": "1.0.105", "when": when}


def test_the_conditions_are_read() -> None:
    from modules import self_update

    assert self_update.when_of({"zip": "z"}) == {}
    found = self_update.when_of({"when": {
        "after_tests": "1.5.21, 1.5.23", "from": "2026-11-04 06:00",
        "when_idle": True}})
    assert found["after_tests"] == ["1.5.21", "1.5.23"]
    assert found["when_idle"] and found["from"] > 0
    assert self_update.when_of(_order(after_tests=["C.8"])) == {
        "after_tests": ["C.8"]}


def test_a_planned_installation_waits_for_every_condition() -> None:
    import time

    from modules import self_update

    order = _order(after_tests=["1.5.21", "1.5.23"],
                   **{"from": time.time() + 3600, "when_idle": True})
    left = self_update.waiting_on(order, ["1.5.21", "K.1"], True)
    assert "1.5.21" in left and "1.5.23" not in left and len(left) == 3
    done = _order(after_tests=["1.5.21"])
    assert self_update.waiting_on(done, ["K.1"]) == []     # K.1 is no matter
    assert self_update.waiting_on(done, []) == []
    past = _order(**{"from": time.time() - 60})
    assert self_update.waiting_on(past, ["K.1"]) == []


def _waiter(tmp_path, **when):
    from modules import self_update

    zip_path = tmp_path / "KaraokeTool_v1.0.105.zip"
    zip_path.write_bytes(b"zip")
    commands = tmp_path / "commands"
    self_update.request(commands, zip_path, "1.0.105", when=when or None)
    return self_update.Waiter(commands, "1.0.104"), commands


def test_a_planned_installation_lets_the_program_work_on(tmp_path) -> None:
    from modules import work_queue

    waiter, commands = _waiter(tmp_path, after_tests=["1.5.21"])
    assert waiter.look(True, ["1.5.21", "K.1"]) == "planned"
    assert waiter.planned_for == ["1.5.21"]
    assert work_queue.INSTALL_WAITING is False      # own rounds go on
    assert waiter.look(False, ["K.1"]) == "go"      # 1.5.21 is done
    assert work_queue.INSTALL_WAITING is True       # now no new own rounds
    work_queue.INSTALL_WAITING = False


def test_an_installation_without_conditions_goes_as_before(tmp_path) -> None:
    from modules import work_queue

    waiter, _commands = _waiter(tmp_path)
    assert waiter.look(True, ["1.5.21"]) == "waiting"
    assert work_queue.INSTALL_WAITING is True
    assert waiter.look(False, ["1.5.21"]) == "go"
    work_queue.INSTALL_WAITING = False


def test_a_planned_installation_can_be_cancelled(tmp_path) -> None:
    from modules import self_update, work_queue

    waiter, commands = _waiter(tmp_path, when_idle=True)
    assert waiter.look(False, ["K.1"]) == "planned"
    assert self_update.cancel(commands) is True
    assert waiter.look(False, ["K.1"]) == ""
    assert work_queue.INSTALL_WAITING is False
    assert self_update.cancel(commands) is False


def test_the_planning_window_builds_the_conditions() -> None:
    import time

    from modules.update_plan_dialog import build_when

    assert build_when([]) == {}
    moment = time.mktime((2026, 11, 4, 6, 0, 0, 0, 0, -1))
    assert build_when(["1.5.21"], moment, True) == {
        "after_tests": ["1.5.21"], "from": "2026-11-04 06:00",
        "when_idle": True}


def test_the_tests_on_record_are_listed(tmp_path) -> None:
    from modules import test_panel

    assert test_panel.running_codes(tmp_path) == []
    test_panel.remember_running(tmp_path, ["1.5.21", "K.1"], "all")
    assert test_panel.running_codes(tmp_path) == ["1.5.21", "K.1"]


# ---- an update must not disturb a test that runs (kept watch on) --------

def test_a_run_goes_on_through_an_update_and_helpers_on_either_version(
        tmp_path) -> None:
    from modules import run_code, work_queue

    root = tmp_path / "program"
    (root / "modules").mkdir(parents=True)
    (root / "modules" / "__init__.py").write_text('__version__ = "1.0.103"')
    queue = tmp_path / "q"
    name = run_code.publish_code(queue, root)
    run_code.start_run(queue, "1.5.21", "1.0.103", name)
    # the program is updated to 1.0.105 and starts again: same run, same
    # version label - the rounds already out stay valid
    assert run_code.run_version(queue, "1.5.21", "1.0.105") == "1.0.103"
    round_of_the_run = {"version": "1.0.103"}
    assert not work_queue.too_new(round_of_the_run, "1.0.103")  # old helper
    assert not work_queue.too_new(round_of_the_run, "1.0.105")  # updated one
    # a test begun after the update waits for helpers that have not updated
    # v1.0.155: the round asks for the helper it needs
    assert work_queue.too_new({"helper": "1.0.157"}, "1.0.156")


def test_the_planning_window_opens_and_gives_its_choice() -> None:
    from PySide6.QtWidgets import QApplication

    from modules.update_plan_dialog import UpdatePlanDialog

    QApplication.instance() or QApplication([])
    dialog = UpdatePlanDialog(None, "1.0.105", "1.0.104",
                              ["1.5.21", "K.1"], planned=True)
    assert dialog.when() == {}
    dialog._tests[0].setChecked(True)
    dialog._idle_box.setChecked(True)
    assert dialog.when() == {"after_tests": ["1.5.21"], "when_idle": True}
    dialog._plan()
    assert dialog.result_kind == "plan"


# ---- the hourly look at new discs and videos is not on the window -------

def test_the_look_at_new_discs_is_split_in_folder_work_and_a_decision(
        monkeypatch) -> None:
    from modules import cdg_watch, karafun_check

    cdg_watch._TRIED.clear()
    wanted, count = cdg_watch.decide({"discs": ["a.cdg"],
                                      "videos": ["v.mp4", "w.mp4"]})
    assert wanted == [cdg_watch.CODE, karafun_check.CODE] and count == 3
    # the same again: not asked again and again
    assert cdg_watch.decide({"discs": ["a.cdg"], "videos": ["v.mp4"]}) == (
        [], 0)
    assert cdg_watch.decide({}) == ([], 0)
    cdg_watch._TRIED.clear()


def test_the_hourly_timer_reads_the_folders_in_a_thread() -> None:
    import inspect

    from modules import cdg_watch

    source = inspect.getsource(cdg_watch.start)
    assert "threading.Thread(target=work" in source
    assert "scan(" in source and "look(window)" not in source
    assert "rglob" not in inspect.getsource(cdg_watch.act)


def test_new_files_are_looked_for_at_the_start_and_on_a_flag_only() -> None:
    import inspect

    from modules import cdg_watch

    assert cdg_watch.FLAG == "new_files.flag"
    assert not hasattr(cdg_watch, "EVERY_MS")             # no hourly look
    assert not hasattr(cdg_watch, "enabled")               # no setting
    assert not hasattr(cdg_watch, "look")
    source = inspect.getsource(cdg_watch.start)
    assert "FIRST_MS" in source and "flag.unlink()" in source
    assert "EVERY_MS" not in source


# --- v1.0.105: at home the rounds for web helpers go on the storage directly


_private = _pytest.mark.skipif(
    _os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
    reason="private part left out")
_MAIN_KEY = "main-key-for-direct-tests"


def _relay():
    from private import relay
    return relay


@_pytest.fixture(scope="module")
def _site(tmp_path_factory):
    import hashlib
    import shutil
    import socket
    import subprocess
    import time
    from pathlib import Path

    if _os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"):
        _pytest.skip("private part left out")
    if shutil.which("php") is None:
        _pytest.skip("no PHP here")
    root = Path(__file__).resolve().parents[1]
    base = tmp_path_factory.mktemp("direct")
    docroot, data = base / "www", base / "data"
    docroot.mkdir()
    data.mkdir()
    shutil.copy(root / "private" / "relay" / "web_relay" / "index.php",
                docroot)
    (docroot / "config.php").write_text(
        "<?php\nconst KT_DATA = " + json.dumps(str(data)) + ";\n"
        "const KT_MAIN_KEY_SHA256 = '"
        + hashlib.sha256(_MAIN_KEY.encode()).hexdigest() + "';\n")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    process = subprocess.Popen(["php", "-S", f"127.0.0.1:{port}", "-t",
                                str(docroot)], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield {"url": f"http://127.0.0.1:{port}/", "data": data}
    process.terminate()
    process.wait(5)


@_pytest.fixture
def _clean(_site):
    import shutil

    for child in _site["data"].iterdir():
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    return _site


def _home_queue(tmp_path):
    queue = work_queue.Queue(tmp_path / "laptop" / "helper" / "kt_work")
    queue.ensure()
    song = queue.root.parent / "kt_data" / "jamendo" / "song1"
    song.mkdir(parents=True)
    (song / "original.mp3").write_bytes(b"audio" * 50)
    code = queue.root / "code" / "c1"
    code.mkdir(parents=True)
    (code / "mod.py").write_text("x = 1\n")
    work_queue._write_json(queue.jobs / "r1.json", {
        "id": "r1", "kind": "jamendo_round", "class": "jam:baseline",
        "version": "1.0.105", "code": "c1", "label": "Song 1",
        "payload": {"folder": "../kt_data/jamendo/song1"}})
    return queue


class _CountingClient:
    """The real client, counting what it puts on the web site."""

    def __init__(self, client):
        self._client = client
        self.puts = []

    def __getattr__(self, name):
        return getattr(self._client, name)

    def put_bytes(self, path, data, mtime=None):
        self.puts.append(path)
        return self._client.put_bytes(path, data, mtime)

    def put_file(self, path, source):
        self.puts.append(path)
        return self._client.put_file(path, source)


def _home_publisher(site, queue, tmp_path, storage, at_home=lambda: True):
    relay = _relay()
    program = tmp_path / "program"
    (program / "modules").mkdir(parents=True, exist_ok=True)
    (program / "modules" / "__init__.py").write_text(
        '__version__ = "1.0.105"\n')
    client = _CountingClient(relay.Client(site["url"], _MAIN_KEY, timeout=10))
    publisher = relay.Publisher(queue, client, program, "1.0.105",
                                storage=storage, at_home=at_home)
    # v1.0.114: without a web helper the relay rests; here one is there
    publisher.live = lambda statuses: [{"worker": "Web-cpu"}]
    return publisher, client


@_private
def test_the_storage_folder_comes_from_the_server_settings() -> None:
    relay = _relay()
    raw = {"server": {"data": "/mnt/kt_nas/kt_relay", "mount": "/mnt/kt_nas",
                      "nas": "//10.0.0.242/g"}}
    folder = relay.storage_folder(raw)
    assert str(folder).replace("\\", "/") == "//10.0.0.242/g/kt_relay"
    assert relay.storage_folder({"server": {"data": "/srv/kt",
                                            "mount": "/mnt/kt_nas",
                                            "nas": "//nas/g"}}) is None
    assert relay.storage_folder({"server": {"nas": ""}}) is None
    assert relay.storage_folder(None) is None


@_private
def test_at_home_the_rounds_go_on_the_storage_and_helpers_get_them(
        _clean, tmp_path) -> None:
    relay = _relay()
    queue = _home_queue(tmp_path)
    publisher, client = _home_publisher(
        _clean, queue, tmp_path, relay.Storage(_clean["data"]))
    counts = publisher.once()
    assert counts["sent"] == 1 and counts["direct"] == 1
    assert client.puts == []                       # nothing through the site
    data = _clean["data"]
    assert (data / "kt_work" / "jobs" / "r1.json").exists()
    assert (data / "kt_data/jamendo/song1/original.mp3").read_bytes() == \
        b"audio" * 50
    assert (data / "kt_work/code/c1/mod.py").read_text() == "x = 1\n"
    assert (data / relay.VERSION).read_text() == "1.0.105"
    assert not list(data.rglob("*.tmp"))
    # the web site shows it as if it came through it
    site = relay.Client(_clean["url"], _MAIN_KEY, timeout=10)
    job = json.loads(site.get("kt_work/jobs/r1.json"))
    assert job["relay_files"] == ["kt_data/jamendo/song1"]
    assert site.get("kt_data/jamendo/song1/original.mp3") == b"audio" * 50
    # a second look sends nothing again
    assert publisher.once()["sent"] == 0


@_private
def test_not_at_home_the_rounds_go_through_the_web_site(_clean,
                                                        tmp_path) -> None:
    relay = _relay()
    queue = _home_queue(tmp_path)
    publisher, client = _home_publisher(
        _clean, queue, tmp_path, relay.Storage(_clean["data"]),
        at_home=lambda: False)
    counts = publisher.once()
    assert counts["sent"] == 1 and counts["direct"] == 0
    assert "kt_work/jobs/r1.json" in client.puts


@_private
def test_at_home_without_the_storage_the_rounds_wait_and_go_later(
        _clean, tmp_path, caplog) -> None:
    import logging

    relay = _relay()
    queue = _home_queue(tmp_path)
    away = tmp_path / "nas_gone"
    storage = relay.Storage(away)
    publisher, client = _home_publisher(_clean, queue, tmp_path, storage)
    with caplog.at_level(logging.WARNING):
        counts = publisher.once()
    assert counts["sent"] == 0
    assert client.puts == []                       # not through the site
    assert (queue.jobs / "r1.json").exists()       # kept here
    assert str(away) in caplog.text
    # the storage back: the next look sends it, directly
    away.mkdir()
    counts = publisher.once()
    assert counts["direct"] == 1
    assert (away / "kt_work" / "jobs" / "r1.json").exists()
    # v1.0.178: only the program for helpers, once, when the site does
    # not see it on the storage (this site never does)
    assert [p for p in client.puts if not p.startswith("releases/")] == []


@_private
def test_the_record_of_a_round_is_written_last(tmp_path) -> None:
    import inspect

    relay = _relay()
    source = inspect.getsource(relay.Publisher.send)
    assert source.index("upload_tree") < source.index("out.put_bytes")
    storage = relay.Storage(tmp_path)
    for bad in ("../x", "kt_work/../../x", ""):
        with _pytest.raises(relay.RelayError):
            storage.put_bytes(bad, b"x")


@_private
def test_the_program_gives_the_publisher_its_storage() -> None:
    import inspect

    relay = _relay()
    source = inspect.getsource(relay.start_publisher)
    assert "storage_folder(config)" in source
    assert "not away(config)" in source


# --- v1.0.105: a test stopped between rounds goes on without doing again
# what it already had (the owner: an update must not wait for the tests)

def _rounds(names):
    return [{"id": work_queue.job_id(name), "kind": "k", "class": "c:x",
             "needs": [], "label": name, "payload": {"n": name}}
            for name in names]


def _go(queue, jobs, version, stop_after=None, feed=None, monkeypatch=None,
        done=None, files_for=()):
    from modules import run_code

    answers = []

    def handler(job, q, stop):
        if job["payload"]["n"] in files_for:
            out = q.out_dir(job["id"])
            out.mkdir(parents=True, exist_ok=True)
            (out / "made.bin").write_bytes(b"x")
        return {"ok": job["payload"]["n"]}

    if monkeypatch is not None:
        def fake_round(job, queue_root, stop, local_root, *a, **k):
            done.append(job["payload"]["n"])
            return handler(job, queue, stop)

        monkeypatch.setattr(run_code, "run_round", fake_round)
    counts = work_queue.run_jobs(
        queue, jobs, version, {"k": handler}, answers.append,
        (lambda: stop_after is not None and len(answers) >= stop_after),
        poll_s=1, sleep=lambda s: None, test="1.5.21", feed=feed,
        feed_kinds=["k"] if feed else ())
    return counts, answers


def test_a_run_carried_on_takes_over_the_answers_it_had(tmp_path,
                                                        monkeypatch) -> None:
    queue = work_queue.Queue(tmp_path / "helper" / "kt_work").ensure()
    jobs = _rounds(["a", "b", "c"])
    _counts, first = _go(queue, jobs, "1.0.103", stop_after=1)
    had = {answer["job"]["payload"]["n"] for answer in first}
    assert 1 <= len(had) < 3
    done = []
    counts, answers = _go(queue, jobs, "1.0.105", monkeypatch=monkeypatch,
                          done=done)
    assert {a["job"]["payload"]["n"] for a in answers} == {"a", "b", "c"}
    assert not had & set(done), "an answer it had was done again"
    replayed = [a for a in answers if a.get("replayed")]
    assert {a["job"]["payload"]["n"] for a in replayed} == had
    assert all(a["result"]["ok"] == a["job"]["payload"]["n"]
               for a in answers)
    assert counts["answered"] == 3


def test_fed_rounds_are_taken_over_too(tmp_path, monkeypatch) -> None:
    queue = work_queue.Queue(tmp_path / "helper" / "kt_work").ensure()

    def feeder():
        batches = [_rounds(["a", "b"]), _rounds(["c"])]

        def feed():
            return batches.pop(0) if batches else None
        return feed

    _go(queue, [], "1.0.103", stop_after=1, feed=feeder())
    done = []
    _counts, answers = _go(queue, [], "1.0.105", feed=feeder(),
                           monkeypatch=monkeypatch, done=done)
    names = [a["job"]["payload"]["n"] for a in answers]
    assert sorted(names) == ["a", "b", "c"]
    assert len(done) < 3


def test_an_answer_with_files_is_done_again(tmp_path) -> None:
    path = tmp_path / "run_1.jsonl"
    queue = work_queue.Queue(tmp_path / "kt_work").ensure()
    for jid, files in (("x", True), ("y", False)):
        work_queue.keep_for_analysis(path, {
            "job": {"id": jid, "kind": "sep"}, "result": {"ok": 1},
            "worker": "A-cpu"}, files=files)
    work_queue.keep_for_analysis(path, {"job": {"id": "z", "kind": "sep"},
                                        "result": {"cancelled": True}},
                                 files=False)
    # before v1.0.105 there was no mark: only kinds without files count
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"id": "old", "kind": "video_read",
                                 "result": {"read": {}}}) + "\n")
        handle.write(json.dumps({"id": "old2", "kind": "sep",
                                 "result": {"ok": 1}}) + "\n")
    kept = work_queue.kept_answers(path)
    assert set(kept) == {"y", "old"}
    assert work_queue._has_files(queue.root / "nothing") is False


def test_the_mark_of_files_is_written_with_every_answer() -> None:
    import inspect

    source = inspect.getsource(work_queue._run_jobs)
    assert "files=_has_files(queue.out_dir(" in source
    # v1.0.197: from their place in the file
    assert "replay = KeptAnswers(kept_at if resumed else None)" in source
