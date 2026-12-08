"""v1.0.63: B798 - the work queue over the internet (private part): the
relay on the web site (PHP, run here with PHP's own server), the
program's publisher, the helper's queue through the relay, the helper
installed from the web site."""
from __future__ import annotations

import hashlib
import inspect
import json
import os
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pytest

from modules import work_queue

pytestmark = pytest.mark.skipif(
    os.environ.get("KT_NO_PRIVATE") in ("1", "true", "yes"),
    reason="private part left out")

ROOT = Path(__file__).resolve().parents[1]
MAIN_KEY = "main-key-for-tests"


def _relay():
    from parts import relay
    return relay


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    if shutil.which("php") is None:
        pytest.skip("no PHP here")
    base = tmp_path_factory.mktemp("relay")
    docroot = base / "www"
    data = base / "data"
    docroot.mkdir()
    data.mkdir()
    shutil.copy(ROOT / "parts" / "relay" / "web_relay" / "index.php", docroot)
    (docroot / "config.php").write_text(
        "<?php\nconst KT_DATA = " + json.dumps(str(data)) + ";\n"
        "const KT_MAIN_KEY_SHA256 = '"
        + hashlib.sha256(MAIN_KEY.encode()).hexdigest() + "';\n")
    port = _free_port()
    process = subprocess.Popen(["php", "-S", f"127.0.0.1:{port}", "-t",
                                str(docroot)], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}/"
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield {"url": url, "data": data}
    process.terminate()
    process.wait(5)


@pytest.fixture
def fresh(server):
    for child in server["data"].iterdir():
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    return server


def _client(server, key=MAIN_KEY):
    return _relay().Client(server["url"], key, timeout=10)


def _status(url, headers=None, data=None):
    request = urllib.request.Request(url, data=data, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=10) as reply:
            return reply.status, reply.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


# ---- the door ------------------------------------------------------------------

def test_without_a_key_everything_is_not_found(fresh) -> None:
    # v1.0.223 (the owner): the page itself, without any code, shows the
    # songs in numbers - nothing of the queue
    status, body = _status(fresh["url"] + "index.php")
    assert status == 200 and b"kt_work" not in body
    assert _status(fresh["url"] + "index.php?k=wrong")[0] == 404
    assert _status(fresh["url"] + "index.php?a=ping")[0] == 404
    assert _status(fresh["url"] + "index.php?a=ping",
                   {"X-KT-Key": "wrong"})[0] == 404
    assert _client(fresh).ping()["role"] == "main"


def test_files_go_in_pieces_and_come_back(fresh, monkeypatch) -> None:
    relay = _relay()
    monkeypatch.setattr(relay, "CHUNK", 1000)
    client = _client(fresh)
    data = os.urandom(3500)
    client.put_bytes("kt_data/song/a.bin", data, mtime=1_700_000_000)
    assert client.get("kt_data/song/a.bin") == data
    tree = client.tree("kt_data")
    assert tree == [{"path": "kt_data/song/a.bin", "size": 3500,
                     "mtime": 1_700_000_000}]
    assert [e["name"] for e in client.list("kt_data/song")] == ["a.bin"]
    client.delete("kt_data/song")
    assert client.tree("kt_data") == []


def test_paths_outside_the_queue_are_refused(fresh) -> None:
    relay = _relay()
    client = _client(fresh)
    for bad in ("../etc/passwd", "config.php", "keys.json", "kt_work/../x"):
        with pytest.raises(relay.RelayError):
            client.get(bad)


# ---- keys and the page ----------------------------------------------------------------

def _new_helper(server, name="Remote1") -> tuple[str, str]:
    status, body = _status(
        server["url"] + "index.php", {"X-KT-Key": MAIN_KEY},
        urllib.parse.urlencode({"do": "new_helper", "name": name}).encode())
    assert status == 200
    text = body.decode()
    key = text.split('set "KT_KEY=')[1].split('"')[0]
    return key, text


