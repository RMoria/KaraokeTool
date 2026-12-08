"""v1.0.211: E.16 - would the text readers of K.6 go faster on Pav's card?

The owner, 3 December: "kijk of er bij pav of het nuttig is (of mogelijk
is) om meer taken over de GPU te laten lopen" - and, on the proposal to
measure first: "gogo".

A task for the computer of the storage (Pav, :mod:`modules.storage_host`)
that measures, nothing changes:

* **Where the time of K.6 goes**: of a few videos at 100 % the pictures
  of :data:`MOMENTS` moments are taken out (the processor's work, also
  with a card) and read by RapidOCR and PARSeq as K.6 does - the seconds
  of both parts.
* **The readers on the card**: their ``.onnx`` models run in an
  environment of their own (``venv_gpu_measure`` beside the helper's,
  made once, with ``onnxruntime-gpu`` and the CUDA libraries it needs),
  on the processor and on the card, on pictures of K.6's sizes - the
  milliseconds of both.

From both the answer: how much faster a round of K.6 would be
(:func:`estimate`). ``nakijken\\gpu\\gpu_measure.json`` and the report.
"""
from __future__ import annotations

import json
import logging
import subprocess
import sys
import time
from pathlib import Path

from .translations import t

logger = logging.getLogger(__name__)

CODE = "E.16"
VENV = "venv_gpu_measure"
#: v1.0.213 (the run of 3 December: onnxruntime-gpu 1.32 saw CUDA on the
#: GTX 1650 but ran every model on the processor, saying nothing): the
#: version of CUDA 12, with its libraries.
PACKAGES = ("onnxruntime-gpu[cuda,cudnn]==1.22.0", "numpy")
MOMENTS = 12
VIDEOS = 3
FOLDER = "gpu"
FILE = "gpu_measure.json"
#: The script that times one model in the environment of the card.
SCRIPT = r'''
import json, os, sys, time
import numpy as np
import onnxruntime as ort
info = {"onnxruntime": ort.__version__,
        "available": ort.get_available_providers()}
try:
    ort.preload_dlls()
    info["preload"] = "ok"
except Exception as exc:
    info["preload"] = str(exc)[-300:]
try:
    # (a script of its own, in its own environment: no proc.run there;
    # no window either)
    import subprocess as sp
    info["card"] = sp.run(
        ["nvidia-smi", "--query-gpu=name,driver_version,memory.total,"
         "compute_cap", "--format=csv,noheader"], capture_output=True,
        text=True, timeout=30,
        creationflags=getattr(sp, "CREATE_NO_WINDOW", 0)).stdout.strip()
except Exception as exc:
    info["card"] = "no nvidia-smi: " + str(exc)[-100:]
ort.set_default_logger_severity(1)
out = []
for path in sys.argv[1:]:
    row = {"model": path}
    for name, providers in (("cpu", ["CPUExecutionProvider"]),
                            ("gpu", ["CUDAExecutionProvider",
                                     "CPUExecutionProvider"])):
        try:
            if name == "gpu":
                # why CUDA does not start, when it does not
                try:
                    ort.InferenceSession(path, providers=[
                        "CUDAExecutionProvider"])
                except Exception as exc:
                    row["cuda_error"] = str(exc)[-300:]
            session = ort.InferenceSession(path, providers=providers)
            row[name + "_providers"] = session.get_providers()
            feed = {}
            for put in session.get_inputs():
                shape = [d if isinstance(d, int) and d > 0 else None
                         for d in put.shape]
                if len(shape) == 4:
                    b, c, h, w = shape
                    base = os.path.basename(path).lower()
                    # the sizes K.6 gives them: a picture for finding
                    # the lines (a multiple of 32), strips of a line
                    if "det" in base:
                        shape = [b or 1, c or 3, h or 640, w or 640]
                    elif "cls" in base:
                        shape = [b or 8, c or 3, h or 48, w or 192]
                    else:
                        shape = [b or 8, c or 3, h or 48, w or 320]
                else:
                    shape = [d or 1 for d in shape]
                kind = np.float16 if "float16" in put.type else np.float32
                feed[put.name] = np.random.rand(*shape).astype(kind)
            for _ in range(3):
                session.run(None, feed)
            began = time.perf_counter()
            for _ in range(20):
                session.run(None, feed)
            row[name + "_ms"] = round(
                (time.perf_counter() - began) * 1000 / 20, 2)
        except Exception as exc:
            row[name + "_error"] = str(exc)[-300:]
    out.append(row)
print("RESULT" + json.dumps({"info": info, "models": out}))
'''


