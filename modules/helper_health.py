"""A helper that repairs itself (v1.0.33).

On 6 October two helpers spoiled rounds of the tests: on one, an update of
PyAV no longer fitted faster-whisper and the text reader did not load,
and it failed eleven video rounds within a second each; on the other,
Windows blocked DLLs of the Python environments. The rounds counted as
results.

Now a helper looks at itself, and at what goes wrong in a round:

* at the start of a lane it really tries its parts - Whisper decodes a
  bit of sound, the text reader starts, Roformer separates its trial
  tone - and does not only look whether a package is there;
* a round that fails on the environment (a DLL that does not load or is
  blocked, a module that is missing, packages that do not fit) is not a
  result: it goes back into the queue for another computer.

The first time a part fails, the helper repairs it: it asks its installer
to build that environment again (``repair.flag``; the next start sees it
as an update waiting). When the same part fails again after a repair:

* in a round, or the program's own environment at the start - the helper
  takes no new rounds at all and says why; the owner fixes it and starts
  the helper again;
* a part that is only one way of working (Roformer, the text reader,
  Demucs) failing at the start - that part is switched off on this
  computer and the helper goes on with the rest.

Every repair, switch-off and stop is noted on the laptop as well
(``logs/helper_repairs.log``), so the owner can read later what happened.
A new version of the helper starts with a clean slate.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import tempfile
import time
from pathlib import Path

from . import proc
from .translations import t

logger = logging.getLogger(__name__)

#: What the helper keeps about its own health, in its own folder.
HEALTH_FILE = "health.json"
#: The parts the installer is asked to build again, one per line.
REPAIR_FLAG = "repair.flag"
#: On the laptop: what every helper did about its health.
REPAIR_LOG = "helper_repairs.log"
#: The parts: the program's environment (Whisper, Demucs, PyTorch), the
#: Roformer environment, the text reader; Demucs is a part of its own for
#: switching off, but it is repaired with the program's environment.
PARTS = ("main", "demucs", "roformer", "ocr")
#: Which environment the installer builds again for a part.
REBUILD = {"main": "main", "demucs": "main", "roformer": "roformer",
           "ocr": "ocr"}
#: Parts that can be switched off and the helper still works.
OPTIONAL = ("demucs", "roformer", "ocr")

#: Texts in a failed round that mean the environment, not the round.
_FAULTS = (
    r"winerror 4551", r"application control",
    r"dll load failed", r"error loading .*\.dll",
    r"no module named", r"cannot import name",
    r"metadata_errors",                        # PyAV that does not fit
    r"procedure entry point", r"specified module could not be found",
    # Windows' own words come in the language of the computer: its error
    # numbers do not (126: a module not found, 127: a procedure not found).
    r"winerror 126\b", r"winerror 127\b",
)


def _ocr_missing_texts() -> list[str]:
    """The text reader's own 'not found' message, in both languages."""
    out = []
    try:
        from .translations import TRANSLATIONS          # type: ignore

        for table in TRANSLATIONS.values():
            text = table.get("err_video_ocr_missing")
            if text:
                out.append(text.split("{")[0].strip().lower())
    except Exception:  # noqa: BLE001 - only a better guess
        pass
    return [text for text in out if text]


def fault_of(answer: dict, job: dict | None = None) -> tuple[str, str] | None:
    """``(part, text)`` when a round's answer failed on the environment,
    else ``None``."""
    if not isinstance(answer, dict):
        return None
    text = str(answer.get("failed") or "")
    if not text:
        return None
    low = text.lower()
    needs = set((job or {}).get("needs") or ())
    if any(missing and missing in low for missing in _ocr_missing_texts()):
        return "ocr", text
    if not any(re.search(pattern, low) for pattern in _FAULTS):
        return None
    if "venv_separator" in low or "audio_separator" in low:
        return "roformer", text
    if "rapidocr" in low or "onnxruntime" in low and "ocr" in needs:
        return "ocr", text
    if "roformer" in needs and "demucs" not in needs:
        return "roformer", text
    if "ocr" in needs:
        return "ocr", text
    return "main", text


# -- the state ----------------------------------------------------------------