def test_the_page_makes_a_helper_with_its_installer(fresh) -> None:
    key, text = _new_helper(fresh)
    assert "\r\n" in text and "install_helper.bat" in text
    assert '"always": true' in text and fresh["url"] in text
    assert "a=fetch_script" in text      # v1.0.65: fetched in pieces
    helper = _client(fresh, key)
    assert helper.ping()["role"] == "helper"
    relay = _relay()
    # a helper may write its answers and status, not the queue itself
    helper.put_bytes("kt_work/out/x/file.txt", b"1")
    helper.put_bytes("kt_work/workers/Remote1-cpu.json", b"{}")
    with pytest.raises(relay.RelayError):
        helper.put_bytes("kt_work/jobs/x.json", b"{}")
    with pytest.raises(relay.RelayError):
        helper.delete("kt_work/out/x")


def test_a_revoked_key_opens_nothing(fresh) -> None:
    key, _text = _new_helper(fresh, "Gone")
    digest = hashlib.sha256(key.encode()).hexdigest()
    _status(fresh["url"] + "index.php", {"X-KT-Key": MAIN_KEY},
            urllib.parse.urlencode({"do": "revoke", "hash": digest}).encode())
    assert _status(fresh["url"] + "index.php?a=ping",
                   {"X-KT-Key": key})[0] == 404


def test_the_page_shows_and_asks_a_start(fresh) -> None:
    status, body = _status(fresh["url"] + "index.php", {"X-KT-Key": MAIN_KEY})
    assert status == 200 and b"KaraokeTool" in body
    _status(fresh["url"] + "index.php", {"X-KT-Key": MAIN_KEY},
            urllib.parse.urlencode({"do": "start", "codes": "1.5.16, 1.5.22",
                                    "local": "1"}).encode())
    asked = json.loads((fresh["data"] / "kt_work" / "commands" /
                        "start.json").read_text())
    assert asked["tests"] == ["1.5.16", "1.5.22"] and asked["local"] is True
    assert asked["remeasure"] is False


# ---- the queue on the relay -------------------------------------------------------------

def _job(client, jid="j1", **fields):
    job = {"id": jid, "kind": "x", "version": "1.0.63", "label": jid}
    job.update(fields)
    client.put_bytes(f"kt_work/jobs/{jid}.json", json.dumps(job).encode())


def test_one_of_two_takes_wins(fresh) -> None:
    client = _client(fresh)
    _job(client)
    first = client.take("j1", "A-cpu", "ta")
    second = client.take("j1", "B-cpu", "tb")
    assert first["taken"] and first["job"]["tries"] == 1
    assert not second["taken"]
    assert client.beat("j1", "A-cpu", 1, "ta") == {"lost": False,
                                                   "answered": False}
    assert client.beat("j1", "B-cpu", 1, "tb")["lost"]
    assert client.claims()["j1"]["worker"] == "A-cpu"


def test_release_and_finish(fresh) -> None:
    client = _client(fresh)
    _job(client)
    client.take("j1", "A-cpu", "ta")
    assert client.release("j1", "ta", count_try=False)["released"]
    again = client.take("j1", "B-cpu", "tb")
    assert again["taken"] and again["job"]["tries"] == 1
    client.finish("j1", "tb", {"job": {"id": "j1"}, "result": {"x": 1},
                               "worker": "B-cpu", "device": "cpu"})
    assert client.claims() == {}
    done = json.loads(client.get("kt_work/done/j1.json"))
    assert done["result"] == {"x": 1}


def test_a_round_done_elsewhere_stops_its_helper(fresh) -> None:
    client = _client(fresh)
    _job(client)
    client.take("j1", "A-cpu", "ta")
    client.mark("j1")
    assert client.beat("j1", "A-cpu", 2, "ta")["answered"]
    assert client.finish("j1", "ta", {"job": {}, "result": {}})["kept"] is False


def test_a_silent_claim_goes_back(fresh) -> None:
    client = _client(fresh)
    _job(client)
    client.take("j1", "A-cpu", "ta")
    claimed = fresh["data"] / "kt_work" / "claimed"
    old = time.time() - 4000
    for name in ("j1.json", "j1.alive"):
        os.utime(claimed / name, (old, old))
    assert [e["name"] for e in client.list("kt_work/jobs")] == ["j1.json"]
    assert client.claims() == {}


