"""v1.0.252: the language model kept on Pav between rounds; a colour per
kind of round in the helper's window."""
from __future__ import annotations

import importlib.util
import json
import os
import time
from pathlib import Path


def _script():
    path = Path(__file__).resolve().parents[1] / "tools" / "llm_host.py"
    spec = importlib.util.spec_from_file_location("llm_host", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_model_is_fetched_once(tmp_path, monkeypatch) -> None:
    script = _script()
    monkeypatch.setattr(script, "CACHE", tmp_path / "llm_cache")
    fetched = []

    def fetch(url, target):
        fetched.append(url)
        Path(target).write_bytes(b"x" * 10)

    monkeypatch.setattr(script, "fetch", fetch)
    first = script.cached_model("https://h/m/model.gguf")
    second = script.cached_model("https://h/m/model.gguf")
    assert first == (tmp_path / "llm_cache" / "model.gguf", False)
    assert second[1] is True and len(fetched) == 1
    (tmp_path / "llm_cache" / "model.gguf").write_bytes(b"x")   # broken
    assert script.cached_model("https://h/m/model.gguf")[1] is False


def test_llama_is_kept_a_week(tmp_path, monkeypatch) -> None:
    script = _script()
    monkeypatch.setattr(script, "CACHE", tmp_path / "llm_cache")
    folder = tmp_path / "llm_cache" / "llama" / "bin"
    folder.mkdir(parents=True)
    (folder / "llama-server.exe").write_bytes(b"")
    (tmp_path / "llm_cache" / "llama" / "fetched.json").write_text(
        json.dumps({"at": time.time()}), encoding="utf-8")
    monkeypatch.setattr(script, "llama", lambda: (_ for _ in ()).throw(
        AssertionError("fetched")))
    exe, cached = script.cached_llama()
    assert cached and exe.name == "llama-server.exe"


def test_the_helper_clears_an_unused_cache(tmp_path) -> None:
    import importlib

    helper = importlib.import_module("tools.helper")
    home = tmp_path
    root = home / "app"
    root.mkdir()
    cache = home / "llm_cache"
    cache.mkdir()
    (cache / "used.txt").write_text("x")
    old = time.time() - 31 * 86400
    os.utime(cache / "used.txt", (old, old))
    gone = helper.clear_leftovers(root, home)
    assert "llm_cache" in gone and not cache.exists()


def test_a_colour_per_kind() -> None:
    from modules import helper_window as hw

    working = {"state": "working"}
    assert hw.colour_of(dict(working, **{"class": "storage:script",
                                         "exclusive": True})) == \
        hw.EXCLUSIVE_COLOUR
    assert hw.colour_of(dict(working, **{"class": "storage:lib_listing",
                                         "exclusive": True})) != \
        hw.EXCLUSIVE_COLOUR
    assert hw.colour_of(dict(working, **{"class": "lyrics"})) != \
        hw.colour_of(dict(working, **{"class": "cdg:read"}))
    assert hw.colour_of({"state": "waiting", "class": "lyrics"}) == ""
