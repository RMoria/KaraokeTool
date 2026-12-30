"""M.17 - the parts of every helper, checked (v1.0.317).

The owner, 24 December: "Zet per helper welke onderdelen wel en niet
gelukt zijn. Laat logging ergens komen dat jij het kunt zien en kijk er
dan ook naar. Maak kleine tests om te kijken of de onderdelen werken".

Two sources, side by side in ``beheer\\helper_onderdelen.md`` (and as data
in ``helper\\kt_work\\onderdelen\\<pc>.json``):

* **Small tests on the helper** (:func:`check`, a task of the storage
  kind): ffmpeg makes a sound of a second; each side installation
  (murmel, Transformers for BuzzASR and mixed-nl, onnx-asr for Parakeet
  and Canary) is imported in a process of its own; murmel's access is
  asked of Hugging Face; the shares are written to. Every test says the
  real line it failed with (never a token).
* **What its rounds did** (:func:`from_rounds`): the answers of the last
  days in the analysis files, per computer and part - how often it went
  well, how often not, and the commonest reason.

At the start of the program (after :data:`FIRST_S`) and every day at
:data:`DAILY_AT`.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "M.17"
TASK = "parts_check"
FOLDER = "onderdelen"
REPORT = "helper_onderdelen.md"
#: The tests run this long after the start, then every day at this hour.
FIRST_S = 600.0
DAILY_AT = "04:30"
#: The helpers have this long to answer.
WAIT_S = 1800.0
#: The rounds of these days count (analysis files).
DAYS = 3
#: A part's own test in a process of its own, at most this long.
PART_TIMEOUT_S = 300
#: The side installations: part -> (folder, what is imported).
SIDES = {"murmel": ("KaraokeToolMurmel/pkg7", "murmel_flash"),
         "transformers": ("KaraokeToolHF", "transformers"),
         "onnx_asr": ("KaraokeToolOnnxAsr", "onnx_asr")}
#: Tests of the analysis files: test -> how a part is named in an answer.
ROUND_TESTS = ("C.19", "E.25", "K.16", "C.3", "K.3", "C.16C", "C.16")
TOKEN = re.compile(r"hf_[A-Za-z0-9]{8,}")


def clean(text) -> str:
    """One line, never a token."""
    return TOKEN.sub("hf_***", " ".join(str(text or "").split()))[:240]


# -- on the helper ------------------------------------------------------------

def _ffmpeg(work: Path) -> dict:
    import math
    import struct
    import wave

    from . import ffmpeg

    tone = work / "tone.wav"
    with wave.open(str(tone), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(b"".join(
            struct.pack("<h", int(8000 * math.sin(i / 8.0)))
            for i in range(16000)))
    made = ffmpeg.convert_to_wav(tone, work / "tone16.wav",
                                 sample_rate=16000, channels=1)
    return {"ok": Path(made).exists()}


def _side(name: str, folder: str, module: str, work: Path) -> dict:
    """``module`` imported beside the program, as its rounds do."""
    from . import proc, side_install

    root = side_install.root_of(folder)
    deps = root / "deps"
    if not deps.is_dir():
        return {"ok": None, "why": t("m17_not_installed")}
    probe = work / f"probe_{name}.py"
    probe.write_text(
        "import sys\nsys.path.insert(0, sys.argv[1])\n"
        f"import {module}\n"
        "extra = ''\n"
        "try:\n    import torchcodec\nexcept Exception as exc:\n"
        "    extra = 'torchcodec: ' + type(exc).__name__\n"
        "print('ok', extra)\n", encoding="utf-8")
    result = proc.run([sys.executable, str(probe), str(deps)],
                      timeout=PART_TIMEOUT_S, check=False)
    lines = (result.stdout or "").strip().splitlines()
    if result.returncode == 0 and lines and lines[-1].startswith("ok"):
        return {"ok": True, "note": clean(lines[-1][2:])}
    tail = (result.stderr or result.stdout or "").strip().splitlines()
    return {"ok": False, "why": clean(tail[-1] if tail else
                                      f"exit {result.returncode}")}


def _murmel_access(repo: str) -> dict:
    from . import murmel_trial

    try:
        from huggingface_hub import HfApi

        HfApi().auth_check(repo)
    except ImportError:
        return {"ok": None, "why": t("m17_not_installed")}
    except Exception as exc:  # noqa: BLE001 - the reason is the answer
        return {"ok": False, "why": clean(f"{type(exc).__name__}: {exc}"),
                "flag": murmel_trial.has_access()}
    return {"ok": True, "flag": murmel_trial.has_access()}


def _shares(paths) -> dict:
    out = {}
    for path in paths or ():
        try:
            probe = Path(path) / f".kt_probe_{os.getpid()}"
            probe.write_text("1", encoding="utf-8")
            probe.unlink()
            out[str(path)] = {"ok": True}
        except OSError as exc:
            out[str(path)] = {"ok": False, "why": clean(exc)}
    return out


def check(shares=None, **_given) -> dict:
    """Task, on a helper: every part tried a little; ``{part: {"ok",
    "why"}}`` (``ok`` None: not there at all)."""
    from . import murmel_trial, temp_tidy

    parts: dict = {}
    with temp_tidy.work_dir("kt_m17_") as work:
        work = Path(work)
        for name, test in (("ffmpeg", lambda: _ffmpeg(work)),
                           ("murmel v5", lambda: _murmel_access(
                               murmel_trial.MODEL)),
                           ("murmel v7", lambda: _murmel_access(
                               murmel_trial.MODEL_7))):
            try:
                parts[name] = test()
            except Exception as exc:  # noqa: BLE001 - said in the table
                parts[name] = {"ok": False,
                               "why": clean(f"{type(exc).__name__}: {exc}")}
        # v1.0.344: the forced aligner was never tried here
        from . import helper_health, word_alignment

        trouble = helper_health.probe_aligner() \
            if word_alignment.is_available() else None
        parts["whisperx"] = {"ok": None, "why": t("m17_not_installed")} \
            if not word_alignment.is_available() else \
            {"ok": trouble is None, "why": clean(trouble)}
        for name, (folder, module) in SIDES.items():
            try:
                parts[name] = _side(name, folder, module, work)
            except Exception as exc:  # noqa: BLE001 - said in the table
                parts[name] = {"ok": False,
                               "why": clean(f"{type(exc).__name__}: {exc}")}
    for path, found in _shares(shares).items():
        parts[f"share {path}"] = found
    return {"parts": parts, "at": time.strftime("%Y-%m-%d %H:%M")}


# -- what the rounds did ------------------------------------------------------

def host_of(worker: str) -> str:
    for mark in ("-cpu", "-extra", "-mixed", "-gpu", "-program", "-card"):
        if mark in worker:
            return worker.split(mark)[0]
    return worker


def part_of(test: str, line: dict) -> list[tuple[str, bool, str]]:
    """``[(part, went well, why)]`` of one answer."""
    payload = line.get("payload") or {}
    result = line.get("result") or {}
    failed = result.get("failed")
    if test == "C.19":
        if failed:
            return [("c19 round", False, clean(failed))]
        out = [("whisper", True, "")]
        if "murmel" in result:
            out.append(("murmel", result.get("murmel") is not None,
                        clean(result.get("murmel_failed"))))
        return out
    if test in ("E.25", "K.16"):
        system = str(payload.get("system") or test)
        return [(system, not failed, clean(failed))]
    return [(test, not failed and result.get("ok", True) is not False,
             clean(failed))]


def from_rounds(analysis: Path, days: int = DAYS,
                now: float | None = None) -> dict:
    """``{host: {part: {"ok", "failed", "why"}}}`` of the answers of the
    last ``days`` (the tail of every analysis file of :data:`ROUND_TESTS`)."""
    now = time.time() if now is None else now
    since = time.strftime("%Y-%m-%d %H:%M", time.localtime(
        now - days * 86400))
    table: dict = defaultdict(lambda: defaultdict(
        lambda: {"ok": 0, "failed": 0, "why": Counter()}))
    for test in ROUND_TESTS:
        folder = Path(analysis) / test
        try:
            files = [p for p in folder.glob("run_*.jsonl")
                     if p.stat().st_mtime >= now - days * 86400]
        except OSError:
            continue
        for path in files:
            try:
                with path.open("rb") as handle:
                    handle.seek(0, 2)
                    size = handle.tell()
                    handle.seek(max(0, size - 20_000_000))
                    raw = handle.read().decode("utf-8", "replace")
            except OSError:
                continue
            for text in raw.splitlines():
                try:
                    line = json.loads(text)
                except ValueError:
                    continue
                if not isinstance(line, dict) or \
                        str(line.get("at") or "") < since:
                    continue
                host = host_of(str(line.get("worker") or ""))
                if not host:
                    continue
                for part, good, why in part_of(test, line):
                    cell = table[host][part]
                    cell["ok" if good else "failed"] += 1
                    if not good and why:
                        cell["why"][why[:90]] += 1
    return {host: {part: {"ok": cell["ok"], "failed": cell["failed"],
                          "why": cell["why"].most_common(1)[0][0]
                          if cell["why"] else ""}
                   for part, cell in parts.items()}
            for host, parts in table.items()}


# -- the program --------------------------------------------------------------

def _mark(found: dict) -> str:
    if found.get("ok") is None:
        return "-"
    return t("m17_ok") if found.get("ok") else t("m17_bad")


def write_report(path: Path, tests: dict, rounds: dict) -> Path:
    """The table the owner and Claude read: per computer the small tests,
    then what its rounds did."""
    hosts = sorted(set(tests) | set(rounds), key=str.lower)
    parts = sorted({part for found in tests.values()
                    for part in (found.get("parts") or {})})
    lines = [f"# {t('m17_title')}", "",
             t("m17_made").format(at=time.strftime("%Y-%m-%d %H:%M"),
                                  days=DAYS), "",
             f"## {t('m17_tests')}", ""]
    if parts:
        lines.append("| pc | " + " | ".join(parts) + " |")
        lines.append("|---" * (len(parts) + 1) + "|")
        for host in hosts:
            found = (tests.get(host) or {}).get("parts") or {}
            lines.append(f"| {host} | " + " | ".join(
                _mark(found[part]) if part in found else "?"
                for part in parts) + " |")
        lines.append("")
        for host in hosts:
            for part, found in sorted(((tests.get(host) or {})
                                       .get("parts") or {}).items()):
                if found.get("ok") is False:
                    lines.append(f"- {host} {part}: {found.get('why', '')}")
    else:
        lines.append(t("m17_no_tests"))
    lines += ["", f"## {t('m17_rounds')}", "",
              "| pc | " + t("m17_part") + " | ok | " + t("m17_failed") +
              " | " + t("m17_why") + " |", "|---|---|---|---|---|"]
    for host in hosts:
        for part, cell in sorted((rounds.get(host) or {}).items()):
            lines.append(f"| {host} | {part} | {cell['ok']} | "
                         f"{cell['failed']} | {cell['why']} |")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return Path(path)


def shares_of(context) -> list[str]:
    """The shares the helpers write to (the media, the overflow)."""
    out = []
    try:
        from . import media_mirror

        target = media_mirror.target_of(context.paths.config_dir)
        if target:
            out.append(str(target))
    except Exception:  # noqa: BLE001 - without
        pass
    try:
        from . import result_store, work_queue

        found = result_store.location(work_queue.data_root(
            work_queue.queue_for(context).ensure()))
        if found:
            out.append(str(found))
    except Exception:  # noqa: BLE001 - without
        pass
    return out


def run(context, cancelled=lambda: False) -> Path | None:
    """Every helper's tests and the rounds' answers, into the report."""
    from . import download_route, work_queue

    queue = work_queue.queue_for(context).ensure()
    place = queue.root / FOLDER
    place.mkdir(parents=True, exist_ok=True)
    hosts = download_route.helpers(context)
    jobs = [download_route._job(TASK, {"shares": shares_of(context)},
                                host, f"onderdelen {host}", CODE)
            for host in hosts]
    tests: dict = {}
    for path in place.glob("*.json"):
        try:
            tests[path.stem] = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue

    def on_answer(answer: dict) -> None:
        host = (answer.get("job") or {}).get("for", "")
        found = download_route._result(answer)
        if not host or not isinstance(found.get("parts"), dict):
            return
        before = tests.get(host, {}).get("parts") or {}
        for part, now in found["parts"].items():
            was = (before.get(part) or {}).get("ok")
            if was is not None and was != now.get("ok"):
                logger.info(t("log_m17_changed"), host, part,
                            _mark({"ok": was}), _mark(now),
                            now.get("why", ""))
        tests[host] = found
        try:
            (place / f"{host}.json").write_text(
                json.dumps(found, ensure_ascii=False, indent=1),
                encoding="utf-8")
        except OSError:
            pass

    if jobs:
        download_route._run(context, jobs, cancelled, on_answer, WAIT_S,
                            code=CODE)
    rounds = from_rounds(work_queue.data_root(queue) / "analysis")
    report = Path(context.paths.root) / "beheer" / REPORT
    try:
        write_report(report, tests, rounds)
    except OSError as exc:
        logger.warning(t("log_m17_failed"), exc)
        return None
    bad = sum(1 for found in tests.values()
              for part in (found.get("parts") or {}).values()
              if part.get("ok") is False)
    logger.info(t("log_m17_done"), len(tests), bad, report)
    return report


def keep_up(context, stop=None) -> None:
    """At the start and every day at :data:`DAILY_AT`."""
    wait = FIRST_S
    while True:
        if stop is not None:
            if stop.wait(wait):
                return
        else:
            time.sleep(wait)
        try:
            run(context)
        except Exception:  # noqa: BLE001 - a look, never the program
            logger.exception(t("log_m17_failed"), "-")
        wait = seconds_until(DAILY_AT)


def seconds_until(hhmm: str, now: float | None = None) -> float:
    now = time.time() if now is None else now
    hour, minute = (int(part) for part in hhmm.split(":"))
    moment = time.localtime(now)
    target = time.mktime((moment.tm_year, moment.tm_mon, moment.tm_mday,
                          hour, minute, 0, 0, 0, -1))
    if target <= now + 60:
        target += 86400
    return target - now