# ---- the program and a helper through the relay ------------------------------------------

def _laptop(tmp_path):
    """A queue as on the laptop: helper/kt_work and helper/kt_data."""
    queue = work_queue.Queue(tmp_path / "laptop" / "helper" / "kt_work")
    queue.ensure()
    song = queue.root.parent / "kt_data" / "jamendo" / "song1"
    song.mkdir(parents=True)
    (song / "original.mp3").write_bytes(b"audio" * 50)
    code = queue.root / "code" / "c1"
    code.mkdir(parents=True)
    (code / "manifest.json").write_text('{"code": "c1"}')
    (code / "mod.py").write_text("x = 1\n")
    job = {"id": "r1", "kind": "jamendo_round", "class": "jam:baseline",
           "version": "1.0.63", "code": "c1", "label": "Song 1",
           "needs": ["ffmpeg"],
           "payload": {"key": "k", "folder": "../kt_data/jamendo/song1"}}
    work_queue._write_json(queue.jobs / "r1.json", job)
    return queue


def _publisher(server, queue, tmp_path):
    relay = _relay()
    program = tmp_path / "program"
    (program / "modules").mkdir(parents=True, exist_ok=True)
    (program / "modules" / "__init__.py").write_text('__version__ = "1.0.63"\n')
    (program / "venv").mkdir(exist_ok=True)
    (program / "venv" / "big.bin").write_bytes(b"x")
    publisher = relay.Publisher(queue, _client(server), program, "1.0.63")
    # v1.0.114: without a web helper the relay rests; here one is there
    publisher.live = lambda statuses: [{"worker": "Web-cpu"}]
    return publisher


def test_a_round_goes_round_through_the_relay(fresh, tmp_path) -> None:
    relay = _relay()
    queue = _laptop(tmp_path)
    publisher = _publisher(fresh, queue, tmp_path)
    counts = publisher.once()
    assert counts["sent"] == 1
    client = _client(fresh)
    job = json.loads(client.get("kt_work/jobs/r1.json"))
    assert job["relay_files"] == ["kt_data/jamendo/song1"]
    assert client.get("kt_data/jamendo/song1/original.mp3") == b"audio" * 50
    assert client.get("kt_work/code/c1/mod.py") == b"x = 1\n"
    # the program for helpers went along, without what they do not need
    import io
    import zipfile

    names = zipfile.ZipFile(io.BytesIO(client.get(relay.RELEASE))).namelist()
    assert "KaraokeTool/modules/__init__.py" in names
    assert not any("venv" in name for name in names)
    assert client.get(relay.VERSION) == b"1.0.63"
    # sent once: the second look sends nothing again
    assert publisher.once()["sent"] == 0

    # a helper elsewhere takes it through the relay
    key, _text = _new_helper(fresh, "Far")
    mirror = relay.RelayQueue(tmp_path / "far" / "relay" / "kt_work",
                              _client(fresh, key))
    mirror.ensure()
    taken, _newer = mirror.claim("Far-cpu", "1.0.63")
    assert taken["id"] == "r1"
    assert (mirror.base / "kt_data" / "jamendo" / "song1" /
            "original.mp3").exists()
    assert (mirror.root / "code" / "c1" / "manifest.json").exists()
    assert (mirror.root / "../kt_data/jamendo/song1").resolve().is_dir()
    mirror.heartbeat("r1", "Far-cpu", 1, taken["token"])
    assert not mirror.answered("r1")

    # the program sees it taken
    publisher.once()
    assert (queue.claimed / "r1.json").exists()
    assert not (queue.jobs / "r1.json").exists()
    alive = json.loads((queue.claimed / "r1.alive").read_text())
    assert alive["token"] == relay.RELAY_TOKEN and alive["worker"] == "Far-cpu"

    # the answer, with a file of its own
    out = mirror.out_dir("r1")
    out.mkdir(parents=True)
    (out / "listen.txt").write_text("made")
    mirror.finish(taken, {"lines": 3}, "Far-cpu", "cpu")
    counts = publisher.once()
    assert counts["answers"] == 1
    record = json.loads((queue.done / "r1.json").read_text())
    assert record["result"] == {"lines": 3} and record["worker"] == "Far-cpu"
    assert (queue.out_dir("r1") / "listen.txt").read_text() == "made"
    assert not (queue.claimed / "r1.json").exists()
    assert client.list("kt_work/done") == []


