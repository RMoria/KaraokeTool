"""v1.0.297: E.29 - the Qwen models together, on a new set.

The owner, 17 December, after E.26 (Qwen3.5 against Qwen2.5 on E.23's
set): "en een combinatie van qwen modellen? gebruiken waar ze goed in
zijn. bij betere antwoorden is 3 maal trager geen probleem" - and then:
"nieuwe set (oude onthouden voor eventuele vervolg tests)". On E.23's
set each model was best where something known before asking holds:

* no lyrics: Qwen3.5 35B-A3B (20 of 30, Qwen2.5 16);
* what was read is the lyrics' word: Qwen3.5 9B (26 of 28, Qwen2.5 24);
* they differ: Qwen2.5 7B (77 of 127, the others 73 and 75).

Chosen so: 123 of 185 against 117; a vote of the three: 117. Two of the
groups are small, so this trial measures it on a set of its own
(:data:`SET_FILE`, discs not in E.23's set, twice as many words; E.23's
set stays as it is): the three models ask the same words neutrally, and
the report holds each alone, the choice by :data:`ROUTE`, the vote and
the best possible (the right one of the three when one has it).
"""
from __future__ import annotations

import json
from pathlib import Path

from .translations import t

CODE = "E.29"
SET_FILE = "e29_set.json"
MODELS = ("7b", "q35-9b", "q35-35b")
#: What is known before asking -> the model that answers.
ROUTE = {"none": "q35-35b", "same": "q35-9b", "differ": "7b"}
GROUPS = ("none", "same", "differ")
GROUP_TEXT = {"none": "e29_group_none", "same": "e29_group_same",
              "differ": "e29_group_differ"}
WAY_TEXT = {"route": "e29_way_route", "vote": "e29_way_vote",
            "best": "e29_way_best"}
SEED = 297


def result_file(model: str) -> str:
    return f"e29_{model}.json"


def group_of(item: dict) -> str:
    """What is known before asking: no lyrics, read = lyrics, or not."""
    from .llm_rules_trial import _plain

    if not _plain(item.get("lyric")):
        return "none"
    return "same" if _plain(item.get("read")) == _plain(item.get("lyric")) \
        else "differ"


def make_set(root: Path):
    """The new set: E.23's discs left out, twice the words."""
    from . import llm_rules_trial

    try:
        old = json.loads((Path(root) / "nakijken" / "llm" /
                          llm_rules_trial.SET_FILE).read_text(
            encoding="utf-8")).get("items") or []
    except (OSError, ValueError, AttributeError):
        old = []
    skip = {str(item.get("disc")) for item in old if item.get("disc")}
    per_kind = {kind: count * 2 for kind, count in
                llm_rules_trial.PER_KIND.items()}

    def build(db) -> list[dict]:
        return llm_rules_trial.build_set(db, per_kind=per_kind, seed=SEED,
                                         skip_discs=skip)
    return build


def run(context, report, cancelled) -> str:
    from . import llm_rules_trial

    root = Path(context.paths.root)
    said = []
    for model in MODELS:
        if cancelled():
            break
        said.append(f"{model}: " + llm_rules_trial.run(
            context, report, cancelled, model=model, code=CODE,
            result_file=result_file(model), sheet=f"e29_{model}.csv",
            set_file=SET_FILE, make_set=make_set(root)))
    return report_text(root / "nakijken" / "llm") + "\n\n" + \
        "\n".join(said)


def judge(items: list[dict], answers: dict[str, dict]) -> dict:
    """Right per group for each model alone, the route, the vote and the
    best possible; ``answers``: model -> {id: word}."""
    from collections import Counter

    from .llm_rules_trial import _plain

    ways = list(MODELS) + ["route", "vote", "best"]
    out = {way: {group: [0, 0] for group in GROUPS + ("all",)}
           for way in ways}
    for item in items:
        truth = _plain(item["truth"])
        group = group_of(item)
        said = {model: (answers.get(model) or {}).get(item["id"], "")
                for model in MODELS}
        plain = {model: _plain(word) for model, word in said.items()}
        counted = Counter(plain.values())
        top, many = counted.most_common(1)[0]
        chosen = {model: plain[model] for model in MODELS}
        chosen["route"] = plain[ROUTE[group]]
        chosen["vote"] = top if many >= 2 else plain["7b"]
        chosen["best"] = truth if truth in plain.values() else plain["7b"]
        for way in ways:
            for key in (group, "all"):
                out[way][key][1] += 1
                out[way][key][0] += chosen[way] == truth
    return out


def report_text(place: Path) -> str:
    try:
        items = json.loads((place / SET_FILE).read_text(
            encoding="utf-8")).get("items") or []
    except (OSError, ValueError, AttributeError):
        items = []
    answers = {}
    for model in MODELS:
        try:
            answers[model] = json.loads((place / result_file(model))
                                        .read_text(encoding="utf-8")) \
                .get("answers") or {}
        except (OSError, ValueError, AttributeError):
            answers[model] = {}
    out = ["## " + t("e29_title"), "", t("e29_intro"), "",
           "| " + t("e29_way") + " | " + " | ".join(
               t(GROUP_TEXT[group]) for group in GROUPS) + " | "
           + t("e26_all") + " |", "| --- | ---: | ---: | ---: | ---: |"]
    if not items or not any(answers.values()):
        return "\n".join(out + ["", t("e29_nothing")])
    judged = judge(items, answers)
    for way, groups in judged.items():
        cells = [f"{groups[g][0]}/{groups[g][1]}" for g in GROUPS + ("all",)]
        name = way if way in MODELS else t(WAY_TEXT[way])
        out.append(f"| {name} | " + " | ".join(cells) + " |")
    return "\n".join(out)
