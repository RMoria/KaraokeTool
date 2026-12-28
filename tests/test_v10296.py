"""v1.0.296: a helper rides out a share that is away; the Hugging Face key
sealed with each helper's own pair, sent again where murmel is missing;
lanes the web site no longer lists stop here; a test asked while the run
ended still begins; sleep written down."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_a_pair_seals_for_its_owner_only(tmp_path) -> None:
    from modules import secret_box

    mine, other = tmp_path / "a", tmp_path / "b"
    public = secret_box.own_public(mine)
    assert public == secret_box.own_public(mine)       # made once
    sealed = secret_box.seal_for(public, "hf_token_x")
    assert secret_box.is_for_pair(sealed) and "hf_token_x" not in sealed
    assert secret_box.unseal_own(sealed, mine) == "hf_token_x"
    assert secret_box.unseal_own(sealed, other) is None
    assert secret_box.seal_for("1", "x") is None        # not a real half


def test_status_says_the_open_half(tmp_path, monkeypatch) -> None:
    from modules import secret_box, work_queue

    monkeypatch.setenv("KT_HELPER_HOME", str(tmp_path / "home"))
    monkeypatch.setattr(work_queue, "_SEAL_KEY", [])
    assert work_queue._seal_key() == secret_box.own_public(
        tmp_path / "home")


def test_hf_token_by_pair(tmp_path, monkeypatch) -> None:
    from modules import hf_login, murmel_trial, secret_box

    monkeypatch.setenv("KT_HELPER_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    monkeypatch.setattr(murmel_trial, "install_root",
                        lambda: tmp_path / "murmel")
    sealed = secret_box.seal_for(secret_box.own_public(), "hf_abc")
    assert hf_login.set_hf_token(sealed)["ok"]
    assert (tmp_path / "hf" / "token").read_text() == "hf_abc"
    # v1.0.317: no mark of access until murmel ran
    assert not (tmp_path / "murmel" / murmel_trial.ACCESS_FLAG).exists()
    assert not hf_login.set_hf_token(secret_box.seal_for(
        secret_box.own_public(tmp_path / "x"), "hf_abc"))["ok"]


def _status(folder: Path, worker: str, host: str, **more) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{worker}.json").write_text(json.dumps(
        dict({"worker": worker, "host": host}, **more)))


def test_who_misses_the_token(tmp_path, monkeypatch) -> None:
    from modules import hf_login, work_queue

    root = tmp_path / "kt_work"
    _status(root / "workers", "Nel-cpu", "Nel", seal_key="ab", can=[])
    _status(root / "workers", "Pav-cpu", "Pav", seal_key="cd",
            can=["murmel"])
    _status(root / "workers", "Old-cpu", "Old", can=[])     # no pair yet
    states = hf_login.helper_states(root)
    assert states["Pav"]["murmel"] and not states["Nel"]["murmel"]
    queue = SimpleNamespace(root=root, ensure=lambda: queue)
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    monkeypatch.setattr(work_queue, "host_name", lambda: "MainPC")
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path))
    assert hf_login.missing(context, now=1e9) == ["Nel"]
    hf_login._mark_sent(context, ["Nel"], now=1e9)
    assert hf_login.missing(context, now=1e9 + 3600) == []
    assert hf_login.missing(context, now=1e9 + 2 * 86400) == ["Nel"]


def test_send_uses_the_pair(tmp_path, monkeypatch) -> None:
    from modules import download_route, hf_login, secret_box, work_queue

    root = tmp_path / "kt_work"
    public = secret_box.own_public(tmp_path / "nel")
    _status(root / "workers", "Nel-cpu", "Nel", seal_key=public, can=[])
    queue = SimpleNamespace(root=root, ensure=lambda: queue,
                            registered_helpers=lambda: [])
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    monkeypatch.setattr(work_queue, "host_name", lambda: "MainPC")
    monkeypatch.setattr(download_route, "_run", lambda *a, **k: None)
    made = []
    real = download_route._job
    monkeypatch.setattr(download_route, "_job", lambda *a, **k: made.append(
        real(*a, **k)) or made[-1])
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path))
    counts = hf_login.send(context, "hf_tok")
    assert counts["sent"] == 1 and counts["no_key"] == []
    sealed = made[0]["payload"]["args"]["sealed"]
    assert secret_box.unseal_own(sealed, tmp_path / "nel") == "hf_tok"


def test_lanes_the_site_lost_stop(tmp_path) -> None:
    relay = pytest.importorskip("parts.relay")
    workers = tmp_path / "workers"
    _status(workers, "Nel-extra1", "Nel", state="working", via_relay=True)
    _status(workers, "Nel-cpu", "Nel", state="working", via_relay=True)
    _status(workers, "Pav-cpu", "Pav", state="working")      # not the site's
    publisher = relay.Publisher.__new__(relay.Publisher)
    publisher.queue = SimpleNamespace(workers=workers)
    assert publisher.forget_gone([{"worker": "Nel-cpu"}]) == 1
    gone = json.loads((workers / "Nel-extra1.json").read_text())
    assert gone["state"] == "stopped" and gone["why"] == "gone"
    assert json.loads((workers / "Pav-cpu.json").read_text())["state"] == \
        "working"


def test_a_network_fault_is_known() -> None:
    from tools import helper

    error = OSError(22, "net")
    error.winerror = 1231
    assert helper._network_fault(error)
    assert not helper._network_fault(FileNotFoundError(2, "x", "C:\\a"))
    assert helper._network_fault(OSError(5, "x", "\\\\10.0.0.18\\Tools"))


def test_busy_with_rides_out_the_share(monkeypatch) -> None:
    from modules import extra_lanes

    def fails(self, *args, **kwargs):
        raise OSError(1231, "away")

    monkeypatch.setattr(Path, "is_dir", fails)
    assert extra_lanes.busy_with(Path("\\\\x\\workers"), "H") is True


def test_the_supervision_survives_a_blip(monkeypatch) -> None:
    from tools import helper

    looks = {"n": 0}

    class Child:
        def __init__(self) -> None:
            self.code = None

        def poll(self):
            return self.code

    child = Child()

    def grow(count):
        looks["n"] += 1
        if looks["n"] == 1:
            error = OSError(1231, "away")
            error.winerror = 1231
            raise error
        child.code = 0
        return 0

    monkeypatch.setattr(helper.time, "sleep", lambda s: None)
    monkeypatch.setattr(helper, "replaced", lambda: False)
    monkeypatch.setattr(helper, "_tell", lambda text: None)
    codes = helper._supervise(lambda lane: child, ["cpu"], "", grow=grow)
    assert looks["n"] == 2 and codes == {"cpu": 0}


def test_sleep_is_noticed(monkeypatch) -> None:
    from tools import helper

    said = []
    monkeypatch.setattr(helper, "_tell", said.append)
    seen = [1000.0, 0.0]
    assert not helper._noticed_sleep(seen, now=1060.0, awake=60.0)
    assert helper._noticed_sleep(seen, now=1060.0 + 1800, awake=70.0)
    assert "30" in said[0]


def test_asked_is_known() -> None:
    from modules import cdg_watch

    cdg_watch.take_asked()
    assert not cdg_watch.has_asked()
    cdg_watch.ask("K.14", first=False)
    assert cdg_watch.has_asked()
    assert cdg_watch.take_asked() == ["K.14"]


def test_start_while_the_last_test_ends(tmp_path) -> None:
    remote = pytest.importorskip("parts.remote_start")
    folder = tmp_path / "commands"
    folder.mkdir()
    (folder / "start.json").write_text(json.dumps({"tests": ["K.14"]}))
    added = []
    answers = iter([False] + [True] * 10)     # free at first, then ending

    class Window:
        _context = SimpleNamespace(paths=SimpleNamespace(
            logs_dir=tmp_path, config_dir=tmp_path))

        def start_tests_by_code(self, codes, scope, remeasure):
            return []                      # the run is still ending

        def tests_busy(self):
            return next(answers)

        def add_tests_by_code(self, codes, first=False):
            added.extend(codes)
            return list(codes)

    remote.look(Window(), folder)
    assert added == ["K.14"]
    assert not (folder / "start.json").exists()


def test_installer_looks_for_the_share_first() -> None:
    text = (ROOT / "helper" / "install_helper.bat").read_text(
        encoding="utf-8", errors="replace")
    assert text.index(":look_for_share") < text.index(
        "call :stop_running_helper")
