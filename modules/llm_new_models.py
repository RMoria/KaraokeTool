"""v1.0.295: E.26 - Qwen3.5 against Qwen2.5, on E.23's set.

The owner, 17 December ("Maak tests voor alle nieuwe dingen"): the
language model of C.16 is Qwen2.5 (7B on Pav's card). Qwen3.5 came out
in 2026: a 9B, and a mixture of experts of 35B with 3B at work per word
(about as fast as a 3B, as knowing as a much larger one). This trial asks
E.23's words (the same set, the same neutral question) of each
(:data:`MODELS`, ``tools/llm_host.py``) and puts them beside E.23's last
answers (Qwen2.5): right per kind of word, and seconds per word.
"""
from __future__ import annotations

import json
from pathlib import Path

from .translations import t

CODE = "E.26"
MODELS = ("q35-9b", "q35-35b")


def result_file(model: str) -> str:
    return f"e26_{model}.json"


def run(context, report, cancelled) -> str:
    from . import llm_rules_trial

    said = []
    for model in MODELS:
        if cancelled():
            break
        said.append(f"{model}: " + llm_rules_trial.run(
            context, report, cancelled, model=model, code=CODE,
            result_file=result_file(model), sheet=f"e26_{model}.csv"))
    return report_text(Path(context.paths.root) / "nakijken" / "llm") + \
        "\n\n" + "\n".join(said)


def _row(path: Path) -> dict | None:
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return found if isinstance(found, dict) else None


def report_text(place: Path) -> str:
    from . import llm_rules_trial

    rows = [(t("e26_now"), _row(place / llm_rules_trial.RESULT_FILE))]
    rows += [(model, _row(place / result_file(model))) for model in MODELS]
    kinds = list(llm_rules_trial.PER_KIND)
    out = ["## " + t("e26_title"), "", t("e26_intro"), "",
           "| " + t("e26_model") + " | " + " | ".join(kinds) + " | "
           + t("e26_all") + " | s |",
           "| --- |" + " ---: |" * (len(kinds) + 2)]
    for name, found in rows:
        if not found:
            out.append(f"| {name} |" + " - |" * (len(kinds) + 2))
            continue
        neutral = (found.get("per") or {}).get("neutral") or {}
        cells = []
        for kind in kinds + ["all"]:
            part = neutral.get(kind) or {}
            cells.append(f"{part.get('right', 0)}/{part.get('asked', 0)}"
                         if part else "-")
        seconds = found.get("s_neutral")
        out.append(f"| {name} ({found.get('model', '')}) | "
                   + " | ".join(cells) + " | "
                   + ("-" if seconds is None else str(seconds)) + " |")
    return "\n".join(out)