def models() -> list[str]:
    """The ``.onnx`` models of the text readers here."""
    found = []
    try:
        import rapidocr_onnxruntime

        found += sorted(str(p) for p in Path(
            rapidocr_onnxruntime.__file__).parent.rglob("*.onnx"))
    except ImportError:
        pass
    try:
        import rapidocr

        found += sorted(str(p) for p in Path(rapidocr.__file__).parent
                        .rglob("*.onnx"))
    except ImportError:
        pass
    for cache in (Path.home() / ".cache" / "onnxtr",
                  Path.home() / ".cache" / "rapidocr"):
        if cache.is_dir():
            found += sorted(str(p) for p in cache.rglob("*.onnx"))
    seen, out = set(), []
    for path in found:
        if Path(path).name not in seen:
            seen.add(Path(path).name)
            out.append(path)
    return out


def _run(command: list[str], timeout: float,
         env: dict | None = None) -> tuple[int, str]:
    from . import proc

    try:
        done = proc.run(command, timeout=timeout, check=False, env=env)
    except (OSError, subprocess.SubprocessError) as exc:
        return 1, str(exc)
    return done.returncode, f"{done.stdout or ''}\n{done.stderr or ''}"


def card_env(home: Path) -> tuple[Path | None, str]:
    """The environment with onnxruntime-gpu, made once."""
    folder = Path(home) / VENV
    python = folder / ("Scripts/python.exe" if sys.platform.startswith(
        "win") else "bin/python")
    if not python.exists():
        code, said = _run([sys.executable, "-m", "venv", str(folder)], 600)
        if code or not python.exists():
            return None, said[-300:]
    _run([str(python), "-m", "pip", "uninstall", "-y", "onnxruntime-gpu",
          "onnxruntime"], 600)
    code, said = _run([str(python), "-m", "pip", "install", "--quiet",
                       *PACKAGES], 3600)
    if code:
        return None, said[-300:]
    return python, ""


def on_card(python: Path, paths: list[str]) -> list[dict]:
    script = Path(python).parents[1] / "measure.py"
    script.write_text(SCRIPT, encoding="utf-8")
    # v1.0.214 (the run of 3 December: "no CUDA-capable device is
    # detected"): an extra lane keeps the card hidden from its rounds;
    # the measurement looks at it all the same
    import os

    seeing = {key: value for key, value in os.environ.items()
              if key != "CUDA_VISIBLE_DEVICES"}
    code, said = _run([str(python), str(script), *paths], 1800, seeing)
    # what onnxruntime said of CUDA on its way (it falls back silently)
    told = [line.strip()[-200:] for line in said.splitlines()
            if any(word in line for word in ("CUDA", "cudnn", "cuDNN",
                                             "cublas", "TensorRT"))
            and not line.startswith("RESULT")][:12]
    for line in said.splitlines():
        if line.startswith("RESULT"):
            found = json.loads(line[len("RESULT"):])
            return [{"info": {**(found.get("info") or {}),
                              "told": told}}] + \
                list(found.get("models") or [])
    return [{"error": said[-300:]}]


