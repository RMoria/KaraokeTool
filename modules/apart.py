"""v1.0.104: work of a test in a process of its own.

The owner (2 November): the window hung while a test did its work in the
program (pure Python holds the GIL, the window did not get its turn).
v1.0.102 moved the rounds, v1.0.103 the learning of C.3; this moves the
rest that was left inside the program: the look at all the projects
(1.5.2) and the lyrics lookup before the finishing of K.1.

A function is named as ``module:function``. The child rebuilds the
context of the program (read only), calls the function with a reporter
that writes its lines to the output, and writes its answer as a last
line. Protocol lines start with :data:`MARK`; every other line is plain
output (log lines of the child) and goes to the log of the program.

    python -m modules.apart job.json
"""
from __future__ import annotations

import importlib
import json
import logging
import queue
import sys
import threading
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

#: Starts every protocol line of the child.
MARK = "\x1e"
#: Switched on by the program (gui.run_gui); tests and helpers run
#: in-process.
ENABLED = False
#: True inside the child, so a function that hands itself over does not
#: start another child.
IN_CHILD = False


def _dumps(value) -> str:
    return json.dumps(value, ensure_ascii=False, default=str)


def run_function(target: str, context, report, cancelled, *,
                 data: dict | None = None):
    """``target`` (``"module:function"``) called as ``function(context,
    report, cancelled)``, or, with ``data``, ``function(data, report,
    cancelled)``. In a process of its own when :data:`ENABLED` (the
    program), otherwise here. Returns what the function returns (it must
    be JSON)."""
    module_name, _sep, name = target.partition(":")
    if IN_CHILD or not ENABLED or context is None:
        # v1.0.118: without a context (the paths for the job file) here
        function = getattr(importlib.import_module(module_name), name)
        return function(data if data is not None else context, report,
                        cancelled)
    return _run_child(target, context, report, cancelled, data)


def _job(target: str, context, data) -> dict:
    paths = context.paths
    return {"target": target, "root": str(paths.root),
            "output_base": str(paths.output_base)
            if getattr(paths, "output_base", None) else "",
            "song": paths.song or "", "data": data}


def _run_child(target, context, report, cancelled, data):
    from . import proc
    from .run_code import program_root

    folder = Path(context.paths.cache_root) if hasattr(
        context.paths, "cache_root") else Path(context.paths.root)
    folder.mkdir(parents=True, exist_ok=True)
    job_file = folder / f"apart_{abs(hash(target)) % 10**8}.json"
    job_file.write_text(_dumps(_job(target, context, data)),
                        encoding="utf-8")
    process = proc.start([sys.executable, "-m", "modules.apart",
                          str(job_file)], cwd=str(program_root()))
    lines: queue.Queue = queue.Queue()

    def read() -> None:
        for line in process.stdout or ():
            lines.put(line.rstrip("\r\n"))
        lines.put(None)

    threading.Thread(target=read, daemon=True).start()
    answer: dict = {}
    try:
        while True:
            if cancelled():
                proc.kill_tree(process)
                break
            try:
                line = lines.get(timeout=1.0)
            except queue.Empty:
                continue
            if line is None:
                break
            if line.startswith(MARK):
                try:
                    body = json.loads(line[len(MARK):])
                except ValueError:
                    continue
                if "report" in body:
                    try:
                        report(*body["report"])
                    except Exception:  # noqa: BLE001 - a view
                        pass
                elif "answer" in body or "failed" in body:
                    answer = body
            elif line.strip():
                logger.warning(t("log_apart_output"), line.strip()[:300])
        process.wait()
    finally:
        proc.finished(process)
        try:
            job_file.unlink()
        except OSError:
            pass
    if "failed" in answer:
        raise RuntimeError(str(answer["failed"])[:300])
    if "answer" not in answer:
        if cancelled():
            return None
        raise RuntimeError(t("apart_no_answer").format(target=target))
    return answer["answer"]


def selftest(data: dict, report, cancelled) -> dict:
    """What the tests hand to a child: reports once, answers twice the
    number."""
    report(0, "halfway")
    return {"twice": int(data["number"]) * 2}


def _build_context(job: dict):
    from . import config as config_module
    from . import filesystem, translations
    from .pipeline import AppContext

    root = Path(job["root"])
    base = Path(job["output_base"]) if job.get("output_base") else None
    paths = filesystem.ProjectPaths(root=root, song=job.get("song") or "",
                                    **({"output_base": base} if base else {}))
    config = config_module.load_config(paths.config_file)
    translations.set_language(config.interface.language)
    store = filesystem.ProjectStore(paths.project_file, writable=False,
                                    quiet=True)
    return AppContext(config=config, paths=paths, store=store)


def main(argv=None) -> int:
    global IN_CHILD
    args = list(sys.argv[1:] if argv is None else argv)
    job = json.loads(Path(args[0]).read_text(encoding="utf-8"))
    IN_CHILD = True

    def say(body: dict) -> None:
        print(MARK + _dumps(body), flush=True)

    def report(*parts) -> None:
        say({"report": list(parts)})

    try:
        module_name, _sep, name = job["target"].partition(":")
        function = getattr(importlib.import_module(module_name), name)
        subject = job["data"] if job.get("data") is not None \
            else _build_context(job)
        say({"answer": function(subject, report, lambda: False)})
    except Exception as exc:  # noqa: BLE001 - the program gets the reason
        say({"failed": f"{type(exc).__name__}: {exc}"})
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
