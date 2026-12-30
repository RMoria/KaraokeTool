"""v1.0.215: E.17 - a script run on one helper, without a new version.

The owner, 3 December: "voor iedere test hoef je niet een nieuw
hoofdprogramma versie te leveren. Alleen als dat nodig is" and "als het
nodig is, zorg ervoor dat het minder vaak nodig is".

``config\\script_task.json``: ``{"host": "Pav", "script":
"nakijken\\scripts\\cudnn.py", "card": true}``. E.17 sends the text of
the script (in the program folder) to that computer as a task of the
storage's kind (:mod:`modules.storage_host`, its code travels with it);
there it runs with the program's Python, beside the program's code (so
``import modules`` works), ``card``: with the graphics card visible also
from an extra lane; ``data``: JSON beside it (its path in ``KT_TRIAL``);
``alone`` (v1.0.290): the computer does nothing else meanwhile. What it prints on its last line starting with
``RESULT`` (JSON) - and the end of what it printed - comes back in
``nakijken\\scripts\\<name>.out.json``.
"""
from __future__ import annotations

import json
import logging
import os
import sys
from pathlib import Path

from .translations import t
from . import temp_tidy

logger = logging.getLogger(__name__)

CODE = "E.17"
CONFIG = "script_task.json"
TIMEOUT_S = 3 * 3600.0
#: v1.0.249: what a running script says it is doing, in the helper's
#: folder (the helper's window shows it beside the round).
PHASE_FILE = "script_phase.json"


def phase_path(root: Path) -> Path:
    """v1.0.251 (8 December: the round runs from the code of its run, not
    from the helper's own copy, so the file landed where the window does
    not look): the helper's own folder on Windows, else beside the code."""
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / "KaraokeToolHelper" / PHASE_FILE
    return Path(root).parent / PHASE_FILE


def script(source: str, card: bool = False, data=None) -> dict:
    """Task: ``source`` run here; ``{"result", "said", "code"}``.
    v1.0.230: ``data`` (JSON) beside it, its path in ``KT_TRIAL``."""
    from . import proc

    root = Path(__file__).resolve().parents[1]
    with temp_tidy.work_dir("kt_script_") as folder:
        path = Path(folder) / "script.py"
        path.write_text(source, encoding="utf-8")
        env = {key: value for key, value in os.environ.items()
               if not (card and key == "CUDA_VISIBLE_DEVICES")}
        env["PYTHONPATH"] = str(root)
        # v1.0.249 (the owner: show in the helper what the language model
        # is doing): where the script says how far it is
        env["KT_PHASE"] = str(phase_path(root))
        if data is not None:
            given = Path(folder) / "trial.json"
            given.write_text(json.dumps(data, ensure_ascii=False),
                             encoding="utf-8")
            env["KT_TRIAL"] = str(given)
        try:
            done = proc.run([sys.executable, str(path)], timeout=TIMEOUT_S,
                            check=False, env=env, cwd=str(root))
            said = f"{done.stdout or ''}\n{done.stderr or ''}"
            code = done.returncode
        except Exception as exc:  # noqa: BLE001 - said back
            said, code = str(exc), -1
    result = None
    for line in said.splitlines():
        if line.startswith("RESULT"):
            try:
                result = json.loads(line[len("RESULT"):])
            except ValueError:
                result = None
    return {"result": result, "said": said[-4000:], "code": code}


def run(context, report, cancelled) -> str:
    from . import download_route

    root = Path(context.paths.root)
    try:
        asked = json.loads((Path(context.paths.config_dir) / CONFIG)
                           .read_text(encoding="utf-8"))
        source = (root / str(asked["script"])).read_text(encoding="utf-8")
        host = str(asked["host"])
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return t("e17_no_task").format(why=exc)
    answer: dict = {}

    def on_answer(found: dict) -> None:
        answer.update(found)

    job = download_route._job("script", {"source": source,
                                         "card": bool(asked.get("card")),
                                         "data": asked.get("data")},
                              host, Path(str(asked["script"])).name, CODE)
    # v1.0.351 (29 December: a script of E.17 filled Pav's memory, and the
    # language model's scripts were left alone there for six hours too)
    job["class"] = "storage:e17"
    # v1.0.290 (the owner, 16 December: Roformer on Dell's processor
    # "zonder andere banen"): "alone": that computer takes nothing else on
    # any lane while the script waits or runs
    queue = None
    if asked.get("alone"):
        from . import work_queue

        job["exclusive"] = True
        queue = work_queue.queue_for(context).ensure()
        queue.alone(host, TIMEOUT_S / 3600 + 1)
    try:
        download_route._run(context, [job], cancelled, on_answer, TIMEOUT_S,
                            code=CODE)
    finally:
        if queue is not None:
            queue.alone("")
    found = download_route._result(answer) if answer else {}
    # v1.0.363 (29 December: a script that hung twice came back as "code
    # None" without a word of why)
    failed = (answer.get("result") or {}).get("failed")
    if failed and not found:
        found = {"code": -1, "failed": str(failed)[:500]}
    place = root / "nakijken" / "scripts"
    place.mkdir(parents=True, exist_ok=True)
    out = place / (Path(str(asked["script"])).stem + ".out.json")
    out.write_text(json.dumps({"host": host, **found}, indent=1),
                   encoding="utf-8")
    if not answer:
        return t("e17_not_taken").format(host=host)
    return t("e17_done").format(host=host, code=found.get("code"),
                                path=out)
