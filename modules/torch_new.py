"""v1.0.295: E.28 - a newer PyTorch, tried beside the program.

The owner, 17 December ("Maak tests voor alle nieuwe dingen"): the
program holds PyTorch below 2.9 (``requirements.txt``), while
audio-separator 0.46 and later is built on PyTorch 2.13. Before the
program moves, this trial puts PyTorch :data:`VERSION` (for the processor)
with Demucs beside the program (:mod:`modules.side_install`) and does, on
a few carnival songs, in two processes - one with the program's PyTorch,
one with the new one - the same:

* Demucs ``htdemucs`` on the song (the same seed, one shift): seconds and
  peak memory, and how alike the two voices are (the difference in dB
  under the voice: higher is more alike);
* what else the program asks of PyTorch's audio part: ``torchaudio``'s
  resampling, forced alignment (``forced_align``) and the MMS_FA bundle
  (WhisperX's and the program's word aligner), each "ok" or the error.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Sequence

from . import proc
from .translations import t
from . import temp_tidy

CODE = "E.28"
JOB_KIND = "torch_new"
PART = "e28"
RESULTS_FILE = "e28.json"
VERSION = "2.13"
FOLDER = "KaraokeToolTorchNew"
INDEX = "https://download.pytorch.org/whl/cpu"
SONGS = 3
ROUND_TIMEOUT_S = 3 * 3600
CHECKS = ("resample", "forced_align", "mms_fa")

RUNNER = r'''
def main():
    audio, folder, out = sys.argv[2:5]
    began = time.monotonic()
    found = {"checks": {}}
    try:
        import numpy as np
        import soundfile as sf
        import torch
        found["torch"] = torch.__version__
        torch.manual_seed(0)
        torch.set_num_threads(max(1, (os.cpu_count() or 2) - 1))
        from demucs.apply import apply_model
        from demucs.pretrained import get_model
        model = get_model("htdemucs")
        model.eval()
        wave, rate = sf.read(audio, dtype="float32", always_2d=True)
        mix = torch.from_numpy(np.ascontiguousarray(wave.T[:2]))
        if mix.shape[0] == 1:
            mix = mix.repeat(2, 1)
        ref = mix.mean(0)
        mean, std = ref.mean(), ref.std()
        with torch.no_grad():
            stems = apply_model(model, ((mix - mean) / std)[None],
                                shifts=1, split=True, overlap=0.25)[0]
        vocals = stems[model.sources.index("vocals")] * std + mean
        os.makedirs(folder, exist_ok=True)
        sf.write(os.path.join(folder, "vocals.wav"), vocals.numpy().T, rate)
        found["seconds"] = round(time.monotonic() - began, 1)
    except Exception as exc:
        print(f"{type(exc).__name__}: {exc}"[-300:], file=sys.stderr)
        return 2
    for name, check in (("resample", check_resample),
                        ("forced_align", check_align),
                        ("mms_fa", check_bundle)):
        try:
            check()
            found["checks"][name] = "ok"
        except Exception as exc:
            found["checks"][name] = f"{type(exc).__name__}: {exc}"[:160]
    found["peak_mb"] = peak_mb()
    with open(out, "w", encoding="utf-8") as handle:
        json.dump(found, handle)
    return 0

def check_resample():
    import torch, torchaudio
    torchaudio.functional.resample(torch.zeros(1, 44100), 44100, 16000)

def check_align():
    import torch, torchaudio
    emission = torch.randn(1, 50, 5).log_softmax(-1)
    targets = torch.tensor([[1, 2, 3]], dtype=torch.int32)
    torchaudio.functional.forced_align(emission, targets, blank=0)

def check_bundle():
    import torchaudio
    bundle = torchaudio.pipelines.MMS_FA
    bundle.get_dict()

sys.exit(main())
'''


def installed() -> dict:
    from . import side_install

    return side_install.ensure(
        FOLDER, ["demucs"], keep=side_install.KEEP - {"torch", "torchaudio"}
        | {"numpy"}, index_url=INDEX,
        with_deps=[f"torch=={VERSION}.*", f"torchaudio=={VERSION}.*"])


def alike_db(first: Path, second: Path) -> float | None:
    """How alike two voices are: the voice over the difference, in dB."""
    import numpy as np
    import soundfile as sf

    a, _ = sf.read(str(first), dtype="float32", always_2d=True)
    b, _ = sf.read(str(second), dtype="float32", always_2d=True)
    n = min(len(a), len(b))
    if not n:
        return None
    a, b = a[:n], b[:n]
    noise = float(np.sum((a - b) ** 2))
    signal = float(np.sum(a ** 2))
    if noise <= 0:
        return 99.0
    return round(10 * np.log10(max(signal, 1e-12) / noise), 1)


def run_round(job: dict, queue, stop) -> dict:

    from . import ffmpeg, side_install
    from .local_copy import fetched

    payload = job["payload"]
    with fetched(queue.root, job["id"], [payload["folder"]]) as (folder,), \
            temp_tidy.work_dir("kt_e28_") as work:
        folder, work = Path(folder), Path(work)
        original = next(iter(sorted(folder.glob("original.*"))), None)
        if original is None:
            return {"failed": t("e9_no_original")}
        try:
            audio = ffmpeg.convert_to_wav(original, work / "original.wav")
            new = installed()
            out = {}
            for side, deps in (("now", "-"), ("new", new["deps"])):
                out[side] = side_install.run_runner(
                    FOLDER, RUNNER, deps, [audio, work / side],
                    work / f"{side}.json", ROUND_TIMEOUT_S)
                if stop is not None and stop():
                    return {"cancelled": True}
            if "failed" not in out["now"] and "failed" not in out["new"]:
                out["alike_db"] = alike_db(work / "now" / "vocals.wav",
                                           work / "new" / "vocals.wav")
            out["size_mb"] = new.get("size_mb")
        except Exception as exc:  # noqa: BLE001 - one round, the answer says
            return {"failed": f"{type(exc).__name__}: {exc}"[:200]}
    return out


def run(context, report, cancelled) -> str:
    import shutil

    from . import __version__, test_panel, work_queue
    from .dutch_listeners import carnival_songs
    from .separation_trial import _clear_files, local_capabilities

    queue = work_queue.queue_for(context).ensure()
    version = work_queue.run_version(queue, CODE, __version__,
                                     test_panel.REMEASURE)
    store = work_queue.data_root(queue) / PART
    try:
        results = json.loads((store / RESULTS_FILE).read_text(
            encoding="utf-8"))
    except (OSError, ValueError):
        results = {}
    jobs, listed = [], []
    for mp3, _lyric in carnival_songs(context, SONGS):
        place = queue.files / PART / work_queue.job_id(mp3.name)
        place.mkdir(parents=True, exist_ok=True)
        target = place / f"original{mp3.suffix.lower()}"
        if not target.exists():
            shutil.copy2(mp3, target)
        key = f"{mp3.stem}|{version}"
        listed.append((mp3.stem, key))
        if key in results and "failed" not in results[key]:
            continue
        jobs.append({"id": work_queue.job_id("e28|" + key),
                     "kind": JOB_KIND, "class": "e28",
                     "needs": ["ffmpeg", "demucs", proc.at_least(queue.ram_need("e28"))],
                     "label": f"{mp3.stem} (torch {VERSION})"[:70],
                     "payload": {"key": key, "folder": place.relative_to(
                         queue.root).as_posix()}})
    if not listed:
        return t("front_to_back_nothing")
    steps = test_panel.Steps(report, CODE, len(jobs),
                             plan=[job["class"] for job in jobs],
                             forecast=work_queue.forecaster(queue, version))

    def on_answer(answer: dict) -> None:
        job = answer["job"]
        result = dict(answer.get("result") or {})
        result["worker"] = answer.get("worker", "")
        results[job["payload"]["key"]] = result
        try:
            store.mkdir(parents=True, exist_ok=True)
            (store / RESULTS_FILE).write_text(json.dumps(results),
                                              encoding="utf-8")
        except OSError:
            pass
        steps.tick(kind=job.get("class"))
        report(0, f"{job.get('label', '')}  ({result['worker']})")

    handlers = {JOB_KIND: run_round}
    if jobs:
        work_queue.run_jobs(queue, jobs, version, handlers, on_answer,
                            cancelled,
                            local_accept=work_queue.accept_for(
                                local_capabilities(), handlers),
                            can=sorted(local_capabilities()), test=CODE,
                            # v1.0.298: one way failing never stops the rest
                            try_first=False,
                            useful=lambda answer: "now" in (
                                answer.get("result") or {}))
    _clear_files(queue, PART)
    return report_text([(song, results.get(key) or {})
                        for song, key in listed])


def report_text(rows: Sequence[tuple[str, dict]]) -> str:
    from .aligners import _cell

    out = ["## " + t("e28_title").format(version=VERSION), "",
           t("e28_intro"), "", t("e28_cols"),
           "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | --- |"]
    for song, found in rows:
        now, new = found.get("now") or {}, found.get("new") or {}
        if not now and not new:
            out.append(f"| {song[:40]} | - | - | - | - | - | - | - "
                       f"| {str(found.get('failed', ''))[:80]} |")
            continue
        checks = new.get("checks") or {}
        bad = [f"{name}: {checks[name]}" for name in CHECKS
               if checks.get(name) not in (None, "ok")]
        why = "; ".join(bad) or new.get("failed", "") or now.get("failed", "")
        out.append(
            f"| {song[:40]} | {_cell(now.get('torch'))} "
            f"| {_cell(new.get('torch'))} | {_cell(now.get('seconds'))} "
            f"| {_cell(new.get('seconds'))} | {_cell(now.get('peak_mb'))} "
            f"| {_cell(new.get('peak_mb'))} | {_cell(found.get('alike_db'))} "
            f"| {str(why)[:120] or 'ok'} |")
    return "\n".join(out)
