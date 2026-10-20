"""v1.0.56: Demucs with a fixed chance (B768), the store apart for an
own compute type (B769), 1.5.23 on one computer, and tests started by a
file (B771, private)."""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from modules import plugins
from modules import result_store
from modules import separation


def test_demucs_starts_with_a_fixed_chance(tmp_path, monkeypatch) -> None:
    script = separation.demucs_script()
    assert "random.seed(0)" in script and "torch.manual_seed(0)" in script
    assert "random.seed(1)" in separation.demucs_script(1)
    asked = []
    monkeypatch.setattr(separation, "is_available", lambda: True)
    monkeypatch.setattr(separation, "_run_separation",
                        lambda command: asked.append(command))
    with pytest.raises(separation.SeparationError):
        separation.separate(tmp_path / "a.wav", tmp_path / "out")
    command = asked[0]
    assert command[1] == "-c" and command[2] == separation.demucs_script()
    assert "-n" in command and "-m" not in command


def test_an_own_compute_type_is_kept_apart(tmp_path, monkeypatch) -> None:
    from modules.config import WhisperSettings

    audio = tmp_path / "a.wav"
    audio.write_bytes(b"x" * 100)
    monkeypatch.setattr(result_store, "root", lambda: tmp_path)
    from modules import whisper

    monkeypatch.setattr(whisper, "cpu_float32", lambda: False)  # B773 off
    usual = result_store.transcript_recipe(audio, WhisperSettings(), "nl",
                                           "")
    plain = result_store.transcript_recipe(
        audio, WhisperSettings(device="cpu", compute_type="float32"), "nl",
        "")
    assert "compute" not in usual
    assert plain["compute"] == "cpu/float32"


def test_a_private_part_can_watch() -> None:
    assert plugins.Registry().watchers == []


def _remote():
    if not plugins.installed():
        pytest.skip("private parts not installed")
    return pytest.importorskip("private.remote_start")


class _Window:
    def __init__(self, busy=False):
        self.busy = busy
        self.started = []
        self._context = SimpleNamespace(paths=SimpleNamespace(
            logs_dir=__import__("pathlib").Path("/nonexistent")))

    def tests_busy(self):
        return self.busy

    def start_tests_by_code(self, codes, scope, remeasure):
        known = [code for code in codes if code in ("1.5.16", "1.5.22")]
        self.started.append((known, scope, remeasure))
        return known


def test_a_command_file_starts_tests(tmp_path) -> None:
    remote = _remote()
    (tmp_path / remote.COMMAND).write_text(json.dumps(
        {"tests": ["1.5.16", "1.5.22", "rm -rf"], "scope": "set"}))
    window = _Window()
    remote.look(window, tmp_path)
    assert window.started == [(["1.5.16", "1.5.22"], "set", False)]
    answer = json.loads((tmp_path / remote.ANSWER).read_text())
    assert answer["started"] == ["1.5.16", "1.5.22"]
    assert answer["unknown"] == ["rm -rf"]
    assert not (tmp_path / remote.COMMAND).exists()
    status = json.loads((tmp_path / remote.STATUS).read_text())
    assert status["busy"] is False


def test_a_command_waits_while_the_window_is_busy(tmp_path) -> None:
    remote = _remote()
    (tmp_path / remote.COMMAND).write_text(json.dumps({"tests": ["1.5.16"]}))
    window = _Window(busy=True)
    remote.look(window, tmp_path)
    assert window.started == [] and (tmp_path / remote.COMMAND).exists()


def test_a_bad_command_is_refused(tmp_path) -> None:
    remote = _remote()
    (tmp_path / remote.COMMAND).write_text("not json")
    remote.look(_Window(), tmp_path)
    answer = json.loads((tmp_path / remote.ANSWER).read_text())
    assert answer["started"] == [] and answer["why"]
    assert not (tmp_path / remote.COMMAND).exists()