def test_a_round_taken_at_home_leaves_the_relay(fresh, tmp_path) -> None:
    queue = _laptop(tmp_path)
    publisher = _publisher(fresh, queue, tmp_path)
    publisher.once()
    job, _ = queue.claim("Home-cpu", "1.0.63")
    assert job is not None
    counts = publisher.once()
    assert counts["withdrawn"] == 1
    assert _client(fresh).list("kt_work/jobs") == []


def test_a_round_given_free_on_the_relay_waits_here_again(fresh,
                                                          tmp_path) -> None:
    queue = _laptop(tmp_path)
    publisher = _publisher(fresh, queue, tmp_path)
    publisher.once()
    client = _client(fresh)
    client.take("r1", "Far-cpu", "t")
    publisher.once()
    assert (queue.claimed / "r1.json").exists()
    client.release("r1", "t", count_try=False)
    publisher.once()
    assert (queue.jobs / "r1.json").exists()
    assert not (queue.claimed / "r1.json").exists()


def test_a_start_asked_on_the_site_reaches_the_program(fresh,
                                                       tmp_path) -> None:
    queue = _laptop(tmp_path)
    publisher = _publisher(fresh, queue, tmp_path)
    _status(fresh["url"] + "index.php", {"X-KT-Key": MAIN_KEY},
            urllib.parse.urlencode({"do": "start", "codes": "E.7"}).encode())
    publisher.once()
    asked = json.loads((queue.root / "commands" / "start.json").read_text())
    assert asked["tests"] == ["E.7"] and asked["local"] is False
    assert not (fresh["data"] / "kt_work" / "commands" / "start.json").exists()


def test_a_new_version_is_fetched_and_unpacked(fresh, tmp_path) -> None:
    relay = _relay()
    queue = _laptop(tmp_path)
    _publisher(fresh, queue, tmp_path).once()
    client = _client(fresh)
    assert relay.newer_offered(client, "1.0.62") == "1.0.63"
    assert relay.newer_offered(client, "1.0.63") == ""
    folder = relay.fetch_release(client, tmp_path / "web_src")
    assert (folder / "modules" / "__init__.py").exists()


# ---- settings ----------------------------------------------------------------------------

def test_the_helpers_of_the_share_get_the_relay_from_the_program(tmp_path):
    relay = _relay()
    queue = tmp_path / "kt_work"
    queue.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    relay.offer_helper_config(queue, {"url": "https://x/kt", "key": "main",
                                      "helper_key": "hk"})
    assert relay.adopt_helper_config(queue, home)
    mine = relay.helper_config(home)
    # v1.0.75: and whether the owner has it on
    assert mine == {"url": "https://x/kt/", "key": "hk", "always": False,
                    "enabled": True}
    assert not relay.adopt_helper_config(queue, home)
    # a helper of the web site keeps its own
    (home / relay.CONFIG).write_text(json.dumps(
        {"url": "https://y/", "key": "own", "always": True}))
    assert not relay.adopt_helper_config(queue, home)
    assert relay.helper_config(home)["key"] == "own"


def test_without_a_helper_key_nothing_is_offered(tmp_path) -> None:
    relay = _relay()
    relay.offer_helper_config(tmp_path, {"url": "https://x/", "key": "m"})
    assert not (tmp_path / relay.HELPER_FILE).exists()


def test_payload_paths_outside_the_queue_are_not_sent(tmp_path) -> None:
    relay = _relay()
    queue = _laptop(tmp_path)
    publisher = relay.Publisher(queue, None, tmp_path, "1")
    outside = tmp_path / "secret.txt"
    outside.write_text("no")
    job = {"payload": {"folder": "../kt_data/jamendo/song1",
                       "other": str(outside), "language": "en"}}
    assert publisher.payload_files(job) == ["kt_data/jamendo/song1"]


