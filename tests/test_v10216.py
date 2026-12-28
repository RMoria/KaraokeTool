"""v1.0.216: the text readers on the card (Pav's GTX 1650: 2.25x), the
lane of the card takes the rounds for the card first, and the processor
stays under HOT_CPU while the card works."""
from __future__ import annotations

import sys
import types
from pathlib import Path

from modules import extra_lanes, ocr_card, work_queue

ROOT = Path(__file__).resolve().parents[1]


def test_which_rounds_are_for_the_card() -> None:
    k6 = {"needs": ["ffmpeg", "ocr", "ocr3", "parseq"]}
    separation = {"needs": ["roformer"]}
    render = {"needs": ["processor", "roformer"]}
    assert work_queue.card_job(separation)
    assert not work_queue.card_job(k6)                 # readers on the cpu
    assert work_queue.card_job(k6, ocr_card=True)      # their card version
    assert not work_queue.card_job(render, ocr_card=True)


def test_the_lane_of_the_card_takes_them_first() -> None:
    source = (ROOT / "modules" / "work_queue.py").read_text(
        encoding="utf-8")
    assert 'os.environ.get("KT_CARD_LANE") == "1"' in source
    helper = (ROOT / "tools" / "helper.py").read_text(encoding="utf-8")
    assert 'os.environ["KT_CARD_LANE"] = "1"' in helper
    assert '"KT_OCR_CARD": "1"' in helper and '"KT_OCR_CARD": None' in helper


def test_the_readers_get_the_card_with_the_fast_settings(monkeypatch):
    made = []

    class Session:
        def __init__(self, path, sess_options=None, providers=None,
                     **kwargs):
            made.append(providers)

    fake = types.SimpleNamespace(
        InferenceSession=Session,
        get_available_providers=lambda: ["CUDAExecutionProvider",
                                         "CPUExecutionProvider"])
    monkeypatch.setitem(sys.modules, "onnxruntime", fake)
    monkeypatch.setattr(ocr_card, "_DONE", [])
    monkeypatch.delenv("KT_OCR_CARD", raising=False)
    assert not ocr_card.use_card_if_asked()
    monkeypatch.setenv("KT_OCR_CARD", "1")
    assert ocr_card.use_card_if_asked()
    fake.InferenceSession("model.onnx", providers=["CPUExecutionProvider"])
    assert made == [[("CUDAExecutionProvider", {
        "cudnn_conv_algo_search": "HEURISTIC",
        "cudnn_conv_use_max_workspace": "0"}), "CPUExecutionProvider"]]


def samples(cpu, gpu):
    return [{"cpu": cpu, "gpu": gpu, "ram_mb": 4000,
             "ram_total_mb": 16000}] * 5


def test_never_processor_and_card_both_at_full() -> None:
    # v1.0.268: processor and card together under 133 %
    assert extra_lanes.decide(samples(80, 90), 2, 10, 8) == -1
    assert extra_lanes.decide(samples(50, 90), 1, 10, 8) == -1
    assert extra_lanes.decide(samples(25, 20), 1, 10, 8) == 1
    assert extra_lanes.decide(samples(30, 0), 1, 10, 8) == 1
    assert extra_lanes.decide(samples(80, 0), 2, 10, 8) == 0


def test_the_card_computers_install_the_readers_of_the_card() -> None:
    bat = (ROOT / "helper" / "install_helper.bat").read_text(
        encoding="utf-8")
    assert 'set "ORT_CARD=1.22.0"' in bat
    assert '"nvidia-cudnn-cu12==9.1.0.70"' in bat
    assert 'pip install --no-deps "onnxruntime-gpu==%ORT_CARD%"' in bat


def test_e16_went() -> None:
    from modules import experiments, storage_host

    assert not (ROOT / "modules" / "gpu_measure.py").exists()
    assert "E.16" not in [a.code for a in experiments.actions()]
    assert "e16_measure" not in storage_host.TASKS
