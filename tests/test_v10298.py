"""v1.0.298: pip's own words when a trial's install fails; Transformers
at the version Mini-Roformer needs; a comparison is not stopped by one
way failing; the murmel key is tried again where it failed."""
from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace

import pytest


def test_pip_says_why(tmp_path, monkeypatch) -> None:
    from modules import proc, side_install

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    def run(command, **kwargs):
        raise subprocess.CalledProcessError(
            1, command, stderr="Looking in indexes\nERROR: No matching "
            "distribution found for torch==2.13.*")

    monkeypatch.setattr(proc, "run", run)
    with pytest.raises(RuntimeError, match="No matching distribution"):
        side_install.ensure("KT_z", ["demucs"])


def test_transformers_pinned(monkeypatch) -> None:
    from modules import dutch_listeners, side_install

    asked = {}
    monkeypatch.setattr(side_install, "ensure",
                        lambda name, packages, **k: asked.update(
                            name=name, packages=packages) or {})
    dutch_listeners.hf_installed()
    assert asked["packages"] == ["transformers==4.55.4"]


def test_comparisons_try_no_trial() -> None:
    import inspect

    from modules import dutch_listeners, separation_new, torch_new, \
        work_queue

    assert "try_first" in inspect.signature(work_queue._run_jobs).parameters
    for module in (dutch_listeners, separation_new, torch_new):
        assert "try_first=False" in inspect.getsource(module.run)


def test_failed_key_is_tried_again(tmp_path, monkeypatch) -> None:
    from modules import download_route, hf_login, secret_box, work_queue

    root = tmp_path / "kt_work"
    (root / "workers").mkdir(parents=True)
    (root / "workers" / "Nel-cpu.json").write_text(json.dumps(
        {"worker": "Nel-cpu", "host": "Nel",
         "seal_key": secret_box.own_public(tmp_path / "nel"), "can": []}))
    queue = SimpleNamespace(root=root, ensure=lambda: queue,
                            registered_helpers=lambda: [])
    monkeypatch.setattr(work_queue, "queue_for", lambda context: queue)
    monkeypatch.setattr(work_queue, "host_name", lambda: "MainPC")

    def run(context, jobs, cancelled, on_answer, wait_s, code=""):
        on_answer({"job": jobs[0], "result": {"result": {
            "ok": False, "why": "x"}}})

    monkeypatch.setattr(download_route, "_run", run)

    class Now:
        def __init__(self, target=None, daemon=None, name=None):
            self.target = target

        def start(self):
            self.target()

    import threading

    monkeypatch.setattr(threading, "Thread", Now)
    context = SimpleNamespace(paths=SimpleNamespace(config_dir=tmp_path))
    hf_login.send(context, "hf_tok")
    assert hf_login.missing(context) == ["Nel"]