# ---- the helper ---------------------------------------------------------------------------

def test_a_lane_on_the_share_switches_when_the_share_stays_away(
        monkeypatch, tmp_path) -> None:
    import tools.helper as helper

    relay = _relay()
    monkeypatch.setattr(helper, "HOME", tmp_path)
    (tmp_path / relay.CONFIG).write_text(json.dumps(
        {"url": "https://x/", "key": "k", "always": False}))
    there = {"yes": False}
    monkeypatch.setattr(helper, "_reachable", lambda path, timeout=15: there["yes"])
    # v1.0.96: a share counts when the work is there too
    monkeypatch.setattr(helper, "_live", lambda path, **kw: True)
    clock = {"now": 1000.0}
    monkeypatch.setattr(helper.time, "monotonic", lambda: clock["now"])
    check = helper._switch_watch("\\\\laptop\\share", False, False)
    assert not check()
    clock["now"] += relay.SWITCH_S + 40
    assert check()
    back = helper._switch_watch("\\\\laptop\\share", True, False)
    clock["now"] += 40
    assert not back()
    there["yes"] = True
    clock["now"] += 40
    assert not back()                  # v1.0.156: not at the first answer
    clock["now"] += helper.SWITCH_BACK_S + 40
    assert back()
    # v1.0.95: a helper of the web site goes over to the laptop as well
    web = helper._switch_watch("\\\\laptop\\share", True, True)
    assert not web()
    clock["now"] += helper.SWITCH_BACK_S + 40
    assert web()


def test_a_helper_of_the_web_site_goes_straight_to_the_relay(
        monkeypatch, tmp_path) -> None:
    import tools.helper as helper

    relay = _relay()
    monkeypatch.setattr(helper, "HOME", tmp_path)
    (tmp_path / relay.CONFIG).write_text(json.dumps(
        {"url": "https://x/", "key": "k", "always": True}))
    called = {}

    def fake_session(requested, window, part, config, serve_, update, sleep):
        called["config"] = config
        return helper.OWNER_EXIT

    monkeypatch.setattr(helper, "relay_session", fake_session)
    monkeypatch.setattr(helper, "_installing", lambda *a: False)
    monkeypatch.setattr(helper, "_owner_asked", lambda: False)

    looked = []

    def no_find(stored):
        # v1.0.95: the laptop is looked for first, also by a helper of the
        # web site; not there, so the relay
        looked.append(stored)
        return None

    code = helper.session("auto", {"ended": lambda: None}, find=no_find,
                          serve_=lambda *a, **k: 0, update=lambda s: False,
                          sleep=lambda s: None)
    assert code == helper.OWNER_EXIT and called["config"]["always"]
    assert looked


def test_a_switching_lane_is_not_restarted(monkeypatch) -> None:
    import inspect

    import tools.helper as helper

    source = inspect.getsource(helper._supervise)
    assert "SWITCH_EXIT" in source
    assert "--relay" in inspect.getsource(helper.serve)


# ---- the program -------------------------------------------------------------------------------

def test_tests_begun_from_afar_say_whether_this_computer_computes(
        monkeypatch) -> None:
    relay = _relay()
    window = type("W", (), {})()
    window._remote_local = False
    relay.before_tests(window)
    assert work_queue.LOCAL_OFF is True and window._remote_local is None
    monkeypatch.setitem(relay._STATE, "config", None)
    relay.before_tests(window)
    assert work_queue.LOCAL_OFF is False


def test_the_start_file_carries_local() -> None:
    import tempfile

    from parts import remote_start

    with tempfile.TemporaryDirectory() as folder:
        command = Path(folder) / "start.json"
        command.write_text(json.dumps({"tests": ["1.5.16"], "local": False}))
        assert remote_start.read_command(command)["local"] is False
        command.write_text(json.dumps({"tests": ["1.5.16"]}))
        assert remote_start.read_command(command)["local"] is True


