"""v1.0.310: E.31 - Qwen3.6 35B-A3B and Qwen4 35B-A3B (3-bit, in two
parts, a newer llama.cpp) on E.29's set."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_the_new_models_are_known() -> None:
    from tools import llm_host

    assert llm_host.MODELS["q36-35b"][0].startswith(
        "hf:unsloth/Qwen3.6-35B-A3B-GGUF")
    assert llm_host.MODELS["q4-35b"][0].endswith("#ud-q3_k_xl")
    assert llm_host.MODEL_GB["q4-35b"] > llm_host.MODEL_GB["q35-35b"]
    assert "q4-35b" in llm_host.LLAMA_AFTER
    for name in ("q35-9b", "q36-35b", "q4-35b"):
        assert name.startswith(llm_host.THINKING)
    assert not "7b".startswith(llm_host.THINKING)


def test_the_files_of_a_model() -> None:
    from tools import llm_host

    unsloth4 = ["README.md",
                "UD-Q3_K_XL/Qwen4-35B-A3B-UD-Q3_K_XL-00002-of-00002.gguf",
                "UD-Q3_K_XL/Qwen4-35B-A3B-UD-Q3_K_XL-00001-of-00002.gguf",
                "UD-Q4_K_M/Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf",
                "mmproj-F16.gguf", "MTP/mtp-Qwen4-35B-A3B-UD-Q3_K_XL.gguf"]
    assert llm_host.pick_files(unsloth4, "ud-q3_k_xl") == [
        "UD-Q3_K_XL/Qwen4-35B-A3B-UD-Q3_K_XL-00001-of-00002.gguf",
        "UD-Q3_K_XL/Qwen4-35B-A3B-UD-Q3_K_XL-00002-of-00002.gguf"]
    unsloth36 = ["Qwen3.6-35B-A3B-UD-Q4_K_M.gguf",
                 "Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf", "mmproj-BF16.gguf"]
    assert llm_host.pick_files(unsloth36, "q4_k_m") == [
        "Qwen3.6-35B-A3B-UD-Q4_K_M.gguf"]
    assert llm_host.pick_files(unsloth36, "q3_k_m") == []
    assert llm_host.resolve_all("https://x/y.gguf") == ["https://x/y.gguf"]


def test_all_parts_kept_the_first_given(tmp_path, monkeypatch) -> None:
    from tools import llm_host

    monkeypatch.setattr(llm_host, "CACHE", tmp_path)

    def fetch(url, target):
        Path(target).write_bytes(b"x" * 10)

    monkeypatch.setattr(llm_host, "fetch", fetch)
    first, cached = llm_host.cached_models(
        ["https://h/m-00001-of-00002.gguf", "https://h/m-00002-of-00002.gguf"])
    assert first.name == "m-00001-of-00002.gguf" and not cached
    assert (tmp_path / "m-00002-of-00002.gguf").exists()
    assert llm_host.cached_models(
        ["https://h/m-00001-of-00002.gguf",
         "https://h/m-00002-of-00002.gguf"])[1] is True


def test_llama_renewed_for_a_new_build(tmp_path, monkeypatch) -> None:
    from tools import llm_host

    folder = tmp_path / "llama"
    folder.mkdir()
    (folder / "llama-server.exe").write_bytes(b"x")
    (folder / "fetched.json").write_text(json.dumps({"at": 1000.0}))
    monkeypatch.setattr(llm_host, "CACHE", tmp_path)
    monkeypatch.setattr(llm_host, "LLAMA_RENEW_S", 10 ** 12)
    asked = []

    def llama():
        asked.append(1)
        raise RuntimeError("offline")

    monkeypatch.setattr(llm_host, "llama", llama)
    exe, cached = llm_host.cached_llama()
    assert cached and asked == []
    exe, cached = llm_host.cached_llama(after=2000.0)
    assert asked == [1] and cached          # offline: the kept one


def test_e31_report(tmp_path) -> None:
    from modules import llm_combo, llm_qwen_new

    items = [{"id": "1", "read": "hond", "lyric": "hond", "truth": "hond"},
             {"id": "2", "read": "kat", "lyric": "", "truth": "kat"},
             {"id": "3", "read": "rnaan", "lyric": "maan", "truth": "maan"}]
    (tmp_path / llm_combo.SET_FILE).write_text(json.dumps({"items": items}))
    (tmp_path / llm_combo.result_file("7b")).write_text(json.dumps(
        {"answers": {"1": "hond", "2": "x", "3": "maan"}}))
    (tmp_path / llm_qwen_new.result_file("q4-35b")).write_text(json.dumps(
        {"answers": {"1": "hond", "2": "kat", "3": "maan"}}))
    said = llm_qwen_new.report_text(tmp_path)
    lines = {line.split("|")[1].strip(): line for line in said.splitlines()
             if line.startswith("| Qwen")}
    assert lines["Qwen4 35B-A3B (3-bit)"].endswith("| 3/3 |")
    assert lines["Qwen2.5 7B"].endswith("| 2/3 |")
    assert lines["Qwen3.6 35B-A3B"].count("-") >= 4
