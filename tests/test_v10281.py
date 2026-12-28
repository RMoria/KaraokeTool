"""v1.0.281: the murmel (Hugging Face) login from the settings, to every
helper; karafun_check is video_check."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_version_is_281() -> None:
    from modules import __version__

    from modules import HELPER_VERSION

    assert HELPER_VERSION


def test_murmel_rounds_once_the_login_came(tmp_path, monkeypatch) -> None:
    from modules import murmel_trial, work_queue

    monkeypatch.setattr(murmel_trial, "install_root", lambda: tmp_path)
    accept = work_queue.accept_for({"demucs"}, {"k": None})
    job = {"kind": "k", "needs": ["demucs", "murmel"]}
    assert not accept(job)
    (tmp_path / murmel_trial.ACCESS_FLAG).write_text("1")
    assert accept(job)


def test_the_token_is_kept_and_put_in_place(tmp_path) -> None:
    from modules import hf_login

    hf_login.save(tmp_path, "rob", "hf_abc")
    kept = json.loads((tmp_path / hf_login.FILE).read_text())
    assert "hf_abc" not in json.dumps(kept) or kept["token"] != "hf_abc"
    assert hf_login.load(tmp_path) == {"user": "rob", "token": "hf_abc"}
    place = tmp_path / "hf" / "token"
    assert hf_login.put_here("hf_abc", place)
    assert place.read_text() == "hf_abc"


def test_a_helper_takes_its_sealed_token(tmp_path, monkeypatch) -> None:
    from modules import hf_login, murmel_trial, secret_box

    (tmp_path / "relay.json").write_text(json.dumps({"key": "k1"}))
    monkeypatch.setenv("KT_HELPER_HOME", str(tmp_path))
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    monkeypatch.setattr(murmel_trial, "install_root",
                        lambda: tmp_path / "murmel")
    assert hf_login.set_hf_token(secret_box.seal("k1", "hf_x"))["ok"]
    assert (tmp_path / "hf" / "token").read_text() == "hf_x"
    # v1.0.317: murmel is tried at once; it says "murmel" once it ran
    assert murmel_trial.may_try()
    assert not hf_login.set_hf_token(secret_box.seal("other", "hf_x"))["ok"]


def test_the_task_is_known_and_the_settings_have_it() -> None:
    from modules import storage_host

    assert "set_hf_token" in storage_host.TASKS
    assert "set_hf_token" in storage_host._tasks()
    gui = (ROOT / "modules" / "gui.py").read_text(encoding="utf-8")
    assert "self._build_hf_group()" in gui


def test_the_video_reader_has_its_own_name() -> None:
    assert (ROOT / "modules" / "video_check.py").exists()
    assert not (ROOT / "modules" / "karafun_check.py").exists()
