"""Does one round from a copy of the code (v1.0.32).

Started by :func:`modules.run_code.run_round` with the copy's folder first
in the search path, so ``modules`` is the code the round came with, not
the one of the computer it runs on. Standard library until the handler.

    python round_runner.py <job.json> <queue folder> <answer.json> <stop>

The answer is written to ``answer.json``; the round stops when the file
``<stop>`` appears.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path


def _plain(value):
    if hasattr(value, "item"):
        return value.item()
    if isinstance(value, (set, frozenset, tuple)):
        return list(value)
    return str(value)


#: v1.0.60 (B788): beside the stop file, this file asks the round to say
#: where every thread of it is (the helper asks before it stops a round
#: that hangs, so the log says what it waited for).
DUMP_SUFFIX = ".dump"


def _watch_dump(stop_file: str) -> None:
    import faulthandler
    import threading

    wanted = stop_file + DUMP_SUFFIX

    def look() -> None:
        while True:
            time.sleep(1.0)
            if os.path.exists(wanted):
                try:
                    from modules.translations import t

                    heading = t("log_round_stacks")
                except Exception:  # noqa: BLE001 - the stacks matter more
                    heading = "ROUND STACKS"
                print(heading, flush=True)
                try:
                    faulthandler.dump_traceback(file=sys.stdout,
                                                all_threads=True)
                except Exception:  # noqa: BLE001 - only a look
                    pass
                sys.stdout.flush()
                try:
                    os.remove(wanted)
                except OSError:
                    pass

    threading.Thread(target=look, daemon=True).start()


def main(argv: list[str]) -> int:
    if len(argv) < 5 or argv[1] in ("-h", "--help"):
        print("usage: round_runner.py <job.json> <queue folder> "
              "<answer.json> <stop file>\n")
        print(__doc__)
        return 0 if len(argv) > 1 and argv[1] in ("-h", "--help") else 2
    job_file, queue_root, answer_file, stop_file = argv[1:5]
    here = Path(__file__).resolve().parent
    if str(here) not in sys.path:
        sys.path.insert(0, str(here))
    try:
        from modules import storage_disk

        storage_disk.use_hub()
    except ImportError:                 # code of before v1.0.312
        pass
    job = json.loads(Path(job_file).read_text(encoding="utf-8"))
    _watch_dump(stop_file)
    if {"whisper", "whisperx", "murmel"} & set(job.get("needs") or ()):
        # v1.0.351: one model file a round is compared with its source
        try:
            from modules import checked_fetch, whisper

            checked_fetch.look(whisper.hub_cache_dir())
        except Exception as exc:  # noqa: BLE001 - never the round
            print(f"checked_fetch: {type(exc).__name__}", flush=True)
    began = time.monotonic()
    try:
        from modules import queue_jobs, work_queue

        # v1.0.48 (B744): the models that are off in the program are off
        # in a round too - until now a round ran them all
        try:
            from modules import model_register
        except ImportError:
            model_register = None
        if model_register is not None:
            model_register.apply_disabled()
        handler = queue_jobs.handlers().get(job.get("kind"))
        if handler is None:
            answer = {"failed": f"unknown kind {job.get('kind')}"}
        else:
            answer = handler(job, work_queue.Queue(Path(queue_root)),
                             lambda: os.path.exists(stop_file))
        if not isinstance(answer, dict):
            answer = {"failed": "the round gave no answer"}
        answer.setdefault("seconds", round(time.monotonic() - began, 1))
    except Exception as exc:  # noqa: BLE001 - one round, not the process
        answer = {"failed": f"{type(exc).__name__}: {exc}"[:300]}
    spare = Path(answer_file + ".tmp")
    spare.write_text(json.dumps(answer, ensure_ascii=False,
                                default=_plain), encoding="utf-8")
    os.replace(spare, answer_file)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
