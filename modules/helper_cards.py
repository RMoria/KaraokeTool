"""v1.0.215: the graphics cards of the helpers, held against what the text
readers need (with M.2, once a day).

The owner, 3 December, after the first measurement (Pav's GTX 1650: cuDNN
failed, no gain): "Als er minder dan 5% winst gehaald wordt, niet doen ...
Wel een check inbouwen om eventuele nieuwe helpers te checken of deze een
beter geschikte kaart hebben (dan moet je wel de 'specs' weten die per
cuDNN e.d. nodig zijn)".

A computer of the helpers that has a card (its lanes say so in their
load) and is not known yet is asked once what it is (task ``card_facts``:
``nvidia-smi``). :func:`judge` holds it against :data:`NEEDS`:

* **works at all** with onnxruntime-gpu 1.22 (CUDA 12, cuDNN 9): compute
  capability 5.0 or more, a driver of CUDA 12 (Windows 528.33 or newer);
* **better suited than Pav's GTX 1650**: tensor cores (compute 7.0 or
  more, and not a GTX 16, which has none) and 6 GB or more.

The answer in ``config\\helper_cards.json`` and the log; a better suited
card is worth a measurement with E.17 (``config\\script_task.json``:
its "host" and ``nakijken\\scripts\\gpu_real_readers.py``).
"""
from __future__ import annotations

import json
import logging
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

FILE = "helper_cards.json"
NEEDS = {"compute_least": 5.0, "driver_least": 528.33,
         "tensor_compute": 7.0, "memory_gb": 6.0,
         "no_tensor": ("GTX 16",)}


def card_facts() -> dict:
    """Task: what ``nvidia-smi`` says of the cards here."""
    from . import proc

    try:
        done = proc.run(["nvidia-smi", "--query-gpu=name,driver_version,"
                         "memory.total,compute_cap",
                         "--format=csv,noheader,nounits"], timeout=60,
                        check=False)
        said = (done.stdout or "").strip()
    except Exception as exc:  # noqa: BLE001 - no card, or no driver
        return {"cards": [], "said": str(exc)[-200:]}
    cards = []
    for line in said.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) >= 4:
            cards.append({"name": parts[0], "driver": parts[1],
                          "memory_mb": parts[2], "compute": parts[3]})
    return {"cards": cards}


def _number(text) -> float:
    try:
        return float(str(text).split()[0])
    except (ValueError, IndexError):
        return 0.0


def judge(card: dict) -> dict:
    """``{"works", "better", "why"}`` for one card."""
    compute = _number(card.get("compute"))
    driver = _number(card.get("driver"))
    memory = _number(card.get("memory_mb")) / 1024.0
    name = str(card.get("name") or "")
    why = []
    works = compute >= NEEDS["compute_least"] and \
        driver >= NEEDS["driver_least"]
    if compute < NEEDS["compute_least"]:
        why.append(f"compute {compute} < {NEEDS['compute_least']}")
    if driver < NEEDS["driver_least"]:
        why.append(f"driver {driver} < {NEEDS['driver_least']}")
    tensor = compute >= NEEDS["tensor_compute"] and \
        not any(mark in name for mark in NEEDS["no_tensor"])
    if not tensor:
        why.append("no tensor cores")
    if memory < NEEDS["memory_gb"]:
        why.append(f"{memory:.1f} GB < {NEEDS['memory_gb']:.0f} GB")
    return {"works": works, "better": works and tensor and
            memory >= NEEDS["memory_gb"], "why": "; ".join(why)}


def with_card(context) -> list[str]:
    """The computers of the helpers whose lanes say they have a card."""
    from . import work_queue

    queue = work_queue.queue_for(context).ensure()
    out = set()
    for status in queue.active_workers():
        load = status.get("load")
        if isinstance(load, str):
            try:
                load = json.loads(load.replace("'", '"'))
            except ValueError:
                load = {}
        if isinstance(load, dict) and float(load.get("gpu_total_mb") or 0):
            out.add(work_queue.host_of(str(status.get("worker") or "")))
    return sorted(host for host in out if host)


def check(context, cancelled=lambda: False) -> dict:
    """The cards of the computers not known yet asked and judged; all."""
    from . import download_route

    path = Path(context.paths.config_dir) / FILE
    try:
        known = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        known = {}
    new = [host for host in with_card(context) if host not in known]
    if new:
        def on_answer(answer: dict) -> None:
            host = download_route._host_of(answer)
            cards = (download_route._result(answer).get("cards") or [])
            known[host] = {"at": time.strftime("%Y-%m-%d %H:%M"),
                           "cards": [{**card, **judge(card)}
                                     for card in cards]}
            for card in known[host]["cards"]:
                if card["better"]:
                    logger.info(t("log_card_better"), host, card["name"],
                                card["compute"], card["memory_mb"])
                else:
                    logger.info(t("log_card_judged"), host, card["name"],
                                card["compute"], card["memory_mb"],
                                card["why"] or "-")

        download_route._run(context, [download_route._job(
            "card_facts", {}, host, f"card {host}", "M.2") for host in new],
            cancelled, on_answer, 600.0, code="M.2")
        try:
            path.write_text(json.dumps(known, indent=1), encoding="utf-8")
        except OSError:
            pass
    return known
