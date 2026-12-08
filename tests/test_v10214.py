"""v1.0.211/212: E.16 - the text readers of K.6 measured on Pav's card
(v1.0.212: why the card was not used, and the sizes of the detection
models)."""
from __future__ import annotations

from modules import gpu_measure as gm


def test_the_estimate() -> None:
    parts = {"pictures": 36, "taking_s": 30.0, "reading_s": 90.0}
    timed = [{"model": "a.onnx", "cpu_ms": 40.0, "gpu_ms": 10.0,
              "gpu_providers": ["CUDAExecutionProvider",
                                "CPUExecutionProvider"]},
             {"model": "b.onnx", "cpu_ms": 20.0, "gpu_ms": 10.0,
              "gpu_providers": ["CUDAExecutionProvider"]},
             {"model": "c.onnx", "cpu_ms": 20.0, "gpu_ms": 19.0,
              "gpu_providers": ["CPUExecutionProvider"]}]   # not on card
    found = gm.estimate(parts, timed)
    assert found["gain"] == 3.0
    assert found["round"] == round(120 / (30 + 30), 2)
    assert gm.estimate(parts, [timed[2]]) == {"gain": None, "round": None}


def test_the_script_times_on_both() -> None:
    assert '"CUDAExecutionProvider"' in gm.SCRIPT
    assert "preload_dlls" in gm.SCRIPT
    # v1.0.213: the version of CUDA 12
    assert "onnxruntime-gpu[cuda,cudnn]==1.22.0" in gm.PACKAGES


def test_pav_does_it_and_it_is_a_test() -> None:
    from modules import experiments, storage_host

    assert "e16_measure" in storage_host.TASKS
    assert "E.16" in [action.code for action in experiments.actions()]


def test_the_script_says_why_the_card_is_not_used() -> None:
    for word in ("get_available_providers", "nvidia-smi", "cuda_error",
                 '"det" in base'):
        assert word in gm.SCRIPT
    # the line of the card's facts is no model
    assert gm.estimate({"pictures": 1, "taking_s": 1, "reading_s": 1},
                       [{"info": {"card": "x"}}]) == {"gain": None,
                                                      "round": None}


def test_the_card_is_seen_also_from_an_extra_lane(tmp_path, monkeypatch):
    # v1.0.214: an extra lane hides the card (CUDA_VISIBLE_DEVICES=-1)
    seen = {}

    def run(command, timeout, env=None):
        seen["env"] = env
        return 0, 'RESULT{"info": {}, "models": []}'

    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "-1")
    monkeypatch.setattr(gm, "_run", run)
    python = tmp_path / "venv" / "Scripts" / "python.exe"
    python.parent.mkdir(parents=True)
    gm.on_card(python, ["a.onnx"])
    assert "CUDA_VISIBLE_DEVICES" not in seen["env"]
