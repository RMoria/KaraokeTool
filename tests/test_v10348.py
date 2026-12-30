"""v1.0.348: PaddleOCR-VL reads along in E.34, on the computers that run a
language model."""
from __future__ import annotations


def test_version():
    from modules import __version__

    assert __version__


def test_the_models_that_look_go_to_the_fast_computers():
    from modules import word_set as w

    assert set(w.LOOKERS) == {"paddle_vl", "glm_ocr"}
    for name in w.LOOKERS:
        assert w.READERS[name][2] == ["llm_cpu"]


def test_a_computer_too_slow_leaves_it_to_another(tmp_path, monkeypatch):
    import types
    import urllib.request

    import numpy as np

    from modules import proc, word_set as w

    source = (
        "from pathlib import Path\n"
        f"WORK = Path({str(tmp_path / 'work')!r})\n"
        "CPU = {}\n"
        "def models_on_storage(): pass\n"
        "def cached_llama(): return WORK / 'llama-server', None\n"
        "def cached_model(url): return url, None\n"
        "def wait_up(server, said): return True\n")
    monkeypatch.setattr(proc, "start", lambda *a, **k: types.SimpleNamespace(
        stdout=[]))
    monkeypatch.setattr(proc, "kill_tree", lambda _s: None)
    monkeypatch.setattr(proc, "finished", lambda _s: None)
    monkeypatch.setattr(w.time, "sleep", lambda _s: None)
    asked = []

    def silent(*_a, **_k):
        asked.append(1)
        raise TimeoutError("timed out")

    monkeypatch.setattr(urllib.request, "urlopen", silent)
    images = [np.zeros((8, 8, 3), np.uint8)] * 9
    found = w._looker("paddle_vl", images, source, None)
    assert found["release"] and found["no_room"] and len(asked) == 2
