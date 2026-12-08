"""v1.0.253: the language model on every computer with a card that carries
it - the biggest card takes the task, the model chosen by the card."""
from __future__ import annotations

import importlib.util
from pathlib import Path


def test_the_biggest_card_is_chosen() -> None:
    from modules import llm_trial

    class Queue:
        @staticmethod
        def active_workers():
            return [{"worker": "Pav-mixed", "host": "Pav",
                     "can": ["llm", "vram4"]},
                    {"worker": "Big-cpu", "host": "Big",
                     "can": ["llm", "vram16"]},
                    {"worker": "Dell-cpu", "host": "Dell", "can": ["ocr"]}]

    assert llm_trial.choose_host(Queue()) == "Big"

    class NoCard:
        @staticmethod
        def active_workers():
            return [{"worker": "Dell-cpu", "host": "Dell", "can": []}]

    assert llm_trial.choose_host(NoCard()) == ""


def _script():
    path = Path(__file__).resolve().parents[1] / "tools" / "llm_host.py"
    spec = importlib.util.spec_from_file_location("llm_host", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_model_follows_the_card() -> None:
    script = _script()
    assert script.choose_model("auto", 4.0) == "7b"
    assert script.choose_model("auto", 12.0) == "14b"
    assert script.choose_model("auto", 24.0) == "32b"
    assert script.slots_for("7b", 4.0) == 1
    assert script.slots_for("7b", 12.0) > 1
    assert script.side_by_side(lambda x: x * 2, [1, 2, 3]) == [2, 4, 6]
    script.SLOTS["n"] = 3
    assert script.side_by_side(lambda x: x * 2, [1, 2, 3]) == [2, 4, 6]
    script.SLOTS["n"] = 1


def test_helpers_say_they_can_carry_it() -> None:
    source = (Path(__file__).resolve().parents[1] / "tools" /
              "helper.py").read_text(encoding="utf-8")
    assert 'have.update({"llm", f"vram{int(round(gb))}"})' in source