def split(videos: list[str], moments: int = MOMENTS) -> dict:
    """Seconds taking pictures out, and reading them, as K.6 does."""
    from . import video_lyrics
    from .video_parseq_check import FIRST, SECOND

    rapid = video_lyrics.make_ocr(SECOND)
    parseq = video_lyrics.make_ocr(FIRST)
    taking = reading = 0.0
    pictures = 0
    for video in videos:
        try:
            duration, width, height = video_lyrics.video_info(Path(video))
        except Exception:  # noqa: BLE001 - the next video
            continue
        size = (video_lyrics.FRAME_WIDTH,
                video_lyrics.frame_height(width, height))
        for number in range(moments):
            moment = duration * (number + 1) / (moments + 1)
            began = time.perf_counter()
            frames = video_lyrics.read_frames(Path(video), moment, 0.1, 10,
                                              size)
            taking += time.perf_counter() - began
            if not frames:
                continue
            began = time.perf_counter()
            lines = rapid(frames[0][1])
            parseq.refine(frames[0][1], lines)
            reading += time.perf_counter() - began
            pictures += 1
    return {"pictures": pictures, "taking_s": round(taking, 2),
            "reading_s": round(reading, 2)}


def estimate(parts: dict, timed: list[dict]) -> dict:
    """How much faster K.6 would be with the readers on the card: the
    reading divided by the readers' gain (the mean over the models that
    ran on the card), the taking out as it is."""
    gains = [row["cpu_ms"] / row["gpu_ms"] for row in timed
             if row.get("cpu_ms") and row.get("gpu_ms") and
             "CUDAExecutionProvider" in (row.get("gpu_providers") or [])]
    if not gains or not parts.get("pictures"):
        return {"gain": None, "round": None}
    gain = sum(gains) / len(gains)
    before = parts["taking_s"] + parts["reading_s"]
    after = parts["taking_s"] + parts["reading_s"] / gain
    return {"gain": round(gain, 2),
            "round": round(before / after, 2) if after else None}


def measure(videos: list) -> dict:
    """The task on the computer of the storage."""
    from . import test_board

    import os

    home = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / \
        "KaraokeToolHelper"
    test_board.running(CODE, phase=t("e16_split"))
    parts = split([str(video) for video in videos])
    test_board.running(CODE, phase=t("e16_env"))
    python, why = card_env(home)
    timed = on_card(python, models()) if python else [{"error": why}]
    return {"parts": parts, "models": timed,
            "estimate": estimate(parts, timed)}


def run(context, report, cancelled) -> str:
    from . import karafun_check, storage_host, test_board, video_trial

    folder = karafun_check.read_folder(video_trial.videos_folder(context))
    try:
        videos = sorted(str(path) for path in folder.iterdir()
                        if path.suffix.lower() in
                        video_trial.VIDEO_SUFFIXES)[:VIDEOS]
    except OSError:
        videos = []
    test_board.running(CODE, phase=t("e16_asking"))
    found = storage_host.ask(context, "e16_measure", {"videos": videos},
                             cancelled, CODE)
    if found is None:
        return t("e16_no_host")
    place = Path(context.paths.root) / "nakijken" / FOLDER
    place.mkdir(parents=True, exist_ok=True)
    (place / FILE).write_text(json.dumps(found, indent=1), encoding="utf-8")
    parts, guess = found.get("parts") or {}, found.get("estimate") or {}
    lines = [t("e16_parts").format(**{"pictures": parts.get("pictures", 0),
                                      "taking": parts.get("taking_s", 0),
                                      "reading": parts.get("reading_s", 0)})]
    for row in found.get("models") or []:
        if "info" in row:
            info = row["info"]
            lines.append(t("e16_info").format(
                card=info.get("card") or "-",
                version=info.get("onnxruntime") or "-",
                available=", ".join(info.get("available") or []) or "-",
                preload=info.get("preload") or "-"))
            continue
        lines.append(t("e16_model").format(
            model=Path(str(row.get("model", "?"))).name,
            cpu=row.get("cpu_ms", "-"), gpu=row.get("gpu_ms", "-"),
            where=str(row.get("cuda_error") or row.get("gpu_error") or
                      row.get("error") or "")[:160] or
            ", ".join(row.get("gpu_providers") or []) or "-"))
    lines.append(t("e16_estimate").format(
        gain=guess.get("gain") or "-", round=guess.get("round") or "-",
        path=place / FILE))
    return "\n".join(lines)