def test_away_follows_the_home_folder(tmp_path) -> None:
    relay = _relay()
    assert not relay.away({})
    assert not relay.away({"home": str(tmp_path)})
    assert relay.away({"home": str(tmp_path / "gone")})


def test_the_program_does_none_when_asked(monkeypatch) -> None:
    import inspect

    source = inspect.getsource(work_queue._run_jobs)
    assert "if LOCAL_OFF:" in source


def test_relay_texts_in_both_languages() -> None:
    relay = _relay()
    import re

    places = re.compile(r"\{[a-z_]+\}|%s")
    nl, en = relay.TRANSLATIONS["nl"], relay.TRANSLATIONS["en"]
    assert set(nl) == set(en)
    for key in nl:
        assert sorted(places.findall(nl[key])) == sorted(places.findall(en[key]))


def test_files_the_relay_lost_are_sent_again(fresh, tmp_path) -> None:
    queue = _laptop(tmp_path)
    publisher = _publisher(fresh, queue, tmp_path)
    publisher.once()
    client = _client(fresh)
    client.delete("kt_data")
    client.delete("kt_work/jobs/r1.json")
    publisher.once()
    assert client.get("kt_data/jamendo/song1/original.mp3") == b"audio" * 50


def test_helper_logs_come_to_the_laptop(fresh, tmp_path) -> None:
    relay = _relay()
    key, _text = _new_helper(fresh, "Far")
    logs = tmp_path / "far_logs" / "helper_cpu"
    logs.mkdir(parents=True)
    (logs / "today.log").write_text("worked")
    assert relay.upload_logs(_client(fresh, key), logs.parent, "Far") == 1
    queue = _laptop(tmp_path)
    publisher = _publisher(fresh, queue, tmp_path)
    publisher.once()
    assert (tmp_path / "program" / "logs" / "helpers" / "Far" /
            "helper_cpu" / "today.log").read_text() == "worked"


def test_the_key_in_the_address_shows_the_page_at_once(fresh) -> None:
    status, body = _status(fresh["url"] + "index.php?k=" + MAIN_KEY)
    assert status == 200 and b"<h1>KaraokeTool</h1>" in body


# ---- v1.0.65: checked transfers in pieces -------------------------------------

def test_a_big_file_comes_in_pieces_and_whole(fresh, monkeypatch) -> None:
    relay = _relay()
    monkeypatch.setattr(relay, "PIECE", 1000)
    client = _client(fresh)
    data = os.urandom(4500)
    client.put_bytes("kt_data/x/big.bin", data)
    calls = []
    real = client._call

    def counted(action, *args, **kwargs):
        calls.append(action)
        return real(action, *args, **kwargs)

    client._call = counted
    assert client.get("kt_data/x/big.bin") == data
    assert calls.count("get") == 5


def test_the_relay_gives_the_hash_of_a_file(fresh) -> None:
    client = _client(fresh)
    client.put_bytes("kt_data/x/a.txt", b"hello")
    found = client._call("hash", {"path": "kt_data/x/a.txt"})
    assert found == {"sha256": hashlib.sha256(b"hello").hexdigest(),
                     "size": 5}
    # its kept hash is no file of the queue
    assert [e["name"] for e in client.list("kt_data/x")] == ["a.txt"]
    assert [e["path"] for e in client.tree("kt_data")] == ["kt_data/x/a.txt"]


def test_a_file_that_does_not_come_whole_is_refused(fresh) -> None:
    relay = _relay()
    client = _client(fresh)
    with pytest.raises(relay.RelayError, match="409"):
        client._call("put", {"path": "kt_data/x/b.txt", "offset": 0,
                             "final": 1, "sha256": "0" * 64}, b"data")
    with pytest.raises(relay.RelayError):
        client.get("kt_data/x/b.txt")