def _load(home: Path) -> dict:
    try:
        data = json.loads((Path(home) / HEALTH_FILE).read_text(
            encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except (OSError, ValueError):
        pass
    return {}


def _save(home: Path, state: dict) -> None:
    path = Path(home) / HEALTH_FILE
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        spare = path.with_name(path.name + f".{os.getpid()}.tmp")
        spare.write_text(json.dumps(state, ensure_ascii=False, indent=1),
                         encoding="utf-8")
        os.replace(spare, path)
    except OSError as exc:
        logger.warning(t("log_health_not_saved"), exc)


def state(home: Path, version: str = "") -> dict:
    """The health of this helper; a new version starts afresh."""
    data = _load(home)
    if version and data.get("version") != version:
        data = {"version": version, "repaired": {}, "off": [],
                "broken": None, "history": data.get("history", [])[-50:]}
    data.setdefault("version", version)
    data.setdefault("repaired", {})
    data.setdefault("off", [])
    data.setdefault("broken", None)
    data.setdefault("history", [])
    return data


def is_broken(home: Path) -> bool:
    return bool(_load(home).get("broken"))


def broken_reason(home: Path) -> dict | None:
    return _load(home).get("broken")


def clear_broken(home: Path) -> None:
    """The owner starts the helper again: it may try once more (the
    count of repairs stays, so a fault that comes back stops it again)."""
    data = _load(home)
    if data.get("broken"):
        data["broken"] = None
        _save(home, data)


def is_off(home: Path, part: str) -> bool:
    return part in (_load(home).get("off") or [])


def repair_waiting(home: Path) -> bool:
    return (Path(home) / REPAIR_FLAG).exists()


def repair_parts(home: Path) -> list[str]:
    try:
        text = (Path(home) / REPAIR_FLAG).read_text(encoding="utf-8")
    except OSError:
        return []
    return [line.strip() for line in text.splitlines() if line.strip()]


def _ask_repair(home: Path, part: str) -> None:
    wanted = REBUILD.get(part, "main")
    parts = repair_parts(home)
    if wanted not in parts:
        parts.append(wanted)
    (Path(home) / REPAIR_FLAG).write_text("\r\n".join(parts) + "\r\n",
                                          encoding="utf-8")


def _note(data: dict, what: str, part: str, fault: str) -> dict:
    entry = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "what": what,
             "part": part, "fault": str(fault)[:300]}
    data["history"] = (data.get("history") or [])[-49:] + [entry]
    return entry


def decide(home: Path, part: str, fault: str, version: str = "",
           at_start: bool = False) -> str:
    """What to do about a part that failed: ``"repair"`` (the first time,
    or the repair is already asked for), ``"off"`` (an optional part that
    fails again at the start) or ``"broken"`` (it failed again)."""
    data = state(home, version)
    repaired = data["repaired"]
    if repair_waiting(home) and REBUILD.get(part, "main") in \
            repair_parts(home):
        return "repair"
    if int(repaired.get(part, 0)) < 1:
        repaired[part] = int(repaired.get(part, 0)) + 1
        _ask_repair(home, part)
        _note(data, "repair", part, fault)
        _save(home, data)
        return "repair"
    if at_start and part in OPTIONAL:
        if part not in data["off"]:
            data["off"].append(part)
        _note(data, "off", part, fault)
        _save(home, data)
        _switch_off(home, part)
        return "off"
    data["broken"] = _note(data, "broken", part, fault)
    _save(home, data)
    return "broken"


def _switch_off(home: Path, part: str) -> None:
    """Roformer and the text reader get their marker, so the installer
    leaves them out too (the box in the helper's window shows it)."""
    from . import helper_options

    marker = helper_options.MARKERS.get(part)
    if marker:
        try:
            (Path(home) / marker).write_text("1\n", encoding="utf-8")
        except OSError:
            pass


def notify(share: str | Path | None, host: str, text: str) -> None:
    """A line on the laptop, in ``logs/helper_repairs.log``, to read later."""
    if not share:
        return
    path = Path(share) / "logs" / REPAIR_LOG
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {host}  "
                         f"{text}\n")
    except OSError as exc:
        logger.warning(t("log_health_not_saved"), exc)


def part_name(part: str) -> str:
    return t(f"helper_part_{part}")


# -- looking at the parts -------------------------------------------------------

MAIN_CHECK = r'''
import os, tempfile, wave
path = os.path.join(tempfile.mkdtemp(), "probe.wav")
w = wave.open(path, "wb")
w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
w.writeframes(b"\0\0" * 1600); w.close()
from faster_whisper.audio import decode_audio
decode_audio(path)
import numpy, soundfile, scipy.signal, scipy.sparse.linalg, librosa
print("ok")
'''

OCR_CHECK = r'''
from rapidocr_onnxruntime import RapidOCR
RapidOCR()
print("ok")
'''


def _try(code: str, python: str | None = None,
         timeout: float = 300.0) -> str | None:
    """Run a check in a process of its own; its last error line, or
    ``None`` when it worked."""
    folder = tempfile.mkdtemp(prefix="kt_probe_")
    script = Path(folder) / "probe.py"
    script.write_text(code, encoding="utf-8")
    try:
        result = proc.run([python or sys.executable, str(script)],
                          check=False, timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - a check, never a fall
        return str(exc)[:300]
    finally:
        try:
            script.unlink()
            os.rmdir(folder)
        except OSError:
            pass
    if result.returncode == 0 and "ok" in (result.stdout or ""):
        return None
    lines = [line.strip() for line in
             ((result.stderr or "") + "\n" + (result.stdout or ""))
             .splitlines() if line.strip()]
    return (lines[-1] if lines else f"exit {result.returncode}")[:300]


def probe_main(python: str | None = None) -> str | None:
    """Whisper decodes a bit of sound, the libraries of the measuring
    load."""
    return _try(MAIN_CHECK, python)


def probe_aligner(python: str | None = None) -> str | None:
    """v1.0.344: WhisperX loads, with the transformers under it."""
    return _try("import whisperx.alignment\nprint('ok')\n", python)


def probe_ocr(python: str | None = None) -> str | None:
    """The text reader starts."""
    return _try(OCR_CHECK, python)
