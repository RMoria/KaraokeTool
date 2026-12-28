"""v1.0.310: E.31 - the newer Qwen models on E.29's set.

The owner, 22 December ("Welke versie qwen gebruiken we? Volgens mij was
er een nieuwere", then "gogo"): C.16 uses Qwen3.5 (February 2026) and
Qwen2.5. Since then: Qwen3.6 35B-A3B (April 2026, the same size as the
35B on Pav) and Qwen4 35B-A3B (December 2026; in 3 bits 31 GB). Both are
asked E.29's set (the same words, the same neutral question) on the
computer with the card, with nothing beside it, and the report puts them
beside E.29's three models, per group of words. A model that wins clearly
can then take the place of one in C.16 (that is the owner's choice).
"""
from __future__ import annotations

import json
from pathlib import Path

from .translations import t

CODE = "E.31"
MODELS = ("q36-35b", "q4-35b")
NAMES = {"7b": "Qwen2.5 7B", "q35-9b": "Qwen3.5 9B",
         "q35-35b": "Qwen3.5 35B-A3B", "q36-35b": "Qwen3.6 35B-A3B",
         "q4-35b": "Qwen4 35B-A3B (3-bit)"}
#: The card's computer does nothing else while a 35B model is asked.
ALONE_H = 3.0


def result_file(model: str) -> str:
    return f"e31_{model}.json"


def run(context, report, cancelled) -> str:
    from . import llm_combo, llm_rules_trial, llm_trial, work_queue

    root = Path(context.paths.root)
    queue = work_queue.queue_for(context).ensure()
    said = []
    for model in MODELS:
        if cancelled():
            break
        host = llm_trial.chosen.get("host") or llm_trial.choose_host(queue)
        if host:
            queue.alone(host, ALONE_H)
        try:
            said.append(f"{NAMES[model]}: " + llm_rules_trial.run(
                context, report, cancelled, model=model, code=CODE,
                result_file=result_file(model), sheet=f"e31_{model}.csv",
                set_file=llm_combo.SET_FILE,
                make_set=llm_combo.make_set(root)))
        finally:
            if host:
                queue.alone("")
    return report_text(root / "nakijken" / "llm") + "\n\n" + \
        "\n".join(said)


def _answers(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8")).get(
            "answers") or {}
    except (OSError, ValueError, AttributeError):
        return {}


def count(items: list[dict], answers: dict) -> dict:
    """Right/asked per group and all, for one model's answers."""
    from .llm_combo import GROUPS, group_of
    from .llm_rules_trial import _plain

    out = {group: [0, 0] for group in GROUPS + ("all",)}
    for item in items:
        right = _plain(answers.get(item["id"], "")) == _plain(item["truth"])
        for key in (group_of(item), "all"):
            out[key][1] += 1
            out[key][0] += right
    return out


def report_text(place: Path) -> str:
    from .llm_combo import GROUP_TEXT, GROUPS, SET_FILE
    from .llm_combo import MODELS as BEFORE
    from .llm_combo import result_file as before_file

    try:
        items = json.loads((place / SET_FILE).read_text(
            encoding="utf-8")).get("items") or []
    except (OSError, ValueError, AttributeError):
        items = []
    out = ["## " + t("e31_title"), "", t("e31_intro"), "",
           "| " + t("e26_model") + " | " + " | ".join(
               t(GROUP_TEXT[group]) for group in GROUPS) + " | "
           + t("e26_all") + " |", "| --- | ---: | ---: | ---: | ---: |"]
    rows = [(model, place / before_file(model)) for model in BEFORE] + \
        [(model, place / result_file(model)) for model in MODELS]
    if not items:
        return "\n".join(out + ["", t("e29_nothing")])
    for model, path in rows:
        answers = _answers(path)
        if not answers:
            out.append(f"| {NAMES[model]} |" + " - |" * (len(GROUPS) + 1))
            continue
        counted = count(items, answers)
        out.append(f"| {NAMES[model]} | " + " | ".join(
            f"{counted[g][0]}/{counted[g][1]}" for g in GROUPS + ("all",))
            + " |")
    return "\n".join(out)