def test_a_broken_piece_is_fetched_again(fresh) -> None:
    client = _client(fresh)
    client.put_bytes("kt_data/x/c.txt", b"abcdef")
    client.sleep = lambda seconds: None
    real = client._call
    broken = {"left": 1}

    def flaky(action, params=None, body=None, raw=False, headers=None):
        result = real(action, params, body, raw, headers)
        if action == "get" and broken["left"]:
            broken["left"] -= 1
            return b"abcxyz"            # damaged on the way
        return result

    client._call = flaky
    assert client.get("kt_data/x/c.txt") == b"abcdef"
    assert client.retries == 1


def test_a_break_is_tried_again_then_given_up(fresh) -> None:
    relay = _relay()
    client = relay.Client("http://127.0.0.1:9/", "k", timeout=1)
    waits = []
    client.sleep = waits.append
    with pytest.raises(relay.RelayError):
        client.get("kt_data/x/c.txt")
    assert waits == list(relay.WAITS_S) and client.retries == 3


def test_the_installer_fetches_in_pieces_and_checks(fresh) -> None:
    _key, text = _new_helper(fresh, "Slow")
    assert "a=fetch_script" in text and "-Folder" in text
    status, body = _status(fresh["url"] + "index.php?a=fetch_script",
                           {"X-KT-Key": MAIN_KEY})
    script = body.decode()
    assert status == 200 and "\r\n" in script
    assert "Get-FileHash" in script and "offset=" in script
    assert "param([string]$Url, [string]$Key, [string]$Folder)" in script


def test_the_page_shows_how_often_a_helper_tried_again(fresh,
                                                       tmp_path) -> None:
    relay = _relay()
    key, _text = _new_helper(fresh, "Far")
    client = _client(fresh, key)
    client.retries = 4
    mirror = relay.RelayQueue(tmp_path / "relay" / "kt_work", client)
    mirror.ensure()
    mirror.status("Far-cpu", "waiting", "cpu", version="1.0.65")
    status, body = _status(fresh["url"] + "index.php", {"X-KT-Key": MAIN_KEY})
    page = body.decode()
    assert "Far-cpu" in page and "<td>4</td>" in page
    worker = json.loads(_client(fresh).get("kt_work/workers/Far-cpu.json"))
    assert worker["relay_retries"] == 4


def test_the_program_for_helpers_goes_before_the_rounds(fresh,
                                                         tmp_path) -> None:
    relay = _relay()
    source = inspect.getsource(relay.Publisher.once)
    assert source.index("release_once") < source.index("self.send(job")
    queue = _laptop(tmp_path)
    publisher = _publisher(fresh, queue, tmp_path)
    order = []
    publisher.send_release = lambda out=None: order.append("release")
    real = publisher.send
    publisher.send = lambda job, out=None: (order.append("job"),
                                            real(job, out))
    publisher.once()
    assert order[0] == "release"


def test_a_resume_never_measures_again() -> None:
    from modules import gui

    source = inspect.getsource(gui.MainWindow._resume_tests)
    assert 'bool(found.get("remeasure"))' not in source


def test_new_texts_in_both_languages() -> None:
    from modules.translations import TRANSLATIONS

    relay = _relay()
    for key in ("log_round_stacks", "yes", "no"):
        assert TRANSLATIONS["nl"][key] and TRANSLATIONS["en"][key]
    assert relay.TRANSLATIONS["nl"] and relay.TRANSLATIONS["en"]


def test_page_texts_in_both_languages() -> None:
    from pathlib import Path
    import re

    php = (Path(__file__).resolve().parents[1] / "parts" / "relay" / "web_relay"
           / "index.php").read_text(encoding="utf-8")
    block = php[php.index("static $texts"):php.index("$language =")]
    nl = set(re.findall(r"'([a-z_]+)' =>", block[:block.index("'en' =>")]))
    en = set(re.findall(r"'([a-z_]+)' =>", block[block.index("'en' =>"):]))
    nl.discard("nl")
    en.discard("en")
    assert nl == en and "retries" in nl
    used = set(re.findall(r"tr\('([a-z_]+)'\)", php))
    assert used <= nl


def test_helpers_on_the_relay_show_in_the_program(fresh, tmp_path) -> None:
    relay = _relay()
    key, _text = _new_helper(fresh, "Far")
    mirror = relay.RelayQueue(tmp_path / "far" / "kt_work", _client(fresh, key))
    mirror.ensure()
    mirror.status("Far-cpu", "waiting", "cpu", version="1.0.65")
    queue = _laptop(tmp_path)
    _publisher(fresh, queue, tmp_path).once()
    seen = {s["worker"]: s for s in queue.active_workers()}
    assert seen["Far-cpu"]["via_relay"] is True


# ---- v1.0.66: the store at home through the web site ------------------------

def _store_folder(base: Path, relative: str, files: dict) -> Path:
    folder = base / relative
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (folder / name).write_bytes(data)
    return folder


def test_a_web_helper_fetches_and_adds_to_the_store(fresh, tmp_path) -> None:
    relay = _relay()
    store = fresh["data"].parent / "KT_overflow"
    shutil.rmtree(store, ignore_errors=True)
    relative = "separations/abcd/1234"
    _store_folder(store, relative, {"vocals.flac": b"v" * 3000,
                                    "instrumental.flac": b"i" * 2000,
                                    "used.txt": b"now",
                                    "meta.json": b"{}"})
    key, _text = _new_helper(fresh, "Far")
    remote = relay.StoreRemote(_client(fresh, key))
    here = tmp_path / "copy"
    assert remote.fetch(relative, here)
    assert (here / relative / "vocals.flac").read_bytes() == b"v" * 3000
    assert (here / relative / "meta.json").is_file()
    assert not (here / relative / "used.txt").exists()
    assert not remote.fetch("separations/abcd/none", here)
    # made here: it goes to the store at home, meta.json last
    made = "transcriptions/ef01/5678"
    _store_folder(here, made, {"segments.json": b"[]", "meta.json": b"{}"})
    assert remote.send(made, here)
    assert (store / made / "segments.json").read_bytes() == b"[]"
    assert (store / made / "meta.json").is_file()
    assert not remote.send(made, here)            # there already
    # a helper never writes over the store, nor outside its kinds
    client = _client(fresh, key)
    with pytest.raises(relay.RelayError):
        client.put_bytes(f"store/{made}/meta.json", b"{}")
    with pytest.raises(relay.RelayError):
        client.put_bytes("store/index.json", b"{}")


def test_the_store_asks_the_web_site_when_it_has_nothing(
        tmp_path, monkeypatch) -> None:
    from modules import plugins, result_store

    calls = []

    class Remote:
        def fetch(self, relative, base):
            calls.append(("fetch", relative))
            _store_folder(Path(base), relative, {"meta.json": b"{}",
                                                 "x.json": b"1"})
            return True

        def send(self, relative, base):
            calls.append(("send", relative))
            return True

    monkeypatch.setattr(plugins.registry().relay, "store_remote",
                        lambda: Remote())
    monkeypatch.setenv(result_store.REMOTE_ENV, "{}")
    result_store.configure(tmp_path / "store")
    try:
        found = result_store._find(Path("pieces/aa/bb"))
        assert found == tmp_path / "store" / "pieces" / "aa" / "bb"
        assert calls == [("fetch", "pieces/aa/bb")]
        made = Path("pieces/cc/dd")

        def write(folder: Path) -> bool:
            _store_folder(folder, "", {"meta.json": b"{}"})
            return True

        assert result_store._keep(made, write)
        assert calls[-1] == ("send", "pieces/cc/dd")
        assert ("fetch", "pieces/cc/dd") not in calls
    finally:
        result_store.configure(None)
    monkeypatch.delenv(result_store.REMOTE_ENV)
    assert result_store._remote() is None


def test_a_web_helper_does_not_close_when_the_work_is_done(tmp_path) -> None:
    relay = _relay()
    queue = relay.RelayQueue(tmp_path / "kt_work", relay.Client(
        "http://127.0.0.1:9/", "x", timeout=1))
    queue.root.mkdir(parents=True, exist_ok=True)
    queue.ask_helpers_to_stop()
    assert queue.helpers_asked_to_stop(0.0) is False
    assert work_queue.HELPERS_COMMAND in relay.SMALL_FILES
